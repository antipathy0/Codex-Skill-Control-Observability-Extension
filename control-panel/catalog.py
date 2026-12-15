"""Read the Personal Skills index and resolve locally installed skill files."""

from collections import defaultdict
from dataclasses import dataclass, field
import hashlib
import json
import os
from pathlib import Path
import re
import stat
import tomllib

import yaml


CATEGORIES = {
    "Learning": "学习与教学", "Development": "编程与软件开发", "Research": "搜索与研究",
    "Office": "文档与办公", "Design": "设计与创作", "Management": "决策与个人管理",
}
POLICIES = {"auto": "自动调用", "manual": "仅手动调用", "off": "禁用"}
MARKET_ROOT = Path(__file__).resolve().parent.parent


# Offline fallback for installations without the optional personal inventory.
# Match whole Latin tokens (e.g. "pr" must not match "presentation").
_CATEGORY_WORDS = {
    "Learning": "learn learning teach teaching tutor tutoring flashcards quiz exam exercises curriculum lesson 学习 教学 课程 练习 复习 考试",
    "Development": "development developer code coding debug debugging bugs programming python git github commit pull-request pr tdd test tests api cli sql refactor react scaffold 编程 代码 开发 调试 测试 数据库",
    "Research": "research search browse browser citation citations references verify arxiv papers scholar literature web-search find-skills 研究 调研 搜索 检索 文献 论文 引用",
    "Office": "office pdf docx documents document docs word excel xlsx spreadsheets spreadsheet sheets slides pptx presentation presentations powerpoint email gmail mail csv 办公 文档 表格 幻灯片 演示文稿 邮件",
    "Design": "design image images imagegen video creative writing illustration prototype figma icons drawio diagram diagrams visual ui ux 设计 创作 写作 图片 绘图 插画 视频 原型",
    "Management": "management manage planning plan tasks task-manager workflows calendar agenda meetings project-management productivity reminders organize 管理 规划 计划 任务 日程 会议 提醒",
}


def _word_pattern(words):
    return re.compile("|".join(
        r"(?<![a-z0-9])" + re.escape(word) + r"(?![a-z0-9])" if word.isascii() else word
        for word in sorted(words.split(), key=len, reverse=True)
    ))


_CATEGORY_PATTERNS = {key: _word_pattern(words) for key, words in _CATEGORY_WORDS.items()}


def infer_category(name, description):
    # Prefer a specific name over incidental examples in a long description.
    for text in (name, description[:1024]):
        text = text.casefold().replace("_", "-")
        scores = {key: len(set(pattern.findall(text))) for key, pattern in _CATEGORY_PATTERNS.items()}
        best = max(scores, key=scores.get)
        if scores[best] and list(scores.values()).count(scores[best]) == 1:
            return best
    return "未分类"


def path_key(path):
    return os.path.normcase(str(Path(str(path).removeprefix("\\\\?\\")).resolve()))


def read_json(path, fallback):
    try:
        value = json.loads(path.read_text(encoding="utf-8-sig"))
        return value if isinstance(value, type(fallback)) else fallback
    except (OSError, ValueError):
        return fallback


def read_toml(path):
    if not path.is_file():
        return {}
    return tomllib.loads(path.read_text(encoding="utf-8-sig"))


def linked(path):
    info = path.lstat()
    return stat.S_ISLNK(info.st_mode) or bool(
        getattr(info, "st_file_attributes", 0) & getattr(stat, "FILE_ATTRIBUTE_REPARSE_POINT", 0)
    )


def tree_files(root, skip=()):
    """Yield regular files without traversing links, even on Windows."""
    if linked(root):
        raise ValueError(f"存在链接或重解析点：{root}")
    for folder, dirs, files in os.walk(root):
        parent = Path(folder)
        dirs[:] = sorted(name for name in dirs if name not in skip)
        for name in dirs:
            child = parent / name
            if linked(child):
                raise ValueError(f"存在链接或重解析点：{child}")
        for name in sorted(files):
            child = parent / name
            if linked(child) or not child.is_file():
                raise ValueError(f"存在非常规文件：{child}")
            yield child


def tree_hash(root):
    result = hashlib.sha256()
    for file in tree_files(root):
        result.update(file.relative_to(root).as_posix().encode("utf-8") + b"\0")
        with file.open("rb") as stream:
            result.update(hashlib.file_digest(stream, "sha256").digest())
    return result.hexdigest()


def scan_skill_roots(root, found, errors, **info):
    if not root.is_dir():
        return
    try:
        for folder, dirs, files in os.walk(root):
            parent = Path(folder)
            dirs[:] = sorted(x for x in dirs if not x.startswith(".") and not linked(parent / x))
            if "SKILL.md" in files:
                path = parent / "SKILL.md"
                if not linked(path):
                    found[path_key(path)] = (path, info)
                dirs.clear()
    except OSError as error:
        errors.append(f"{root}：{error}")


def recommended_manual(text, legacy_manual):
    if legacy_manual:
        return "原说明或旧版元数据建议显式指定。"
    if re.search(
        r"\b(?:use(?: this skill)? only|only (?:use|invoke)(?: this skill)?) (?:when|if)\b"
        r"[^.!?\n]{0,100}\bexplicit(?:ly)?\b|(?:仅|只)(?:在|当)[^。！？\n]{0,36}明确"
        r"[^。！？\n]{0,24}(?:要求|指定|调用|使用)",
        text, re.I,
    ):
        return "作者要求在用户明确指定或要求时使用。"
    if re.search(
        r"\b(?:ask (?:the )?user to |(?:must|first) )(?:specify|confirm|select|choose)\b"
        r"[^.!?\n]{0,55}\b(?:target branch|deployment environment|release target|migration scope|operation scope)\b"
        r"|(?:先|必须)(?:请用户|由用户)?(?:明确|确认|指定|选择)"
        r"(?:发布目标|目标分支|部署环境|迁移范围|操作范围)",
        text, re.I,
    ):
        return "执行前需明确目标、范围或环境。"
    return ""


def skill_metadata(path):
    text = path.read_text(encoding="utf-8-sig")
    match = re.match(r"^---\s*?\n(.*?)\n---(?:\n|$)", text, re.S)
    if not match:
        raise ValueError("缺少 YAML frontmatter")
    front = yaml.safe_load(match.group(1)) or {}
    data = {}
    native_manual = False
    for file in (path.parent / "agents" / "openai.yaml", path.parent / "SKILL.json"):
        if file.is_file() and not linked(file):
            raw = file.read_text(encoding="utf-8-sig")
            meta = (json.loads(raw) if file.suffix == ".json" else yaml.safe_load(raw)) or {}
            if file.name == "openai.yaml":
                native_manual = (meta.get("policy") or {}).get("allow_implicit_invocation") is False
            data.update(meta)
    front_policy = front.get("disable-model-invocation") is True
    policy = data.get("policy") or {}
    manual = policy.get("allow_implicit_invocation", policy.get("allowImplicitInvocation")) is False
    tool_deps = (data.get("dependencies") or {}).get("tools") or []
    if native_manual:
        guidance = ("only", "通过 $ 显式指定此 Skill。")
    else:
        reason = recommended_manual(text, manual or front_policy)
        guidance = ("recommended", reason) if reason else ("", "")
    return front, manual, front_policy, tool_deps, guidance


@dataclass
class Skill:
    key: str
    name: str
    description: str
    category: str
    origin: str
    association: str
    path: Path
    default: str
    available: bool = True
    plugin: str = ""
    version: str = ""
    sha: str = ""
    license: str = ""
    notes: str = ""
    dependency_skills: list = field(default_factory=list)
    dependency_tools: list = field(default_factory=list)
    dependency_notes: list = field(default_factory=list)
    relative: list = field(default_factory=list)
    duplicate: str = ""
    package_root: Path | None = None
    bundle_tools: bool = False
    manual_usage: str = ""
    manual_reason: str = ""
    disabled_reason: str = ""

    @property
    def fingerprint(self):
        try:
            return tree_hash(self.path.parent)
        except (OSError, ValueError):
            return ""


def scan(project, market=MARKET_ROOT, user_root=None, *, codex_home=None, discovered=()):
    user_root = user_root or Path.home()
    codex_home = codex_home or user_root / ".codex"
    errors, found, installed = [], {}, []
    index = read_json(market / "skills-index.json", {})
    items = index.get("skills", [])
    exact = {path_key(row["path"]): row for row in items}
    packaged = {row["name"]: row for row in items if row["status"] == "packaged"}
    plugin_index = {(row["source"].get("marketplace"), row["source"].get("name"), row["name"]): row
                    for row in items if row["kind"] == "plugin"}
    try:
        config = read_toml(codex_home / "config.toml")
    except (OSError, ValueError) as error:
        errors.append(f"读取 Codex 配置失败：{error}")
        config = {}
    settings = config.get("skills", {})
    rules = settings.get("config", [])
    scan_skill_roots(user_root / ".agents" / "skills", found, errors, origin="用户 Skill")
    scan_skill_roots(codex_home / "skills", found, errors, origin="用户 Skill")
    scan_skill_roots(codex_home / "skills" / ".system", found, errors, origin="Codex 系统",
                     active=settings.get("bundled", {}).get("enabled", True))
    for root in reversed((project, *project.parents)):
        if root != user_root:
            scan_skill_roots(root / ".agents" / "skills", found, errors, origin=f"项目 · {root.name}")
    cache = codex_home / "plugins" / "cache"
    plugin_settings = config.get("plugins", {})
    if cache.is_dir():
        for source in sorted(p for p in cache.iterdir() if p.is_dir() and not linked(p)):
            for plugin in sorted(p for p in source.iterdir() if p.is_dir() and not linked(p)):
                plugin_id = f"{plugin.name}@{source.name}"
                versions = sorted((x for x in plugin.iterdir() if x.is_dir() and not x.name.startswith(".")
                                   and not linked(x)), key=lambda x: x.stat().st_mtime_ns, reverse=True)
                if not versions:
                    continue
                for version in versions:
                    portable = read_json(version / "plugin.json", {})
                    overlay = read_json(version / ".codex-plugin" / "plugin.json", {})
                    enabled = plugin_settings.get(plugin_id, {}).get("enabled")
                    active = version == versions[0] and enabled is not False
                    installed.append((plugin_id, version.name, "已启用" if enabled is True and active else
                                      "缓存 · 待运行器确认" if active else "停用或旧版本"))
                    skill_root = portable.get("skills", overlay.get("skills", "skills"))
                    if not isinstance(skill_root, str):
                        errors.append(f"{plugin_id}：无法识别 skills 路径")
                        continue
                    component = version / skill_root
                    if not component.resolve().is_relative_to(version.resolve()):
                        errors.append(f"{plugin_id}：清单路径超出插件目录")
                        continue
                    with_tools = any((version / part).is_file() for part in
                                     ("mcp.json", ".mcp.json", ".app.json"))
                    scan_skill_roots(component, found, errors, origin=plugin_id, plugin=plugin_id,
                                     active=enabled is not False, historical=version != versions[0],
                                     version=version.name, package_root=version,
                                     tools=with_tools)

    reported_paths = set()
    for entry in discovered:
        # Add only the individual file Codex reported. Keep the general directory walk link-free.
        reported = Path(entry["path"].removeprefix("\\\\?\\"))
        if not reported.is_absolute() or reported.name.casefold() != "skill.md":
            continue
        try:
            path = reported.resolve(strict=True)
            key = path_key(path)
            reported_paths.add(key)
            if key in found:
                continue
            if path.name.casefold() != "skill.md" or not path.is_file() or linked(path):
                continue
        except (OSError, RuntimeError, ValueError):
            continue
        plugin_id = entry.get("pluginId")
        plugin = plugin_id if isinstance(plugin_id, str) and "@" in plugin_id else ""
        found[key] = (path, {"origin": plugin or str(path.parent), "plugin": plugin,
                             "discovered": True, "enabled": entry["enabled"]})

    results = []
    for key, (path, info) in found.items():
        if info.get("historical") and key not in reported_paths:
            continue
        try:
            meta, manual, front_manual, tools, guidance = skill_metadata(path)
            name = str(meta.get("name") or path.parent.name)
            sha = hashlib.sha256(path.read_bytes()).hexdigest()
        except (OSError, ValueError, yaml.YAMLError, AttributeError) as error:
            errors.append(f"{path}：{error}")
            continue
        plugin = info.get("plugin", "")
        row = exact.get(key) or {}
        if plugin:
            plugin_name, source = plugin.split("@", 1)
            if source == "personal-skills":
                candidate = packaged.get(name)
                if candidate and ("personal-" + candidate["category"].lower()) == plugin_name:
                    row = candidate
            if not row:
                row = plugin_index.get((source, plugin_name, name), {})
        category = row.get("category") or (plugin.split("@")[0][9:].title() if
                                            plugin.endswith("@personal-skills") else "未分类")
        if category == "未分类" and not row.get("category"):
            category = infer_category(name, str(meta.get("description") or row.get("description", "")))
        available = info.get("active", True)
        active = available
        for rule in rules:
            if (rule.get("path") and path_key(rule["path"]) == key) or rule.get("name") in (
                name, f"{plugin.split('@')[0]}:{name}" if plugin else name
            ):
                active = available and bool(rule.get("enabled", True))
        disabled_reason = ""
        if not available:
            disabled_reason = "插件已停用" if plugin else "系统技能已关闭"
        elif not active:
            disabled_reason = "配置中已禁用"
        dependency = row.get("dependencies", {})
        provenance = row.get("source", {})
        origin = provenance.get("source") or info["origin"]
        association = ("Codex 发现" if info.get("discovered") else "实际封装" if plugin.endswith("@personal-skills")
                       else "索引关联" if row else "扫描发现")
        license_label = row.get("license") or ""
        if isinstance(license_label, dict):
            license_label = license_label.get("id") or json.dumps(license_label, ensure_ascii=False)
        notes = []
        if front_manual and not manual:
            notes.append("原说明标为仅手动，Skill 元数据尚未声明该策略。")
        if disabled_reason:
            notes.append(disabled_reason)
        if row.get("status") == "deferred":
            notes.append(str(row.get("reason") or "迁移暂缓"))
        default = ("manual" if manual or front_manual else "auto") if active and info.get("enabled", True) else "off"
        results.append(Skill(
            key, name, str(meta.get("description") or row.get("description", "")), category,
            origin, association, path, default,
            available=available, plugin=plugin, version=info.get("version", ""), sha=sha, disabled_reason=disabled_reason,
            license=str(license_label), notes=" ".join(notes), dependency_skills=dependency.get("referenced_skills", []),
            dependency_tools=tools or dependency.get("declared_tools", []),
            dependency_notes=dependency.get("workflow_requirements", []),
            relative=dependency.get("relative_references", []), package_root=info.get("package_root"),
            bundle_tools=info.get("tools", False), manual_usage=guidance[0], manual_reason=guidance[1]
        ))
    # Index entries enrich installed files only. Stale favorites are handled by the panel.
    names = defaultdict(list)
    for skill in results:
        names[skill.name.casefold()].append(skill)
    for group in names.values():
        if len(group) > 1:
            for skill in group:
                same = sum(record.sha == skill.sha for record in group) if skill.sha else 0
                skill.duplicate = f"同名 {len(group)} 项" + (f" · 正文相同 {same} 项" if same > 1 else "")
    available_names = {item.name for item in results if item.available}
    for skill in results:
        missing = sorted(set(skill.dependency_skills) - available_names)
        if missing:
            skill.notes += " 未发现依赖：" + "、".join(missing)
    return sorted(results, key=lambda x: (x.category, x.name.casefold(), x.association, x.key)), installed, errors
