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

## 签名顺序

1. 从准备发布的同一个提交构建，保存提交编号和未签名的 `dist\CodexSkillBar.exe`。
2. 在已授权的签名流程中签署启动器。使用签回的启动器重做安装包，避免再次编译覆盖内层签名。构建脚本校验产品名、版本与 Authenticode 有效性。发布前另行确认签名主体和构建来源。
3. 签署最终的安装包。签名会改变文件摘要。以签名后的文件为准，重新验证安装卸载并生成 SHA-256。不要将签名凭据放入仓库。

```powershell
python -B packaging/build.py --signed-launcher .\signed\CodexSkillBar.exe --iscc "C:\Program Files\Inno Setup 7\ISCC.exe"
# 安装包签回并放入 dist 后
$file = Get-Item .\dist\CodexSkillBar-0.1.0-windows-x64-setup.exe
Get-AuthenticodeSignature -LiteralPath $file.FullName
$hash = (Get-FileHash -LiteralPath $file.FullName -Algorithm SHA256).Hash.ToLowerInvariant()
"$hash  $($file.Name)" | Set-Content -Encoding ascii -LiteralPath ($file.FullName + '.sha256')
& .\packaging\Test-Installer.ps1
```

升级时保持 `SkillBar.iss` 的 AppId 不变，并同步启动器、构建脚本和安装测试的版本号。Windows 设置卸载仅移除程序及安装程序创建的入口，保留用户数据与诊断资料。
