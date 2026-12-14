# 安装与部署

[返回项目首页](../README.md)

## 安装和网络

安装脚本首次运行时创建本地 Python 虚拟环境并安装依赖。向导会尝试识别系统语言，可在第一屏切换。全局访问密码与创作者密码各需 12 至 256 个字符。

| 网络模式 | 仅本机 | 允许其他设备访问 |
| --- | --- | --- |
| IPv4 | `127.0.0.1` | `0.0.0.0` |
| IPv6 | `::1` | `::` |
| 双栈 | 同时监听 `127.0.0.1` 和 `::1` | 同时监听 `0.0.0.0` 和 `::` |

默认端口是 `520`。可设置为 `1–65535` 中可用的端口。部分系统要求服务账户拥有低端口绑定权限。向导会检查端口占用、绑定权限与所选协议。IPv6 URL 里的地址需要方括号，如 `http://[::1]:520`。双栈需要操作系统提供两种协议。启动时两个地址都成功绑定后才提供 HTTP 服务。允许其他设备访问时，根据实际需要配置防火墙的入站规则。后端使用的预绑定 Socket 接口见 [Waitress 参数文档](https://docs.pylonsproject.org/projects/waitress/en/latest/arguments.html#sockets)。

服务默认提供 HTTP。公网部署请通过 HTTPS 反向代理连接，并限制后端端口仅能被代理访问。代理与应用位于同一台机器时，可用仅本机模式。通过 HTTPS 访问时，将应用进程的 `CAPSULE_SECURE_COOKIE` 设为 `1`。请参考 [Flask 的安全说明](https://flask.palletsprojects.com/en/stable/web-security/)。

## CLI

安装依赖后，从项目目录运行以下命令。Windows 启动脚本和 macOS / Linux 启动脚本也可接受相同参数。

| 命令 | 行为 |
| --- | --- |
| `python -m capsule launch` | 首次运行向导，随后启动。已有实例直接启动 |
| `python -m capsule manage setup` | 保存网络模式、访问范围、端口和安装器语言。配置变更在下次启动生效 |
| `python -m capsule manage doctor` | 检查 SQLite、密钥和当前配置下能否绑定地址。建议停服后运行 |
| `python -m capsule manage password reset gate` | 本机重置全局密码并结束现有会话 |
| `python -m capsule manage password reset admin` | 本机重置创作者密码。现有阅读端仍可使用，进入创作者工作区需重新验证 |
| `python -m capsule manage backup diary.capsule-backup` | 创建 SQLite 一致性快照，附带密钥与已有配置。可在服务运行时执行 |
| `python -m capsule --data restored-diary manage restore diary.capsule-backup` | 恢复到新目录或空目录，恢复后的实例要求重新登录 |
| `python -m capsule manage upgrade` | 检查现有数据库和密钥并执行数据库迁移 |
| `python -m capsule serve --port 8250 --family dual --scope network` | 临时覆盖本次运行的网络配置 |

`--data` 和 `--language` 写在子命令前。也可以通过环境变量 `CAPSULE_DATA` 为实例指定数据目录。默认目录为项目下的 `data/`。安装器的语言可用 `--language zh-CN`、`zh-TW`、`en`、`ja`、`es` 、`fr`、`de`、`pt-BR`、`ko`、`id`、`vi`、`it`、`ar`、`hi` 或 `uk` 覆盖。Windows 与 POSIX 启动器会原样传递参数。

## 脚本化安装

使用 `python -m capsule --data 一处目录 manage setup --non-interactive --family dual --scope local --port 8250`。首次初始化从环境读取 `CAPSULE_SETUP_GATE` 和 `CAPSULE_SETUP_ADMIN`，通过部署环境的密钥管理功能注入。已有实例允许无密码输入更新监听配置，原密码与数据继续使用。

## 旧版本升级

1. 停止旧服务，备份整个旧数据目录。默认目录为 `data/`，自定义安装以 `CAPSULE_DATA` 为准。
2. 替换源码，保留旧数据库和密钥。运行 `manage upgrade` 或启动服务，已有数据库会自动迁移。旧版的四种解锁配置保持原语义。
3. 如果旧目录没有 `server.json`，继续使用 IPv4、全接口、520 端口。运行 `manage setup` 可改为双栈或自定义端口。

## 存储和权限

- `diary.sqlite3` 保存日记、条件、互动、密码哈希与会话状态。正文、照片和留言文本使用 Fernet 加密。锁定标题和开启条件是阅读时间轴可见的元数据。
- `content.key` 用来解密日记，`session.key` 用来签署会话，`server.json` 保存监听配置和终端语言。服务主机上能访问相应密钥的账户可以读取加密内容。
- 有效门禁会话仍需满足每篇日记的读取权限。密钥开封记录随门禁会话保存；重新登录后按当前解锁规则验证。撤回阻止未来访问，伴侣已自行保存的副本可能保留。
- 保管好实例目录与备份。准备贡献代码时，请将自定义实例目录和备份放在仓库外。恢复到新目录后，可通过同一个 `--data` 路径检查或启动新实例。

## 项目结构

```text
app.py             Flask API、权限、加密与存储
capsule.py         安装向导、服务启动与管理 CLI
cli_locale.py      安装向导与 CLI 翻译
schema.sql         SQLite 数据模型
start.cmd          Windows 安装与启动入口
start.sh           macOS / Linux 安装与启动入口
static/            HTML、样式、主题、网页语言与交互
docs/              多语言项目首页及部署文档
test_app.py        权限、解锁与数据库升级测试
test_capsule.py    安装、语言检测、备份恢复与 CLI 测试
```

