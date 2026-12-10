from contextlib import ExitStack, contextmanager, redirect_stdout
from io import StringIO
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import Mock, call, patch

import loader


class CompatibilityTests(unittest.TestCase):
    def test_unknown_build_cannot_inherit_native_capabilities(self):
        with self.assertRaises(loader.ProbeError):
            loader.verified_capabilities("99.9999.99999.0")

    def test_invalid_or_unverified_feature_dependencies_block_native(self):
        with TemporaryDirectory() as directory:
            root = Path(directory)
            registry = root / "compatibility.json"
            for capabilities in (
                {"mount": "true", "session": True, "draft": False, "audit": False},
                {"mount": True, "session": False, "draft": True, "audit": False},
                {"mount": False, "session": True, "draft": False, "audit": False},
                {"mount": True, "session": True, "draft": False, "audit": False, "nameDraft": True},
                {"mount": True, "session": True, "draft": True, "audit": False, "pickerDraft": True},
            ):
                with self.subTest(capabilities=capabilities), patch.object(loader, "ROOT", root):
                    registry.write_text(json.dumps({"schema": 1, "builds": {"build": capabilities}}),
                                        encoding="utf-8")
                    with self.assertRaises(loader.ProbeError):
                        loader.verified_capabilities("build")

    def test_layout_can_be_approved_without_write_capabilities(self):
        with TemporaryDirectory() as directory:
            root = Path(directory)
            capabilities = {"mount": True, "session": False, "draft": False, "audit": False}
            (root / "compatibility.json").write_text(
                json.dumps({"schema": 1, "builds": {"build": capabilities}}), encoding="utf-8")
            with patch.object(loader, "ROOT", root):
                self.assertEqual(loader.verified_capabilities("build"), capabilities)

    def test_daily_client_exits_before_pipe_closes(self):
        actions = Mock()
        pipe = Mock(process=actions.process, writer=7, thread=actions.reader)
        with patch.object(loader.os, "close", actions.close):
            loader.close_devtools_pipe(pipe, daily=True)
        self.assertEqual(actions.mock_calls, [call.process.wait(), call.close(7), call.reader.join(timeout=1)])

    def test_disposable_client_cleanup_is_bounded(self):
        actions = Mock()
        pipe = Mock(process=actions.process, writer=7, thread=actions.reader)
        pipe.process.wait.side_effect = [subprocess.TimeoutExpired("Codex", 7), 0]
        with patch.object(loader.os, "close", actions.close):
            loader.close_devtools_pipe(pipe, daily=False)
        self.assertEqual(actions.mock_calls, [call.close(7), call.process.wait(timeout=7),
                                             call.process.terminate(), call.process.wait(timeout=5),
                                             call.reader.join(timeout=1)])


class DailyAuditTests(unittest.TestCase):
    def setUp(self):
        directory = TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.config = Path(directory.name) / "config.toml"
        self.original = b'model = "example"\r\n'
        self.config.write_bytes(self.original)
        self.endpoint = "http://127.0.0.1:32341/personal-skills-" + "a" * 32 + "/v1/logs"

    def test_daily_observes_by_default_with_an_opt_out(self):
        package = {"build": "test"}
        result = {"state": "mounted", "aboveComposer": True}
        for arguments, expected in ((["--daily"], True), (["--daily", "--observe-skills"], True),
                                    (["--daily", "--no-skill-audit"], False), (["--integrated"], False)):
            with (self.subTest(arguments=arguments), patch("sys.argv", ["loader.py", *arguments]),
                  patch.object(loader, "desktop_package", return_value=package),
                  patch.object(loader, "check_release_window"),
                  patch.object(loader, "manifest_builds", return_value={"test": {}}),
                  patch.object(loader, "verified_capabilities", return_value={}),
                  patch.object(loader, "run", return_value=result) as run, redirect_stdout(StringIO())):
                self.assertEqual(loader.main(), 0)
                self.assertIs(run.call_args.kwargs["observe_skills"], expected)

    def test_an_existing_exporter_is_kept_and_collection_is_skipped(self):
        existing = self.original + b'\r\n[otel]\r\nlog_user_prompt = false\r\n'
        self.config.write_bytes(existing)
        close = Mock()

        @contextmanager
        def collector():
            try:
                yield self.endpoint, object()
            finally:
                close()

        with ExitStack() as stack:
            events, reason = loader.start_daily_audit(stack, self.config, collector())
            self.assertIsNone(events)
            self.assertTrue(reason)
            close.assert_called_once()
            self.assertEqual(self.config.read_bytes(), existing)

    def test_run_prepares_the_collector_before_starting_daily_and_integrated_clients(self):
        root = self.config.parent
        profile = root / ".codex"
        profile.mkdir()
        profile_config = profile / "config.toml"
        profile_config.write_bytes(self.original)
        (root / "codex-home").mkdir()
        stop = loader.ProbeError("stop before launching the client")

        @contextmanager
        def collector(*, endpoint_path):
            self.assertRegex(endpoint_path, r"^/personal-skills-[0-9a-f]{32}/v1/logs$")
            yield "http://127.0.0.1:32341" + endpoint_path, object()

        def launch(*args, **kwargs):
            if kwargs["daily"]:
                self.assertIn(b"[otel]", profile_config.read_bytes())
            else:
                kwargs["prepare"]()
                self.assertIn(b"[otel]", (root / "codex-home" / "config.toml").read_bytes())
            raise stop

        with (patch.object(sys, "path", [str(loader.ROOT.parent), *sys.path]),
              patch.object(loader.Path, "home", return_value=root),
              patch.object(loader, "launch_test_desktop", side_effect=launch)):
            with patch("runtime.collector", side_effect=collector):
                for daily in (True, False):
                    with self.subTest(daily=daily), self.assertRaisesRegex(loader.ProbeError, str(stop)):
                        loader.run(root, package={"path": "ChatGPT.exe", "build": "test"},
                                   features={"audit": True}, integrated=True, daily=daily, observe_skills=daily)
        self.assertEqual(profile_config.read_bytes(), self.original)

    def test_interrupted_owned_configuration_is_replaced_and_removed_on_exit(self):
        stale_url = self.endpoint.replace(":32341/", ":32342/")
        stale = self.original + loader.skill_audit_block(stale_url, self.original)
        self.config.write_bytes(stale)
        with patch.object(loader, "create_connection", side_effect=ConnectionRefusedError):
            with loader.temporary_skill_audit(self.config, self.endpoint, recover_inactive=True):
                contents = self.config.read_bytes()
                self.assertIn(self.endpoint.encode(), contents)
                self.assertNotIn(stale_url.encode(), contents)
        self.assertEqual(self.config.read_bytes(), self.original)

    def test_active_owned_configuration_is_left_in_place(self):
        active = self.original + loader.skill_audit_block(self.endpoint, self.original)
        self.config.write_bytes(active)
        with patch.object(loader, "create_connection"):
            with self.assertRaises(loader.ProbeError):
                with loader.temporary_skill_audit(self.config, self.endpoint, recover_inactive=True):
                    self.fail("an active collector was replaced")
        self.assertEqual(self.config.read_bytes(), active)


class AutoMountTests(unittest.TestCase):
    def setUp(self):
        temporary = TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        folder = Path(temporary.name)
        self.project = folder / "source"
        self.project.mkdir()
        self.toolbar = b"toolbar"
        (self.project / "toolbar.js").write_bytes(self.toolbar)
        self.manifest = self.project / "compatibility.json"
        self.manifest.write_text('{"schema": 1, "builds": {}}', encoding="utf-8")
        self.root = folder / "local" / "NativeMount"
        self.package = {"build": "26.1201.5006.0", "fullName": "OpenAI.Codex_26.1201.5006.0_x64__publisher"}
        self.patch_root = patch.object(loader, "ROOT", self.project)
        self.patch_profile = patch.object(loader.mount_state, "local_root", return_value=self.root)
        self.patch_root.start()
        self.patch_profile.start()
        self.addCleanup(self.patch_root.stop)
        self.addCleanup(self.patch_profile.stop)
        self.evidence = {
            "state": "mounted", "mainWindow": True, "isolatedProcess": True,
            "visibleComposerRoots": 1, "aboveComposer": True, "removed": True,
            "mountChecks": {"categories": list(loader.mount_state.CATEGORIES), "hitTargets": True,
                            "search": True, "collapsedLists": True, "singleMount": True},
        }

    def publish(self, worker):
        path = self.project / "worker.json"
        path.write_text(json.dumps(worker), encoding="utf-8")
        return loader.finish_mount_check(self.package, path)

    def test_success_enrolls_mount_only_and_is_bound_to_source_and_package(self):
        with (patch.object(loader, "run", return_value=self.evidence),
              patch.object(loader, "desktop_package", return_value=self.package) as recheck):
            worker = loader.auto_mount_check(self.package, self.project, wait=1, proxy_port=7897, prepare=True)
        self.assertFalse(loader.mount_status(self.package, self.toolbar)["nativeEligible"])
        self.assertTrue(self.publish(worker)["registered"])
        recheck.assert_called_once_with(self.package["fullName"])
        status = loader.mount_status(self.package, self.toolbar)
        self.assertTrue(status["nativeEligible"])
        self.assertEqual(status["capabilities"],
                         {"mount": True, "session": False, "draft": False, "audit": False})
        self.assertTrue(loader.mount_status(self.package, b"changed source")["shouldProbe"])
        changed = {**self.package, "fullName": "OpenAI.Codex_26.1201.5006.0_arm64__publisher"}
        self.assertTrue(loader.mount_status(changed, self.toolbar)["shouldProbe"])

    def test_login_page_keeps_fallback_and_stores_attempt(self):
        with (patch.object(loader, "run", return_value={"state": "sign-in-required"}),
              patch.object(loader, "desktop_package", return_value=self.package)):
            worker = loader.auto_mount_check(self.package, self.project, wait=1, proxy_port=None, prepare=True)
        self.assertFalse(self.publish(worker)["registered"])
        status = loader.mount_status(self.package, self.toolbar)
        self.assertFalse(status["nativeEligible"])
        self.assertFalse(status["shouldProbe"])
        self.assertEqual(status["lastAttempt"], "sign-in-required")

    def test_manual_disable_cannot_be_overridden_by_a_local_pass(self):
        with loader.mount_state.isolated_profile(self.root):
            receipts = loader.mount_receipt_root()
            loader.mount_state.ensure_local_root(receipts)
            loader.mount_state.save_attempt(receipts, loader.mount_binding(self.package, self.toolbar),
                                            self.evidence, register=True)
        build = self.package["build"]
        self.manifest.write_text(json.dumps({"schema": 1, "builds": {
            build: {**loader.mount_state.MOUNT_ONLY, "mount": False}}}), encoding="utf-8")
        status = loader.mount_status(self.package, self.toolbar)
        self.assertFalse(status["nativeEligible"])
        self.assertFalse(status["shouldProbe"])

    def test_missing_cleanup_or_wrong_composer_count_cannot_approve(self):
        for key, value in (("removed", False), ("visibleComposerRoots", 2),
                           ("isolatedProcess", False), ("mountChecks", {})):
            with self.subTest(key=key):
                self.assertFalse(loader.mount_state.mount_passed({**self.evidence, key: value}))

    def test_receipt_enables_only_each_proven_capability(self):
        checks = {"session": "verified", "projects": 2, "sessionTransitions": 3, "draft": "verified",
                  "draftMode": "name", "draftSkillConfirmed": True, "audit": "verified",
                  "messageSubmitted": True, "skillBodyConfirmed": True, "explicitSameTurn": True}
        receipts = loader.mount_receipt_root()
        loader.mount_state.ensure_local_root(receipts)
        binding = loader.mount_binding(self.package, self.toolbar)
        for incomplete, expected in (
            ({"sessionTransitions": 2}, (False, False, False)),
            ({"draftSkillConfirmed": False}, (True, False, False)),
            ({"messageSubmitted": False}, (True, True, False)),
            ({"skillBodyConfirmed": False}, (True, True, False)),
            ({"explicitSameTurn": False}, (True, True, False)),
            ({}, (True, True, True)),
        ):
            with self.subTest(incomplete=incomplete):
                evidence = {**self.evidence, "acceptance": {**checks, **incomplete}}
                loader.mount_state.save_attempt(receipts, binding, evidence, register=True)
                features = loader.mount_status(self.package, self.toolbar)["capabilities"]
                self.assertEqual(tuple(features[key] for key in ("session", "draft", "audit")), expected)
                self.assertEqual(features.get("nameDraft", False), expected[1])

    def test_send_consent_is_local_and_separate_from_mount_enrollment(self):
        with loader.mount_state.isolated_profile(self.root):
            binding = loader.mount_binding(self.package, self.toolbar)
            self.assertFalse(loader.mount_state.test_message_allowed(self.root))
            self.assertFalse(loader.mount_state.claim_test_message(self.root, binding))
            loader.mount_state.allow_test_message(self.root)
            self.assertTrue(loader.mount_state.test_message_allowed(self.root))
            self.assertFalse(loader.mount_state.test_message_allowed(self.root.parent / "another-profile"))
            self.assertTrue(loader.mount_state.claim_test_message(self.root, binding))
            self.assertFalse(loader.mount_state.claim_test_message(
                self.root, loader.mount_binding(self.package, b"new toolbar")))
            self.assertTrue(loader.mount_state.claim_test_message(self.root, binding, explicit_retry=True))

    def test_changed_installation_cannot_approve(self):
        with (patch.object(loader, "run", return_value=self.evidence),
              patch.object(loader, "desktop_package", side_effect=loader.ProbeError("package changed"))):
            worker = loader.auto_mount_check(self.package, self.project, wait=1, proxy_port=None, prepare=True)
        report = self.publish(worker)
        self.assertEqual(report["state"], "mount-check-failed")
        self.assertFalse(report["registered"])

if __name__ == "__main__":
    unittest.main()
