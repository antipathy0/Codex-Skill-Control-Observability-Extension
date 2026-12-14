"""Project and session-scoped view for an independently verified desktop host."""

from copy import deepcopy
from hashlib import sha256
from pathlib import Path
from secrets import token_urlsafe

from catalog import POLICIES, scan
from runtime import Blocked


class ClientView:
    def __init__(self, preferences, app_server, focused_thread, *, scanner=scan):
        # The host owns this callback. Web/renderer requests cannot supply a thread or a path.
        self.preferences = preferences
        self.app_server = app_server
        self.focused_thread = focused_thread
        self.scanner = scanner
        self.invalidate()

    def invalidate(self):
        self.identity = None
        self.scope = ""
        self.rows = {}

    def resolve(self):
        thread_id = self.focused_thread()
        if not isinstance(thread_id, str) or not thread_id or len(thread_id) > 128:
            raise Blocked("前台会话未确认。")
        response = self.app_server.rpc("thread/read", {"threadId": thread_id, "includeTurns": False})
        thread = response.get("thread") or {}
        if thread.get("id") != thread_id or thread_id != self.focused_thread() or not thread.get("cwd"):
            raise Blocked("前台会话与官方会话元数据不一致。")
        cwd = Path(thread["cwd"])
        if not cwd.is_absolute() or not cwd.is_dir():
            raise Blocked("无法确认本地项目目录。")
        return self.bind(cwd, thread_id)

    def bind(self, directory, context):
        """Only a trusted native host can bind an explicitly chosen project."""
        project = directory.resolve()
        if not project.is_dir():
            raise Blocked("无法确认本地项目目录。")
        identity = (context, project)
        if identity != self.identity:
            self.scope = token_urlsafe(18)
            self.identity = identity
            self.rows = {}
        return project

    def load_rows(self, project):
        rows, self.plugins, self.scan_warnings = self.scanner(project)
        self.rows = {sha256(row.key.encode("utf-8")).hexdigest(): row for row in rows}

    def read(self):
        project = self.resolve()
        self.load_rows(project)
        return self.snapshot(project)

    def snapshot(self, project, *, thread=None):
        profile = self.preferences.effective_profile(project, thread)
        values = []
        chosen = []
        for skill_id, row in self.rows.items():
            policy = self.preferences.policy(row, project, thread)
            values.append({
                "id": skill_id, "name": row.name, "description": row.description,
                "origin": row.origin, "category": row.category, "available": row.available,
                "policy": policy, "effective": row.default,
                "manualUsage": row.manual_usage, "manualReason": row.manual_reason,
                "association": row.association, "duplicate": row.duplicate,
                "plugin": row.plugin, "license": row.license,
                "dependencies": [*row.dependency_skills, *row.dependency_notes],
            })
            if row.available and policy != "off" and row.key in profile.get("selected", {}):
                fingerprint = row.fingerprint
                if fingerprint and profile["selected"][row.key] == fingerprint:
                    chosen.append(skill_id)
        return {"scope": self.scope, "project": project.name or str(project.anchor), "skills": values,
                "selected": chosen, "mode": profile.get("mode", "smart"),
                "requestedLevel": profile.get("level", "提示词级"),
                "level": "项目偏好 · 未应用隔离"}

    def change(self, request):
        return self.change_project(self.resolve(), request)

    def change_project(self, project, request, *, thread=None, selection_key=None):
        if not isinstance(request, dict) or not self.scope or request.get("scope") != self.scope:
            raise Blocked("会话已切换，操作已取消。")
        action = request.get("action")
        profile = (self.preferences.project_profile(project) if thread is None
                   else self.preferences.session_profile(project, thread))
        if action == "mode" and request.get("value") in ("smart", "specified", "isolated"):
            profile["mode"] = request["value"]
        elif action == "level" and request.get("value") in ("提示词级", "技能发现级", "运行环境级"):
            profile["level"] = request["value"]
        elif action == "reset":
            for key in ("selected", "mode", "level", "policies"):
                profile.pop(key, None)
        elif action in ("select", "policy"):
            # Scan again so the ID and state are tied to the current catalog, including package upgrades.
            self.load_rows(project)
            skill_id = request.get("id")
            row = self.rows.get(skill_id) if isinstance(skill_id, str) else None
            if not row or not row.available:
                raise Blocked("技能入口已移除或不可用。")
            current_selection = self.preferences.effective_profile(project, thread).get("selected", {})
            if action == "select" and isinstance(request.get("selected"), bool):
                selected = profile.setdefault("selected", deepcopy(current_selection))
                if request["selected"]:
                    fingerprint = row.fingerprint
                    if not fingerprint or self.preferences.policy(row, project, thread) == "off":
                        raise Blocked("技能已禁用或无法核对内容。")
                    if selection_key:
                        for sibling in self.rows.values():
                            if sibling.key != row.key and selection_key(sibling) == selection_key(row):
                                selected.pop(sibling.key, None)
                    selected[row.key] = fingerprint
                else:
                    selected.pop(row.key, None)
            elif action == "policy" and isinstance(request.get("value"), str) and request["value"] in POLICIES:
                if request["value"] == "off" and row.key in current_selection:
                    profile.setdefault("selected", deepcopy(current_selection)).pop(row.key, None)
                self.preferences.update_policy(row, request["value"], project, thread)
                return self.snapshot(project, thread=thread)
            else:
                raise Blocked("技能状态请求无效。")
        else:
            raise Blocked("该宿主动作未授权。")
        self.preferences.save()
        return self.snapshot(project, thread=thread)
