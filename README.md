# Codex Skill Bar

在 Windows 版 Codex 输入框上方搜索和选用 Skill，按项目保存收藏与选择，查看每轮实际记录到的调用。这是一款非官方扩展，Skill 的安装和更新仍交给 Codex 或第三方管理器。

**[下载 v0.1.0 安装包 · Windows x64 · 11.7 MiB](https://github.com/antipathy0/Codex-Skill-Control-Observability-Extension/releases/download/%27CodexSkillBar%27v0.1.0/CodexSkillBar-0.1.0-windows-x64-setup.exe)**　·　[发布页](https://github.com/antipathy0/Codex-Skill-Control-Observability-Extension/releases/tag/%27CodexSkillBar%27v0.1.0)　·　[SHA-256 校验文件](https://github.com/antipathy0/Codex-Skill-Control-Observability-Extension/releases/download/%27CodexSkillBar%27v0.1.0/CodexSkillBar-0.1.0-windows-x64-setup.exe.sha256)

安装包已包含 Python 和 PyYAML。**v0.1.0 尚未签名**，Windows 可能显示未知发布者提示。请下载文件名以 `-setup.exe` 结尾的安装包。单独的 `CodexSkillBar.exe` 依赖配套脚本和运行环境，无法独立运行。

<img width="810" height="580" alt="Codex Skill Bar 的分类、项目选择和调用记录示例" src="https://github.com/user-attachments/assets/a140ef81-996a-4b7f-a55a-3fd4e1942d0c" />

## 首次使用

1. 确认电脑上已安装并能正常打开 Microsoft Store 版 Codex。运行 `CodexSkillBar-0.1.0-windows-x64-setup.exe`，按向导为当前用户安装。桌面快捷方式可选。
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

## 启动与更新（v0.2.0 开发版）

安装后可从工具栏的 **更多 → 启动与更新** 或开始菜单的 **Codex Skill Bar → 启动与更新** 打开设置。以下选项默认关闭，只对当前 Windows 用户生效。上方的 v0.1.0 下载暂不包含这些功能。

- **登录后监听**。首次安装时也可以勾选。登录 Windows 后，监听器等待你从原入口打开 Codex。符合条件时，它会在窗口显示前停止刚启动的进程，再通过工具栏启动器重开。监听器不会在登录时主动打开 Codex。关闭开关并保存即可停用安装版监听。若以前配置过源码版计划任务，请单独管理该任务。
- **检查更新**。手动检查只显示结果。点击“查看发布页”可自行下载。检查对象是 Codex Skill Bar，Codex 客户端仍由原渠道更新。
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

升级或卸载前请正常退出客户端。如果手动开启过监听器，请先[停止监听](control-panel/native-prototype/README.md#可选启动方式)。重新运行安装包可覆盖安装。通过 Windows 设置中的「已安装的应用」卸载时会保留用户数据。

## Code signing policy

v0.1.0 的安装包和启动器均未签名。可在下载目录运行以下命令，将输出与上方校验文件中的 SHA-256 比对。摘要用于检查文件内容是否一致，不能证明发布者身份。

```powershell
Get-FileHash -Algorithm SHA256 .\CodexSkillBar-0.1.0-windows-x64-setup.exe
```

## 从源码构建

**v0.1.0 安装版对应的源码为 [`63f3194`](https://github.com/antipathy0/Codex-Skill-Control-Observability-Extension/tree/63f3194e26d357d5965505a565ca1b2678e4f9a0)。** 这个版本的 Release 标签指向更早的提交，页面自动生成的 `Source code` 压缩包缺少安装程序构建脚本。需要构建安装版时，请使用[对应源码 ZIP](https://github.com/antipathy0/Codex-Skill-Control-Observability-Extension/archive/63f3194e26d357d5965505a565ca1b2678e4f9a0.zip) 和[安装包构建说明](packaging/README.md)。

直接运行源码版需要 Windows PowerShell、Python 3.11+（含 `pythonw.exe`）和 .NET Framework 自带的 C# 编译器。在源码根目录执行以下命令。

```powershell
python -m pip install PyYAML
& .\control-panel\native-prototype\Build-Launcher.ps1
& .\dist\CodexSkillBar.exe
```

请保留完整源码目录。源码版数据位于 `control-panel/data/`，安装版不会自动导入。

[启动与诊断](control-panel/native-prototype/README.md) · [兼容性记录](COMPATIBILITY.md) · [变更日志](CHANGELOG.md) · [MIT 许可证](LICENSE)
