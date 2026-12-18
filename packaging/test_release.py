import hashlib
import os
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

import release


class ReleaseTests(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.directory = Path(tmp.name)
        self.setup = self.directory / "CodexSkillBar-0.3.0-windows-x64-setup.exe"
        self.setup.write_bytes(b"installer")
        self.checksum = self.setup.with_suffix(".exe.sha256")
        self.digest = hashlib.sha256(b"installer").hexdigest()
        self.checksum.write_text(f"{self.digest}  {self.setup.name}\n", encoding="ascii")
        self.log = "## 尚未发布\nfuture\n## 0.3.0\nnew\n## 0.2.0\nold\n"

    def prepare(self, signed=False):
        return release.prepare(self.directory, "0.3.0", self.log, signed)

    def test_notes_select_only_this_version(self):
        setup, checksum, notes = self.prepare()
        self.assertEqual((setup, checksum), (self.setup, self.checksum))
        self.assertTrue(notes.startswith("new\n"))
        self.assertNotIn("old", notes)
        self.assertIn(self.digest, notes)
        self.assertIn("未签名", notes)
        self.assertIn("已签名", self.prepare(signed=True)[2])

    def test_require_one_nonempty_section(self):
        for self.log in ("## 0.3.01\nother", "## 0.3.0\n", self.log * 2):
            with self.assertRaises(ValueError):
                self.prepare()

    def test_reject_changed_or_missing_assets(self):
        self.setup.write_bytes(b"changed")
        with self.assertRaises(ValueError):
            self.prepare()
        self.checksum.unlink()
        with self.assertRaises(FileNotFoundError):
            self.prepare()

    def test_prevent_duplicate_or_older_release(self):
        for tag in ("CodexSkillBar-v0.2.0", "v0.2.0", "v0.10.0"):
            with self.assertRaises(ValueError):
                release.check_new_version("0.2.0", [tag])
        release.check_new_version("0.10.0", ["v0.9.1", "CodexSkillBar-v0.2.0"])

    @patch.dict(os.environ, GITHUB_REPOSITORY="owner/repo", GITHUB_EVENT_NAME="push",
                GITHUB_REF="refs/tags/v0.3.0", GITHUB_SHA="abc", GITHUB_RUN_ID="42")
    @patch("release.subprocess.run")
    @patch("release.subprocess.check_output")
    def test_publish_only_verified_files_for_original_tag(self, query, create):
        files = self.prepare()
        query.side_effect = ["v0.1.0\n", "moved\n", "CodexSkillBar-v0.2.0\n", "abc\n"]
        with patch.dict(os.environ, GITHUB_REF="refs/heads/main"), self.assertRaises(ValueError):
            release.publish("0.3.0", *files)
        query.assert_not_called()
        with self.assertRaises(ValueError):
            release.publish("0.3.0", *files)
        create.assert_not_called()
        release.publish("0.3.0", *files)
        create.assert_called_once()
        command = create.call_args.args[0]
        self.assertEqual(command[:6], ["gh", "release", "create", "v0.3.0", str(self.setup), str(self.checksum)])
        self.assertIn("--verify-tag", command)
        self.assertIn("actions/runs/42", create.call_args.kwargs["input"])
