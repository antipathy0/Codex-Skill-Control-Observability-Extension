"""Use the installed Codex account, CLI, and supported configuration RPCs."""

from collections import Counter
import re

from runtime import Blocked


DISCOVERY_FLAGS = ('features.remote_plugin=false',)
SKILL_SEGMENT = r"[A-Za-z0-9][A-Za-z0-9_-]*"
SKILL_REFERENCE_NAME = re.compile(f"{SKILL_SEGMENT}(?::{SKILL_SEGMENT})?")


def skill_refs(rows, selected, policy, *, native_paths=False, reference_names=None):
    active = [row for row in rows if row.available and row.default != "off"]
    counts = Counter(row.name.casefold() for row in active)
    chosen = [row for row in rows if row.key in selected]
    if len(chosen) != len(selected):
        raise Blocked("有已选入口已被移除。请重新扫描再选择。")
    refs = []
    for row in chosen:
        if not row.available or row.default == "off" or policy(row) == "off":
            raise Blocked(f"{row.name} 在当前配置中不可调用。请先在 Codex 中启用。")
        if row.fingerprint != selected[row.key]:
            raise Blocked(f"{row.name} 的内容已变化。请重新选择。")
        reference = row.name if reference_names is None else reference_names[row.key]
        qualified = reference_names is not None and ":" in reference
        # NativePanel has already checked exact discovery names (e.g. pdf vs pdf:pdf).
        if counts[row.name.casefold()] > 1 and not (native_paths or reference_names is not None):
            raise Blocked(f"有多个启用的 {row.name} 入口，请在 Codex 输入 $ 并选择对应来源。")
        if not SKILL_REFERENCE_NAME.fullmatch(reference) or (":" in reference and not qualified):
            raise Blocked(f"请在 Codex 的 $ 选择器选取 {row.name}。")
        refs.append("$" + reference)
    return refs


def invocation(rows, selected, policy, mode, level, *, native_paths=False, reference_names=None):
    if mode == "smart":
        return "请按任务需要自动选择适用的 Skill。\n\n"
    if mode == "isolated" and level != "prompt":
        raise Blocked("内嵌工具栏仅支持提示词级隔离。")
    if not selected:
        raise Blocked("请至少勾选一个 Skill。")
    refs = " ".join(skill_refs(rows, selected, policy, native_paths=native_paths, reference_names=reference_names))
    if mode == "specified":
        return f"{refs}\n优先使用以上 Skill。\n\n"
    return f"{refs}\n本次请仅使用以上 Skill；如需其他 Skill，请先询问我。\n\n"
