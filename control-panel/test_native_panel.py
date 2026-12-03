"""Exercise the shared preference file through both native and workbench interfaces."""

from contextlib import contextmanager
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from catalog import scan
from client_view import ClientView
from controller import Preferences
from native_panel import NativePanel
from runtime import Blocked


FIRST = "019aeed0-0001-7000-8000-001000000000"
SECOND = "019aeed0-0002-7000-8000-002000000000"
THIRD = "019aeed0-0003-7000-8000-003000000000"


class NativePanelTest(unittest.TestCase):
    def setUp(self):
        temporary = TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.state = self.root / "preferences"
        self.projects = {}
        for thread in (FIRST, SECOND, THIRD):
            project = self.root / ("B" if thread == THIRD else "A")
            skill = project / ".agents" / "skills" / "panel-fixture" / "SKILL.md"
            skill.parent.mkdir(parents=True, exist_ok=True)
            skill.write_text("---\nname: panel-fixture\ndescription: Verify local prefs.\n---\n\nNo action.\n",
                             encoding="utf-8")
            self.projects[thread] = project
        self.context = {"thread": FIRST, "epoch": 1}
        self.panel = self.make_panel()

    def scanner(self, project):
        return scan(project, self.root, self.root)

    def make_panel(self):
        return NativePanel(self.state, self.root / ".codex", scanner=self.scanner, server=self.fake_server)

    @contextmanager
    def fake_server(self, project):
        case = self

        class Server:
            def rpc(self, method, params):
                if method == "thread/list":
                    assert params["currentAccountOnly"] is True
                    return {"data": [{"id": thread} for thread in params["includedThreadIds"]
                                     if thread in case.projects]}
                if method == "thread/read":
                    thread = params["threadId"]
                    return {"thread": {"id": thread, "cwd": str(case.projects[thread])}}
                if method == "thread/turns/list":
                    assert params["itemsView"] == "notLoaded" and params["limit"] == 1
                    return {"data": [{"id": "latest-" + params["threadId"]}]}
                raise AssertionError(method)

            def skills(self):
                rows, _, _ = case.scanner(project)
                return {"skills": [{"path": str(row.path), "enabled": row.default != "off"} for row in rows]}

        yield Server()

    def snap(self, owner="project"):
        self.panel.observe(self.context)
        return self.panel.snapshot(owner)

    def fixture(self, view):
        return next(row for row in view["skills"] if row["name"] == "panel-fixture")

    def write(self, action, owner="project", **fields):
        scope = self.snap(owner)["scope"]
        return self.panel.dispatch(self.context, {"scope": scope, "owner": owner, "action": action, **fields})

    def test_bundled_cli_is_available_without_path_entry(self):
        executable = self.root / "resources" / "codex.exe"
        executable.parent.mkdir()
        executable.touch()
        with patch("runtime.shutil.which", return_value=None) as lookup:
            panel = NativePanel(self.state, self.root / ".codex", cli_executable=executable)
            self.assertEqual(Path(panel.app_server(self.projects[FIRST]).executable), executable)
            lookup.assert_not_called()

    def test_projects_sessions_and_other_frontend(self):
        view = self.snap()
        skill = self.fixture(view)["id"]
        project = self.projects[FIRST]
        workbench = ClientView(Preferences(self.state), None, lambda: None, scanner=self.scanner)
        workbench.bind(project, "workbench")
        workbench.load_rows(project)
        workbench.change_project(project, {"scope": workbench.scope, "action": "policy", "id": skill, "value": "manual"})
        self.assertEqual(self.fixture(self.snap())["policy"], "manual")

        self.write("policy", "session", id=skill, value="off")
        self.assertEqual(self.fixture(self.snap("session"))["policy"], "off")
        self.assertEqual(self.fixture(self.snap())["policy"], "manual")
        self.write("mode", "project", value="specified")
        self.assertEqual(Preferences(self.state).project_profile(project)["mode"], "specified")

        self.context = {"thread": SECOND, "epoch": 2}
        self.assertEqual(self.fixture(self.snap("session"))["policy"], "manual")
        self.context = {"thread": THIRD, "epoch": 3}
        self.assertEqual(self.snap()["mode"], "smart")
        with self.assertRaises(Blocked):
            self.panel.dispatch(self.context, {"scope": view["scope"], "owner": "project", "action": "reset"})
        self.context = {"thread": FIRST, "epoch": 4}
        self.assertNotEqual(self.snap()["scope"], view["scope"])
        self.assertEqual(self.fixture(self.snap("session"))["policy"], "off")

        self.panel = self.make_panel()
        self.assertEqual(self.fixture(self.snap("session"))["policy"], "off")
        self.write("reset", "session")
        self.assertEqual(self.fixture(self.snap("session"))["policy"], "manual")

    def test_invocation_is_scoped_and_audit_uses_runtime_events(self):
        skill = self.fixture(self.snap())["id"]
        self.assertIn("$panel-fixture", self.write("invoke", id=skill)["draft"])
        self.write("select", id=skill, selected=True)
        self.write("mode", value="isolated")
        self.assertIn("本次请仅使用以上 Skill", self.write("prepare")["draft"])
        self.write("level", value="技能发现级")
        with self.assertRaises(Blocked):
            self.write("prepare")
        self.write("policy", id=skill, value="off")
        self.assertEqual(self.snap()["selected"], [])
        with self.assertRaises(Blocked):
            self.write("invoke", id=skill)
        for thread in (FIRST, SECOND):
            Preferences(self.state).record({"conversation.id": thread, "skill.name": thread,
                                            "skill.invocation_type": "explicit", "turn.id": "turn"})
        self.assertEqual([entry["skill"] for entry in self.snap()["audit"]], [FIRST])
        self.panel.observe({"thread": "remote:ignored", "epoch": 4})
        self.assertEqual(self.panel.snapshot()["audit"], [])
        self.assertFalse(self.panel.snapshot()["scope"])

    def test_audit_keeps_model_report_separate_and_scoped(self):
        self.assertEqual(self.snap()["audit"], [])
        self.write("self-report", skill=" panel-fixture ")
        prefs = Preferences(self.state)
        self.assertEqual(prefs.audit_rows(), [])
        for kind in ("explicit", "implicit"):
            prefs.record({"conversation.id": FIRST, "turn.id": "observed", "skill.name": "panel-fixture",
                          "skill.invocation_type": kind})
        entries = self.snap()["audit"]
        self.assertEqual([entry["kind"] for entry in entries], ["implicit", "explicit", "self_report"])
        self.assertEqual(entries[-1], {"skill": "panel-fixture", "kind": "self_report", "turn": "latest-" + FIRST})
        self.context = {"thread": SECOND, "epoch": 2}
        self.assertEqual(self.snap()["audit"], [])


if __name__ == "__main__":
    unittest.main()
