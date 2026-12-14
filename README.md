# Codex Skill Bar · Windows x64

`Codex-Skill-Control-Observability-Extension` 提供非官方的 Codex 内嵌工具栏。在输入框上方查找和调用 Skill，按项目保存偏好，查看每轮记录到的调用。安装、更新和删除 Skill 仍由 Codex 或第三方管理器负责。

![工具栏示例，展示分类、项目选择与本轮调用](docs/toolbar.png)

*示例使用实际工具栏组件和虚构的项目、Skill 与调用数据。*

## 安装 v0.1.0

1. 确认 Microsoft Store 版 Codex 已经可以正常使用。安装包面向 Windows x64，已内置私有 Python 和 PyYAML，无需配置开发环境。
2. 从[发布页](https://github.com/antipathy0/Codex-Skill-Control-Observability-Extension/releases)选择 `CodexSkillBar-0.1.0-windows-x64-setup.exe`。若没有该附件，请按下方源码方式构建。安装到当前用户，桌面快捷方式可选。
3. 保存工作并从托盘完全退出 Codex。在开始菜单打开 **Codex Skill Bar**。启动器只会激活已运行的窗口，无法给已有进程补挂工具栏。安装不会替换原来的 Codex 快捷方式，也不会注册登录任务。
4. 若只能浏览，打开「更多 → 兼容性诊断」。首次使用可能需要在隔离窗口登录。基础诊断不发消息，勾选「同时验证调用观测」才会发送一条固定测试消息。按提示重启 Codex 应用结果。

## 日常使用

- **查找**　默认显示已启用的 Skill，切换到「未启用」查看原因。搜索可以叠加六分类、收藏和调用方式筛选。本地索引优先，其余条目按名称和描述中的中英文关键词归类。无法判断的条目仍可从「全部」或搜索找到。
- **调用**　将选中的 Skill 填入输入框，确认草稿后自行发送。同名入口无法唯一匹配时，请用原生 `$` 菜单。
- **观测**　展开「最近一轮」查看记录，或到「更多 → 使用统计」查看排名。同一聊天、轮次和 Skill 只计一次。有 `explicit` 记为手动，仅有 `implicit` 记为自动。未观测到事件时无法确定是否调用，模型自报不计入统计。

## 本机数据和卸载

启动器通过本机匿名管道连接它启动的 Codex。支持观测时默认临时设置本机回环遥测出口，正常退出时清理。存在其他遥测设置时跳过采集。若希望关闭本次采集，可从开始菜单选择「启动且不采集调用记录」。

| 内容 | 安装版位置 |
| --- | --- |
| 程序默认目录 | `%LOCALAPPDATA%\Programs\CodexSkillBar` |
| 偏好、调用记录与诊断结果 | `%USERPROFILE%\.personal-skills\SkillBar` |
| 隔离诊断资料，可能包含登录状态 | `%USERPROFILE%\.personal-skills\NativeMount` |
| 启动日志 | `%LOCALAPPDATA%\CodexSkillBar\launcher.log` |

升级和卸载前请正常退出 Codex Skill Bar 启动的客户端。如手动开启了监听器，请先停止监听。重新运行安装程序可覆盖安装，卸载请使用 Windows 设置中的「已安装的应用」。卸载保留上述用户资料。隔离诊断目录可能与源码版共用，请勿上传。

## 从源码启动

需要 Python 3.11+（包括 `pythonw.exe`）、Windows PowerShell 和 .NET Framework 自带的 C# 编译器。在仓库根目录运行以下命令。

```powershell
python -m pip install PyYAML
& .\control-panel\native-prototype\Build-Launcher.ps1
& .\dist\CodexSkillBar.exe
```

请保留完整源码目录。源码版继续使用 `control-panel/data/`，安装版不自动导入源码版数据。

[启动与诊断](control-panel/native-prototype/README.md) · [构建安装包](packaging/README.md) · [兼容性记录](COMPATIBILITY.md) · [变更日志](CHANGELOG.md) · [MIT](LICENSE)
