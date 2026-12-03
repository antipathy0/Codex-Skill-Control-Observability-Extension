"""Private stdio bridge owned by the Personal Skills desktop test host."""

from base64 import b64encode
from hashlib import sha256
import json
import os
from pathlib import Path
import sys
from uuid import uuid4

DESKTOP = Path(__file__).resolve().parent
sys.path[:0] = [str(DESKTOP.parent), str(DESKTOP.parents[1])]

import loader
from catalog import MARKET_ROOT, path_key
from client_view import ClientView
from controller import Preferences
from native import (
    DISCOVERY_FLAGS, codex_home, invocation, launch, project_cli_flags, snapshot_discovery,
)
from runtime import AppServer, Blocked

UI_HASHES = {
    "panel.html": "1c068f69e6cf4c82b014ff5f9313d1ea03ac35f8cd9cb49bb80d1311b6353bfd",
    "panel.js": "21de3c687f29678bd1f2273a0de27d4fa4485d46e26238bb1bd2a149cc00e5e5",
    "panel.css": "d0efc331961465ddbf5aa7242423afbf866ea82c4d4bb9e4edac5b575e1ddb0b",
}
LEVELS = {"提示词级": "prompt", "技能发现级": "discovery", "运行环境级": "runtime"}


def trusted_html():
    content = {}
    for name, expected in UI_HASHES.items():
        raw = (DESKTOP / name).read_bytes()
        if sha256(raw).hexdigest() != expected:
            raise Blocked(f"面板资源校验失败：{name}")
        content[name] = raw.decode("utf-8")
    renderer = loader.assets()["renderer.js"]
    scripts = [renderer, content["panel.js"]]
    sources = " ".join(
        "'sha256-" + b64encode(sha256(script.encode("utf-8")).digest()).decode("ascii") + "'"
        for script in scripts
    )
    return (content["panel.html"].replace("@@CSP@@", sources)
            .replace("@@CSS@@", content["panel.css"]).replace("@@RENDERER@@", renderer)
            .replace("@@PANEL@@", scripts[1]))


class Bridge:
    def __init__(self, state, initial_project=None):
        self.state = state
        self.prefs = Preferences(state)
        starting = initial_project or self.prefs.data.get("injector_last_project") or self.prefs.data.get("toolbar", {}).get("project")
        self.project = Path(starting).expanduser().resolve() if starting else MARKET_ROOT
        if not self.project.is_dir():
            self.project = MARKET_ROOT
        self.view = ClientView(self.prefs, None, lambda: None)
        self.reports = {}
        self.set_project(self.project)

    def set_project(self, directory):
        self.project = self.view.bind(directory, uuid4().hex)
        self.session = None
        self.sessions = {}
        self.observed = None
        self.applied = "未启动"
        self.view.load_rows(self.project)

    def refresh_preferences(self):
        self.view.preferences = self.prefs = Preferences(self.state)

    def snapshot(self):
        result = self.view.snapshot(self.project)
        observation = self.observed or {}
        for row in result["skills"]:
            source = self.view.rows[row["id"]]
            row["checkedByCodex"] = observation.get(path_key(source.path)) if self.observed is not None else None
        result.update(
            projectPath=str(self.project), activeLevel=self.applied,
            session=self.session and self.session["id"], sessions=list(self.sessions.values()),
            warnings=len(self.view.scan_warnings), plugins=len(self.view.plugins), audit=self.audit(),
            reports=self.reports.get((self.project, self.session and self.session["id"]), []),
        )
        return result

    def audit(self):
        ids = {self.session["id"], self.session.get("sessionId")} if self.session else None
        return [
            {"skill": event["skill.name"], "kind": event["skill.invocation_type"],
             "turn": event["turn.id"], "time": event.get("time", "")}
            for event in self.prefs.audit_rows()
            if isinstance(event, dict) and event.get("skill.invocation_type") in {"explicit", "implicit"}
            and all(isinstance(event.get(key), str) for key in ("skill.name", "turn.id", "conversation.id"))
            and (ids is None or event["conversation.id"] in ids)
        ][:25]

    def codex(self):
        return AppServer(codex_home(), self.project, native=True, overrides=DISCOVERY_FLAGS)

    def session_list(self):
        with self.codex() as server:
            response = server.rpc("thread/list", {
                "cwd": str(self.project), "limit": 25, "currentAccountOnly": True,
            })
        sessions = {}
        for row in response["data"]:
            identifier = row.get("id")
            if isinstance(identifier, str) and 0 < len(identifier) <= 128:
                sessions[identifier] = {"id": identifier, "name": (row.get("name") or identifier[:12])[:160]}
        if self.session:
            identifier = self.session["id"]
            sessions.setdefault(identifier, self.sessions[identifier])
        self.sessions = sessions

    def select_session(self, identifier):
        if not isinstance(identifier, str) or identifier not in self.sessions:
            raise Blocked("请从当前项目的会话列表中选择。")
        with self.codex() as server:
            row = server.rpc("thread/read", {"threadId": identifier, "includeTurns": False})["thread"]
        cwd = row.get("cwd")
        if row.get("id") != identifier or not isinstance(cwd, str) or not Path(cwd).is_absolute() or path_key(cwd) != path_key(self.project):
            raise Blocked("Codex 未确认这个会话属于当前项目。")
        self.session = {"id": identifier, "sessionId": row.get("sessionId") or identifier}
        self.view.bind(self.project, uuid4().hex)
        self.view.load_rows(self.project)

    def action(self, request):
        op = request.get("op")
        if op == "bootstrap":
            return {"html": trusted_html()}
        if op == "project":
            self.refresh_preferences()
            project = Path(request["path"]).resolve()
            if not project.is_dir():
                raise Blocked("本地项目目录已不可用。")
            self.prefs.data["injector_last_project"] = str(project)
            self.prefs.save()
            self.set_project(project)
            return {"view": self.snapshot()}
        if op == "read":
            self.refresh_preferences()
            return {"view": self.snapshot()}
        if request.get("scope") != self.view.scope:
            raise Blocked("项目或会话已切换，请在当前视图中重试。")
        self.refresh_preferences()
        result = {}
        if op == "refresh":
            self.view.load_rows(self.project)
            self.observed = None
            with self.codex() as server:
                found = server.skills()
            if found.get("errors"):
                raise Blocked("Codex 报告了技能发现错误。")
            self.observed = {path_key(row["path"]): row["enabled"] for row in found["skills"]}
        elif op == "sessions":
            self.session_list()
        elif op == "session":
            self.select_session(request.get("value"))
        elif op == "clearSession":
            self.session = None
            self.view.bind(self.project, uuid4().hex)
            self.view.load_rows(self.project)
        elif op in {"select", "policy", "mode", "level", "reset"}:
            self.view.change_project(self.project, {**request, "action": op})
            self.refresh_preferences()
            self.applied = "未启动"
        elif op in {"copy", "launch"}:
            self.view.load_rows(self.project)
            rows = list(self.view.rows.values())
            profile = self.prefs.project_profile(self.project)
            mode = profile.get("mode", "smart")
            level = LEVELS.get(profile.get("level"), "prompt")
            policy = lambda row: self.prefs.policy(row, self.project)
            selected = profile.get("selected", {})
            if op == "launch" and mode == "isolated" and level == "runtime":
                raise Blocked("运行环境级隔离仍由原独立面板的高级功能处理。")
            if op == "launch" and mode == "isolated" and level == "discovery":
                flags = snapshot_discovery(self.project, selected, rows)
                launch(self.project, flags)
                self.applied = "新 CLI 会话 · 技能发现级（已核验）"
            else:
                result["clipboard"] = invocation(rows, selected, policy, mode, level)
                if op == "launch":
                    flags = project_cli_flags(self.project, rows, profile.get("policies", {}))
                    launch(self.project, flags)
                    self.applied = "新 CLI 会话 · " + ("仅提示词" if mode == "isolated" else "项目启停规则")
        elif op == "report":
            value = request.get("value")
            if not isinstance(value, str) or not value.strip() or len(value) > 160:
                raise Blocked("请输入 1 至 160 个字的模型自报告。")
            key = (self.project, self.session and self.session["id"])
            self.reports[key] = [value.strip(), *self.reports.get(key, [])][:20]
        else:
            raise Blocked("未知面板操作。")
        result["view"] = self.snapshot()
        return result


def main():
    state = Path(sys.argv[1])
    bridge = Bridge(state, os.environ.get("PERSONAL_SKILLS_DESKTOP_PROJECT"))
    for line in sys.stdin:
        try:
            request = json.loads(line)
            if not isinstance(request, dict) or len(line) > 8192:
                raise Blocked("无效的面板消息。")
            response = bridge.action(request)
        except (Blocked, loader.Rejected, OSError, ValueError, TypeError, KeyError) as error:
            response = {"error": str(error)}
        print(json.dumps(response, ensure_ascii=True), flush=True)


if __name__ == "__main__":
    main()
