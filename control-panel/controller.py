"""Resolve current policy and run a single bounded local task."""

from collections import Counter
from contextlib import contextmanager
from copy import deepcopy
from pathlib import Path
import json
import os
import shutil
import tempfile
import threading

from catalog import path_key, scan
from isolation import inspect_image, run_container
from runtime import Blocked, local_provider, run_staged, stage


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
        with self.lock, preferences_lock(self.root / "audit.lock"), self.audit_path.open("a", encoding="utf-8") as writer:
            writer.write(json.dumps(row, ensure_ascii=False, separators=(",", ":")) + "\n")

    def audit_rows(self, *, include_self_reports=False):
        try:
            lines = self.audit_path.read_text(encoding="utf-8").splitlines()[-200:]
        except OSError:
            return []
        rows = []
        for line in reversed(lines):
            try:
                row = json.loads(line)
            except ValueError:
                continue
            if isinstance(row, dict) and "skill.name" in row and "skill.invocation_type" in row and "turn.id" in row:
                if include_self_reports or row["skill.invocation_type"] in ("explicit", "implicit"):
                    rows.append(row)
        return rows

    def project_profile(self, project):
        """Share one local profile between the desktop window and a verified host."""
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


def prepare(rows, policy, selected, mode):
    chosen = {row.key: row for row in rows if row.key in selected}
    if chosen.keys() != selected.keys():
        raise Blocked("所选技能已移动或被移除。请刷新后重新选择。")
    if mode != "smart" and not selected:
        raise Blocked("请至少选择一个可用技能。")
    for key, row in chosen.items():
        fingerprint = row.fingerprint
        if not selected[key] or fingerprint != selected[key]:
            raise Blocked(f"{row.name} 的目录内容已变化。请刷新后重新选择。")
        if not row.available or policy(row) == "off":
            raise Blocked(f"{row.name} 当前不可用或已被禁用。")
    if mode == "isolated":
        counts = Counter(row.name for row in chosen.values())
        for row in chosen.values():
            missing = sorted(dep for dep in row.dependency_skills if counts[dep] != 1)
            if missing:
                raise Blocked(f"{row.name} 需要明确选中一个依赖入口：{'、'.join(missing)}。")
        if any(n > 1 for n in counts.values()):
            raise Blocked("隔离允许列表含多个同名技能。请保留明确的一个入口。")
        return list(chosen.values())
    return [row for row in rows if row.available and policy(row) != "off"]


def run_task(preferences, project, mode, selected, prompt, model, provider, image, emit, cancelled,
             market=None, user_root=None, project_scope=None):
    if not project.is_dir() or not prompt.strip():
        raise Blocked("请选择项目目录并输入任务说明。")
    if len(prompt) > 200_000:
        raise Blocked("任务说明过长。")
    if mode == "isolated":
        inspect_image(image)
        if not model.strip():
            raise Blocked("请输入隔离镜像中的本地模型 ID。")
    else:
        local_provider(provider, model)
    keys = {} if mode == "smart" else selected
    rows, _, errors = scan(project, user_root=user_root, **({"market": market} if market else {}))
    if errors:
        emit("status", f"扫描发现 {len(errors)} 条问题，具体信息可从目录查看。")
    def policy(row):
        return preferences.policy(row, project_scope)

    candidates = prepare(rows, policy, keys, mode)
    if cancelled.is_set():
        raise Blocked("任务已取消。")
    emit("status", "正在生成本次任务的技能副本和运行配置。")

    def observed(event, data):
        if event == "audit":
            preferences.record(data)
        emit(event, data)

    with tempfile.TemporaryDirectory(prefix="panel-task-", dir=preferences.root) as temporary:
        scratch = Path(temporary)
        if mode == "isolated":
            execution = scratch / ("run-" + scratch.name.removeprefix("panel-task-"))
        else:
            execution = scratch / "codex-home"
        source_root = execution / "skills"
        source_root.mkdir(parents=True)
        planned, skipped = [], []
        for row in candidates:
            if cancelled.is_set():
                raise Blocked("任务已取消。")
            try:
                planned.append(stage(row, source_root, policy(row), row.key in keys,
                                     keys.get(row.key, "")))
            except (Blocked, OSError, ValueError) as error:
                if row.key in keys:
                    raise Blocked(str(error)) from error
                skipped.append(row.name)
        if mode != "isolated":
            while True:
                present = Counter(item.skill.name for item in planned)
                excluded = [item for item in planned if any(present[dep] != 1 for dep in item.skill.dependency_skills)]
                if not excluded:
                    break
                for item in excluded:
                    if item.selected:
                        raise Blocked(f"{item.skill.name} 的关联技能缺失或同名不唯一，无法满足完整工作流。")
                    planned.remove(item)
                    skipped.append(item.skill.name)
                    shutil.rmtree(item.file.parent)
        if skipped:
            emit("status", f"{len(skipped)} 个入口因工具或文件依赖不可用，已从本次运行排除。"
                           f"示例：{'、'.join(skipped[:4])}")
        if mode == "isolated":
            run_container(execution, project, planned, model, prompt, image, observed, cancelled)
        else:
            run_staged(execution, project, model, provider, planned, prompt, observed, cancelled)
