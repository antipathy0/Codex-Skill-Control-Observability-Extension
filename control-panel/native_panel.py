"""Translate a verified native-window context into shared Personal Skills operations."""

from pathlib import Path
import re
from time import monotonic

from catalog import MARKET_ROOT, path_key, scan
from client_view import ClientView
from controller import Preferences
from native import DISCOVERY_FLAGS, invocation
from runtime import AppServer, Blocked


THREAD_ID = re.compile(r"[0-9a-fA-F]{8}(?:-[0-9a-fA-F]{4}){3}-[0-9a-fA-F]{12}")


class NativePanel:
    def __init__(self, state, codex_home, *, cli_executable=None, process_env=None, user_root=None,
                 server=None, scanner=None, audit_enabled=False):
        self.state = state
        self.codex_home = codex_home
        self.cli_executable = cli_executable
        self.process_env = process_env
        self.audit_enabled = audit_enabled
        self.server = server or self.app_server
        self.view = ClientView(Preferences(state), None, lambda: None,
                               scanner=scanner or (lambda project: scan(
                                   project, user_root=user_root, codex_home=codex_home)))
        self.context = None
        self.project = None
        self.thread = None
        self.latest_turn = None
        self.audit_ids = set()
        self.observed = {}
        self.status = "打开一条本地 Codex 对话以管理项目。"
        self.revision = None
        self.snapshot_cache = None
        self.next_scan = 0
        self.retry_after = 0

    def app_server(self, project):
        return AppServer(self.codex_home, project, native=True, overrides=DISCOVERY_FLAGS,
                         process_env=self.process_env, executable=self.cli_executable)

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
        self.audit_ids = set()
        self.observed = {}
        self.next_scan = self.retry_after = 0
        self.view.invalidate()
        self.snapshot_cache = None
        self.status = "打开一条本地 Codex 对话以管理项目。"
        if key is None:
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
            self.audit_ids = {thread}
            if isinstance(native.get("sessionId"), str):
                self.audit_ids.add(native["sessionId"])
            self.status = ""
        except (Blocked, OSError) as exc:
            self.retry_after = monotonic() + 4
            self.status = str(exc)

    def refresh_catalog(self):
        project = self.project or MARKET_ROOT
        self.view.load_rows(project)
        self.next_scan = monotonic() + 15
        if self.project is not None:
            try:
                with self.server(project) as server:
                    discovered = server.skills()
                    try:
                        self.latest_turn = self.latest_saved_turn(server)
                    except Blocked:
                        self.latest_turn = None
                self.observed = {path_key(row["path"]): bool(row["enabled"])
                                 for row in discovered["skills"]} if not discovered.get("errors") else {}
            except (Blocked, OSError):
                self.observed = {}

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
        if self.snapshot_cache is not None and not updated and revision == self.revision:
            return self.snapshot_cache
        self.revision = revision
        self.view.preferences = Preferences(self.state)
        result = self.view.snapshot(self.project or MARKET_ROOT,
                                    thread=self.thread if owner == "session" else None)
        result.update(context=self.context, owner=owner, hasSession=self.thread is not None,
                      project=result["project"] if self.project else None, status=self.status,
                      invocationAvailable=bool(self.project and self.observed), auditEnabled=self.audit_enabled,
                      latestTurn=self.latest_turn)
        for item in result["skills"]:
            row = self.view.rows[item["id"]]
            item["discovery"] = self.observed.get(row.key)
        result["audit"] = [{"skill": item["skill.name"], "kind": item["skill.invocation_type"],
                            "turn": item["turn.id"]}
                           for item in self.view.preferences.audit_rows(include_self_reports=True)
                           if item.get("conversation.id") in self.audit_ids
                           and item["skill.invocation_type"] in ("explicit", "implicit", "self_report")][:15]
        self.snapshot_cache = result
        return result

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
        if action in ("invoke", "prepare"):
            return self.command(request, thread)
        if action == "self-report":
            return self.record_self_report(request.get("skill"))
        if action not in ("select", "policy", "mode", "level", "reset"):
            raise Blocked("未知工具栏操作。")
        self.view.change_project(self.project, request, thread=thread)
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
                                      "skill.name": name.strip(), "skill.invocation_type": "self_report"})
        self.latest_turn = turn
        self.snapshot_cache = None
        return {"message": "已将模型自报标记在最近一轮。"}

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
        if mode != "smart" and any(self.observed.get(key) is not True for key in picks):
            raise Blocked("Codex 未确认全部所选 Skill 可被发现。")
        rows = list(self.view.rows.values())
        command = invocation(rows, picks, policy, mode, level, native_paths=True)
        mentions = [{"name": row.name, "path": str(row.path)} for row in rows if row.key in picks] if mode != "smart" else []
        return {"draft": command, "mentions": mentions}
