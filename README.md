# Personal Skills 本地市场

六个插件由同一份个人市场清单登记。Codex 的插件目录中可选择 **Personal Skills**，按名称找到 Learning、Development、Research、Office、Design 和 Management。

## 目录与来源

- 市场清单位于 `%USERPROFILE%\.agents\plugins\marketplace.json`，其中的 `source.path` 相对于用户目录解析。
- `plugins/` 是插件源，`SKILLS.md` 是按用途编排的索引，`skills-index.json` 记录原始描述、来源版本、路径、许可证、哈希、调用策略和依赖。索引里的命令是说明中提及的工具，实际前置条件由具体工作流决定。
- 备份位于 `%USERPROFILE%\.codex\backups\personal-skills\20261129-113524`，其中 `backup-manifest.json` 记录每个备份文件的 SHA-256。
- Codex 安装副本写到用户的插件缓存。源目录是维护位置。跨 Skill 依赖沿用已安装的目标，例如 `loop-me` 和 `writing-fragments` 使用 `grilling`。

## 开发入口

实际项目根目录是 `%USERPROFILE%\Documents\Codex\codex-skills-marketplace`。两条开发聊天共用这个本地 Git 工作树。工作目录和分工见 [开发交接](HANDOFF.md)，原生适配状态见 [兼容性记录](COMPATIBILITY.md)，变更见 [变更日志](CHANGELOG.md)。

`skills-index.json` 是本机生成的盘点，包含已安装 Skill 的绝对路径和验证元数据。现有加载器会原位读取该文件，因此保留本机副本并由 `.gitignore` 排除。若从干净检出启动原生加载器，先把对应机器的盘点放回项目根目录。偏好、审计、安装缓存与本地构建留在各自原目录。

## 新增、更新与移除

1. 核对 `skills-index.json` 中的名称、来源插件和上游版本，并检查当前个人市场及已安装插件有没有同名入口。已有归属的 Skill 可在索引补充来源和用途。
2. 新增无插件归属的 Skill 时，在对应 `plugins/personal-*/skills/` 下放入完整目录，并保留原名、资源、许可证以及现有的 `agents/openai.yaml`。检查相对路径和外部工具依赖。更新时保留本地备份，再用已核对的新版本替换插件源和索引条目。
3. 同步两份插件清单的版本和界面元数据。重新加载 Codex 的市场并检查插件内容。若仍看到旧版本，可通过插件目录重新安装这个本地插件。验证手动选择以及原有自动调用策略后，再切换旧入口。
4. 移除 Skill 时先将它的插件源目录归档，同步索引并刷新安装。如果插件将变为空包，可在市场清单移除该条目并通过 Codex 卸载它。

## 回退已迁移的入口

在 `%USERPROFILE%\.codex\config.toml` 里移除对应原路径的 `[[skills.config]]` 停用项，或通过 Codex 将该绝对路径重新启用。回退单个 Skill 时，按索引中的 `installed_entry.path` 停用对应插件副本。回退整个插件时，确认其中各原入口可选后，通过 Codex 插件目录卸载它。整套回退时只需要处理 `personal-skills` 的六项和本次迁移的路径。备份用于比对与恢复需要的片段，避免覆盖之后的其他配置改动。

自动选择依赖模型与请求匹配。原本仅手动调用的 Skill 仍只提供主动选择。`software-factory` 的原始指令声明手动调用，插件版另附 Codex 对应的调用策略文件。

[官方本地市场说明](https://developers.openai.com/plugins/build/plugins#build-your-own-curated-plugin-list) · [官方 Skill 启停说明](https://learn.chatgpt.com/docs/build-skills#enable-or-disable-local-codex-skills)
