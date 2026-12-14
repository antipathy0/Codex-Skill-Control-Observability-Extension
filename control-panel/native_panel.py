"""Translate a verified native-window context into shared Personal Skills operations."""

from collections import defaultdict
from contextlib import ExitStack
from datetime import date, timedelta
from functools import partial
from hashlib import sha256
from pathlib import Path
import re
from time import monotonic, time_ns

from catalog import MARKET_ROOT, path_key, scan
from client_view import ClientView
from controller import Preferences
from native import DISCOVERY_FLAGS, SKILL_REFERENCE_NAME, invocation
from runtime import AppServer, Blocked
from usage_report import PERIODS, RUNTIME_KINDS, invocation_timestamp, project_id, summarize_usage


THREAD_ID = re.compile(r"[0-9a-fA-F]{8}(?:-[0-9a-fA-F]{4}){3}-[0-9a-fA-F]{12}")


class NativePanel:
    def __init__(self, state, codex_home, *, cli_executable=None, process_env=None, user_root=None,
                 server=None, scanner=None, audit_enabled=False, audit_status=None, name_references=False,
                 picker_references=False):
        self.state = state
        self.codex_home = codex_home
        self.cli_executable = cli_executable
        self.process_env = process_env
        self.audit_enabled = audit_enabled
        self.audit_status = audit_status
        self.usage_chats = {}
        self.usage_project = None
        self.name_references = name_references
        self.picker_references = picker_references
        self.enabled_skill_paths = defaultdict(set)
        self.enabled_skill_names = defaultdict(set)
        self.picker_labels = {}
        self.entry_paths = defaultdict(set)
        self.server = server or self.app_server
        self.discovered = ()
        scanner = scanner or partial(scan, user_root=user_root, codex_home=codex_home)
        self.view = ClientView(Preferences(state), None, lambda: None,
                               scanner=lambda project: scanner(project, discovered=self.discovered))
        self.context = None
        self.project = None
        self.thread = None
        self.latest_turn = None
        self.rollout = None
        self.rollout_revision = None
        self.next_turn_check = 0
        self.audit_ids = set()
        self.observed = {}
        self.status = "打开本地 Codex 对话以选择 Skill 和查看调用记录。"
        self.revision = None
        self.snapshot_cache = None
        self.next_scan = 0
        self.retry_after = 0
        self.discovery_ready = False
        self.settings_skill = self.codex_home / "skills" / ".system" / "match-settings-to-the-task" / "SKILL.md"
        self.config_tools = None
        self.discovery_started = 0
        self.discovery_stack = ExitStack()
        self.discovery_project = None
        self.discovery_server = None

    def app_server(self, project):
        return AppServer(self.codex_home, project, native=True, overrides=DISCOVERY_FLAGS,
                         process_env=self.process_env, executable=self.cli_executable)

    def close(self):
        self.discovery_project = self.discovery_server = None
        self.discovery_stack.close()
        self.config_tools = None

    def identify(self, context):
        declared = context.get("thread") if isinstance(context, dict) else None
        epoch = context.get("epoch") if isinstance(context, dict) else None
        if not isinstance(declared, str) or not THREAD_ID.fullmatch(declared) or type(epoch) is not int:
            return None
        return epoch, declared

    def observe(self, context):
        key = self.identify(context)
        if key == self.context and (key is None or self.project is not None or monotonic() < self.retry_after):
            return
        self.context = key
        self.project = self.thread = None
        self.latest_turn = None
        self.rollout = self.rollout_revision = None
        self.next_turn_check = 0
        self.audit_ids = set()
        self.observed = {}
        self.discovered = ()
        self.next_scan = self.retry_after = 0
        self.view.invalidate()
        self.snapshot_cache = None
        self.status = "打开本地 Codex 对话以选择 Skill 和查看调用记录。"
        if key is None:
            self.close()
            return

        _, thread = key
        try:
            with self.server(MARKET_ROOT) as server:
                found = server.rpc("thread/list", {
                    "includedThreadIds": [thread], "currentAccountOnly": True, "limit": 1,
                })
                if not any(row.get("id") == thread for row in found.get("data", [])):
                    raise Blocked("前台对话尚未出现在当前本机账号的会话记录中。")
                native = server.rpc("thread/read", {"threadId": thread, "includeTurns": False}).get("thread", {})
            directory = Path(native.get("cwd") or ".")
            if native.get("id") != thread or not directory.is_absolute() or not directory.is_dir():
                raise Blocked("无法从 Codex 核对前台对话的项目目录。")
            self.project = self.view.bind(directory, key)
            self.thread = thread
            rollout = native.get("path")
            sessions = self.codex_home / "sessions"
            if isinstance(rollout, str) and Path(rollout).is_absolute():
                try:
                    resolved = Path(path_key(rollout))
                    if resolved.is_relative_to(Path(path_key(sessions))):
                        self.rollout = resolved
                except OSError:
                    pass
            self.audit_ids = {thread}
            if isinstance(native.get("sessionId"), str):
                self.audit_ids.add(native["sessionId"])
            self.status = ""
        except (Blocked, OSError) as exc:
            self.close()
            self.retry_after = monotonic() + 4
            self.status = str(exc)

    def refresh_catalog(self):
        self.refresh_discovery()
        self.view.load_rows(self.project or MARKET_ROOT)
        self.next_scan = monotonic() + 15

    def comparable_bundles(self):
        # Only hash resources for same-name candidates with matching instructions.
        candidates = defaultdict(list)
        for row in self.view.rows.values():
            if row.sha:
                candidates[row.name.casefold(), row.sha].append(row)
        return {row.key: row.fingerprint for group in candidates.values() if len(group) > 1 for row in group}

    def refresh_discovery(self):
        project = self.project
        self.snapshot_cache = None
        self.discovered = ()
        self.observed = {}
        self.discovery_ready = False
        self.entry_paths.clear()
        self.enabled_skill_paths.clear()
        self.enabled_skill_names.clear()
        self.picker_labels.clear()
        if project is not None:
            try:
                if self.discovery_project != project:
                    self.close()
                    # Account plugin bundles finish syncing after this process initializes.
                    self.discovery_server = self.discovery_stack.enter_context(self.server(project))
                    self.discovery_project = project
                    self.discovery_started = monotonic()
                discovered = self.discovery_server.skills()
                self.refresh_latest_turn(self.discovery_server)
                self.discovery_ready = not discovered.get("errors")
                self.discovered = discovered["skills"] if self.discovery_ready else ()
                for skill in self.discovered:
                    path = path_key(skill["path"])
                    enabled = bool(skill["enabled"])
                    reported = skill["path"].removeprefix("\\\\?\\")
                    self.entry_paths[path].add(reported)
                    self.observed[path] = self.observed.get(path, False) or enabled
                    if enabled:
                        name = skill["name"]
                        self.enabled_skill_paths[name.casefold()].add(path)
                        self.enabled_skill_names[path].add(name)
                        label = (skill.get("interface") or {}).get("displayName")
                        if self.picker_references and isinstance(label, str) and label.strip():
                            self.picker_labels[path, name] = label
                if (self.discovery_ready and self.config_tools is None and self.settings_skill.is_file()
                        and path_key(self.settings_skill) not in self.observed):
                    self.config_tools = self.config_tools_enabled()
            except (Blocked, OSError):
                self.discovery_ready = False
                self.close()
                self.discovered = ()
                self.observed = {}
                self.entry_paths.clear()
                self.enabled_skill_paths.clear()
                self.enabled_skill_names.clear()
                self.picker_labels.clear()
                self.latest_turn = None

    def config_tools_enabled(self):
        # Optional on older clients. Missing metadata must not invalidate skills/list.
        try:
            result = self.discovery_server.rpc("experimentalFeature/list", {"limit": 200})
            return next((feature.get("enabled") for feature in result.get("data", [])
                         if feature.get("name") == "config_tools"), None)
        except (Blocked, OSError, KeyError, TypeError, AttributeError):
            return None

    def disabled_reason(self, row, policy):
        if row.disabled_reason:
            return row.disabled_reason
        if not row.available:
            return "入口不可用"
        if self.observed.get(row.key) is False:
            return "Codex 已禁用"
        if row.default == "off":
            return "配置中已禁用"
        if policy == "off":
            return "工具栏偏好已跳过"
        if self.discovery_ready and row.key not in self.observed:
            if (self.config_tools is False and row.name == "match-settings-to-the-task"
                    and row.key == path_key(self.settings_skill)):
                return "设置工具未开放（config_tools）"
            if row.plugin and monotonic() - self.discovery_started < 30:
                return "等待插件同步"
            return "Codex 未返回该入口"
        return ""

    def rollout_stamp(self):
        if self.rollout is not None:
            try:
                return self.rollout.stat().st_mtime_ns
            except OSError:
                pass
        return None

    def refresh_latest_turn(self, server):
        self.rollout_revision = self.rollout_stamp()
        self.next_turn_check = monotonic() + 3
        try:
            self.latest_turn = self.latest_saved_turn(server)
        except (Blocked, OSError):
            self.latest_turn = None

    def preferences_revision(self):
        stamps = []
        for path in (self.view.preferences.path, self.view.preferences.audit_path):
            try:
                info = path.stat()
                stamps.append((info.st_mtime_ns, info.st_size))
            except FileNotFoundError:
                stamps.append(None)
        return tuple(stamps)

    def snapshot(self, owner="project"):
        owner = "session" if owner == "session" and self.thread is not None else "project"
        revision = (owner, self.preferences_revision())
        updated = monotonic() >= self.next_scan
        if updated:
            self.refresh_catalog()
        elif self.rollout is not None and monotonic() >= self.next_turn_check:
            if self.rollout_stamp() != self.rollout_revision:
                previous_turn = self.latest_turn
                try:
                    with self.server(self.project) as server:
                        self.refresh_latest_turn(server)
                except (Blocked, OSError):
                    self.latest_turn = None
                    self.next_turn_check = monotonic() + 3
                updated = self.latest_turn != previous_turn
        if self.snapshot_cache is not None and not updated and revision == self.revision:
            return self.snapshot_cache
        self.revision = revision
        self.view.preferences = Preferences(self.state)
        result = self.view.snapshot(self.project or MARKET_ROOT,
                                    thread=self.thread if owner == "session" else None)
        result.update(context=self.context, owner=owner, hasSession=self.thread is not None,
                      project=result["project"] if self.project else None, status=self.status,
                      invocationAvailable=bool(self.project and self.observed), auditEnabled=self.audit_enabled,
                      auditStatus=self.audit_status, usageReportsAvailable=True,
                      latestTurn=self.latest_turn)
        result["discoveryReady"] = self.discovery_ready
        comparable_bundles = self.comparable_bundles()
        for item in result["skills"]:
            row = self.view.rows[item["id"]]
            item["discovery"] = self.observed.get(row.key)
            item["disabledReason"] = self.disabled_reason(row, item["policy"])
            names = self.enabled_skill_names.get(row.key, ())
            if len(names) == 1:
                item["nativeName"] = next(iter(names))
            item["entryPaths"] = sorted(self.entry_paths.get(row.key) or [str(row.path)], key=str.casefold)
            fingerprint = comparable_bundles.get(row.key)
            if fingerprint:
                tool_context = str(row.package_root) if row.bundle_tools or row.dependency_tools else ""
                item["equivalence"] = [fingerprint, row.default, tool_context, item["policy"]]
            if self.name_references and row.available and row.default != "off" and item["discovery"] is True:
                reference = self.reference_target(row)
                if not reference:
                    item["draftIssue"] = "同名入口无法准确指定，请在 Codex 的 $ 选择器里选来源。"
                elif self.picker_references:
                    item["pickerName"] = reference["name"]
        profile = self.view.preferences.project_profile(self.project) if self.project is not None else {}
        favorites = {key for key, saved in profile.get("favorites", {}).items() if saved is True}
        result["favorites"] = [skill_id for skill_id, row in self.view.rows.items()
                               if row.key in favorites]
        unavailable = favorites - {row.key for row in self.view.rows.values() if row.available}
        result["missingFavorites"] = [
            {"id": sha256(key.encode("utf-8")).hexdigest(), "name": Path(key).parent.name, "path": key}
            for key in sorted(unavailable)
        ]
        result["audit"], result["recent"] = self.call_history()
        self.snapshot_cache = result
        return result

    def skill_candidates(self):
        candidates = defaultdict(list)
        for skill_id, row in self.view.rows.items():
            if row.available:
                for name in {row.name, *self.enabled_skill_names.get(row.key, ())}:
                    candidates[name].append((skill_id, row.plugin))
        return candidates

    @staticmethod
    def event_skill(candidates, name, plugin):
        matches = [skill_id for skill_id, source in candidates.get(name, ()) if not plugin or plugin == source]
        return matches[0] if len(matches) == 1 else None

    def call_history(self):
        if not self.audit_ids:
            return [], []
        candidates = self.skill_candidates()
        audit, recent = {}, []
        for item in self.view.preferences.audit_rows(include_self_reports=True):
            conversation = item.get("conversation.id")
            if not isinstance(conversation, str) or conversation not in self.audit_ids:
                continue
            name, kind, turn = (item[key] for key in ("skill.name", "skill.invocation_type", "turn.id"))
            if not all(isinstance(value, str) and value for value in (name, kind, turn)):
                continue
            is_runtime = kind in RUNTIME_KINDS
            if not is_runtime and kind != "self_report":
                continue
            plugin = item.get("skill.plugin_id")
            plugin = plugin if isinstance(plugin, str) else ""
            if is_runtime:
                skill_id = self.event_skill(candidates, name, plugin)
                key = (turn, skill_id or (name, plugin))
                if skill_id and len(recent) < 10 and skill_id not in recent:
                    recent.append(skill_id)
            else:
                key = (turn, (name, plugin, kind))
            entry = audit.setdefault(key, {"skill": name, "kind": kind, "turn": turn})
            stamp = invocation_timestamp(item)
            if stamp and ("timeMs" not in entry or stamp.timestamp() * 1000 < entry["timeMs"]):
                entry["timeMs"] = int(stamp.timestamp()) * 1000
                entry["timeSource"] = item.get("timeSource", "timeUnixNano")
            if kind == "explicit":
                entry["kind"] = kind
            if plugin:
                entry.setdefault("plugin", plugin)
        return list(audit.values())[:30], recent

    def track_usage_scope(self):
        self.usage_project = project_id(self.project) if self.project else None
        for identity in self.audit_ids:
            self.usage_chats[identity] = (self.thread, self.usage_project)

    def record_usage_event(self, event):
        thread, project = self.usage_chats[event["conversation.id"]]
        enriched = {**event, "thread.id": thread, "project.id": project}
        if project == self.usage_project:
            skill_id = self.event_skill(self.skill_candidates(), event["skill.name"], event.get("skill.plugin_id"))
            if skill_id:
                enriched["skill.id"] = skill_id
        self.view.preferences.record(enriched)

    def usage_report(self, request):
        days, scope = request.get("days"), request.get("reportScope")
        if type(days) is not int or days not in PERIODS or scope not in ("project", "all"):
            raise Blocked("请选择有效的统计时间和范围。")
        rows = self.view.preferences.audit_rows(limit=None)
        chats = dict(self.usage_chats)
        for row in rows:
            identity, thread, directory = (row.get(field) for field in ("conversation.id", "thread.id", "project.id"))
            if all(isinstance(value, str) and value for value in (identity, thread, directory)):
                chats.setdefault(identity, (thread, directory))
        today = date.today()
        start = today - timedelta(days=days - 1) if days else None
        unknown = sorted({
            identity for row in rows if not row.get("project.id")
            and isinstance(identity := row.get("conversation.id"), str)
            and identity not in chats and THREAD_ID.fullmatch(identity)
            and (start is None or (stamp := invocation_timestamp(row)) is None or start <= stamp.date() <= today)
        })
        if unknown:
            try:
                with self.server(self.project) as server:
                    for offset in range(0, len(unknown), 100):
                        batch = unknown[offset:offset + 100]
                        history = server.rpc("thread/list", {
                            "includedThreadIds": batch, "currentAccountOnly": True, "limit": len(batch),
                        })
                        for thread in history.get("data", []):
                            directory = Path(thread.get("cwd") or ".")
                            if thread.get("id") in batch and directory.is_absolute():
                                chats[thread["id"]] = (thread["id"], project_id(directory))
            except (Blocked, OSError):
                pass
        candidates = self.skill_candidates()
        current = project_id(self.project)

        def lookup(project, name, plugin):
            return self.event_skill(candidates, name, plugin) if project == current else None

        return {"usageReport": summarize_usage(
            rows, days=days, project=current if scope == "project" else None,
            chats=chats, skill_lookup=lookup, today=today,
        )}

    def dispatch(self, context, request):
        self.observe(context)
        if (not isinstance(request, dict) or self.project is None or self.thread is None
                or not self.view.scope or request.get("scope") != self.view.scope):
            raise Blocked("会话已切换或无法核对，请在当前对话重试。")
        owner = request.get("owner")
        if owner not in ("project", "session"):
            raise Blocked("未知设置范围。")
        thread = self.thread if owner == "session" else None
        self.view.preferences = Preferences(self.state)
        action = request.get("action")
        if action == "usage-report":
            return self.usage_report(request)
        if action in ("invoke", "prepare"):
            return self.command(request, thread)
        if action == "self-report":
            return self.record_self_report(request.get("skill"))
        if action in ("favorite", "select", "policy"):
            self.refresh_discovery()
        if action == "favorite":
            self.view.load_rows(self.project)
            skill_id = request.get("id")
            row = self.view.rows.get(skill_id) if isinstance(skill_id, str) else None
            enabled = request.get("favorite")
            favorites = self.view.preferences.project_profile(self.project).setdefault("favorites", {})
            key = row.key if row else None
            if key is None and enabled is False and isinstance(skill_id, str):
                key = next((saved for saved in favorites if sha256(saved.encode("utf-8")).hexdigest() == skill_id), None)
            if key is None or not isinstance(enabled, bool) or enabled and not row.available:
                raise Blocked("此 Skill 已移动或不可用。")
            if enabled:
                favorites[key] = True
            else:
                favorites.pop(key, None)
            self.view.preferences.save()
            self.snapshot_cache = None
            return {}
        if action not in ("select", "policy", "mode", "level", "reset"):
            raise Blocked("未知工具栏操作。")
        self.view.change_project(self.project, request, thread=thread, selection_key=self.selection_key)
        self.snapshot_cache = None
        return {}

    def latest_saved_turn(self, server):
        turns = server.rpc("thread/turns/list", {
            "threadId": self.thread, "itemsView": "notLoaded", "limit": 1, "sortDirection": "desc",
        }).get("data", [])
        turn = turns[0].get("id") if turns else None
        return turn if isinstance(turn, str) and turn else None

    def record_self_report(self, name):
        if not isinstance(name, str) or not name.strip() or len(name.strip()) > 160:
            raise Blocked("请输入模型提到的 Skill 名称（最多 160 字）。")
        with self.server(self.project) as server:
            turn = self.latest_saved_turn(server)
        if turn is None:
            raise Blocked("当前对话还没有可核对的轮次。")
        self.view.preferences.record({"conversation.id": self.thread, "turn.id": turn,
                                      "time": str(time_ns()), "timeSource": "reported",
                                      "skill.name": name.strip(), "skill.invocation_type": "self_report"})
        self.latest_turn = turn
        self.snapshot_cache = None
        return {"message": "已将模型自报标记在最近一轮。"}

    def selection_key(self, row):
        names = self.enabled_skill_names.get(row.key, ())
        return (next(iter(names)) if len(names) == 1 else row.name).casefold()

    def reference_target(self, row):
        names = self.enabled_skill_names.get(row.key, ())
        if len(names) != 1:
            return None
        name = next(iter(names))
        if not SKILL_REFERENCE_NAME.fullmatch(name):
            return None
        same_name = self.enabled_skill_paths.get(name.casefold(), set())
        if self.picker_references:
            if len(same_name) > 1:
                siblings = [s for s in self.view.rows.values() if s.key in same_name]
                fingerprints = {s.fingerprint for s in siblings}
                if len(siblings) != len(same_name) or len(fingerprints) != 1 or "" in fingerprints:
                    return None
            target = {"name": name}
            if label := self.picker_labels.get((row.key, name)):
                target["label"] = label
            return target
        if same_name == {row.key}:
            return {"name": name, "path": str(row.path)}
        return None

    def command(self, request, thread):
        self.refresh_catalog()
        project = self.project
        settings = self.view.preferences.effective_profile(project, thread)
        policy = lambda row: self.view.preferences.policy(row, project, thread)
        if request["action"] == "invoke":
            skill_id = request.get("id")
            row = self.view.rows.get(skill_id) if isinstance(skill_id, str) else None
            if row is None or not row.available or not row.fingerprint:
                raise Blocked("此 Skill 已移动或不可用，请刷新后重试。")
            picks = {row.key: row.fingerprint}
            mode, level = "specified", "prompt"
        else:
            picks = settings.get("selected", {})
            mode = settings.get("mode", "smart")
            level = "prompt" if settings.get("level", "提示词级") == "提示词级" else "unavailable"
            if request.get("quick") is True:
                mode, level = "specified", "prompt"
        if mode != "smart" and any(self.observed.get(key) is not True for key in picks):
            raise Blocked("Codex 未确认全部所选 Skill 可被发现。")
        rows = list(self.view.rows.values())
        if mode != "smart" and any(row.key in picks and policy(row) == "off" for row in rows):
            raise Blocked("当前工具栏偏好会略过所选 Skill。")
        chosen = [row for row in rows if row.key in picks] if mode != "smart" else []
        reference_names = None
        mentions = []
        if self.name_references:
            reference_names = {}
            if len({self.selection_key(row) for row in chosen}) != len(chosen):
                raise Blocked("每个同名 Skill 请选择一个入口。")
            for row in chosen:
                target = self.reference_target(row)
                if not target:
                    raise Blocked(f"Codex 当前有多个或无法核对的 {row.name} 入口，无法按名称准确调用。")
                reference_names[row.key] = target["name"]
                mentions.append(target)
        else:
            mentions = [{"name": row.name, "path": str(row.path)} for row in chosen]
        command = invocation(rows, picks, policy, mode, level,
                             native_paths=not self.name_references or self.picker_references,
                             reference_names=reference_names)
        if self.picker_references and mode == "specified":
            command = command.partition("\n")[0]
        return {"draft": command, "mentions": mentions}
