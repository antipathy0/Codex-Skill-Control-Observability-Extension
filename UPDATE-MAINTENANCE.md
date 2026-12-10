# Personal Skills 的 Codex 更新维护方案

建议采用**同一日常入口兜底，原生能力逐项验收恢复**。新版尚未验收时，入口自动启动普通 Codex。新版的挂载、会话联动、原生草稿和调用记录按实机结果恢复。维护集中在现有启动器、宿主适配及诊断入口，保留现有技能目录、偏好、账号、模型和权限设置。 [开发交接](HANDOFF.md) · [原生加载器说明](control-panel/native-prototype/README.md)

## 实施前基线

2026 年 12 月 3 日，本机 Store 构建为 **26.1123.12889.0**，随包 CLI 为 **0.173.0-alpha.4.1**。现有启动器和 Python 加载器都只接受 **26.1120.6357.0**。新版目前会被版本检查拦截，可以手动从原入口启动普通 Codex。此段为实施前记录，当前实机状态见 [兼容性记录](COMPATIBILITY.md) · [启动器](control-panel/native-prototype/Launch.ps1) · [加载器](control-panel/native-prototype/loader.py)

旧版在隔离资料里验证了真实输入框上方的六分类、重复加载和卸载。日常资料实机确认了挂载、当前项目与本地会话识别及已有偏好读取。原生发送后同轮的真实 Skill 调用事件、单 Skill 会话策略的实际生效、日常两项目偏好往返与重启后恢复仍待验。维护表应保留这些条目的各自状态。 [兼容性记录](COMPATIBILITY.md) · [原生加载器实测](control-panel/native-prototype/README.md)

## 上游项目如何处理变化

| 案例 | 上游实现 | 对 Personal Skills 的启发 |
| --- | --- | --- |
| Woodfish-Theme | Windows Codex 入口提供原生配色、独立效果开关、失败原因显示、诊断与停用。可选的启动恢复会在一定条件下重启客户端。维护者在文档中区分了具体构建的真机测试和静态检查加浏览器复现。Windows CI 检查生成资源、运行包测试及 CLI 帮助冒烟。 | 保留诊断与停用入口，自动启动普通 Codex 时以不中断现有窗口为约束。用离线检查定位宿主变化，再用真实窗口确认。项目继续自主运行。 [Woodfish 桌面工具](https://github.com/woodfishhhh/Woodfish-Theme/blob/1b0502009b8947d11c31770cce25be1762e5d3c1/apps/cli/README.md) · [适配实测](https://github.com/woodfishhhh/Woodfish-Theme/blob/1b0502009b8947d11c31770cce25be1762e5d3c1/docs/hosts/chatgpt-app.md#L5-L11) · [Windows CI](https://github.com/woodfishhhh/Woodfish-Theme/blob/1b0502009b8947d11c31770cce25be1762e5d3c1/.github/workflows/ci.yml) |
| Refined GitHub | 各 JavaScript 功能可按设置和页面条件独立运行，功能管理器可跳过已停用的项，也读取故障功能的热修名单。 | 把一处宿主变化限制在对应能力。原生输入框可挂载时，即使前台会话无法核对也可以显示六分类与搜索。启用记录和结果在本机保存。 [功能管理器](https://github.com/refined-github/refined-github/blob/06d22eeac079e507b95604b770b936dd96e7a1e2/source/feature-manager.tsx#L122-L170) · [页面条件和初始化](https://github.com/refined-github/refined-github/blob/06d22eeac079e507b95604b770b936dd96e7a1e2/source/feature-manager.tsx#L208-L239) · [故障名单维护](https://github.com/refined-github/refined-github/blob/06d22eeac079e507b95604b770b936dd96e7a1e2/build/broken-features.ts) |
| Vencord | 上游的补丁测试工作流可选 Discord Stable、Canary 或两者。其 Web reporter 记录宿主构建号、构建哈希和未找到目标模块的补丁。 | 本地报告按构建和能力记录失败位置。把页面挂载、前台会话和 App Server 协议变更区分到对应检查，用报告决定人工复测的范围。 [Test Patches 工作流](https://github.com/Vendicated/Vencord/blob/4a96887e7ce14119a5f48b5cf13819fc1908ba3b/.github/workflows/reportBrokenPlugins.yml) · [构建与补丁诊断](https://github.com/Vendicated/Vencord/blob/4a96887e7ce14119a5f48b5cf13819fc1908ba3b/src/debug/runReporter.ts) |
| Codex++ | 发布包提供静默启动器和单独的诊断、修复管理面板。项目维护说明指出，Codex 页面结构变化时可能需要更新适配脚本。 | 日常入口可以直接启动，维修操作留在单独入口。把能力验证和诊断做成一个本地命令即可。 [启动器与管理器](https://github.com/xianyu110/CodexPlusPlus/blob/main/README_EN.md#quick-start) · [维护说明](https://github.com/xianyu110/CodexPlusPlus/blob/main/README_EN.md#notes) |
| VS Code 扩展测试 | 官方测试工具默认使用 Stable，也支持 Insiders、命名配置和固定发行版。官方 Windows CI 示例运行扩展集成测试。 | 用有历史证据的构建作已知基线，用当前已注册的构建作候选。两者用同一份夹具和真实窗口检查项。旧版实机环境可用时再重放旧构建，日常机器由 Store 继续更新。 [测试配置](https://code.visualstudio.com/api/working-with-extensions/testing-extension#quick-setup-the-test-cli) · [固定版本和 Insiders](https://github.com/microsoft/vscode-test#usage) · [Windows CI 示例](https://code.visualstudio.com/api/working-with-extensions/continuous-integration#github-actions) |

## 维护方式的取舍

| 做法 | 优点 | 日常成本和限制 |
| --- | --- | --- |
| 每个构建整体放行 | 版本判定容易理解，当前机制能明确拦截未登记构建。 | 版本一变，所有原生能力同时停用。维护者需要重新确认整个工具栏的可用范围。 [现有兼容性记录](COMPATIBILITY.md) |
| 所有新版直接尝试现有适配器 | 启用最快，初期省去逐构建登记。 | 界面能显示时，会话身份、草稿和事件仍可能发生语义变化。错误影响可能落到正在使用的聊天。 |
| 普通启动兜底并逐项恢复原生能力 | 新版到来时先保住日常使用。挂载、会话、草稿和审计的失效范围清楚，能复用既有适配器与夹具。 | 首次需补启动生命周期、兼容记录与报告。每个新构建仍需隔离窗口测试，涉及真实调用的能力还需一个用户主动提交的测试轮次。 |
| 长期走官方扩展点 | 官方管理入口、对话侧板和输入框提及可承载相应操作，减少对私有宿主结构的维护。 | 迁移布局和操作路径需要设计与验收。现有公开扩展点提供侧板及提及入口，当前项目需要的常驻原生输入框工具栏仍由宿主适配维护。 [官方扩展点](https://developers.openai.com/plugins/build/extensions#extension-reference) · [项目现有边界](HANDOFF.md#5-当前进度障碍与未完成项) |

## 更新当天保住哪些操作

| 实际状态 | 用户能做什么 |
| --- | --- |
| 已验签的新版尚未登记 | 日用入口启动普通 Codex，沿用现有账号和代理。用户可通过 Codex 自带的 Skill 选择器选取 Skill。 |
| 包身份或签名验证失败 | 启动器记录原因，通过 Windows 注册入口打开或恢复普通 Codex。 |
| 启动后窗口身份或输入框定位检查失败 | 当前窗口继续运行，可使用 Codex 自带的 Skill 选择器。 |
| 真实窗口和挂载已验收，前台项目或会话未核对 | 原生工具栏可浏览目录与搜索。前台会话的设置和草稿写入暂停。 |
| 挂载及会话已验收，原生标记待验 | 原生工具栏可使用对应项目偏好和已核对会话的偏好覆盖。可在普通 Codex 的 Skill 选择器手动选取该聊天中可见的 Skill。 |
| 原生标记已验收 | 工具栏可在核对后的原生输入框准备草稿，检查标记与选中的技能路径，并保留已有草稿。由用户提交。 |
| 真实调用事件独立验收后 | 按会话 ID 与轮次归属记录。OTLP 事件缺失或无法归属时显示「未观测」。单 Skill 会话策略的实际生效沿用单独验收状态。 |

核心流程是启动 Codex、浏览和选用 Skill、恢复项目偏好、准备调用文本并自行提交。涉及会话列表、技能发现回读或实机调用的操作按各自的可用状态显示。 [偏好与会话的现有约束](HANDOFF.md#4-关键决策和原因) · [官方 Skill 选择](https://learn.chatgpt.com/docs/build-skills#how-chatgpt-and-codex-use-skills) · [官方 Skill 调用日志](https://github.com/openai/codex/blob/main/codex-rs/otel/README.md#skill-invocation-logs)

## 启动与验收流程

1. **先保证 Codex 能打开。** 将启动器和加载器共用的构建判定集中到一份本机兼容记录，带上 Store 构建、随包 CLI、适配器版本和逐项验收状态。已验签的未知构建走普通启动路径。包身份或签名失败时，通过 Windows 注册入口打开普通 Codex。本机已有 Codex 窗口时继续用这个窗口。已经由适配器启动客户端的情况下，适配失败只清理工具栏资源并保持私有管道到客户端正常退出。只有确认该次启动的进程已经退出，才发起一次普通启动。进程归属或状态不明确时保留现有窗口及手动入口。回滚从本地停用新版原生能力开始。维护者可用本地 Git 回退本次兼容性变更，保留已验收的适配记录。Store 更新依照官方周期进行。 [日常停用和管道生命周期](control-panel/native-prototype/README.md#配置调用与回滚) · [加载器](control-panel/native-prototype/loader.py)
2. **识别新版本，生成本机只读预检。** 记录注册包标识、版本、签名验证结果、随包 CLI 版本、现有适配器版本及相关协议摘要。对受影响的检查给出差异和诊断原因。静态文件标记、摘要或夹具结果可用于决定复测范围。每个新构建的原生功能仍须取得对应的真实窗口证据。预检只存必要元数据与原因，使用本地文件。用该构建自带的 CLI 生成 App Server schema，只对比集成实际使用的请求和字段，例如 `thread/list`、`thread/read` 和 `skills/list`。界面结构和 OTLP 字段各自检查。若检查期间注册包发生变化，按实际安装的构建重新跑预检。 [官方 schema 导出](https://learn.chatgpt.com/docs/app-server#message-schema) · [兼容性记录规范](COMPATIBILITY.md) · [交接中的现有测试入口](HANDOFF.md#6-测试结果和重跑入口)
3. **在隔离资料验收新构建。** 复用现有夹具，每版用真实 Codex 窗口核对普通启动、唯一输入框、六分类操作、重复加载和停用清理。要启用会话联动时，用两个测试项目做 A→B→A，确认前台会话与项目目录一致、偏好恢复、旧操作失效。前台线索来自宿主，App Server 用于核对已知会话与工作目录。`thread/status/changed` 的含义限于会话运行状态。首次实现及布局、生命周期相关改动增加深浅主题、常用缩放、页面重建和重启恢复的定向回归。 [会话状态事件](https://learn.chatgpt.com/docs/app-server#track-thread-status-changes) · [已实现的窗口与流程检查](control-panel/native-prototype/README.md#本机验证) · [现有回归与证据](HANDOFF.md#6-测试结果和重跑入口)
4. **分别恢复后续能力。** 原生草稿需验证正确的技能路径和标记、原草稿保留及错误时的回退。审计测试单独启用本地采集，由用户在测试会话中提交一次，核对同一会话、同一轮的真实事件，并验证退出后的配置恢复。现有遥测设置由用户控制。会话策略需独立核对实际生效范围。验收后更新 [兼容性记录](COMPATIBILITY.md) 和 [变更日志](CHANGELOG.md)，记录精确构建、环境、逐项结果、证据位置和回滚方式。共享报告只保留通过状态和诊断所需的元数据。 [原生调用、配置与回滚](control-panel/native-prototype/README.md#配置调用与回滚)

## 实施顺序和维护成本

| 阶段 | 交付与验收 |
| --- | --- |
| 普通启动兜底 | 先打通并实测签名有效的未知构建以现有代理正常打开和联网。覆盖已有窗口、启动失败或超时、用户停用和正常退出。当前从 `26.1123.12889.0` 开始。 |
| 构建清单和诊断 | 启动器和加载器共用一份本地构建与能力清单。保留现有夹具和隔离客户端探测入口，汇总为一份本地报告。相同接口的构建复用同一组宿主规则，新版实测后只增补验证记录。规则有变化时只更新对应适配部分。 |
| 新版实机恢复 | 先验收 `26.1123.12889.0` 的挂载与会话核对，再按结果登记原生草稿与调用审计。用逐项证据和人工用时建立之后的维护基线。 |

工具就绪后，宿主接口未变的版本以 **5–15 分钟人工冒烟**为目标，单列登录等待、修复和高级功能验收用时。定位或主题变化时，集中修改宿主适配和对应夹具。会话身份、草稿格式或事件协议变化时，按项报告仍可用的操作和回退入口。记录从发现更新到恢复普通启动和核心原生能力的时间，以及本次实际改动和人工分钟数。用最初几次更新校正目标。连续更新期间优先验证本机当前正式构建，同一套检查可复用于可靠的预览构建。 [现有兼容记录](COMPATIBILITY.md) · [已有回归工具](HANDOFF.md#6-测试结果和重跑入口)

日用入口的验收覆盖普通 Codex 启动、代理和已有窗口恢复。原生能力随每项验收单独登记。
