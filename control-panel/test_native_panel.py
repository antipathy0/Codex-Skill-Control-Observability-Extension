"""Exercise the native panel and its shared project preferences."""

from contextlib import contextmanager
from dataclasses import replace
from datetime import date, datetime, time, timedelta
import os
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
import json
from unittest.mock import patch

from catalog import path_key, scan
from client_view import ClientView
from controller import Preferences
from native_panel import NativePanel
from runtime import Blocked, otel_records
from usage_report import summarize_usage
from backfill_usage import backfill


FIRST = "019aeed0-0001-7000-8000-001000000000"
SECOND = "019aeed0-0002-7000-8000-002000000000"
THIRD = "019aeed0-0003-7000-8000-003000000000"


class FreshCatalogTests(unittest.TestCase):
    def test_clean_install_categories_and_index_precedence(self):
        examples = [
            ("teach", "", "Learning"), ("code-review", "Review PDF", "Development"),
            ("citation-verification", "", "Research"), ("pdf", "Review code", "Office"),
            ("web-design-guidelines", "", "Design"), ("helper", "管理会议日程", "Management"),
            ("preview", "Quick preview", "未分类"), ("custom", "生成电子表格", "Office"),
        ]
        with TemporaryDirectory() as folder:
            root = Path(folder).resolve()
            for name, description, _ in examples:
                path = root / ".agents" / "skills" / name / "SKILL.md"
                path.parent.mkdir(parents=True)
                path.write_text(f"---\nname: {name}\ndescription: '{description}'\n---\n", encoding="utf-8")
            def categories():
                rows, _, _ = scan(root / "project", market=root, user_root=root)
                return {row.name: row.category for row in rows if root in row.path.parents}
            self.assertEqual(categories(), {name: expected for name, _, expected in examples})
            index = {"skills": [{"path": str(path), "name": "custom", "category": "Design",
                                 "kind": "local", "status": "installed"}]}
            (root / "skills-index.json").write_text(json.dumps(index), encoding="utf-8")
            self.assertEqual(categories()["custom"], "Design")


class NativePanelTest(unittest.TestCase):
    def setUp(self):
        temporary = TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(temporary.cleanup)
        # Windows runners may give TEMP an 8.3 alias. Match the paths returned by the panel.
        self.root = Path(temporary.name).resolve()
        self.state = self.root / "preferences"
        self.projects = {}
        self.rollouts = {}
        self.turns = {}
        for thread in (FIRST, SECOND, THIRD):
            project = self.root / ("B" if thread == THIRD else "A")
            skill = project / ".agents" / "skills" / "panel-fixture" / "SKILL.md"
            skill.parent.mkdir(parents=True, exist_ok=True)
            skill.write_text("---\nname: panel-fixture\ndescription: Verify local prefs.\n---\n\nNo action.\n",
                             encoding="utf-8")
            self.projects[thread] = project
        self.context = {"thread": FIRST, "epoch": 1}
        self.panel = self.make_panel()

    def scanner(self, project, *, discovered=()):
        return scan(project, self.root, self.root, discovered=discovered)

    def make_panel(self, server=None, **options):
        panel = NativePanel(self.state, self.root / ".codex", scanner=self.scanner,
                            server=server or self.fake_server, **options)
        self.addCleanup(panel.close)
        return panel

    @contextmanager
    def fake_server(self, project):
        case = self

        class Server:
            def rpc(self, method, params):
                if method == "thread/list":
                    assert params["currentAccountOnly"] is True
                    return {"data": [{"id": thread, "cwd": str(case.projects[thread])}
                                     for thread in params["includedThreadIds"] if thread in case.projects]}
                if method == "thread/read":
                    thread = params["threadId"]
                    return {"thread": {"id": thread, "cwd": str(case.projects[thread]),
                                       "path": case.rollouts.get(thread)}}
                if method == "thread/turns/list":
                    assert params["itemsView"] == "notLoaded" and params["limit"] == 1
                    thread = params["threadId"]
                    return {"data": [{"id": case.turns.get(thread, "latest-" + thread)}]}
                raise AssertionError(method)

            def skills(self):
                rows, _, _ = case.scanner(project)
                return {"skills": [{"name": row.name, "path": str(row.path), "enabled": row.default != "off"}
                                   for row in rows]}

        yield Server()

    def snap(self, owner="project"):
        self.panel.observe(self.context)
        return self.panel.snapshot(owner)

    def fixture(self, view):
        return next(row for row in view["skills"] if row["name"] == "panel-fixture")

    def write(self, action, owner="project", **fields):
        scope = self.snap(owner)["scope"]
        return self.panel.dispatch(self.context, {"scope": scope, "owner": owner, "action": action, **fields})

    def test_manual_guidance_reports_native_policy_and_author_notes(self):
        project = self.projects[FIRST]
        examples = (
            ("native-manual", "Use only when explicitly requested.", False, True, "only"),
            ("document-guidance", "Only use this skill when the user explicitly asks.", False, False, "recommended"),
            ("requires-target", "First confirm the target branch before releasing.", False, False, "recommended"),
            ("legacy-manual", "Prepare an outline.", True, False, "recommended"),
            ("normal", "Use when writing documentation.", False, False, ""),
        )
        for name, instructions, legacy, native, expected in examples:
            skill = project / ".agents" / "skills" / name / "SKILL.md"
            skill.parent.mkdir()
            legacy_field = "disable-model-invocation: true\n" if legacy else ""
            skill.write_text(f"---\nname: {name}\ndescription: Test guidance.\n{legacy_field}---\n\n{instructions}\n",
                             encoding="utf-8")
            if native:
                metadata = skill.parent / "agents" / "openai.yaml"
                metadata.parent.mkdir()
                metadata.write_text("policy:\n  allow_implicit_invocation: false\n", encoding="utf-8")
        skills = {row["name"]: row for row in self.snap()["skills"]}
        for name, _, legacy, native, expected in examples:
            with self.subTest(skill=name):
                self.assertEqual(skills[name]["manualUsage"], expected)
                self.assertEqual(bool(skills[name]["manualReason"]), bool(expected))
                self.assertEqual(skills[name]["effective"], "manual" if legacy or native else "auto")

    def test_usage_report_reads_history_and_keeps_projects_separate(self):
        self.snap()
        self.panel.track_usage_scope()
        prefs = Preferences(self.state)
        today = date.today()
        stamp = int(datetime.combine(today, time(12)).timestamp()) * 1_000_000_000
        event = {"conversation.id": FIRST, "time": str(stamp), "turn.id": "one",
                 "skill.name": "panel-fixture", "skill.invocation_type": "implicit"}
        self.panel.record_usage_event(event)
        self.panel.record_usage_event({**event, "skill.invocation_type": "explicit"})
        prefs.record({**event, "conversation.id": THIRD, "turn.id": "other"})
        prefs.record({**event, "conversation.id": "unattributed", "turn.id": "unknown"})
        for index in range(201):
            prefs.record({**event, "turn.id": str(index), "skill.invocation_type": "self_report"})
        request = {"scope": self.panel.view.scope, "owner": "project", "action": "usage-report", "days": 30}
        current = self.panel.dispatch(self.context, {**request, "reportScope": "project"})["usageReport"]
        self.assertEqual([(r["manual"], r["automatic"], r["count"]) for r in current["skills"]], [(1, 0, 1)])
        self.assertEqual(current["skills"][0]["skill"], "panel-fixture")
        result = self.panel.dispatch(self.context, {**request, "reportScope": "all"})["usageReport"]
        self.assertEqual(sum(r["count"] for r in result["skills"]), 3)
        self.assertEqual(result["unattributed"], 1)
        with self.assertRaises(Blocked):
            self.panel.dispatch(self.context, {**request, "reportScope": "all", "days": 7})

    def test_month_and_lifetime_ranking(self):
        today = date(2026, 12, 14)
        def event(name, turn, age):
            stamp = int(datetime.combine(today - timedelta(days=age), time()).timestamp())
            return {"conversation.id": FIRST, "turn.id": turn, "skill.name": name,
                    "skill.invocation_type": "implicit", "time": str(stamp * 1_000_000_000)}
        rows = [event("beta", "a", 29), event("beta", "b", 0), event("alpha", "c", 30),
                {**event("beta", "a", 28), "skill.invocation_type": "explicit", "skill.id": "b"},
                {**event("unknown", "d", 0), "time": "0"}, event("alpha", "e", 1),
                {**event("beta", "f", 0), "skill.invocation_type": "self_report"}]
        def report(days):
            return summarize_usage(rows, days=days, project=None, chats={}, today=today,
                                   skill_lookup=lambda *_: "b" if _[1] == "beta" else None)
        month = report(30)
        self.assertEqual([(r["skill"], r["count"]) for r in month["skills"]], [("beta", 2), ("alpha", 1)])
        self.assertEqual(month["skills"][0]["manual"], 1)
        self.assertEqual(month["undated"], 1)
        total = report(0)
        self.assertEqual([(r["skill"], r["count"]) for r in total["skills"]],
                         [("alpha", 2), ("beta", 2), ("unknown", 1)])
        self.assertEqual(total["undated"], 1)

    def test_clock_priority_and_local_receipt_fallback(self):
        fields = {"conversation.id": FIRST, "turn.id": SECOND, "skill.name": "panel-fixture",
                  "skill.invocation_type": "implicit"}
        def parse(**extra):
            record = {"eventName": "codex.skill_invocation", **extra,
                      "attributes": [{"key": k, "value": {"stringValue": v}} for k, v in fields.items()]}
            return next(otel_records({"resourceLogs": [{"scopeLogs": [{"logRecords": [record]}]}]}))
        self.assertEqual(parse(timeUnixNano="123", observedTimeUnixNano="456")["time"], "123")
        self.assertEqual(parse(timeUnixNano="0", observedTimeUnixNano=456)["timeSource"], "observedTimeUnixNano")
        with patch("runtime.time.time_ns", return_value=1797044230387000000):
            for value in ("0", -1, None, "bad", 2**64):
                row = parse(timeUnixNano=value)
                self.assertEqual((row["time"], row["timeSource"]), ("1797044230387000000", "received"))

    def test_backfill_matches_both_ids_preserves_valid_events_and_is_idempotent(self):
        prefs = Preferences(self.state)
        row = {"conversation.id": FIRST, "turn.id": SECOND, "skill.name": "panel-fixture",
               "skill.invocation_type": "implicit", "time": "0"}
        prefs.record(row)
        prefs.record({**row, "conversation.id": THIRD})
        prefs.record({**row, "time": "1797044230387000000"})
        home = self.root / ".codex"
        sessions = home / "sessions"
        sessions.mkdir(parents=True)
        path = sessions / f"rollout-test-{FIRST}_{THIRD}.jsonl"
        events = [{"type": "session_meta", "payload": {"id": FIRST}},
                  {"type": "event_msg", "timestamp": "2026-12-12T02:57:10.387Z",
                   "payload": {"type": "task_started", "turn_id": SECOND}}]
        path.write_text("\n".join(map(json.dumps, events)), encoding="utf-8")
        before = prefs.audit_path.read_bytes()
        self.assertEqual(backfill(prefs.audit_path, home), (1, 1))
        self.assertEqual(prefs.audit_path.read_bytes(), before)
        self.assertEqual(backfill(prefs.audit_path, home, apply=True), (1, 1))
        self.assertEqual(backfill(prefs.audit_path, home, apply=True), (0, 1))
        self.assertEqual(next(self.state.glob("audit-before-time-*.bak")).read_bytes(), before)
        first, other, valid = prefs.audit_rows(limit=None)
        self.assertEqual(first["timeSource"], "turn_started")
        self.assertEqual(first["time"], "1797044230387000000")
        self.assertEqual(other["time"], "0")
        self.assertNotIn("timeSource", valid)
        self.assertEqual(self.snap()["audit"][0]["timeMs"], 1797044230000)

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
        other_view = ClientView(Preferences(self.state), None, lambda: None, scanner=self.scanner)
        other_view.bind(project, "other frontend")
        other_view.load_rows(project)
        other_view.change_project(project, {"scope": other_view.scope, "action": "policy", "id": skill, "value": "manual"})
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

    def test_name_draft_requires_a_unique_enabled_native_path(self):
        self.panel = self.make_panel(name_references=True)
        skill = self.fixture(self.snap())["id"]
        self.assertTrue(self.write("invoke", id=skill)["draft"].startswith("$panel-fixture\n"))

        @contextmanager
        def ambiguous_server(project):
            with self.fake_server(project) as server:
                original = server.skills

                def skills():
                    result = original()
                    result["skills"].append({"name": "panel-fixture", "enabled": True,
                                             "path": str(project / "other" / "SKILL.md")})
                    return result

                server.skills = skills
                yield server

        self.panel.close()
        self.panel.server = ambiguous_server
        self.panel.next_scan = 0
        self.assertIn("无法准确指定", self.fixture(self.snap())["draftIssue"])
        with self.assertRaisesRegex(Blocked, "无法按名称准确调用"):
            self.write("invoke", id=skill)

    def test_plain_and_qualified_names_can_be_selected_and_invoked_independently(self):
        project = self.projects[FIRST]
        for source in (project / ".agents" / "skills" / "pdf-fixture",
                       self.root / ".codex/plugins/cache/example/pdf-fixture/2/skills/pdf-fixture"):
            source.mkdir(parents=True)
            (source / "SKILL.md").write_text(f"---\nname: pdf-fixture\ndescription: {source.parent.parent.name}\n---\n",
                                             encoding="utf-8")

        @contextmanager
        def qualified(directory):
            with self.fake_server(directory) as server:
                original = server.skills

                def skills():
                    data = original()
                    for item in data["skills"]:
                        if "plugins" in Path(item["path"]).parts:
                            item["name"] = "pdf-fixture:pdf-fixture"
                    return data

                server.skills = skills
                yield server

        self.panel = self.make_panel(server=qualified, name_references=True)
        rows = {r["nativeName"]: r for r in self.snap()["skills"] if r["name"] == "pdf-fixture"}
        self.assertEqual(set(rows), {"pdf-fixture", "pdf-fixture:pdf-fixture"})
        for name, item in rows.items():
            self.assertFalse(item["disabledReason"])
            self.assertNotIn("draftIssue", item)
            self.assertTrue(self.write("invoke", id=item["id"])["draft"].startswith("$" + name + "\n"))
            self.write("select", id=item["id"], selected=True)
            self.write("favorite", id=item["id"], favorite=True)
        self.assertEqual(set(self.snap()["favorites"]), {item["id"] for item in rows.values()})
        self.assertEqual(set(self.write("prepare", quick=True)["draft"].splitlines()[0].split()), {"$pdf-fixture", "$pdf-fixture:pdf-fixture"})

    def test_disabled_reasons_require_evidence_and_skip_stale_index(self):
        system = self.root / ".codex/skills/.system/match-settings-to-the-task/SKILL.md"
        system.parent.mkdir(parents=True)
        system.write_text("---\nname: match-settings-to-the-task\ndescription: Test\n---\n", encoding="utf-8")
        old = self.root / ".codex/plugins/cache/example/pdf-fixture/1/skills/pdf-fixture/SKILL.md"
        (self.root / "skills-index.json").write_text(json.dumps({"skills": [{
            "name": "pdf-fixture", "status": "indexed", "kind": "plugin", "source": {}, "path": str(old)
        }]}), encoding="utf-8")
        flags = {"enabled": False}

        @contextmanager
        def limited(directory):
            with self.fake_server(directory) as server:
                read = server.rpc
                server.rpc = lambda method, args: ({"data": [{"name": "config_tools", **flags}]}
                                                    if method == "experimentalFeature/list" else read(method, args))
                server.skills = lambda: {"skills": [{"path": str(directory / ".agents/skills/panel-fixture/SKILL.md"),
                                                     "name": "panel-fixture", "enabled": False}]}
                yield server

        self.panel = self.make_panel(server=limited)
        rows = {r["name"]: r for r in self.snap()["skills"]}
        self.assertNotIn("pdf-fixture", rows)
        self.assertIn("config_tools", rows["match-settings-to-the-task"]["disabledReason"])
        self.assertEqual(rows["panel-fixture"]["disabledReason"], "Codex 已禁用")
        flags["enabled"] = True
        self.panel = self.make_panel(server=limited)
        item = next(r for r in self.snap()["skills"] if r["name"] == "match-settings-to-the-task")
        self.assertEqual(item["disabledReason"], "Codex 未返回该入口")

    def test_unavailable_discovery_preserves_local_browsing(self):
        @contextmanager
        def failing(directory):
            with self.fake_server(directory) as server:
                server.skills = lambda: {"skills": [], "errors": ["offline"]}
                yield server

        self.panel = self.make_panel(server=failing, name_references=True)
        view = self.snap()
        row = self.fixture(view)
        self.assertFalse(view["discoveryReady"])
        self.assertIsNone(row["discovery"])
        self.assertFalse(row["disabledReason"])
        with self.assertRaises(Blocked):
            self.write("invoke", id=row["id"])

    def test_same_name_bundle_comparison_includes_resources_and_policy(self):
        project = self.projects[FIRST]
        first = project / ".agents" / "skills" / "panel-fixture" / "SKILL.md"
        second = self.root / ".codex" / "skills" / "panel-fixture" / "SKILL.md"
        second.parent.mkdir(parents=True)
        second.write_bytes(first.read_bytes())
        first_resource = first.with_name("example.txt")
        second_resource = second.with_name("example.txt")
        first_resource.write_bytes(b"one")
        second_resource.write_bytes(b"two")
        self.panel = self.make_panel(name_references=True)

        def versions():
            self.panel.next_scan = 0
            return {row["entryPaths"][0]: row for row in self.snap()["skills"] if row["name"] == "panel-fixture"}

        rows = versions()
        self.assertNotEqual(rows[str(first)]["equivalence"], rows[str(second)]["equivalence"])
        self.assertTrue(all(row["draftIssue"] for row in rows.values()))
        second_resource.write_bytes(first_resource.read_bytes())
        rows = versions()
        self.assertEqual(rows[str(first)]["equivalence"], rows[str(second)]["equivalence"])
        self.write("policy", id=rows[str(second)]["id"], value="manual")
        rows = versions()
        self.assertNotEqual(rows[str(first)]["equivalence"], rows[str(second)]["equivalence"])

    def test_same_name_picker_draft_carries_only_one_native_name(self):
        project = self.projects[FIRST]
        first = project / ".agents" / "skills" / "panel-fixture" / "SKILL.md"
        second = project / ".agents" / "skills" / "other fixture" / "SKILL.md"
        second.parent.mkdir()
        second.write_bytes(first.read_bytes())
        self.panel = self.make_panel(name_references=True, picker_references=True)
        matched = {row["entryPaths"][0]: row for row in self.snap()["skills"] if row["name"] == "panel-fixture"}
        for path in (first, second):
            row = matched[str(path)]
            self.assertNotIn("draftIssue", row)
            self.assertEqual(row["pickerName"], "panel-fixture")
            reply = self.write("invoke", id=row["id"])
            self.assertEqual(reply, {"draft": "$panel-fixture", "mentions": [{"name": "panel-fixture"}]})
            self.write("select", id=row["id"], selected=True)
        self.assertEqual(self.snap()["selected"], [matched[str(second)]["id"]])
        self.assertEqual(self.write("prepare", quick=True)["draft"], "$panel-fixture")

    def test_reuses_skill_query_process_until_remote_entries_are_discovered(self):
        project = self.projects[FIRST]
        opened, closed = [], []

        @contextmanager
        def warming_server(directory):
            with self.fake_server(directory) as server:
                if directory == project:
                    original = server.skills
                    scans = 0

                    def skills():
                        nonlocal scans
                        scans += 1
                        return original() if scans > 1 else {"skills": []}

                    server.skills = skills
                    opened.append(directory)
                try:
                    yield server
                finally:
                    if directory == project:
                        closed.append(directory)

        self.panel = self.make_panel(server=warming_server, name_references=True)
        row = self.fixture(self.snap())
        self.assertIsNone(row["discovery"])
        self.panel.next_scan = 0
        self.assertIs(self.fixture(self.snap())["discovery"], True)
        self.assertTrue(self.write("invoke", id=row["id"])["draft"].startswith("$panel-fixture\n"))
        self.context = {"thread": SECOND, "epoch": 2}
        self.assertIs(self.fixture(self.snap())["discovery"], True)
        self.assertEqual(opened, [project])
        self.context = {"thread": THIRD, "epoch": 3}
        self.assertIs(self.fixture(self.snap())["discovery"], True)
        self.assertEqual(closed, [project])

    def test_name_draft_uses_the_exact_plugin_qualified_name(self):
        @contextmanager
        def plugin_server(project):
            with self.fake_server(project) as server:
                original = server.skills

                def skills():
                    result = original()
                    fixture = next(skill for skill in result["skills"] if skill["name"] == "panel-fixture")
                    fixture["name"] = "example-plugin:panel-fixture"
                    result["skills"].append({"name": "panel-fixture", "enabled": True,
                                             "path": str(project / "other" / "SKILL.md")})
                    return result

                server.skills = skills
                yield server

        self.panel = self.make_panel(server=plugin_server, name_references=True)
        skill = self.fixture(self.snap())["id"]
        reply = self.write("invoke", id=skill)
        self.assertTrue(reply["draft"].startswith("$example-plugin:panel-fixture\n"))
        self.assertEqual(reply["mentions"][0]["name"], "example-plugin:panel-fixture")
        Preferences(self.state).record({"conversation.id": FIRST, "turn.id": "plugin-turn",
                                        "skill.name": "example-plugin:panel-fixture",
                                        "skill.invocation_type": "explicit"})
        self.assertEqual(self.snap()["recent"], [skill])

    def test_native_catalog_includes_confirmed_external_entry_and_revalidates_it(self):
        project = self.projects[FIRST]
        external = self.root / "manager-library" / "linked-fixture" / "SKILL.md"
        external.parent.mkdir(parents=True)
        external.write_text("---\nname: linked-fixture\ndescription: Managed skill.\n---\n", encoding="utf-8")
        discovery = [{"path": str(external), "name": "linked-fixture", "enabled": True}]

        @contextmanager
        def linked_server(directory):
            with self.fake_server(directory) as server:
                original = server.skills

                def skills():
                    result = original()
                    if directory == project:
                        result["skills"].extend(discovery * 2)
                    return result

                server.skills = skills
                yield server

        self.assertNotIn("linked-fixture", [row.name for row in self.scanner(project)[0]])
        self.panel = self.make_panel(server=linked_server, name_references=True)
        view = self.snap()
        entries = [item for item in view["skills"] if item["name"] == "linked-fixture"]
        self.assertEqual(len(entries), 1)
        self.assertTrue(entries[0]["discovery"])
        skill = entries[0]["id"]
        self.write("select", id=skill, selected=True)
        self.write("favorite", id=skill, favorite=True)
        self.assertIn(skill, self.snap()["selected"])
        self.assertIn(skill, self.snap()["favorites"])
        self.assertIn("$linked-fixture\n", self.write("prepare", quick=True)["draft"])

        self.context = {"thread": THIRD, "epoch": 2}
        self.assertNotIn(skill, {item["id"] for item in self.snap()["skills"]})
        self.context = {"thread": FIRST, "epoch": 3}
        self.assertIn(skill, self.snap()["selected"])

        # Unlinking a deployment leaves the manager's original file intact.
        discovery.clear()
        with self.assertRaisesRegex(Blocked, "已移动或不可用"):
            self.write("invoke", id=skill)
        self.assertNotIn(skill, {item["id"] for item in self.snap()["skills"]})
        self.assertTrue(external.is_file())
        self.assertEqual(self.snap()["missingFavorites"], [
            {"id": skill, "name": "linked-fixture", "path": path_key(external)},
        ])
        self.write("favorite", id=skill, favorite=False)
        self.assertEqual(self.snap()["missingFavorites"], [])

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
        event = {"conversation.id": FIRST, "skill.name": "panel-fixture"}
        for turn, kinds in (("manual-first", ("explicit", "implicit")),
                            ("manual-last", ("implicit", "explicit")),
                            ("auto-only", ("implicit", "implicit"))):
            for kind in kinds:
                prefs.record({**event, "turn.id": turn, "skill.invocation_type": kind})
        entries = self.snap()["audit"]
        self.assertEqual([(entry["turn"], entry["kind"]) for entry in entries],
                         [("auto-only", "implicit"), ("manual-last", "explicit"),
                          ("manual-first", "explicit"), ("latest-" + FIRST, "self_report")])
        self.assertEqual(entries[-1]["skill"], "panel-fixture")
        self.assertEqual(len(prefs.audit_rows()), 6)
        self.context = {"thread": SECOND, "epoch": 2}
        self.assertEqual(self.snap()["audit"], [])

    def test_project_favorites_and_quick_selection_restore(self):
        second = self.projects[FIRST] / ".agents" / "skills" / "second-fixture" / "SKILL.md"
        second.parent.mkdir()
        second.write_text("---\nname: second-fixture\ndescription: Second fixture.\n---\n", encoding="utf-8")
        view = self.snap()
        first_id = self.fixture(view)["id"]
        second_id = next(row["id"] for row in view["skills"] if row["name"] == "second-fixture")
        self.write("favorite", id=first_id, favorite=True)
        self.write("select", id=first_id, selected=True)
        self.write("select", id=second_id, selected=True)
        self.write("mode", value="isolated")
        self.write("level", value="技能发现级")
        self.panel = self.make_panel()
        self.context = {"thread": SECOND, "epoch": 2}
        self.assertEqual(self.snap()["favorites"], [first_id])
        self.assertCountEqual(self.snap()["selected"], [first_id, second_id])
        self.assertEqual(self.snap()["requestedLevel"], "技能发现级")
        reply = self.write("prepare", quick=True)
        self.assertCountEqual([row["name"] for row in reply["mentions"]], ["panel-fixture", "second-fixture"])
        self.assertIn("优先使用", reply["draft"])
        self.context = {"thread": THIRD, "epoch": 3}
        self.assertEqual(self.snap()["favorites"], [])
        self.assertEqual(self.snap()["selected"], [])
        self.context = {"thread": FIRST, "epoch": 4}
        self.write("favorite", id=first_id, favorite=False)
        self.assertEqual(self.snap()["favorites"], [])

    def test_recent_uses_runtime_events_and_disambiguates_plugin(self):
        def scanner(project, *, discovered=()):
            rows, plugins, errors = self.scanner(project, discovered=discovered)
            row = next(row for row in rows if row.name == "panel-fixture")
            return [replace(row, plugin="first@local"),
                    replace(row, key=row.key + "-duplicate", plugin="second@local")], plugins, errors

        self.panel.view.scanner = scanner
        second_id = next(row["id"] for row in self.snap()["skills"] if row["plugin"] == "second@local")
        self.write("self-report", skill="panel-fixture")
        event = {"skill.name": "panel-fixture", "turn.id": "run", "conversation.id": FIRST,
                 "skill.invocation_type": "explicit"}
        prefs = Preferences(self.state)
        prefs.record(event)
        self.assertEqual(self.snap()["recent"], [])
        entry = {**event, "skill.plugin_id": "second@local"}
        fields = [{"key": key, "value": {"stringValue": value}} for key, value in entry.items()]
        logs = {"resourceLogs": [{"scopeLogs": [{"logRecords": [
            {"eventName": "codex.skill_invocation", "attributes": fields},
        ]}]}]}
        for record in otel_records(logs):
            prefs.record(record)
        self.assertEqual(self.snap()["recent"], [second_id])
        prefs.record({**event, "skill.plugin_id": "first@local", "skill.invocation_type": "implicit"})
        prefs.record({**event, "skill.plugin_id": "second@local", "skill.invocation_type": "implicit"})
        entries = self.snap()["audit"]
        self.assertEqual([(entry.get("plugin"), entry["kind"]) for entry in entries],
                         [("second@local", "explicit"), ("first@local", "implicit"),
                          (None, "explicit"), (None, "self_report")])
        self.context = {"thread": SECOND, "epoch": 2}
        self.assertEqual(self.snap()["recent"], [])

    def test_new_turn_refreshes_without_reading_rollout_contents(self):
        rollout = self.root / ".codex" / "sessions" / "test.jsonl"
        rollout.parent.mkdir(parents=True)
        rollout.write_text("not a readable conversation record", encoding="utf-8")
        self.rollouts[FIRST] = "\\\\?\\" + str(rollout) if os.name == "nt" else str(rollout)
        self.assertEqual(self.snap()["latestTurn"], "latest-" + FIRST)
        self.turns[FIRST] = "new-turn"
        stamp = rollout.stat()
        os.utime(rollout, ns=(stamp.st_atime_ns, stamp.st_mtime_ns + 1_000_000_000))
        self.panel.next_turn_check = 0
        with patch.object(self.panel.view, "load_rows", side_effect=AssertionError("unexpected catalog scan")):
            self.assertEqual(self.snap()["latestTurn"], "new-turn")


if __name__ == "__main__":
    unittest.main()
