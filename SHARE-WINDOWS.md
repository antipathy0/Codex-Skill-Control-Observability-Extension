# 在 Windows 安装 Personal Skills

将源码检出到会长期保留的本地目录。工具栏使用当前 ChatGPT 登录和本机已安装的 Skills。

## 复用现有的 ChatGPT 快捷方式

先安装 Microsoft Store 版 ChatGPT／Codex，以及 Python 3.11 或更新版本。在普通权限的 Windows PowerShell 中进入仓库根目录，安装 Python 依赖。

```powershell
python -m pip install PyYAML
```

下面的命令以开始菜单里的可编辑 ChatGPT 快捷方式为例。如果你用的是桌面上的现有 `.lnk`，把 `$entry` 改成那个文件的绝对路径。

```powershell
$entry = Join-Path $env:APPDATA 'Microsoft\Windows\Start Menu\Programs\ChatGPT.lnk'
& .\control-panel\native-prototype\Attach-ChatGPTShortcut.ps1 -Shortcut $entry -Check
& .\control-panel\native-prototype\Attach-ChatGPTShortcut.ps1 -Shortcut $entry
```

脚本会生成 `dist/PersonalSkillsLauncher.exe`，并将同名快捷方式指向它。EXE 用 Windows 自带的 .NET Framework 编译器构建，运行时仍使用同一个目录里的 PowerShell 和 Python 加载器。请保留项目目录结构。原始文件以 `.personal-skills-original` 为后缀备份。从旧 Python 入口升级时，升级前的文件另存为 `.personal-skills-previous`。

如果需要指定本地代理，接入时可加 `-ProxyPort 7897`。恢复时优先使用原始备份，只有升级前备份时恢复到旧 Python 入口。

```powershell
& .\control-panel\native-prototype\Attach-ChatGPTShortcut.ps1 -Shortcut $entry -Restore
```

从商店注册的应用图标启动时，Windows 按应用标识直接启动已安装包。若你的电脑只有这类固定图标，当前原生挂载需要先使用一个可编辑的 ChatGPT 启动入口。Windows 的两种入口可以核对。 [应用标识](https://learn.microsoft.com/en-us/windows/configuration/store/find-aumid) · [开始菜单的应用标识和快捷方式](https://learn.microsoft.com/windows/configuration/start/layout)

## 更新后的自动挂载

用下面的命令准备隔离验收资料。在打开的测试窗口看到登录页时，按普通流程登录并打开聊天输入框即可。

```powershell
& .\control-panel\native-prototype\Launch.ps1 -PrepareAutoMount -Wait 180
& .\control-panel\native-prototype\Launch.ps1 -MountStatus
```

更新后，启动入口先打开普通 ChatGPT，再用隔离资料逐项检查原生挂载、会话识别和 Skill 草稿。通过的能力在下次启动时启用。

调用事件需要发送一条固定测试消息。要启用这一项，可在自己的机器上运行 `& .\control-panel\native-prototype\Launch.ps1 -PrepareAutoMount -AllowTestMessage -Wait 180`。授权只保存在本机隔离资料里。
