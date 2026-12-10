# Personal Skills Injector 测试宿主

## 第二阶段浏览器原型

第二阶段原型使用 Python 标准库和本地 HTML。Loader 支持的唯一宿主是 `personal-skills-fixture`，构建 `fixture-1`，协议 1。目录中没有 Codex 启动、注入或配置写入入口。

从当前目录运行 `python -X utf8 -B loader.py demo`。第一次会建立启用状态的本地测试页面，之后打开已有安装。页面内的「停用」「挂载」「重载工具栏」只操作当前页。宿主中的输入框和回显选项用于测试布局，相应文字不会发送给 Codex。

| 命令 | 行为 |
| --- | --- |
| `check --host personal-skills-fixture --build fixture-1 --protocol 1` | 校验兼容规则、清单和构建产物。 |
| `status` | 读取安装状态。路径缺失时只报告 `absent`。 |
| `install` | 首次生成停用版测试页面，重复执行保留已有状态。 |
| `enable` / `disable` | 更新本地页面。刷新或重开后在浏览器生效。 |
| `open` | 打开已安装的测试页面。 |
| `uninstall` | 移除与当前受信产物逐字节匹配的页面，保留目录和其他文件。页面已打开时可先在页面中停用，再关闭该标签页。 |

通过全局选项 `--state-dir <目录>` 可以选择另一个测试安装位置。默认位置是项目内的 `local-install`。现有安装文件有外部改动时，Loader 拒绝覆盖或删除。安装目录使用本机支持硬链接的卷，初次发布用硬链接确保不会覆盖已存在的目标。

构建产物由 `bundle/manifest.json` 的 SHA-256 校验，清单的哈希固定在 Loader 源码里。HTML 为自包含页面，脚本由内容安全策略按哈希限制。原型未使用代码签名。维护产物时要同时更新清单及已审查的 Loader 哈希；当前原型只有一个支持的构建，没有跨构建升级功能。
