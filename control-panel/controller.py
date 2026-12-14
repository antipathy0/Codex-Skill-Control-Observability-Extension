"""Store project and chat preferences and Skill invocation records."""

from collections import deque
from contextlib import contextmanager
from copy import deepcopy
from pathlib import Path
import json
import os
import tempfile
import threading

from catalog import path_key
from runtime import Blocked


_MISSING = object()


@contextmanager
def preferences_lock(path):
    with path.open("a+b") as handle:
        if os.name == "nt":
            import msvcrt
            handle.seek(0)
            msvcrt.locking(handle.fileno(), msvcrt.LK_LOCK, 1)
            try:
                yield
            finally:
                handle.seek(0)
                msvcrt.locking(handle.fileno(), msvcrt.LK_UNLCK, 1)
        else:
            import fcntl
            fcntl.flock(handle.fileno(), fcntl.LOCK_EX)
            try:
                yield
            finally:
                fcntl.flock(handle.fileno(), fcntl.LOCK_UN)


def merge_preferences(baseline, changes, current):
    """Replay local edits over the latest values, rejecting conflicting edits."""
    merged = dict(current)
    for key in baseline.keys() | changes.keys():
        before = baseline.get(key, _MISSING)
        after = changes.get(key, _MISSING)
        if before == after:
            continue
        latest = current.get(key, _MISSING)
        if isinstance(after, dict) and isinstance(latest, dict) and (before is _MISSING or isinstance(before, dict)):
            merged[key] = merge_preferences({} if before is _MISSING else before, after, latest)
        elif latest != before and latest != after:
            raise Blocked("另一窗口已修改同一项偏好。请重新读取后再操作。")
        elif after is _MISSING:
            merged.pop(key, None)
        else:
            merged[key] = after
    return merged


class Preferences:
    def __init__(self, state):
        self.root = state
        self.root.mkdir(parents=True, exist_ok=True)
        self.path = self.root / "preferences.json"
        self.audit_path = self.root / "audit.jsonl"
        self.lock = threading.Lock()
        self.data = self.read_file()
        self.baseline = deepcopy(self.data)

    def read_file(self, *, strict=False):
        try:
            current = json.loads(self.path.read_text(encoding="utf-8"))
            if not isinstance(current, dict):
                raise ValueError("Expected a preferences object")
            return current
        except FileNotFoundError:
            return {}
        except (OSError, ValueError):
            if strict:
                raise Blocked("无法读取现有偏好文件，已保留原文件。")
            return {}

    def save(self):
        with self.lock, preferences_lock(self.root / "preferences.lock"):
            merged = merge_preferences(self.baseline, self.data, self.read_file(strict=True))
            with tempfile.NamedTemporaryFile(mode="w", dir=self.root, encoding="utf-8",
                                             delete=False) as temporary:
                path = Path(temporary.name)
                json.dump(merged, temporary, ensure_ascii=False, indent=2)
            try:
                os.replace(path, self.path)
            finally:
                path.unlink(missing_ok=True)
            # Keep object references held by existing callers valid. New views
            # read the merged disk state when they next open or change scope.
            self.baseline = deepcopy(self.data)

    def record(self, row):
        self.append_record(self.audit_path, row)

    def append_record(self, path, row):
        with self.lock, preferences_lock(self.root / "audit.lock"), path.open("a", encoding="utf-8") as writer:
            writer.write(json.dumps(row, ensure_ascii=False, separators=(",", ":")) + "\n")

    def saved_records(self, path, *, limit=None):
        try:
            with path.open(encoding="utf-8") as source:
                lines = source if limit is None else reversed(deque(source, maxlen=limit))
                for line in lines:
                    try:
                        row = json.loads(line)
                    except ValueError:
                        continue
                    if isinstance(row, dict):
                        yield row
        except (OSError, UnicodeError):
            return

    def audit_rows(self, *, include_self_reports=False, limit=200):
        return [row for row in self.saved_records(self.audit_path, limit=limit)
                if all(key in row for key in ("skill.name", "skill.invocation_type", "turn.id"))
                and (include_self_reports or row["skill.invocation_type"] in ("explicit", "implicit"))]

    def project_profile(self, project):
        """Load the project profile, migrating saved selections from older settings."""
        key = "local:" + path_key(project)
        profiles = self.data.setdefault("project_profiles", {})
        if key not in profiles:
            old = self.data.get("toolbar", {})
            legacy = old.get("project")
            profile = {"project": str(project)}
            if legacy and path_key(legacy) == path_key(project):
                profile.update({field: deepcopy(old[field]) for field in ("category", "mode", "level", "selected")
                                if field in old})
            if not profiles and (not legacy or path_key(legacy) == path_key(project)):
                profile["policies"] = deepcopy(self.data.get("policies", {}))
            profiles[key] = profile
        return profiles[key]

    def session_profile(self, project, thread):
        return self.project_profile(project).setdefault("sessions", {}).setdefault(thread, {})

    def effective_profile(self, project, thread=None):
        base = self.project_profile(project)
        if thread is None:
            return base
        override = base.get("sessions", {}).get(thread, {})
        return {**base, **override, "policies": {**base.get("policies", {}), **override.get("policies", {})}}

    def policy(self, row, project=None, thread=None):
        owner = self.data if project is None else self.effective_profile(project, thread)
        saved = owner.get("policies", {}).get(row.key)
        return saved["policy"] if saved and saved.get("sha") == row.sha else row.default

    def update_policy(self, row, policy, project=None, thread=None):
        if thread is not None:
            owner = self.session_profile(project, thread)
        else:
            owner = self.data if project is None else self.project_profile(project)
        owner.setdefault("policies", {})[row.key] = {"sha": row.sha, "policy": policy}
        self.save()
