# Codex Skill 分类索引

盘点日期为 2026-11-29（北京时间）。114 个源入口包含 46 个独立安装、6 个系统内置和 62 个已有插件入口。
下表按主要用途归类。`skills-index.json` 保留完整描述、版本、路径、调用策略、校验值及依赖明细。

## 同名入口

- `pdf` — anthropics/skills · document-skills、pdf@openai-primary-runtime
- `visualize` — visualize@openai-bundled、visualize@openai-curated-remote

## 暂缓迁移

- `claude-handoff`。依赖 Claude Code CLI 和后台会话。
- `git-guardrails-claude-code`。依赖 Claude Code 的 PreToolUse hooks 和 Bash。
- `chief-of-staff`。相对路径依赖 retro、to-spec、to-tickets、implement-spec。
- `setup-ts-deep-modules`。本地原版缺少被引用的 src/packages/README.md。

## Learning · 4

| Skill | 来源 | 入口 |
|---|---|---|
| `notion-organize-my-semester` | notion@openai-curated-remote | 已有插件 |
| `scaffold-exercises` | mattpocock/skills | 本地插件 |
| `teach` | mattpocock/skills · mattpocock-skills | 原入口 · 已有上游归属 |
| `wait-what` | mattpocock/skills · mattpocock-skills | 原入口 · 已有上游归属 |

## Development · 39

| Skill | 来源 | 入口 |
|---|---|---|
| `agents` | openai-developers@openai-curated-remote | 已有插件 |
| `artifact-template-system-design` | openai-templates@openai-curated-remote | 已有插件 |
| `ask-matt` | mattpocock/skills · mattpocock-skills | 原入口 · 已有上游归属 |
| `code-review` | mattpocock/skills · mattpocock-skills | 原入口 · 已有上游归属 |
| `codebase-design` | mattpocock/skills · mattpocock-skills | 原入口 · 已有上游归属 |
| `create-plugin` | plugin-creator@openai-curated-remote | 已有插件 |
| `create-statusline` | Codex 系统 | 系统内置 |
| `diagnosing-bugs` | mattpocock/skills · mattpocock-skills | 原入口 · 已有上游归属 |
| `domain-modeling` | mattpocock/skills · mattpocock-skills | 原入口 · 已有上游归属 |
| `git-guardrails-claude-code` | mattpocock/skills | 原入口 · 暂缓 |
| `grill-with-docs` | mattpocock/skills · mattpocock-skills | 原入口 · 已有上游归属 |
| `implement` | mattpocock/skills · mattpocock-skills | 原入口 · 已有上游归属 |
| `implement-spec` | mattpocock/skills · mattpocock-skills | 原入口 · 已有上游归属 |
| `improve-codebase-architecture` | mattpocock/skills · mattpocock-skills | 原入口 · 已有上游归属 |
| `migrate-to-shoehorn` | mattpocock/skills | 本地插件 |
| `notion-build-my-engineering-wiki` | notion@openai-curated-remote | 已有插件 |
| `notion-spec-to-implementation` | notion@openai-curated-remote | 已有插件 |
| `openai-api-migration` | openai-developers@openai-curated-remote | 已有插件 |
| `openai-api-troubleshooting` | openai-developers@openai-curated-remote | 已有插件 |
| `openai-computer-use` | openai-developers@openai-curated-remote | 已有插件 |
| `openai-platform-api-key` | openai-developers@openai-curated-remote | 已有插件 |
| `pr` | mattpocock/skills · mattpocock-skills | 原入口 · 已有上游归属 |
| `prepare-plugin-submission` | plugin-creator@openai-curated-remote | 已有插件 |
| `review-agent` | Codex 系统 | 系统内置 |
| `setup` | openai-developers@openai-curated-remote | 已有插件 |
| `setup-matt-pocock-skills` | mattpocock/skills · mattpocock-skills | 原入口 · 已有上游归属 |
| `setup-pre-commit` | mattpocock/skills | 本地插件 |
| `setup-ts-deep-modules` | mattpocock/skills | 原入口 · 暂缓 |
| `skill-creator` | Codex 系统 | 系统内置 |
| `skill-installer` | Codex 系统 | 系统内置 |
| `software-factory` | mattpocock/skills | 本地插件 |
| `tdd` | mattpocock/skills · mattpocock-skills | 原入口 · 已有上游归属 |
| `to-spec` | mattpocock/skills · mattpocock-skills | 原入口 · 已有上游归属 |
| `to-tickets` | mattpocock/skills · mattpocock-skills | 原入口 · 已有上游归属 |
| `triage` | mattpocock/skills · mattpocock-skills | 原入口 · 已有上游归属 |
| `update-plugin` | plugin-creator@openai-curated-remote | 已有插件 |
| `wayfinder` | mattpocock/skills · mattpocock-skills | 原入口 · 已有上游归属 |
| `wizard` | mattpocock/skills · mattpocock-skills | 原入口 · 已有上游归属 |
| `writing-for-agents` | mattpocock/skills · mattpocock-skills | 原入口 · 已有上游归属 |

## Research · 7

| Skill | 来源 | 入口 |
|---|---|---|
| `artifact-template-experiment-analysis` | openai-templates@openai-curated-remote | 已有插件 |
| `artifact-template-market-trends-report` | openai-templates@openai-curated-remote | 已有插件 |
| `citation-verification` | KalarisLabs/research-agent-skills · literature-review | 原入口 · 已有上游归属 |
| `find-skills` | vercel-labs/skills | 本地插件 |
| `notion-research-documentation` | notion@openai-curated-remote | 已有插件 |
| `openai-docs` | Codex 系统 | 系统内置 |
| `research` | mattpocock/skills · mattpocock-skills | 原入口 · 已有上游归属 |

## Office · 21

| Skill | 来源 | 入口 |
|---|---|---|
| `artifact-template-analytics-dashboard` | openai-templates@openai-curated-remote | 已有插件 |
| `artifact-template-legal-memorandum` | openai-templates@openai-curated-remote | 已有插件 |
| `artifact-template-minimal-letterhead` | openai-templates@openai-curated-remote | 已有插件 |
| `artifact-template-three-statement-forecast` | openai-templates@openai-curated-remote | 已有插件 |
| `computer-use` | computer-use@openai-bundled | 已有插件 |
| `control-in-app-browser` | browser@openai-bundled | 已有插件 |
| `documents` | documents@openai-primary-runtime | 已有插件 |
| `docx` | anthropics/skills · document-skills | 原入口 · 已有上游归属 |
| `excel-live-control` | spreadsheets@openai-primary-runtime | 已有插件 |
| `maintain-space` | pages@openai-curated-remote | 已有插件 |
| `notion-create-my-team-handbook` | notion@openai-curated-remote | 已有插件 |
| `notion-knowledge-capture` | notion@openai-curated-remote | 已有插件 |
| `pdf` | anthropics/skills · document-skills | 原入口 · 已有上游归属 |
| `pdf` | pdf@openai-primary-runtime | 已有插件 |
| `pptx` | anthropics/skills · document-skills | 原入口 · 已有上游归属 |
| `Presentations` | presentations@openai-primary-runtime | 已有插件 |
| `Spreadsheets` | spreadsheets@openai-primary-runtime | 已有插件 |
| `template-creator` | template-creator@openai-primary-runtime | 已有插件 |
| `write-page` | pages@openai-curated-remote | 已有插件 |
| `writing-shape` | mattpocock/skills | 本地插件 |
| `xlsx` | anthropics/skills · document-skills | 原入口 · 已有上游归属 |

## Design · 12

| Skill | 来源 | 入口 |
|---|---|---|
| `artifact-template-design-report` | openai-templates@openai-curated-remote | 已有插件 |
| `artifact-template-simple-dark-mode` | openai-templates@openai-curated-remote | 已有插件 |
| `artifact-template-simple-light-mode` | openai-templates@openai-curated-remote | 已有插件 |
| `imagegen` | Codex 系统 | 系统内置 |
| `prototype` | mattpocock/skills · mattpocock-skills | 原入口 · 已有上游归属 |
| `sites` | sites@openai-curated-remote | 已有插件 |
| `sites-remix` | sites@openai-curated-remote | 已有插件 |
| `visualize` | visualize@openai-bundled | 已有插件 |
| `visualize` | visualize@openai-curated-remote | 已有插件 |
| `web-design-guidelines` | vercel-labs/agent-skills | 本地插件 |
| `writing-beats` | mattpocock/skills | 本地插件 |
| `writing-fragments` | mattpocock/skills | 本地插件 |

## Management · 31

| Skill | 来源 | 入口 |
|---|---|---|
| `artifact-template-business-review` | openai-templates@openai-curated-remote | 已有插件 |
| `artifact-template-financial-budget` | openai-templates@openai-curated-remote | 已有插件 |
| `artifact-template-investment-committee-memo` | openai-templates@openai-curated-remote | 已有插件 |
| `artifact-template-operating-calendar` | openai-templates@openai-curated-remote | 已有插件 |
| `artifact-template-operating-review` | openai-templates@openai-curated-remote | 已有插件 |
| `artifact-template-project-kickoff` | openai-templates@openai-curated-remote | 已有插件 |
| `artifact-template-project-tracker` | openai-templates@openai-curated-remote | 已有插件 |
| `artifact-template-sales-pipeline` | openai-templates@openai-curated-remote | 已有插件 |
| `artifact-template-strategy-memorandum` | openai-templates@openai-curated-remote | 已有插件 |
| `artifact-template-team-alignment` | openai-templates@openai-curated-remote | 已有插件 |
| `chief-of-staff` | mattpocock/skills | 原入口 · 暂缓 |
| `claude-handoff` | mattpocock/skills | 原入口 · 暂缓 |
| `create-pet` | work-pets@openai-curated-remote | 已有插件 |
| `devday-guide` | openai-developers@openai-curated-remote | 已有插件 |
| `grill-me` | mattpocock/skills · mattpocock-skills | 原入口 · 已有上游归属 |
| `grilling` | mattpocock/skills · mattpocock-skills | 原入口 · 已有上游归属 |
| `handoff` | mattpocock/skills · mattpocock-skills | 原入口 · 已有上游归属 |
| `loop-me` | mattpocock/skills | 本地插件 |
| `manage-schedules` | pages@openai-curated-remote | 已有插件 |
| `notion-database-designer` | notion@openai-curated-remote | 已有插件 |
| `notion-meeting-prep` | notion@openai-curated-remote | 已有插件 |
| `notion-plan-marketing-campaigns` | notion@openai-curated-remote | 已有插件 |
| `notion-set-up-my-project` | notion@openai-curated-remote | 已有插件 |
| `notion-setup` | notion@openai-curated-remote | 已有插件 |
| `notion-weekly-project-digest` | notion@openai-curated-remote | 已有插件 |
| `organize-space` | pages@openai-curated-remote | 已有插件 |
| `pets` | work-pets@openai-curated-remote | 已有插件 |
| `plugin-management` | plugin-management@openai-curated-remote | 已有插件 |
| `retro` | mattpocock/skills · mattpocock-skills | 原入口 · 已有上游归属 |
| `to-questionnaire` | mattpocock/skills · mattpocock-skills | 原入口 · 已有上游归属 |
| `update-pet` | work-pets@openai-curated-remote | 已有插件 |

## 备份

`%USERPROFILE%\.codex\backups\personal-skills\20261129-113524`
