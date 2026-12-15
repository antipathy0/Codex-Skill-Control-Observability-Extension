# Codex-Skill-Control-Observability-Extension

在 Windows 版 Codex 的输入框上方搜索、选择和调用 Skill，并查看每轮实际记录到的调用。安装和更新 Skill 仍由 Codex 或第三方管理器负责。项目沿用 `PersonalSkillsLauncher.exe` 作为启动器文件名。

<img width="810" height="580" alt="image" src="https://github.com/user-attachments/assets/a140ef81-996a-4b7f-a55a-3fd4e1942d0c" />

## 从源码启动

需要 Microsoft Store 版 Codex、Windows PowerShell、Python 3.11 或更高版本（含 `python.exe` 和 `pythonw.exe`），以及 .NET Framework 自带的 C# 编译器。请在仓库根目录运行以下命令。

```powershell
python -m pip install PyYAML
& .\control-panel\native-prototype\Build-Launcher.ps1
```

1. 保存工作，从托盘完全退出正在运行的 Codex。
2. 打开 `dist\PersonalSkillsLauncher.exe`。请保留整个源码目录，启动器需要其中的脚本。
3. 若工具栏只支持浏览，打开「更多 → 兼容性诊断」。首次使用可能需要在隔离窗口登录。基础诊断不发消息，勾选「同时验证调用观测」才会发送一条固定测试消息。按提示重启 Codex 应用结果。

## 日常使用

- **查找**　默认显示已启用的 Skill。切换到「未启用」查看原因。搜索可叠加分类、收藏和手动调用筛选，筛选不会更改 Codex 设置。
- **调用**　选择 Skill 后填入原生输入框，确认草稿后自行发送。工具栏按项目保存选择和收藏。同名入口无法唯一匹配时，请使用原生 `$` 菜单。
- **观测**　展开「最近一轮」查看记录，或在「更多 → 使用统计」查看当前项目或全部项目的排名。同一聊天、轮次和 Skill 只计一次。有 `explicit` 记为手动，只有 `implicit` 记为自动。未观测到事件时无法确定是否调用，模型自报不计入统计。

## 本地数据与兼容性

这是非官方扩展。启动器通过本机匿名管道连接它启动的客户端，依赖 Codex 界面结构。更新后可能需要重新诊断。若没有出现工具栏，请参阅[启动与诊断](control-panel/native-prototype/README.md)。

支持调用观测的构建默认通过本机回环地址接收事件。项目偏好、调用记录和诊断结果保存在 `control-panel/data/`，不随 Git 提交。需要关闭本次采集时，完全退出 Codex 后运行以下命令。

```powershell
& .\control-panel\native-prototype\Launch.ps1 -Daily -NoSkillAudit
```

[兼容性记录](COMPATIBILITY.md) · [开发与测试](control-panel/native-prototype/README.md#开发与测试) · [变更日志](CHANGELOG.md)
