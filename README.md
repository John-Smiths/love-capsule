# 恋爱时间胶囊

[简体中文](README.md) · [繁體中文](docs/README.zh-TW.md) · [English](docs/README.en.md) · [日本語](docs/README.ja.md) · [Español](docs/README.es.md) · [Français](docs/README.fr.md)

给伴侣使用的自托管私密日记。写下一封信，决定什么时候或用什么方式开封。伴侣可以在时间轴上读信、送爱心和留言。

- 创作者可以用 Markdown 写信、上传照片、编辑或撤回日记，并回复留言。编辑器支持加密草稿自动保存、密封封面、伴侣视角预览及单篇 ZIP 导出。
- 门禁密码和创作者密码分别设置。后端限制对锁定正文、照片和互动数据的访问。
- 阅读端和创作者工作区可独立选择主题。界面和安装向导支持十五种语言，包含阿拉伯语从右向左布局。
- Python、Flask、Waitress 和 SQLite 提供服务。前端使用原生 HTML、CSS 和 JavaScript。

| 门禁 | 手机时间轴 | 创作者编辑器 |
| --- | --- | --- |
| <img src="docs/assets/lock-screen.png" width="360" alt="时间胶囊门禁"> | <img src="docs/assets/mobile-timeline.png" width="150" alt="手机时间轴"> | <img src="docs/assets/author-editor.png" width="360" alt="创作者编辑器与伴侣视角预览"> |

## 快速开始

[下载最新版完整 ZIP](https://github.com/John-Smiths/love-capsule/releases/latest/download/love-capsule.zip) · [所有版本](https://github.com/John-Smiths/love-capsule/releases)

1. 安装 Python 3.11 或更新版本。克隆本仓库，或通过 GitHub 的 **Code → Download ZIP** 获取并解压源码。
2. Windows 双击 `start.cmd`。macOS / Linux 在项目目录执行 `sh start.sh`。
3. 第一次启动时选择语言、网络协议、访问范围和端口，再设置两组密码。默认端口为 `520`，新安装默认仅本机可访问。
4. 打开终端显示的地址。仅 IPv4 的默认地址为 <http://127.0.0.1:520>，IPv6 回环地址为 `http://[::1]:520`。允许其他设备访问后，伴侣可使用服务器的局域网地址与配置的端口。

后续启动会复用配置。按 Ctrl+C 停止服务。使用已有 `data/` 的旧版本升级时，会保留原来 IPv4 全接口、520 端口的监听默认值，直到主动保存新配置。

## 解锁方式

| 模式 | 伴侣何时可读 |
| --- | --- |
| 立即公开 | 发布后立即可读 |
| 仅密钥 | 输入正确的单篇密钥后 |
| 仅定时 | 到达预定时间后自动可读 |
| 密钥或时间 | 可用密钥提前打开，也可以等到预定时间 |
| 时间和密钥 | 到达预定时间以后，还须输入正确的单篇密钥 |

## 管理命令

下面用 Windows 命令演示。macOS / Linux 将命令开头的 `.\start.cmd` 换为 `sh start.sh`。在已安装依赖的 Python 环境中，也可使用 `python -m capsule`。

```powershell
.\start.cmd manage setup
.\start.cmd manage doctor
.\start.cmd manage password reset admin
.\start.cmd manage backup my-diary.capsule-backup
.\start.cmd --data restored-diary manage restore my-diary.capsule-backup
.\start.cmd manage upgrade
.\start.cmd serve --port 8250 --family dual --scope network
```

安装、监听配置、忘记密码后的重置、备份和迁移由 CLI 管理。网页用于创作、阅读与互动，也可在知道当前创作者密码的情况下修改密码。

## 文档与测试

- [安装、网络、备份和升级](docs/DEPLOYMENT.md)
- [语言、主题和翻译维护](docs/TRANSLATIONS.md)
- [创作、预览与单篇导出](docs/AUTHORING.md)
- [备份、恢复与版本升级](docs/MAINTENANCE.md)
- [版本变更记录](CHANGELOG.md)
- 安装依赖后运行 `python -B -m unittest -v`。测试使用临时数据库。

正文、照片和留言在 SQLite 中加密保存，服务进程持有解密密钥。归档内的备份包含密钥，应和实际数据一样保管。部署到公网时请按部署文档通过 HTTPS 反向代理访问。

## 许可证

本项目自 **v0.1.1** 起采用[恋爱时间胶囊非商业许可](LICENSE)。允许非商业自用、自托管、修改、集成到其他产品，以及免费转发原版或修改版。转发时保留版权和许可全文。未经版权所有者书面允许，禁止收费销售、付费托管、集成到收费产品，以及通过广告、订阅等方式获利。软件按现状提供，作者在适用法律允许的最大范围内免除担保和责任。

此前发布的 [v0.1.0](https://github.com/John-Smiths/love-capsule/releases/tag/v0.1.0) 仍适用该版本随附的 MIT 许可证。
