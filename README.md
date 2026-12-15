# 云上部署代码（Aliyun ECS / QQ 机器人）

这台 ECS 上跑的东西全部在这里有源码：**QQ 群机器人（waylay + 群聊大脑）**、以及之前的 **Qwen-Agent WebUI**。
目标只有一个：任何一次线上改动都能在这里找到对应提交，出问题可以 `git revert` 后退回。

```
仓库根（<repo>）
├─ qqbot/                  ← QQ 机器人（当前主力）
│  ├─ bot/                 onebot_bot.py、compose、.env 模板
│  ├─ waylay/              协议端 compose（无头 NTQQ）
│  ├─ remote/              远端运维/诊断脚本（都是可在服务器上直接跑的 shell）
│  └─ deploy.ps1           ★ 一键部署（上传 + 重启 + 打日志）
├─ qwen-agent/             之前的 Qwen-Agent WebUI（当前已停）
├─ rc.py                   ★ 在远程 ECS 上执行命令（走云助手 OpenAPI，不需要 SSH）
└─ ecs_api.py / ecs_cas.py 阿里云 OpenAPI 直连调用器（签名 V1）
```

## 服务器

| 项 | 值 |
|---|---|
| 实例 | `i-xxxxxxxxxxxxxxxxx`（主机名 `iZxxxxxxxxxxxxxxxxxZ`） |
| 公网 | `198.51.100.7`（EIP，也是百炼 Key 白名单里唯一放行的 IP） |
| 区域 / 系统 | cn-hangzhou / Alibaba Cloud Linux 3 / 2 vCPU / 1.8 GiB |
| 登录方式 | **root + 密钥对**；`PasswordAuthentication no`、root 密码锁定，**没有开放密码登录** |
| 远程执行 | `python rc.py --script-file <脚本>`（云助手通道，毫秒级，不需要 SSH/daemon） |

## 部署流程

```powershell
# 1) 改本地文件（qqbot/bot/onebot_bot.py 等）
# 2) 部署到服务器（上传 + 重建容器 + 打日志）
powershell -File qqbot\deploy.ps1

# 只看不重启
powershell -File qqbot\deploy.ps1 -NoRestart

# 3) 需要时单独跑诊断脚本
python rc.py --script-file qqbot\remote\health.sh
```

`deploy.ps1` 依赖：

- 本机 Python（DSH 自带）：`%USERPROFILE%\.dsh\dsh-runtimes\dsh-primary-runtime\dependencies\python\python.exe`
- 阿里云 AK：从 `%USERPROFILE%\.workbench\config.json` 读取（`rc.py` 内部完成，不写在仓库里）
- 目标机上的 `/opt/qqbot-bot/`（首次部署的初始化记录保留在本机，不入库）

## 密钥与人设怎么管

**仓库里没有任何真实密钥，也没有任何人设卡内容。** 全部走「私有配置文件 + 脱敏示例」：

| 内容 | 私有文件（已忽略） | 入库示例 |
|---|---|---|
| 大模型 Key、OWNER_QQ、插话概率 | `qqbot/bot/.env.group` | `qqbot/bot/.env.group.example` |
| 默认人设 / 分群覆盖 | `qqbot/config/personas.json` | `qqbot/config.example/personas.json` |
| 人设卡库 | `qqbot/config/personas/*.md` | `qqbot/config.example/personas/*.md` |
| 运行时状态（群号、主人改过的覆盖） | 服务器 `/opt/qqbot-bot/data/` | —— （`qqbot/data/` 已忽略） |

首次拉起：

```powershell
Copy-Item -Recurse qqbot\config.example qqbot\config
Copy-Item qqbot\bot\.env.group.example qqbot\bot\.env.group   # 然后填值
powershell -File qqbot\deploy.ps1
```

`.gitignore` 挡住的关键项：`.env*`、`qqbot/config/`、`qqbot/data/`、`secrets/`、`*.key`、`*.pem`。
提交前自查（应无输出）：

```powershell
.tools\mingit\cmd\git.exe grep -I -n -E "sk-[A-Za-z0-9]{20,}|LTAI[0-9A-Za-z]{10,}" --
```

> 百炼 Key 带 IP 白名单，只允许 `198.51.100.7` 调用；换机器要先去控制台加白名单。

## git 在哪

本机原本没装 git，仓库用的是便携版 MinGit（放在 `.tools\mingit`，**不进仓库**）：

```powershell
.tools\mingit\cmd\git.exe status
.tools\mingit\cmd\git.exe log --oneline --decorate
.tools\mingit\cmd\git.exe diff
```

想让它出现在 PATH 里（`git ...` 直接用），可以 `winget install --id Git.Git -e`。注意那是装到
`C:\Program Files`，需要管理员权限，并且会触发 DSH 沙箱的文件写入限制（要授权一次）。

也可以把 `.tools\mingit\cmd` 临时加进本次会话的 PATH：

```powershell
$env:PATH = "<repo>\.tools\mingit\cmd;" + $env:PATH
```

> `qqbot\deploy.ps1` 里的提示文字**故意全用英文/ASCII**：Windows PowerShell 5.1 会把无 BOM 的
> UTF-8 脚本当 ANSI 读，中文字符串会乱码甚至导致语法错误。改这个脚本时别加中文。

### 推送（已配置成无需放宽沙箱）

远端：`git@github.com:LoomisChen/qqbot-deploy.git`（**SHA-256 仓库**，本地仓库也是 sha256）。

两处环境适配，缺一不可：

1. SSH 密钥放在系统默认位置 `%USERPROFILE%\.ssh\id_ed25519`（不是 `.tools\ssh`）。
   否则就得用 `core.sshCommand`，而 git 会经 `sh.exe` 执行它 —— 沙箱禁止创建信号管道，报 `Win32 error 5`。
2. MinGit 自带的 `usr\bin\ssh.exe`（MSYS 版本）已改名为 `ssh.exe.disabled`，
   让 git 落到系统 `C:\WINDOWS\System32\OpenSSH\ssh.exe`（原生进程，不需要管道）。

配好之后普通 `git push` 就能用：

```powershell
.tools\mingit\cmd\git.exe push origin main
.tools\mingit\cmd\git.exe push origin --tags
```

## 提交前隐私检查

仓库自带 `tools/privacy_check.py`，提交前会扫这几类东西：

| 类别 | 例子 |
|---|---|
| 密钥 | `sk-…`、`LTAI…`（阿里云 AK）、私钥头、GitHub token |
| 基础设施 | 公网 IP、实例 ID `i-bp…` |
| 本机信息 | `C:\Users\<用户名>` 绝对路径 |
| 疑似 QQ / 群号 | 8–11 位数字（时间戳、`YYYYMMDD` 日期、测试占位号会被自动放过） |

```powershell
python tools\privacy_check.py            # 检查暂存区（默认）
python tools\privacy_check.py --all      # 检查全部跟踪文件
powershell -File tools\commit.ps1 -Message "feat: xxx"   # 检查 + 提交一步到位
```

**本机私人词表**：把不想出现在仓库里的词（QQ 昵称、群名、角色名等）写进
`.git/info/privacy_denylist.txt`（每行一个，永不提交，已存在于 `.git/info/` 下）。
检查脚本会自动读取它，暂存内容里出现任何一个词都会被拦下 —— 这样敏感词本身不需要写进代码。

### 为什么用包装命令而不是 git hook

本机 DSH 沙箱禁止 MinGit 的 `sh.exe` 创建管道，**git 钩子根本跑不起来**（`Win32 error 5`）。
所以分两条路：

- **本机**：用 `tools\commit.ps1`（先检查再提交），或手动先跑 `privacy_check.py`
- **正常环境**（无沙箱限制）：`git config core.hooksPath .githooks` 启用真钩子，`.githooks/pre-commit` 已就位

### 「忽略规则」本身也是信息

这条值得单独记一笔：`.gitignore` 是要提交的公开文件，里面的**目录名/脚本名会暴露你本地在做什么**。
比如类似下面这样的私人条目，就不该写进公开的 `.gitignore`：

```
book_ocr/           ← 说明你在做某部作品的 OCR
character_notes/    ← 说明你在写角色卡
private_tools/  style_mine.py        ← 一条私人工作流水线
```

这些名字拼起来，外人就能推断出你的私人项目。所以规则分两处：

| 放哪 | 放什么 | 是否公开 |
|---|---|---|
| `.gitignore` | 对任何使用者都有意义的通用规则（`.env`、`__pycache__`、`*.key`…） | ✅ 公开 |
| `.git/info/exclude` | 本机路径、私人目录、一次性脚本 | ❌ 永不提交 |

写 `.gitignore` 之前先问一句：**这条规则外人看了能推断出什么？** 能推断出私人内容的，就写进 local exclude。
`privacy_check.py` 也加了对应的自动检查：`.gitignore` 里出现非 ASCII 的模式（中文目录名等）会直接拒绝提交。

## 提交规范（建议）

- 一次线上变更 = 一次提交，commit message 写清「改了什么 + 为什么」
- 只在**部署成功之后**提交，保证 `HEAD` 永远等于线上版本
- 回滚：`git revert <sha>` → `powershell -File qqbot\deploy.ps1`

## 状态与踩坑

- 现场状态和踩坑记录保留在本机（`qqbot/STATUS.md`，不入库 —— 里面有群号、人设、群聊样例等私人内容）
- 架构与运行参数：见 [qqbot/README.md](qqbot/README.md)
