# Codex Skill Bar

在 Windows 版 Codex 输入框上方搜索和选用 Skill，按项目保存收藏与选择，查看每轮实际记录到的调用。这是一款非官方扩展，Skill 的安装和更新仍交给 Codex 或第三方管理器。

**[下载最新稳定版 · Windows x64](https://github.com/antipathy0/Codex-Skill-Control-Observability-Extension/releases/latest)**　·　[更新记录](CHANGELOG.md)　·　[校验安装包](#校验安装包)

在发布页的 **Assets** 中下载以 `-windows-x64-setup.exe` 结尾的安装包。安装包已包含 Python 和 PyYAML。**目前安装包未签名**，Windows 可能显示未知发布者提示。升级时请手动下载并覆盖安装。

<img width="810" height="580" alt="Codex Skill Bar 的分类、项目选择和调用记录示例" src="https://github.com/user-attachments/assets/a140ef81-996a-4b7f-a55a-3fd4e1942d0c" />

## 首次使用

1. 确认电脑上已安装并能正常打开 Microsoft Store 版 Codex。运行下载的安装包，按向导为当前用户安装。桌面快捷方式可选。
2. 保存工作，从托盘完全退出 Codex，再从开始菜单打开 **Codex Skill Bar**。已有窗口只会被带到前台，无法补挂工具栏。安装不会替换原来的 Codex 快捷方式，也不会自动开启登录监听。
3. 如果只能浏览和搜索，打开 **更多 → 兼容性诊断**。首次诊断可能需要在隔离窗口登录。基础诊断不发送消息。勾选「同时验证调用观测」后，本次诊断会在隔离聊天中发送一条固定测试消息。
4. 如果诊断提示重启，请先等当前任务结束，再选择「立即重启 Codex」。看不到工具栏时，可从开始菜单的 **Codex Skill Bar → 兼容性诊断** 运行基础检查。

## 工具栏能做什么

| 操作 | 用法 |
| --- | --- |
| 查找 Skill | 搜索可叠加六分类、收藏和调用方式筛选。切到「未启用」查看原因。没有本地索引时，工具栏按名称和描述中的中英文关键词分类，未分类的条目仍可在「全部」或搜索中找到。 |
| 填入草稿 | 选中一个或多个 Skill 后填入原生输入框，检查草稿后自行发送。无法区分同名入口时，可用 Codex 的 `$` 菜单选择。 |
| 查看调用 | 展开「最近一轮」查看记录。进入「更多 → 使用统计」查看当前项目或全部项目近 30 天及累计用量。 |

同一聊天、轮次和 Skill 只计一次。出现 `explicit` 事件记为手动，只有 `implicit` 事件记为自动。没有观测到事件时无法判断是否调用，模型自报不计入统计。

## 启动与更新

从 v0.2.0 起，可在工具栏的 **更多 → 启动与更新** 或开始菜单的 **Codex Skill Bar → 启动与更新** 打开设置。登录监听和自动更新默认关闭，只对当前 Windows 用户生效。

- **登录后监听**。首次安装时也可以勾选。登录 Windows 后，监听器等待你从原入口打开 Codex。符合条件时，它会在窗口显示前停止刚启动的进程，再通过工具栏启动器重开。监听器不会在登录时主动打开 Codex。关闭开关并保存即可停用安装版监听。若以前配置过源码版计划任务，请单独管理该任务。
- **检查更新**。手动检查只显示结果。点击“查看发布页”可自行下载。检查对象是 Codex Skill Bar，Codex 客户端仍由原渠道更新。v0.2.0 的安装版可能无法识别自身的发布标签，检查失败时请直接查看[最新发布页](https://github.com/antipathy0/Codex-Skill-Control-Observability-Extension/releases/latest)。
- **自动更新**。启用后，在工具栏正常运行、Codex 退出且没有其他实例占用时检查 GitHub 最新稳定版。成功检查后 24 小时内不重复自动检查。近一次结果显示在设置窗口。更新前会核对发布地址、文件大小、SHA-256、产品名、版本和 Windows 签名。只允许同一签名证书的更高版本自动安装。未签名、证书更换或无法核验时请手动更新。更新后如进入基础模式，请重新做兼容性诊断。

检查时会请求 GitHub 的公开 Release 接口或发布页，下载时会访问 GitHub 的文件分发服务。请求包含当前扩展版本和通常的网络信息，不上传聊天、项目路径或调用日志。关闭自动更新后，只有手动检查或打开发布页才会触发相应请求。

## 隐私与卸载

启动器通过本机匿名管道连接它启动的 Codex。启用调用观测后，工具栏会临时在 `%USERPROFILE%\.codex\config.toml` 配置本机回环地址，正常退出时清理。已有其他遥测配置时会跳过采集。若要关闭本次采集，请从开始菜单选择「启动且不采集调用记录」。

调用记录保存在本机，包含 Skill 名称、调用方式、时间、聊天及轮次标识，以及可用的项目和插件标识。普通聊天及完整诊断中的测试消息由 Codex 处理。请勿公开上传个人数据目录或隔离登录资料。

| 安装版文件 | 默认位置 |
| --- | --- |
| 程序 | `%LOCALAPPDATA%\Programs\CodexSkillBar` |
| 偏好、调用记录和诊断结果 | `%USERPROFILE%\.personal-skills\SkillBar` |
| 隔离诊断资料 | `%USERPROFILE%\.personal-skills\NativeMount` |
| 启动日志 | `%LOCALAPPDATA%\CodexSkillBar\launcher.log` |

升级或卸载前请正常退出客户端。如果启用了登录监听，请先在「启动与更新」中关闭并保存。重新运行安装包可覆盖安装。通过 Windows 设置中的「已安装的应用」卸载时会保留用户数据。

## 校验安装包

从同一发布页下载同名的 `.exe.sha256` 文件。将两个文件放在同一个目录，在该目录打开 PowerShell，运行以下命令。示例使用 v0.2.0，其他版本请替换文件名。摘要只能核对文件内容，无法证明发布者身份。

```powershell
$file = 'CodexSkillBar-0.2.0-windows-x64-setup.exe'
$hash = (Get-FileHash -LiteralPath $file -Algorithm SHA256 -ErrorAction Stop).Hash
$expected = (Get-Content -LiteralPath "$file.sha256" -Raw -ErrorAction Stop).Trim()
if ($expected -ne "$hash  $file") { throw '校验失败，请勿安装' }
'SHA-256 校验通过'
```

## 从源码构建

构建 Windows 安装包或了解如何通过 GitHub Actions 发布新版本，请参考[构建与发布说明](packaging/README.md)。

直接运行源码版需要 Windows PowerShell、Python 3.11+（含 `pythonw.exe`）和 .NET Framework 自带的 C# 编译器。在源码根目录执行以下命令。

```powershell
python -m pip install PyYAML
& .\control-panel\native-prototype\Build-Launcher.ps1
& .\dist\CodexSkillBar.exe
```

请保留完整源码目录。源码版数据位于 `control-panel/data/`，安装版不会自动导入。

[启动与诊断](control-panel/native-prototype/README.md) · [兼容性记录](COMPATIBILITY.md) · [变更日志](CHANGELOG.md) · [MIT 许可证](LICENSE)
