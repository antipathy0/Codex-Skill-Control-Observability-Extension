# Windows x64 安装包

本目录面向维护者。安装版的运行文件由 [build.py](build.py) 明确列举。构建不会复制个人 Skill、私有索引、运行日志或验收记录。打包前请检查分支与工作树。

## 构建

使用 Windows x64、Python 3.11+、Windows PowerShell 5.1、.NET Framework C# 编译器和 [Inno Setup 7](https://jrsoftware.org/inno-setup/downloads)。本版使用 7.1.1 x64。请在仓库根目录运行命令。

```powershell
python -B packaging/build.py --iscc "C:\Program Files\Inno Setup 7\ISCC.exe"
```

未指定 `--iscc` 时使用 `build\iscc\ISCC.exe`。首次构建会下载 [Python 3.14.7 嵌入版](https://www.python.org/ftp/python/3.14.7/) 和 [PyYAML 6.0.3](https://pypi.org/project/PyYAML/6.0.3/)，缓存于 `build/`。每次打包前校验 SHA-256。升级依赖时同步更新摘要和隔离路径文件。各自的许可证位于安装目录的 `runtime/LICENSE.txt` 和 `runtime/pyyaml-6.0.3.dist-info/licenses/LICENSE`。

构建结果位于 `dist/`。对外提供安装包和对应的 SHA-256。单独的 `CodexSkillBar.exe` 依赖相邻的运行时与脚本，不能单独分发。

## 验证

先运行[本地回归](../control-panel/native-prototype/README.md#开发与测试)。在未安装本产品的 Windows 测试账号中运行以下脚本。请确保已安装 Store 版 Codex。脚本临时创建真实的用户级安装和开始菜单入口，检查私有运行时、重装保留的偏好与记录、挂载资格，最后运行卸载器。

```powershell
& .\packaging\Test-Installer.ps1
```

可选的 `-SimulateUpdate` 会打开隔离客户端，要求隔离资料已经登录。该项验证基础挂载、退出重开、聊天切换和草稿，不发送测试消息。调用观测必须由测试者另行在兼容性诊断中明确勾选。

## 自动发布 GitHub Release

[Windows Build](../.github/workflows/build.yml) 在面向 `main` 的 PR、推送到 `main`、手动运行及推送 `v*` 标签时执行。每次构建都会运行回归测试、打包、用 `-WithoutCodex` 验证安装、重装和卸载，校验 SHA-256 并预览发布说明。真实 Codex 挂载需在本机验证。

只有在原仓库推送匹配版本的标签才会正式发布。普通合并和手动运行仅提供 Actions 构建产物。建议限制 `v*` 标签的创建和修改权限。

1. 将根目录 `VERSION` 改为更高的三段版本号，如 `0.2.1`。保持 `SkillBar.iss` 的 AppId 不变。在 [CHANGELOG.md](../CHANGELOG.md) 中把本次变更放在单独一行的 `## 0.2.1` 标题下。合并到 `main`，确认构建通过。
2. 在仓库根目录执行以下 PowerShell 命令，核对远端主分支的版本和提交。最后一行会触发公开发布。

```powershell
git fetch origin main
if ($LASTEXITCODE) { throw '无法获取 main' }
$version = (git show origin/main:VERSION).Trim()
git log -1 --oneline origin/main
git push origin "refs/remotes/origin/main:refs/tags/v$version"
```

工作流要求标签与 `VERSION` 一致，提交已进入 `main`。发布作业从同一次运行下载构建产物，重新校验安装包与摘要，核对标签指向，并检查历史版本。通过后自动创建最新稳定版，上传 `-setup.exe` 和 `.exe.sha256`，附上本版更新说明、签名状态、文件摘要和构建链接。已发布的 `CodexSkillBar-v0.2.0` 也计入版本比较。遇到同版、更新版本或同版草稿时请先核对发布页，流程不会覆盖已有文件。

本地构建后可预览发布说明并运行发布测试。以下命令不会上传文件。

```powershell
python -X utf8 -B packaging/release.py dist
python -B -m unittest discover -s packaging -p test_release.py
```

## 可选签名

当前无需配置 SignPath。默认发布未签名安装包，用户需手动升级。启动器和安装包通过同证书验证后才允许自动安装。

<details>
<summary>将来启用 SignPath</summary>

获批后按 [SignPath 接入说明](https://docs.signpath.io/trusted-build-systems/github) 和 [基金会要求](https://signpath.org/terms) 配置。

1. 连接 GitHub 仓库和 SignPath 项目，配置审批人和正式签名策略，补全项目主页及发布页的 Code signing policy。设置两份 ZIP 文件配置，分别只签署包根的 `CodexSkillBar.exe` 和 `CodexSkillBar-*-windows-x64-setup.exe`。
2. 保护 `v*` 标签，限制创建者。创建 GitHub 环境 `signing`，限制为正式标签并要求审批。仅在该环境中保存提交者密钥 `SIGNPATH_API_TOKEN`。设置环境变量 `SIGNPATH_ORGANIZATION_ID`、`SIGNPATH_PROJECT_SLUG`、`SIGNPATH_POLICY_SLUG`、`SIGNPATH_LAUNCHER_CONFIG` 和 `SIGNPATH_SETUP_CONFIG`，后两项对应上述配置的 slug。
3. 核对以上设置后，将仓库变量 `SIGNPATH_ENABLED` 设为 `true`。仅原仓库受保护标签的 push 可进入签名作业。先签署启动器，重新打包，再签署安装包。两次申请各等待最多一小时。工作流核对内外签名后重新计算摘要。
4. 启用后仅发布同次构建的 `-signed` 产物。签名未执行或失败会阻止发布。无签名的旧版本需要手动安装首个签名版。

</details>
