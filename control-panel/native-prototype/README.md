# Personal Skills 原生界面加载器原型

工具栏直接挂在真实 Windows Codex 输入框根节点之前。布局回归入口保留六分类和既有静态索引。接入模式通过现有 Personal Skills 后端读取本机 Skill、还原项目偏好、叠加会话偏好，并准备原生输入框里的调用草稿。

## 日常启动

日常可使用已接入加载器的同名 ChatGPT 快捷方式。接入和恢复见 [Windows 分享说明](../../SHARE-WINDOWS.md)。`dist/PersonalSkillsLauncher.exe` 是无控制台入口，会在后台调用 `Launch.ps1`，Python 加载器继续负责原生挂载和会话桥接。启动器从 Windows 注册包读取当前 Codex 路径并验证签名。自动验收使用系统默认网络。

新版暂未验收、启动条件核对失败或原生加载器无法启动时，使用 Windows 的注册应用入口打开普通 Codex。已经在运行的 Codex 会回到前台。需要原生挂载时，先从托盘完全退出普通 Codex，再用桌面入口启动。

排查桌面快捷方式时，可以查看 `%LOCALAPPDATA%\PersonalSkills\launcher.log`。日志仅记录启动时间、启动器进程号、执行阶段和退出码。

`compatibility.json` 是构建和能力清单。只有登记且通过当前窗口检验的构建才能日常挂载。原生布局失效时，加载器清理工具栏，当前 Codex 窗口可继续使用。加载器在客户端正常退出后关闭私有管道。

日用启动在兼容构建上默认开启本地 Skill 调用记录。采集通过回环地址，只保存 Skill 名称、调用方式、聊天及轮次标识、时间和可用的插件标识。当前配置已有遥测出口或无法打开采集时，Codex 继续启动，工具栏显示原因。使用 `Launch.ps1 -Daily -NoSkillAudit` 可关闭本次采集。正常退出会移除临时采集配置。

使用构建清单中手工登记的构建从日常入口启动后，保存 `toolbar.js` 会更新当前窗口的工具栏。加载器会核对新工具栏的挂载位置，更新失败时保留上一份可用脚本。当前对话、输入框草稿、工具栏的折叠与搜索状态随更新保留。修改 Python 加载器或共享后端后需重新启动。已经通过普通 Codex 入口打开的窗口需先正常退出，再从日常入口启动以建立私有管道。

## 更新后的自动挂载验收

普通入口的启动恢复可由 Windows 登录任务启动。在仓库根目录运行 `& .\dist\PersonalSkillsLauncher.exe -Watch` 也可手动开启，运行 `& .\dist\PersonalSkillsLauncher.exe -StopWatching` 可停止本次监听。加上 `-ObserveOnly` 可以只观察启动信号。

监听器使用普通权限定期查询本会话的进程列表。它只在观察到 Codex 从完全退出进入启动时请求接手。现有启动器核对已验签的安装包、兼容记录、用户、进程启动时间和窗口状态。只接受近期且尚未显示主窗口的普通启动，以及已支持的本地 HTTP 代理参数。接手后复用日用匿名管道，原生启动失败时由同一个入口回退。开始菜单对应的 Windows 注册入口和任务栏固定图标均已在日用构建 `26.1201.5006.0` 通过验收。

每次启动监听器后，首次进入空闲时会核对安装包签名和挂载资格。之后只比对 Windows 注册的安装包标识、路径和本地兼容记录的文件状态。安装包或本地兼容记录变化时重新核对。实际挂载前的启动器校验继续执行。

下面的自动挂载验收用于 Codex 更新后的版本兼容性核对。

首次使用时运行 `& .\Launch.ps1 -PrepareAutoMount -Wait 180`。若出现登录页，在隔离窗口登录后再运行一次准备命令。隔离资料保存在 `%USERPROFILE%\.personal-skills\NativeMount`，登录由隔离客户端自行管理。日常资料继续由原窗口使用。

首次实机检查通过后，日常入口遇到新构建会先启动普通 Codex，再运行隔离验收。隔离验收逐项登记：

- 挂载检查唯一可见输入框、六分类、位置和交互、搜索、重复挂载和卸载。
- 会话检查在两个临时项目的测试聊天之间往返切换，核对会话、目录和工具栏作用域。
- 草稿检查用工具栏将唯一可发现的测试 Skill 按名称填入空白输入框，并核对写入结果。
- 调用事件检查需要本机授权。预先核对目标聊天和草稿，再发送一条固定消息，确认模型取得 Skill 正文中的随机验收码，以及同轮的显式调用事件。

`& .\Launch.ps1 -PrepareAutoMount -AllowTestMessage -Wait 180` 会授权隔离验收发送固定测试消息。后台每个签名安装包最多尝试发送一次。移除隔离资料下的 `allow-compatibility-test-message` 可撤销后续发送。再次明确传入 `-AllowTestMessage` 可以主动复验同一安装包。测试聊天由本地 App Server 准备并在结束时归档，真实测试消息使用隔离账号和默认网络。

`& .\Launch.ps1 -MountStatus` 查看本机构建、挂载资格和逐项结果。通过的能力在从固定入口重新启动时启用。自动验收记录保存在 Git 排除的 `control-panel/data/native-mount/`，与签名安装包的完整标识以及加载器、工具栏和会话桥代码摘要绑定。项目构建清单有同一版本的明确记录时，以该记录为准，包括手工停用。

## 入口

从此目录使用 PowerShell 运行：

- `& .\Launch.ps1 -Integrated -Wait 360 -Hold 420` 打开真实 Codex 的临时测试资料。登录后选择一个有本地对话记录的项目，用工具栏搜索和测试 Skill。临时偏好和 Skill 审计由本次测试实例持有。
- `& .\Launch.ps1 -Daily -Wait 120` 是日常入口。已有 Codex 窗口时将它恢复到前台。需要原生挂载时，从客户端正常退出后再次使用此入口。
- `& .\Launch.ps1 -Diagnostics` 只读核对当前安装包、签名、随包 CLI 和原生资格，生成启动、会话和技能查询所用的 App Server schema 摘要。可传 `-SchemaBaseline <目录>` 比对之前的 schema 导出。
- `& .\Launch.ps1 -PlainProbe -Wait 25` 用隔离资料启动真实普通 Codex，检测可见窗口后清理该测试实例。
- `& .\Launch.ps1 -Probe` 用隔离资料核对受信新构建的私有管道、真实主窗口和页面状态。
- `& .\Launch.ps1 -Candidate -Wait 150` 对尚未登记的签名构建执行隔离原生挂载验收。登录后打开聊天输入框，检查六类交互、位置、重复加载和卸载。可加 `-Integrated` 单独验收会话、草稿与调用事件。候选结果须人工核对后按能力登记。
- `& .\Launch.ps1 -Wait 120 -Hold 15 -Screenshot .\native-toolbar.png` 等待真实输入框，挂载后检查按钮数、位置、分类交互和重复加载。截图只截工具栏及输入框上缘，路径必须尚不存在。测试完成后移除自有节点并退出测试实例。

已登记的构建和独立能力见 [兼容性记录](../../COMPATIBILITY.md)。`26.1123.13983.0` 用经过发现核对的唯一 `$技能名` 填入草稿，可使用 `-Candidate -Integrated -NameDraftCandidate` 复测这条路线。普通候选验收在包上下文内启动签名应用，使用全新的应用资料和 Codex 数据目录。自动挂载验收使用单独保留的隔离资料。CDP 走两个继承的匿名管道。窗口目标和页面顶层地址都通过验证后，渲染脚本在独立执行上下文运行。关闭管道会结束本次测试启动。脚本遇到多个可见输入框或自有标记冲突时撤下工具栏。

## 配置、调用与回滚

- 已活动的本地对话由当前构建侧栏的活动会话标识提供。后端使用当前账号的会话列表和 `thread/read` 核对目录。上下文变更后作废旧操作。没有可核对的已保存对话时，仍可查看技能目录。
- 项目配置保存在本地偏好文件。会话覆盖继承项目设置，随后可以独立修改模式、选中项和策略。会话覆盖跟随本地会话 ID 持久化。
- 工具栏的启用状态选择保存为偏好。界面另标独立 App Server 实际核对的技能发现状态。现有桌面会话的原生运行器仍未接入单技能自动、手动和禁用写入。
- 支持 `pickerDraft` 的构建通过 Codex 的 `$` 菜单填入原生 Skill 标签。按 Skill 名称选择，同名项使用原生菜单中的第一个匹配项。展开区仅展示来源路径。用户使用原生发送按钮提交。
- 「停用工具栏」移除自有节点和监听器。日常实例在停用后由原启动器保留私有管道，直到用户在客户端正常退出。关闭启动程序可能同时结束它创建的客户端。恢复原启动方式时从开始菜单打开 Codex。

## Woodfish 对照

- Windows 启动器在 Store 包上下文里带调试参数运行客户端。本原型沿用了包上下文这一步，传输采用 Windows 匿名管道。直接从外部启动测试期间可以获得浏览器版本，但枚举真实窗口超时。包上下文内实际取得 `app://-/index.html` 并创建执行上下文。[Woodfish Windows 启动器](https://github.com/woodfishhhh/Woodfish-Theme/blob/1b0502009b8947d11c31770cce25be1762e5d3c1/apps/cli/src/platform/windows.ts#L132-L160) · [Electron 调试处理器](https://github.com/electron/electron/blob/main/shell/browser/electron_browser_main_parts.cc) · [Chromium Windows 管道](https://chromium.googlesource.com/chromium/src/+/main/chrome/test/chromedriver/pipe_builder.cc)
- Woodfish 筛选唯一的主页面地址，接上渲染会话，用当前页求值和新文档脚本处理加载。本原型用同一个公开观察到的主页面地址检查顶层页面，由 DOM 观察器重新定位输入框，并在停用时清理自己的节点和事件。[窗口筛选](https://github.com/woodfishhhh/Woodfish-Theme/blob/1b0502009b8947d11c31770cce25be1762e5d3c1/apps/cli/src/cdp/targets.ts#L47-L50) · [渲染时序](https://github.com/woodfishhhh/Woodfish-Theme/blob/1b0502009b8947d11c31770cce25be1762e5d3c1/apps/cli/src/inject/watcher.ts#L274-L320)
- 两种对话布局均用 `data-codex-composer-root`。本机安装包的前端资源仍有这一标记及 `data-composer-body`。挂载使用可见、唯一的根节点，在普通文档流中插入兄弟节点，避免覆盖输入框和原生按钮。[Woodfish 输入框定位](https://github.com/woodfishhhh/Woodfish-Theme/blob/1b0502009b8947d11c31770cce25be1762e5d3c1/apps/chatgpt-app/src/selectors.ts#L93-L139)

## 本机验证

2026 年 11 月 30 日，手动登录隔离的真实 Codex 实例后，检测到一个可见输入框，六个按钮的边界位于输入框上方。学习分类展开显示四条索引项，收起后列表隐藏。重复加载时只有一个工具栏节点。测试结束后自有节点卸载通过。

同日复测了六个分类的展开与收起。按索引去重后的条目数分别为学习 4、开发 39、研究 7、办公 20、设计 11、管理 31。所有按钮中心均能命中工具栏，重复加载和卸载再次通过。

截图仍未验收。实际位图没有同时匹配两枚工具栏绘制标记，加载器据此拒绝保存裁切后的图像。临时标记和裁切在 125% 缩放的独立 Chromium 画面已通过验证。

## 共享后端接入复核

- 在当前账号两条真实项目会话上，经 App Server 核对目录后，使用临时偏好文件验证 A→B→A、不同项目独立设置、会话覆盖和重新启动后端后恢复。原用户偏好文件保持不变。
- 独立 App Server 在测试项目中核对了精确的单 Skill 发现允许列表。已使用受控测试模型的现有回归确认显式技能运行和实际 OTLP 事件。联动 Chromium 夹具另核对了两种主题颜色方案、原生标记的粘贴数据、保留已有草稿、旧请求失效和卸载。真实桌面视觉效果与模型调用仍要分别验证。
- 隔离的真实 Codex 已重新打开两次。新集成的测试等待最终返回登录页，原生联动、手动发送、原生会话内强制隔离、日常资料启动与重启尚未完成验收。
