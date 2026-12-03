"""Use the installed Codex account, CLI, and supported configuration RPCs."""

from collections import Counter
from pathlib import Path
import os
import re
import shutil
import subprocess
from contextlib import nullcontext

from catalog import path_key
from runtime import AppServer, Blocked, collector, toml


DISCOVERY_FLAGS = ('features.remote_plugin=false',)


def codex_home():
    return Path(os.environ.get("CODEX_HOME") or Path.home() / ".codex")


def skill_refs(rows, selected, policy, *, native_paths=False):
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
        if counts[row.name.casefold()] > 1 and not native_paths:
            raise Blocked(f"有多个启用的 {row.name} 入口，请在 Codex 输入 $ 并选择对应来源。"
                          "也可使用技能发现级启动已选入口。")
        if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_-]*", row.name):
            raise Blocked(f"请在 Codex 的 $ 选择器选取 {row.name}。")
        refs.append("$" + row.name)
    return refs


def invocation(rows, selected, policy, mode, level, *, native_paths=False):
    if mode == "smart":
        return "请按任务需要自动选择适用的 Skill。\n\n"
    if mode == "isolated" and level != "prompt":
        raise Blocked("使用「在 Codex 中启动」应用技能发现级设置，或打开高级面板启动运行环境隔离。")
    if not selected:
        raise Blocked("请至少勾选一个 Skill。")
    refs = " ".join(skill_refs(rows, selected, policy, native_paths=native_paths))
    if mode == "specified":
        return f"{refs}\n优先使用以上 Skill。\n\n"
    return f"{refs}\n本次请仅使用以上 Skill；如需其他 Skill，请先询问我。\n\n"


def user_layer(server):
    data = server.rpc("config/read", {"includeLayers": True})
    layer = next((it for it in (data.get("layers") or []) if it["name"]["type"] == "user"
                  and not it["name"].get("profile")), None)
    if layer is None:
        raise Blocked("Codex 尚未返回可写的用户配置层。")
    return layer, data["config"]


def configured_skill_rules(layer):
    return (layer["config"].get("skills") or {}).get("config")


def set_rules(server, layer, rules):
    server.rpc("config/batchWrite", {"filePath": layer["name"]["file"],
        "expectedVersion": layer["version"], "reloadUserConfig": True,
        "edits": [{"keyPath": "skills.config", "value": rules, "mergeStrategy": "replace"}]})
    saved, _ = user_layer(server)
    if configured_skill_rules(saved) != rules:
        raise Blocked("Codex 配置的回读结果与请求不同。请查看面板中的恢复设置。")


def with_path_rule(existing, path, enabled):
    target = path_key(path)
    return [rule for rule in (existing or []) if not (
        rule.get("path") and path_key(rule["path"]) == target
    )] + [{"path": str(path), "enabled": enabled}]


def skill_rule_flags(rules):
    selectors = []
    for rule in rules:
        key = "path" if rule.get("path") else "name"
        if not rule.get(key):
            raise Blocked("现有技能规则包含无法解析的路径或名称。")
        enabled = "true" if rule.get("enabled", True) else "false"
        selectors.append("{" + key + "=" + toml(rule[key]) + ",enabled=" + enabled + "}")
    return "skills.config=[" + ",".join(selectors) + "]"


def project_cli_flags(project, scan_rows, overrides):
    """Apply the project's explicit enable/disable preferences to this process only."""
    requested = {
        row.key: (row.path, override["policy"] != "off")
        for row in scan_rows
        if row.available and (override := overrides.get(row.key))
        and override.get("sha") == row.sha and override.get("policy") in ("auto", "manual", "off")
        and (row.default == "off") != (override["policy"] == "off")
    }
    if not requested:
        return ()
    with AppServer(codex_home(), project, native=True) as server:
        _, effective = user_layer(server)
    rules = (effective.get("skills") or {}).get("config") or []
    for path, enabled in requested.values():
        rules = with_path_rule(rules, path, enabled)
    flag = skill_rule_flags(rules)
    if len(subprocess.list2cmdline(["-c" + flag])) > 25000:
        raise Blocked("项目的启停规则超过 Windows 命令行限制。")
    with AppServer(codex_home(), project, native=True, overrides=(flag,)) as server:
        catalog = server.skills()
    observed = {path_key(row["path"]): row["enabled"] for row in catalog["skills"]}
    if catalog.get("errors") or any(observed.get(key) is not enabled
                                    for key, (_, enabled) in requested.items()):
        raise Blocked("Codex 未确认全部项目规则，已停止启动。")
    return (flag,)


def apply_global(preferences, project, path=None, enabled=None):
    """Save only skill rules and refuse to overwrite a concurrent external edit."""
    with AppServer(codex_home(), project, native=True, overrides=DISCOVERY_FLAGS) as server:
        layer, _ = user_layer(server)
        current = configured_skill_rules(layer)
        saved = preferences.data.get("native_rules_undo")
        if saved and saved.get("file") != layer["name"]["file"]:
            raise Blocked("Codex 用户配置路径已改变，原撤销记录仍保留。")
        if saved and current not in (saved["before"], saved["after"]):
            raise Blocked("Codex 技能规则已在外部修改。为保留这些修改，本次未写入。")
        if path is None:
            if not saved:
                return
            set_rules(server, layer, saved["before"])
            preferences.data.pop("native_rules_undo", None)
            preferences.save()
            return
        updated = with_path_rule(current, path, enabled)
        if updated == current:
            return
        preferences.data["native_rules_undo"] = {
            "file": layer["name"]["file"], "before": saved["before"] if saved else current, "after": updated,
        }
        preferences.save()
        set_rules(server, layer, updated)


def snapshot_discovery(project, selected, scan_rows):
    if not selected:
        raise Blocked("请勾选希望保留的技能。")
    selected_rows = {row.key: row for row in scan_rows if row.key in selected}
    if selected_rows.keys() != selected.keys() or any(row.fingerprint != selected[key]
                                                       for key, row in selected_rows.items()):
        raise Blocked("选择的技能已变化，请重新扫描并勾选。")
    counts = Counter(row.name for row in selected_rows.values())
    for row in selected_rows.values():
        missing = [name for name in row.dependency_skills if counts[name] != 1]
        if missing:
            raise Blocked(f"{row.name} 需要明确选中其依赖：{'、'.join(missing)}。")
    with AppServer(codex_home(), project, native=True, overrides=DISCOVERY_FLAGS) as server:
        discovered = server.skills()
        _, runtime_config = user_layer(server)
    if discovered.get("errors"):
        raise Blocked("Codex 当前目录有解析错误，无法核对完整技能列表。")
    available = {path_key(row["path"]): row for row in discovered["skills"] if row["enabled"]}
    if not selected.keys() <= available.keys():
        absent = sorted(row.name for key, row in selected_rows.items() if key not in available)
        raise Blocked("当前 Codex 无法发现这些选择：" + "、".join(absent))
    base_rules = (runtime_config.get("skills") or {}).get("config") or []
    exclusions = [{"path": row["path"], "enabled": False} for key, row in available.items() if key not in selected]
    flags = (*DISCOVERY_FLAGS, skill_rule_flags([*base_rules, *exclusions]))
    if len(subprocess.list2cmdline([f"-c{x}" for x in flags])) > 25000:
        raise Blocked("本项目的技能规则超过 Windows 单进程命令行限制。")
    with AppServer(codex_home(), project, native=True, overrides=flags) as server:
        verified = server.skills()
    effective = {path_key(it["path"]) for it in verified["skills"] if it["enabled"]}
    if verified.get("errors") or effective != selected.keys():
        raise Blocked("Codex 实际启用目录与所选技能不一致。已停止启动。")
    return flags


def launch(project, flags, local_audit=False):
    executable = shutil.which("codex")
    if not executable:
        raise Blocked("未找到本机 Codex CLI。")
    command = [executable, "--no-daemon", "--cd", str(project)]
    for flag in flags:
        command.extend(("-c", flag))
    env = None
    if local_audit:
        proxy_bypass = os.environ.get("NO_PROXY", "")
        env = {**os.environ, "NO_PROXY": ",".join(x for x in (proxy_bypass, "127.0.0.1", "localhost") if x)}
    return subprocess.Popen(command, cwd=project, env=env,
                            creationflags=getattr(subprocess, "CREATE_NEW_CONSOLE", 0))


def watch_session(preferences, project, flags, emit, stop, observe):
    """Observe only a CLI session the user explicitly launches from the panel."""
    if observe:
        with AppServer(codex_home(), project, native=True, overrides=DISCOVERY_FLAGS) as server:
            _, config = user_layer(server)
        exporter = (config.get("otel") or {}).get("exporter")
        if exporter not in (None, "none"):
            observe = False
            emit("native_note", "现有 Codex 遥测配置保持生效。此会话未启用面板采集。")
    context = collector() if observe else nullcontext((None, None))
    with context as (url, events):
        if url:
            flags = (*flags, 'otel.log_user_prompt=false', 'otel.log_agent_responses=false',
                     f'otel.exporter={{otlp-http={{endpoint={toml(url)},protocol="json"}}}}')
        child = launch(project, flags, local_audit=bool(url))
        emit("native_started", "Codex 已在独立终端打开。")
        if events is None:
            return
        seen = set()
        while not stop.wait(0.22):
            while not events.empty():
                event = events.get_nowait()
                key = tuple(event[k] for k in ("conversation.id", "turn.id", "skill.name", "skill.invocation_type"))
                if key not in seen:
                    seen.add(key)
                    preferences.record(event)
                    emit("native_audit", event)
            if child.poll() is not None and events.empty():
                return
