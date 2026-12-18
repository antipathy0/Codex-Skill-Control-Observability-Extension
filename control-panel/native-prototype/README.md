# 启动与诊断

安装版的日用入口和诊断入口都在开始菜单的 Codex Skill Bar 文件夹。下列启动命令可从安装根目录或源码根目录运行。首次构建请参阅[项目首页](../../README.md)。

## 工具栏未出现

1. 如果 Codex 已经打开，启动器只会将已有窗口带到前台。保存工作、从托盘完全退出，再打开 `dist\CodexSkillBar.exe`。
2. 运行 `& .\control-panel\native-prototype\Launch.ps1 -MountStatus` 查看各项能力。启动日志位于 `%LOCALAPPDATA%\CodexSkillBar\launcher.log`。无法确认安装包或启动条件时，启动器会尝试打开普通 Codex。
3. 仍看不到工具栏时，运行 `& .\dist\CodexSkillBar.exe -CheckCompatibility` 进行基础诊断。若更新后布局改变，参阅[兼容性记录](../../COMPATIBILITY.md)。

## 隔离诊断

「更多 → 兼容性诊断」使用单独的客户端资料，首次登录后可重新诊断。基础诊断检查挂载、搜索、聊天与项目切换、草稿插入。选择「同时验证调用观测」将发送一条固定测试消息，核对 Skill 正文中的随机验收码及同轮显式事件。该选项仅对本次生效。

诊断结果改变可用功能时，先保存工作并等待运行中的任务结束，再选「立即重启 Codex」并确认。启动器等待客户端正常退出后重开一次。退出超时或无法识别菜单时，请手动退出并重开。

隔离资料保存在 `%USERPROFILE%\.personal-skills\NativeMount`。安装版验收记录位于 %USERPROFILE%\.personal-skills\SkillBar\native-mount，源码版位于 `control-panel/data/native-mount/`，绑定安装包标识与代码摘要。旧版命令写入的持续授权可通过移除隔离资料中的 `allow-compatibility-test-message` 撤销。

## 可选启动方式

安装版可从开始菜单的「Codex Skill Bar → 启动与更新」开关登录监听并保存。以下命令在源码根目录执行。

- `& .\dist\CodexSkillBar.exe -Watch` 启动当前会话的监听器。加 `-ObserveOnly` 仅观察。使用 `& .\dist\CodexSkillBar.exe -StopWatching` 停止。监听器只尝试接手刚启动且尚未显示主窗口的受支持进程。
- `& .\control-panel\native-prototype\Attach-ChatGPTShortcut.ps1 -Shortcut "已有快捷方式的完整路径.lnk" -Check` 检查兼容性（仅源码版）。去掉 `-Check` 会备份并接入该快捷方式，改用 `-Restore` 可恢复。移动或删除源码前请先恢复快捷方式。

## 调用记录

采集器记录 Skill、调用方式、聊天和轮次标识、时间以及可用的插件和项目标识。若已有遥测配置或采集器不可用，请查看「最近一轮」的提示。采集缺失期间的调用不会自动补齐。

「近一个月」包含今天及之前 29 个本地自然日。「总计」包含缺少日期的记录。无法确定项目的记录只计入全部项目。源码版可运行 `python -B control-panel/backfill_usage.py` 可预览旧记录的时间补录。追加 `--apply` 会先备份，再用匹配的本机轮次开始时间近似补齐缺失值。压缩日志需要 Python 3.14 的 `compression.zstd`。

## 开发与测试

- `control-panel/` 负责目录发现、偏好、App Server 通信和统计。日用模式直接读取本机 Skill，可选的 `skills-index.json` 补充分类。独立的静态布局测试需要该本地索引。
- `control-panel/native-prototype/` 负责 Windows 启动、兼容检查与界面挂载。通过验收的日用实例支持热更新 `toolbar.js` 中由 `// ui:start` 与 `// ui:end` 标出的区块。修改其他逻辑后需要重启，关键代码变化可能需要重新诊断。

以下回归仅供源码版使用，使用临时数据。JavaScript 语法检查需要 Node.js。

```powershell
node --check control-panel/native-prototype/toolbar.js
python -B -m unittest discover -s control-panel -p test_native_panel.py
python -B -m unittest discover -s control-panel/native-prototype -p test_loader.py
& .\control-panel\native-prototype\test_startup_recovery.ps1
```

另可用 `& .\control-panel\native-prototype\Launch.ps1 -SimulateUpdate -Wait 120` 在隔离窗口模拟没有验收记录的构建。此操作使用临时记录，不发送消息。

Windows 包上下文启动和输入框定位参考了 Woodfish 的[启动器](https://github.com/woodfishhhh/Woodfish-Theme/blob/1b0502009b8947d11c31770cce25be1762e5d3c1/apps/cli/src/platform/windows.ts)及[选择器](https://github.com/woodfishhhh/Woodfish-Theme/blob/1b0502009b8947d11c31770cce25be1762e5d3c1/apps/chatgpt-app/src/selectors.ts)。
