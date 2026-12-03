# Personal Skills 开发交接

2026 年 12 月 3 日更新工作目录和 Git 交接。当前客户端构建、已有实机结果及待验能力见 [兼容性记录](COMPATIBILITY.md)，维护改动见 [变更日志](CHANGELOG.md)。下列架构及验收经过保留 11 月 29 日至 30 日各阶段的记录。

### 自主加载器接续

后续采用双前端和共享后端。原生界面加载器原型在 `control-panel/native-prototype/`，Windows Store 测试实例已通过私有管道握手和真实主窗口定位。隔离测试窗口手动登录后，真实输入框上方的六分类按钮、分类展开、重复加载及卸载已通过 DOM 验收。之后复测覆盖全部六个分类和按钮位置命中。真实客户端位图未同时匹配两枚绘制标记，截图仍待验收。接续可复用共享后端接入项目偏好，随后处理活动会话。

### 共享后端接入

新增 `control-panel/native_panel.py`，复用项目偏好、技能目录与调用文本，提供会话覆盖、基于前台行与账号元数据的核对、原生标记草稿及当前会话审计。工作台自动重新读取共享项目设置。已对两个真实项目会话做临时偏好回归。真客户端接入测试等待停在登录页，日常窗口未重启。详见 `control-panel/native-prototype/README.md`。

## 1. 工作位置和文件基线

| 位置 | 用途 |
| --- | --- |
| `%USERPROFILE%/Documents/Codex/codex-skills-marketplace` | 实际项目源目录。本文件在该目录根部。 |
| `%USERPROFILE%/Documents/Codex/2026-11-29/plugin-creator-plugin-plugin-creator-openai-2/work` | 已有测试脚本、生成的 App Server schema、技术查证及临时测试材料。 |
| `%USERPROFILE%/Documents/Codex/2026-11-29/plugin-creator-plugin-plugin-creator-openai-2/outputs` | 启动入口、阶段验收报告、截图和本文件的交付副本。 |
| `%USERPROFILE%/.agents/plugins/marketplace.json` | 用户本地市场登记。市场 ID 为 `personal-skills`，六个源路径指向项目的 `plugins/`。 |
| `%USERPROFILE%/.codex/backups/personal-skills/20261129-113524` | 初次技能迁移前的备份，含 `backup-manifest.json`。核对配置或恢复片段时使用。 |

**两条开发聊天的工作目录。** 「维护 Personal Skills 兼容性」和「恢复项目上下文与进度」原有的聊天目录是 `%USERPROFILE%\Documents\ChatGPT\Personal Skills`。两条聊天的读取、编辑、测试和 Git 命令都显式定位到本节表内的实际项目根目录。PowerShell 中可按下面的方式进入同一个工作树并确认仓库根目录。新的开发聊天从 Codex 中打开实际源码目录。现有聊天保留原来的会话绑定。

```powershell
Set-Location -LiteralPath (Join-Path $env:USERPROFILE 'Documents\Codex\codex-skills-marketplace')
git rev-parse --show-toplevel
git status --short --branch
```

兼容性聊天维护版本检测、原生加载器、界面定位、会话桥接和 Skill 协议兼容。两边动手前查看工作树差异，及时把已验收结果写入共享文档。涉及相同文件时先协调，保留另一条聊天的修改。凡涉及客户端构建的变更同步更新 `COMPATIBILITY.md` 和 `CHANGELOG.md`。

本地 Git 基线覆盖 `plugins/`、控制面板及开发文档。`skills-index.json` 仍原位供运行时读取，随 `control-panel/data/` 下的偏好和审计、WebView2 `local-build/` 及测试宿主 `local-install/` 一并由 `.gitignore` 排除。用户的插件缓存是安装副本，既有 `work` 和 `outputs` 继续保存在原会话目录。

## 2. 项目目标与当前架构

本地统一管理现有 Codex Skills。六个分类为 Learning、Development、Research、Office、Design、Management。最终目标是在**真实 Codex 原生输入框上方**提供快速分类、多选、模式切换和当前会话的真实调用记录。工具栏应跟随前台项目和会话，隔离项目偏好，并支持主题、缩放、输入区重建、版本检测、热重载、停用和回滚。

```text
Personal Skills 市场与 Skills 文件 ──> catalog.py / skills-index.json
                                          │
独立 Tk 悬浮工具栏 ────────────────────────┤
独立 Windows WebView2 工作台 ─ 私有 stdio ─ ClientView / Preferences
                                          │
                             native.py / runtime.py
                                          │
                               Codex CLI / App Server

未来的真正内嵌工具栏 ── 需验证宿主挂载点与可信前台会话桥 ──> 复用同一后端
```

现有两个独立界面共用项目偏好文件。WebView2 工作台是自有 Windows 宿主，它的网页由宿主进程内提供，URL 为 `https://personal-skills.invalid/panel`，该网址不会通过网络监听或外部服务来提供。浏览器测试宿主和未启用的 Woodfish 候选界面仅用于验证生命周期或作为设计参考。

## 3. 已完成事项和对应文件

### 市场与技能分类

- 已登记 Personal Skills 市场。六份插件源均为 `1.0.0`，合计实际封装 10 个 Skill。原索引含 114 个入口，包含 46 个独立、62 个原插件归属和 6 个系统入口。
- Learning 封装 `scaffold-exercises`；Development 封装 `migrate-to-shoehorn`、`setup-pre-commit`、`software-factory`；Research 封装 `find-skills`；Office 封装 `writing-shape`；Design 封装 `web-design-guidelines`、`writing-beats`、`writing-fragments`；Management 封装 `loop-me`。
- 文件为根目录的 `README.md`、`SKILLS.md`、`skills-index.json`，以及 `plugins/personal-*/` 下的清单、图标、Skills、资源、策略元数据和许可证。原来已有插件归属的技能只做索引关联。初次迁移按原绝对路径停用了 10 个被封装的旧入口，未删除原 Skill。详细回退步骤见项目 `README.md` 与输出中的《本地市场验收与维护》。

### 共享后端、原悬浮窗和近期修复

以下路径相对项目根目录。

| 文件 | 当前职责及需保留的实现 |
| --- | --- |
| `control-panel/catalog.py` | 动态扫描技能和已安装插件，读取归属、重复项、依赖、默认策略与指纹。路径按本机规则归一。同名 Skill 以路径区分。 |
| `control-panel/controller.py` | `Preferences` 保存 `project_profiles`，旧版浮窗偏好按项目迁移。近期加入文件锁、原子写入和基于基线的合并。不同项目的修改可合并，同一设置发生冲突时拒绝覆盖。保留原有高级任务准备和运行逻辑。 |
| `control-panel/client_view.py` | 提供 `read`、`snapshot` 和变更入口。可信宿主提供项目或会话身份。会话路径用 `thread/read` 核对，空白或旧作用域会被拒绝。工作台项目切换会重新签发作用域，包括 A→B→A。 |
| `control-panel/native.py` | 生成调用指令、按路径配置技能、保留作用域的撤销记录、临时发现级允许列表，以及启动独立 CLI 等待用户提交任务。浮窗的显式「应用到 Codex」才会写用户级技能规则，带版本校验、回读和撤销。 |
| `control-panel/runtime.py` | App Server stdio 客户端、日志解析、可选的本地审计接收器和旧的高级运行器。近期修复 Windows 下子进程退出后 stdout 仍被后代持有而阻塞读取的问题。 |
| `control-panel/isolation.py` | 既有可选运行环境级隔离和有关前置检查。Docker、镜像和运行时边界须单独实测。 |
| `control-panel/app.py`、`floating.py`、`Launch Control Panel.cmd`、`README.md` | Tk 浮窗、六分类、折叠、置顶、拖动、全局快捷键、调用与审计。已修复关闭时残留轮询回调和已选列表配色。原浮窗如在本次升级前已打开，关闭重开才能使用新的偏好并发检查。 |

### 独立 Injector 测试宿主和工作台

| 文件 | 当前职责及需保留的实现 |
| --- | --- |
| `control-panel/injector-prototype/loader.py` 与 `bundle/{manifest.json,host.html,host.js,renderer.js}` | 独立 Loader 和自有浏览器测试宿主。仅允许 `personal-skills-fixture / fixture-1 / 协议 1`，校验清单和文件 SHA-256。验证过激活、停用、回滚、资源回收和未知结构拒绝。涉及资源变更时，需要同步清单及 Loader 中固定的清单哈希。 |
| `control-panel/injector-prototype/desktop/{Host.cs,Launch.ps1,bridge.py}` | Windows WPF/WebView2 宿主、受限消息桥和 Python stdio 后端。宿主限制导航、权限与可调用动作。项目目录通过原生选择器或启动参数传入，渲染层不能提交任意路径。启动器对本机 Visual Studio 提供的 WebView2 DLL 验证签名，记录本地构建哈希。卸载只删除受其管理且哈希匹配的程序和 DLL。 |
| `control-panel/injector-prototype/desktop/{panel.html,panel.css,panel.js}`、`control-panel/injector-prototype/README.md` | 六分类、搜索、详情、跨分类多选、移除选择、模式切换、手动关联当前项目的会话及查阅日志。界面资源哈希固定在 `bridge.py` 的 `UI_HASHES`，更新这些资源时须同步。绑定会话在独立窗口中明确选择，未自动跟随桌面前台。 |
| `control-panel/woodfish/personal-skills/{effect.json,effect.js,README.md}` | 早期的候选前端。清单 `enabled: false`，源码的 `VERIFIED_HOSTS` 为空。开发路线为自主适配，勿把这一目录注册、安装或当成已经通过的宿主方案。 |

输出中的三个入口分别为 `启动 Skill Control Panel.cmd`、`启动 Personal Skills Injector 测试宿主.cmd`、`启动 Personal Skills 本地工作台.cmd`。当前应首选独立工作台，原浮窗作为备用。工作台可接收 `-Project <目录>`，`-Diagnostics` 只读诊断。关闭工作台后，`-Uninstall` 可撤销自有的构建文件；现有项目偏好和 WebView2 本地数据保留。没有默认自启动、额外模型或 API 密钥需求。

## 4. 关键决策和原因

- **宿主和业务分层。** 先验证宿主版本、挂载点和可信前台身份，再复用现有 `ClientView` 和项目配置。业务设置以规范化本地项目路径作用域保存。确认会话时，校验会话 ID、工作目录和上下文代次，防止迟到操作写入其他项目。
- **以前台可证实身份为准。** `thread/list`、加载状态、最近时间和当前工具的启动环境只提供线索。已有会话列表可手选，前台切换需要宿主事件。不可凭窗口标题、DOM 文本或最近活跃时间绑定目标。
- **分开项目选择、实际策略和运行证据。** 智能模式沿用自动选择，指定模式显式引用选择，其他自动候选仍可能参与。提示词级隔离只表达任务意图，技能发现级通过临时 CLI 配置和 `skills/list` 回读确证，文件权限仍沿用运行环境。运行环境级由高级入口验证。自动与仅手动的实际支持由技能的原生元数据和运行时能力决定。
- **调用记录需要来源。** 用 Codex 产生的 `codex.skill_invocation`，以会话和轮次关联显式或检测到的隐式调用。没有真实运行事件显示「未观测」。本地手记的模型自报告单独显示，默认不保存聊天内容。工作台的新 CLI 默认不采集；浮窗在用户主动选择观测时才给所启动的进程用既有回环接收器，且保留用户已有导出器。
- **对当前客户端保守启用。** Woodfish 只作为源码参考，已核对的上游提交是 `1b0502009b8947d11c31770cce25be1762e5d3c1`。可以参考适配层、版本检查、节点所有权和资源清理。上游调试运行时权限覆盖整个已登录渲染器，不能当作受限业务桥。未经验证的构建或异常布局继续保持禁用。

## 5. 当前进度、障碍与未完成项

### 2026 年 11 月 30 日复核

- 正在运行的 Windows Codex 已更新为 `26.1120.6357.0`，其随包 CLI 仍为 `0.171.0-alpha.13.2`，与 PATH 指向同一可执行文件。桌面启动了 App Server，进程没有显式的 `--listen` 参数，该 CLI 的默认传输为 stdio。使用该二进制执行 `app-server proxy` 仍返回退出码 1 和 Windows 错误 `10050`。
- 用随包 CLI 重新生成含实验定义的协议，核对了 276 个请求及服务端通知方法。未找到用于识别桌面前台会话切换或注册输入框工具栏的方法。`thread/status/changed` 只有会话 ID 和运行状态。公开的插件入口支持对话侧板和输入框提及，原生候选宿主仍未登记。[Plugin Extensions](https://developers.openai.com/plugins/build/extensions#extension-reference) · [App Server 会话状态](https://learn.chatgpt.com/docs/app-server#track-thread-status-changes)
- 新确认 `thread/settings/update.disabledPluginIds` 可以在临时会话里设置并清除整包插件停用名单，`thread/settings/updated` 回报了两个变化，第二个临时会话的名单为空。测试包内两个 Skill 在目录级 `skills/list` 的前后结果中都保持启用。该结果只证明名单按会话保存和回报，未验证模型实际调用，也未提供按路径的单技能会话回读。`skills/list`、`skills/config/write` 仍没有会话参数。[App Server 插件设置](https://github.com/openai/codex/blob/main/codex-rs/app-server/README.md#thread-plugin-settings)
- 本轮没有提交模型轮次。独立 App Server 仍报告 71 个技能入口、61 个启用、0 个发现错误和 0 个已加载会话。桌面配置文件哈希一致，工作台及原生候选代码无改动。接续仍需要分别验证原生挂载点，以及能提供实际前台会话身份的宿主事件。

### 2026 年 11 月 29 日交接记录

最近一次原生复核使用 Windows Codex `26.1120.5083.0` 和 CLI `0.171.0-alpha.13.2`。此次交接重新核对了桌面注册包版本。最近原生复核结果如下。

| 验收项 | 真实结果 |
| --- | --- |
| 真实输入框上方挂载 | 官方接口可做插件提及和对话侧板，未发现常驻自定义工具栏注册位置。本机 CLI 的 `enable_mcp_apps` 为开发中且关闭，只表示 CLI 查询结果。候选效果保持关闭。 |
| 现有桌面服务连接 | `codex app-server proxy` 连接现有控制套接字失败，退出 1，Windows `10050`。这条路没有取得桌面会话的运行状态、技能发现或调用事件。 |
| 前台项目与会话 | 调用方已知的会话 ID 和工作目录可用只读元数据核对。桌面窗口实时选中的会话、自动切换项目与自动恢复仍缺宿主信号。 |
| 技能发现与应用 | 最近独立诊断 App Server 返回 71 个入口，61 个启用，0 个发现错误；`thread/loaded/list` 为 0。这和独立工作台的 124 个扫描入口、28 个插件版本是不同统计。按路径启停缺少会话 ID。已有 `queue` 命令可排入文本，但本机真实发送及逐会话策略尚未验收，工作台自动发送未接入。 |
| 原生实时审计 | 最近桌面会话没有可关联的本地真实 Skill 事件，显示「未观测」。没有正式会话的新模型轮次测试。 |
| 原生缩放、主题与恢复 | 尚未在实际原生挂载后执行。自有宿主已测试的结果只适用于自有宿主。 |
| 其他待完善 | 工作台提供动态扫描和诊断。技能新增、升级或删除仍按市场维护说明处理。已声明依赖可查看和校验，尚无自动补齐的工作流。运行环境级隔离因本机缺少 Docker/受信镜像尚未实测。 |

## 6. 测试结果和重跑入口

以下为已有验收记录，本次交接只做了文件核对。首次市场验收已验证 6 个插件的本地 App Server 目录状态、10 个原指令的显式装载、5 个自动候选及 5 个原有手动策略。原始备份含 300 个文件，299 个原 Skill 及锁文件的哈希当时保持一致。该验收没有确认真实客户端里的自定义工具栏。

| 验证内容 | 测试文件或证据 |
| --- | --- |
| 市场扫描、官方清单可见、原指令装载和调用策略 | `work/check_marketplace.py`、`work/smoke_skill_invocations.py`、`work/invocation-final.json`；交付文档 `本地市场验收与维护.md`。 |
| 原浮窗六类、全局快捷键、搜索、跨类别选择、还原项目和新 CLI 发现级允许列表 | `work/verify_floating_panel.py`、`work/verify_desktop_fallback.py`、`work/verify_project_integration.py`。Windows 文件管道关闭回归见 `work/verify_appserver_pipe_shutdown.py`。 |
| Loader 版本、完整性、启停、重复安装和安全卸载 | `work/verify_injector_loader.py`。浏览器的挂载、重载、输入框重建、布局与清理见 `work/verify_injector_renderer.cjs` 及《Injector 第二阶段验收》。 |
| 工作台真实技能目录、两项目、A→B→A 旧请求、合并写入、事件区分 | `work/verify_injector_desktop.py`。当前本机 `skills/list`、`thread/list` 已实测，会话归属及筛选用隔离夹具核验。 |
| 真窗口操作、外部导航拦截、渲染层提交任意路径拦截和工作台卸载 | `desktop/Launch.ps1` 的 `-SmokeImage` / `-SmokeResult` 参数及 `Host.cs` 的 `Smoke`。默认用独立测试状态和构建目录。证据为 `work/workbench-verified-a1cabaf1.json`、`work/workbench-verified-b5d80917.json` 和输出中的截图。 |
| Codex 运行事件 | `work/verify_panel_runtime.py` 用受控的本地模型产生真实显式 OTLP 事件。隐式分类和自报告用样本验证。未在生产桌面会话提交测试模型任务。 |
| 原生边界诊断 | `work/check_personal_skills_native_boundary.py` 和《Personal Skills 原生挂载与桌面桥接复核》。脚本只读使用现有代理和独立 App Server，预期复现桌面错误。 |

从会话目录运行下列 PowerShell 命令可复用已存在的测试。若新线程以项目根目录启动，先用上方绝对路径切到会话目录或显式指定各文件。

```powershell
$panel = (Resolve-Path '..\..\codex-skills-marketplace\control-panel').Path
& '.\outputs\启动 Personal Skills 本地工作台.cmd' -Diagnostics
python -X utf8 -B '.\work\check_personal_skills_native_boundary.py' $panel
python -X utf8 -B '.\work\verify_injector_loader.py' (Join-Path $panel 'injector-prototype\loader.py')
python -X utf8 -B '.\work\verify_injector_desktop.py' (Join-Path $panel 'injector-prototype\desktop')
python -X utf8 -B '.\work\verify_appserver_pipe_shutdown.py' $panel
python -X utf8 -B '.\work\verify_floating_panel.py'
```

Windows 实际窗口冒烟请为 `desktop/Launch.ps1` 传入单独的 `-StateDir`、`-BuildDir` 和截图、结果路径。真实宿主构建依赖本机 Visual Studio 的签名 WebView2 程序集和 Windows .NET Framework C# 编译器。浏览器回归需要已有的 Playwright 和 Chrome，不是日常运行依赖。测试夹具不要写入实际用户的偏好或审计文件。

`work/` 里的其他开发材料也应保留。市场构建和备份有 `build_marketplace.py`、`backup_skills.py`、`approved-classification.json` 和 `personal-marketplace.json`。早期控制面板及候选界面有 `probe_control_panel.py`、`check_control_panel_prototype.cjs`、`create_personal_skills_preview.py`、`build_personal_skills_ui_test.py`。源码查证有 `woodfish-reviewed-sources.md`，本机生成的协议样例在 `app-server-schemas/`。这些文件属于既有开发记录，执行前须核对用途及输入，尤其是可能写入市场和备份的脚本。

## 7. 接续顺序与验收标准

1. **先复核入口。** 查看实际安装构建、官方原生扩展点和该构建的 App Server schema。可先用只读脚本验证既有桌面代理。只登记已验证的宿主版本。任一入口仍不可用时，保持原生候选停用，记录具体缺口。
2. **先接会话身份，再接界面和应用操作。** 宿主提供受信任的窗口与会话切换事件；通过 `ClientView.resolve` 或同等的已核验绑定获得绝对项目路径。复用现有 `Preferences`，验证两个真实项目切换恢复以及旧请求失效。
3. **实际读取和核验。** 挂载到真实原生 composer 之前，确认唯一有效宿主节点，采用普通布局和自有样式，避免遮挡原生按钮、消息和输入区。会话发现状态、写入意图和真实调用证据分开呈现。逐会话设置要由目标会话读回，并将运行事件关联到同一会话和轮次。
4. **在真实客户端验收。** 六类展开与多选、主题共存、模型菜单、消息发送、窗口缩放、输入区动态变化、热重载、停用、卸载、客户端重启和更新后拒绝未知构建逐项验证。本机有已授权的目标时再做真实会话测试，留截图和测试记录。独立工作台及模拟页的测试结果仅适用于各自宿主。

## 8. 必须遵守的约束与偏好

- 优先完成真实 Codex 原生输入框上方的工具栏。自主开发，沿用现有索引、业务后端、项目偏好和工作台。无需安装或依赖 Woodfish。直接复用 MIT 源码时保留原版权和许可证。
- 优先官方插件、CLI、App Server 或可验证的宿主接口。不得修改客户端认证、模型通信、安全校验或权限机制。不要为日常使用引入额外模型、API 费用、Docker 要求或不必要的后台服务。
- 不暴露调试接口到公网，不临时放宽宿主安全边界，也不覆盖未知第三方扩展。版本未知、宿主结构变化或会话无法核对时停用。所有可选更改按所有权和原状态备份、验证与回滚。
- 技能原文件、许可证、依赖、已有插件和 `AGENTS.md` 要保留。不要上传或公开发布用户本地文件。日志只记录验收所需的最少信息，不写认证数据或聊天内容。
- 正常使用保留用户现有 Codex 账号、默认模型及权限。隔离的三个层级、项目偏好、已应用状态和调用来源须准确标识。用户希望轻量可视化，并以实际运行截图与测试记录验收。

参考资料集中在交付目录的《Personal Skills 原生挂载与桌面桥接复核》《Personal Skills 本地工作台验收》《Personal Skills Injector 技术可行性与原型方案》，以及项目内两份控制面板 README。
