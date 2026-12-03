# Personal Skills 原生界面加载器原型

工具栏直接挂在真实 Windows Codex 输入框根节点之前。布局回归入口保留六分类和既有静态索引。接入模式通过现有 Personal Skills 后端读取本机 Skill、还原项目偏好、叠加会话偏好，并准备原生输入框里的调用草稿。

## 入口

从此目录使用 PowerShell 运行：

- `& .\Launch.ps1 -Integrated -Wait 360 -Hold 420` 打开真实 Codex 的临时测试资料。登录后选择一个有本地对话记录的项目，用工具栏搜索和测试 Skill。临时偏好和 Skill 审计由本次测试实例持有。
- `& .\Launch.ps1 -Daily -Wait 120` 是日常资料启动入口，需先退出当前 Codex。此入口尚未在日常资料上验收。
- `& .\Launch.ps1 -Probe` 启动隔离测试实例，验证私有管道和真实主窗口。
- `& .\Launch.ps1 -Wait 120 -Hold 15 -Screenshot .\native-toolbar.png` 等待真实输入框，挂载后检查按钮数、位置、分类交互和重复加载。截图只截工具栏及输入框上缘，路径必须尚不存在。测试完成后移除自有节点并退出测试实例。

已知构建范围为 Windows Store 包 `26.1120.6357.0`。启动器在包上下文内启动签名应用，使用全新的应用资料和 Codex 数据目录。CDP 走两个继承的匿名管道。窗口目标和页面顶层地址都通过验证后，渲染脚本在独立执行上下文运行。关闭管道会结束本次测试启动。脚本遇到多个可见输入框或自有标记冲突时撤下工具栏。

## 配置、调用与回滚

- 已活动的本地对话由当前构建侧栏的活动会话标识提供。后端使用当前账号的会话列表和 `thread/read` 核对目录。上下文变更后作废旧操作。没有可核对的已保存对话时，仍可查看技能目录。
- 项目配置走现有偏好文件，可在原生工具栏和工作台之间同步。会话覆盖继承项目设置，随后可以独立修改模式、选中项和策略。会话覆盖跟随本地会话 ID 持久化。
- 工具栏的启用状态选择保存为偏好。界面另标独立 App Server 实际核对的技能发现状态。现有桌面会话的原生运行器仍未接入单技能自动、手动和禁用写入。
- 「填入输入框」将选中的技能路径交给该构建的原生 Skill 标记解析，检查对应标记后才提示成功。用户使用原生发送按钮提交。隔离意图随草稿体现。按技能路径进行强制发现隔离的现有 CLI 验证使用独立进程。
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
