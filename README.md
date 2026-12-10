# Personal Skills

Personal Skills 是 Codex 输入框上方的 Skill 快捷调用与观测工具。工具栏按分类和插件选择 Skill，保存项目收藏及多选，生成原生引用，并按轮次展示真实运行事件及模型自报。原生工具栏不可用时，日用启动器打开普通 Codex。

## 从源码启动

在 Windows 上安装 Microsoft Store 版 ChatGPT／Codex 和 Python 3.11 或更新版本。在仓库根目录用 Windows PowerShell 运行以下命令，安装 Python 依赖、核对本机构建的挂载资格，并生成日用启动器。

```powershell
python -m pip install PyYAML
& .\control-panel\native-prototype\Launch.ps1 -MountStatus
& .\control-panel\native-prototype\Build-Launcher.ps1
```

从 `dist/PersonalSkillsLauncher.exe` 启动。快捷方式接入、恢复及隔离验收见 [Windows 安装说明](SHARE-WINDOWS.md)。各构建通过的能力见 [兼容性记录](COMPATIBILITY.md)。

## 仓库结构

| 路径 | 用途 |
| --- | --- |
| `control-panel/native-prototype/` | Windows 启动与兼容检查、原生工具栏和相应回归测试 |
| `control-panel/` | Skill 目录、项目与聊天偏好、App Server 及调用记录 |
| `control-panel/injector-prototype/` 与 `control-panel/woodfish/` | 本地浏览器测试宿主和历史界面参考 |
| `plugins/` 与 `SKILLS.md` | 六个插件的源文件，以及 2026-11-29 的分类盘点 |

日用模式可直接扫描本机和项目中的 Skill。本机可选的 `skills-index.json` 提供既有分类和来源补充，部分静态布局测试也会读取它。该文件含本机绝对路径，与运行数据 `control-panel/data/`、构建结果 `dist/` 及本地验收材料 `work/`、`outputs/` 一同由 Git 忽略。

## 本地验证

在仓库根目录运行以下回归。这些测试使用临时资料和夹具。

```powershell
python -B -m unittest discover -s control-panel -p test_native_panel.py
python -B -m unittest discover -s control-panel/native-prototype -p test_loader.py
& .\control-panel\native-prototype\test_startup_recovery.ps1
```

实窗验证、变更和项目交接分别见 [原生加载器说明](control-panel/native-prototype/README.md)、[变更日志](CHANGELOG.md) 和 [开发交接](HANDOFF.md)。

## 维护保留的插件源

六个插件源保留 Learning、Development、Research、Office、Design 和 Management 分类。使用打包插件时，在用户目录的 `.agents/plugins/marketplace.json` 登记对应源路径。插件实际安装到本机缓存。跨 Skill 依赖沿用已安装的目标，例如 `loop-me` 和 `writing-fragments` 使用 `grilling`。

## 新增、更新与移除

1. 核对 `skills-index.json` 中的名称、来源插件和上游版本，并检查当前个人市场及已安装插件有没有同名入口。已有归属的 Skill 可在索引补充来源和用途。
2. 新增无插件归属的 Skill 时，在对应 `plugins/personal-*/skills/` 下放入完整目录，并保留原名、资源、许可证以及现有的 `agents/openai.yaml`。检查相对路径和外部工具依赖。更新时保留本地备份，再用已核对的新版本替换插件源和索引条目。
3. 同步两份插件清单的版本和界面元数据。重新加载 Codex 的市场并检查插件内容。若仍看到旧版本，可通过插件目录重新安装这个本地插件。验证手动选择以及原有自动调用策略后，再切换旧入口。
4. 移除 Skill 时先将它的插件源目录归档，同步索引并刷新安装。如果插件将变为空包，可在市场清单移除该条目并通过 Codex 卸载它。

## 回退已迁移的入口

本机日用配置已切回这 10 个 Skill 的独立入口，六个自建插件已在 Codex 配置中停用。市场清单、插件源和缓存保留，可按需恢复打包版。本机索引可补充工具栏的分类。

在 `%USERPROFILE%\.codex\config.toml` 里移除对应原路径的 `[[skills.config]]` 停用项，或通过 Codex 将该绝对路径重新启用。回退单个 Skill 时，按索引中的 `installed_entry.path` 停用对应插件副本。回退整个插件时，确认其中各原入口可选后，通过 Codex 插件目录卸载它。整套回退时只需要处理 `personal-skills` 的六项和本次迁移的路径。备份用于比对与恢复需要的片段，避免覆盖之后的其他配置改动。

自动选择依赖模型与请求匹配。Codex 通过 Skill 目录中的 `agents/openai.yaml` 读取 `policy.allow_implicit_invocation`。`software-factory` 的独立版已补齐这项配置，继续仅支持显式调用。

[官方本地市场说明](https://developers.openai.com/plugins/build/plugins#build-your-own-curated-plugin-list) · [官方 Skill 启停说明](https://learn.chatgpt.com/docs/build-skills#enable-or-disable-local-codex-skills)
