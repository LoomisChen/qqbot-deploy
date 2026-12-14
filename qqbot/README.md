# qqbot —— 真实 QQ 号群聊机器人

用一台 ECS 上的无头 QQ 客户端（waylay）登一个真实 QQ 号，把它接上大模型，让它在群里像群友一样聊天。

```
QQ 服务器
   │  (真实协议)
   ▼
waylay 容器（无头 NTQQ 3.2.31 + OneBot v11 协议端）
   │  ws://127.0.0.1:3001  (只绑本地，不暴露公网)
   ▼
qqbot-group 容器（onebot_bot.py 群聊大脑）
   │  OpenAI 兼容接口
   ▼
阿里云百炼 qwen3.8-flash / qwen4-max
```

## 两个容器

| 容器 | 镜像 | 作用 | 端口 |
|---|---|---|---|
| `waylay` | `micuks/waylay:0.4.3` | 无头 QQ + OneBot v11 协议端 | host 网络，`127.0.0.1:13000`（WebUI/二维码）、`127.0.0.1:3001`（OneBot WS） |
| `qqbot-group` | `qqbot:local` | 群聊大脑：收全群消息、判断要不要接话、调模型、回群 | 无（出站长连接） |

两个都用 `network_mode: host`，所以 `127.0.0.1` 就是宿主机本地；**没有任何公网端口**。

## 群聊大脑怎么决定说话

| 情况 | 行为 |
|---|---|
| 有人 @ 它 | **必回** |
| 没人 @ | 每条消息 `REPLY_PROB` 概率插话（默认 18%），同群 `MIN_INTERVAL` 秒内不重复 |
| 纯图片消息 | `ENABLE_VISION=true` 时下载图片喂视觉模型；关掉则直接跳过 |
| 自己的消息 / 纯表情 | 忽略 |

## 人格系统（三层覆盖，后者优先）

1. `.env.group` 里的 `BOT_NAME` / `SYSTEM_PROMPT` / `REPLY_PROB`
2. `bot/personas.json` 的 `default` + 每个群的覆盖（**改完 1 秒热生效，不用重启**）
3. `data/persona_overrides.json` —— 主人在群里用指令改的结果（持久化，重启不丢）

主人（`OWNER_QQ`）可用指令：`人格：…`、`改名：…`、`活跃点`、`闭嘴`、`你的人格`、`恢复默认`。

**活跃度开关**（群里 @ 它、或直接发都行，只对当前群生效）：

| 指令 | 效果 |
|---|---|
| `活跃度 30%` / `活跃度 30` / `活跃度0.3` | 插话概率设为该值（0.3 = 30%，超过 100% 按 100% 算） |
| `活跃度` | 回报当前概率、冷却和「约每 N 条接一次」 |
| `活跃度 默认` | 清掉覆盖，回到 `personas.json` 的设定 |
| `活跃点` / `闭嘴` | 快捷档：35% / 0% |

## 常用命令

```bash
# 看状态
curl -s http://127.0.0.1:13000/api/statusdocker ps --format '{{.Names}} | {{.Status}}'

# 看日志
docker logs -f --tail 50 qqbot-group

# 重新登录（二维码约 2 分钟过期）
curl -s http://127.0.0.1:13000/api/refresh-qr   # 刷新
curl -s -o /tmp/qr.png http://127.0.0.1:13000/qrcode.png

# 重启
cd /opt/qqbot-bot && docker compose -f docker-compose.group.yml up -d --force-recreate
```

## 目录

```
bot/
  onebot_bot.py              群聊大脑（单文件，无框架）
  docker-compose.group.yml   大脑容器编排（挂载 personas.json 与 data/）
  .env.group.example         密钥/参数模板（真实 .env.group 不入库）
  bot.py / setup.sh / Dockerfile   早期的「官方 QQ Bot」方案，已弃用但保留
config/                      ★ 私有配置（已被 .gitignore 忽略）
  personas.json              默认人设 + 分群覆盖
  personas/*.md              人设卡库，文件名即人格名
config.example/              ★ 可入库的脱敏示例（复制成 config/ 用）
waylay/
  docker-compose.yml         协议端编排（镜像自带 src，不要覆盖）
remote/                      远端诊断/运维脚本，全部可直接在服务器上 sh 执行
STATUS.md                    ★ 现场状态 + 踩坑记录
deploy.ps1                   一键部署（本机运行，会把 config/ 一起上传）
```

## 配置怎么管（密钥 / 人设 / 群号都不入库）

| 内容 | 放在哪 | 是否入库 |
|---|---|---|
| 百炼 Key、OWNER_QQ、插话概率 | `bot/.env.group` | ❌ 只留 `.env.group.example` |
| 默认人设、分群覆盖、分群模型 | `config/personas.json` | ❌ 只留 `config.example/personas.json` |
| 人设卡库（`切换人格：<名字>`） | `config/personas/*.md` | ❌ 只留 `config.example/personas/` |
| 运行时状态（主人改过的覆盖、群号） | 服务器 `/opt/qqbot-bot/data/` | ❌ `qqbot/data/` 已忽略 |

### 每个会话不同模型 / 思考强度

`personas.json` 里 `default` / `groups.<群号>` / `groups.__private__` 都可写 `model` 和 `reasoning_effort`
（`null` = 跟随全局）。主人也能在会话里直接改：`模型：qwen4-max`、`思考：max`，用 `…：默认` 还原。
当前 Key 只放行 `qwen3.8-flash` / `qwen4-max`；`reasoning_effort=max` 实测让单条回复从 ~2 s 变成 ~26 s。

### 口头禅去重（引擎层，不靠提示词）

提示词写着「偶尔提」模型仍会句句提，所以引擎里加了一层去重：`REPETITION_GUARDS` 里列的词
（奶茶、团购券、哼、本小姐），只要最近 4~5 条回复里出现过，下一次调用就会临时附一句针对性提示
（「这次不要用『哼』开头」「这次用『我』自称」等）。实测：
- 奶茶/团购券密度 6/8 → 1/12，且不再同句并列
- `哼` 1/20、`本小姐` 4/20（原先 12 条里 10 条带本小姐）

要加词只需往 `REPETITION_GUARDS` 里追加 `(标签, (命中词...), 窗口条数)`，`GUARD_ADVICE` 里写对应措辞即可。

首次拉下仓库后：

```powershell
Copy-Item -Recurse qqbot\config.example qqbot\config            # 人设配置
Copy-Item qqbot\bot\.env.group.example qqbot\bot\.env.group     # 密钥模板，然后填值
powershell -File qqbot\deploy.ps1
```

部署脚本会把 `config/personas.json` 上传成 `/opt/qqbot-bot/personas.json`，
把 `config/personas/*.md` 上传到 `/opt/qqbot-bot/data/personas/`。

## 坑（务必先读 STATUS.md）

- waylay 的镜像**不要**再挂载本地 `src/`，会覆盖镜像里的桥接代码
- compose 自动创建的命名卷是 root 所有，容器以 uid 1000 运行 → 必须先 chown
- 百炼 `enable_search` 必须配 `search_options.forced_search=true`，否则模型会假装搜过
- 百炼 Key 若设了 IP 白名单，非白名单机器调用会报 `IP access denied by API-Key restriction`
