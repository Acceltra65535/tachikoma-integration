# Telegram IP 查询机器人

这个机器人通过 Telegram Inline Mode 查询 IPv4 和 IPv6 地址的 ASN 与地域信息。它从本地 SQLite 数据库读取 IP 网段，不提供 OAuth 登录、JWT 或 HTTP API。

## 功能

- 查询 IP 所属网段、ASN、AS 名称、国家或地区和大洲。
- 支持 IPv4、IPv6 和 IPv4 映射 IPv6 地址。
- 使用 SQLite 只读数据库，构建数据时先写入临时文件，再替换数据库文件。
- 通过 Telegram 长轮询接收消息。

## 项目结构

```text
.
├── tg.py              Telegram Bot 入口和消息处理
├── ipdb.py            JSONL 数据库构建器和 IP 查询接口
├── requirements.txt   Python 运行依赖
├── Dockerfile         容器构建配置
├── docker-compose.yml 容器启动配置
├── ipinfo_lite.json   本地 JSONL 数据源，不提交到 Git
└── ipinfo_lite.db     本地 SQLite 数据库，不提交到 Git
```

## 准备数据

仓库不包含 IP 数据文件。准备名为 `ipinfo_lite.json` 的 JSONL 文件。每行必须包含 `network` 和非空字符串 `country_code`。其他地域和 ASN 字段可按数据源提供。例如：

```json
{"network":"1.0.0.0/24","country":"Australia","country_code":"AU","continent":"Oceania","continent_code":"OC","asn":"AS13335","as_name":"Cloudflare, Inc.","as_domain":"cloudflare.com"}
```

将文件放在项目根目录，然后运行：

```sh
python3 ipdb.py ipinfo_lite.json ipinfo_lite.db
```

构建器会检查网段格式和重叠情况。构建失败时不会替换现有数据库。更新数据后重新构建数据库，并重启机器人以加载新文件。

## 本地运行

容器使用 Python 3.12。使用相同版本运行本地命令：

```sh
python3.12 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
```

在 Telegram 中创建机器人并启用 Inline Mode。将 Bot Token 设置为环境变量，然后启动机器人：

```sh
export TELEGRAM_BOT_TOKEN="替换为你的 Bot Token"
python tg.py
```

机器人默认从项目根目录读取 `ipinfo_lite.db`。如需使用其他路径，设置 `IPDB_PATH`：

```sh
export IPDB_PATH="/path/to/ipinfo_lite.db"
```

## Docker Compose 部署

在项目根目录创建 `.env` 文件，并写入 Bot Token：

```env
TELEGRAM_BOT_TOKEN=替换为你的 Bot Token
```

确认 `ipinfo_lite.db` 已存在，再构建并启动容器：

```sh
docker compose up --build -d
docker compose logs -f ipbot
```

Compose 将数据库以只读方式挂载到容器的 `/data/ipinfo_lite.db`。容器以非 root 用户运行。更新数据库后运行 `docker compose restart ipbot`，让机器人重新打开数据库。

## 使用机器人

在任意聊天的输入框中输入机器人的用户名和 IP 地址：

```text
@你的机器人用户名 1.1.1.1
```

选择查询结果后，Telegram 会把 IP、网段、ASN 和地域信息发送到当前聊天。机器人不会查询无效输入；私有或保留地址通常没有公开网络归属信息。

## 运行配置

| 变量 | 必需 | 默认值 | 用途 |
| --- | --- | --- | --- |
| `TELEGRAM_BOT_TOKEN` | 是 | 无 | Telegram Bot Token |
| `IPDB_PATH` | 否 | 项目根目录下的 `ipinfo_lite.db` | SQLite 数据库路径 |

## 数据与隐私

机器人根据用户提交的 IP 查询本地数据库。数据库不会因查询而修改。Telegram Bot API 仍会接收机器人所需处理的 Telegram 更新。

IP 数据文件和 `.env` 不应提交到版本控制。仓库的 `.gitignore` 已忽略这些文件。
