# 配置目录示例

`qqbot/config/` 是**本地私有的配置目录**（整个人设库、密钥、群号都在里面），已被 `.gitignore` 忽略。
这里 `config.example/` 是可入库的脱敏示例，**不含任何个人信息**。

## 目录约定

```
qqbot/config/                 ← 私有，不进 git
├─ personas.json              ← 默认人设 + 分群覆盖
└─ personas/                  ← 人设卡库（*.md，可按名字切换）
   ├─ 角色A.md
   └─ 角色B.md

qqbot/config.example/         ← 可入库示例（不含任何个人信息）
├─ personas.json              ← 默认人设 = 公开二创角色「千问大小姐」
└─ personas/
   ├─ 千问大小姐.md            ← 同一个人设的卡片版（切换人格：千问大小姐）
   └─ assistant.md            ← 最小骨架模板（自己写卡时照抄）
```

> 示例用的是**公开二创角色「千问大小姐」**（源自 B 站 UP主「小伙伴Ko」的角色曲《千问帮我》），
> 属于网络公有梗，不含用户个人信息，可以直接当模板改。

## 人设卡格式

文件名即「人格库」里的名字（`切换人格：角色A` 会用 `角色A.md`）。

```markdown
# 显示名

（这里写人格提示词：身份、说话风格、字数限制、口头禅、禁忌）
```

第一行 `# xxx` 是显示名，其余全文作为提示词。

## 用法

1. 复制示例起步：
   ```powershell
   Copy-Item -Recurse qqbot\config.example qqbot\config
   ```
2. 改 `qqbot/config/personas.json` 和 `personas/*.md`
3. 部署（会把 `personas.json` 和所有 `*.md` 一起上传）：
   ```powershell
   powershell -File qqbot\deploy.ps1
   ```
4. 群里/私聊让机器人切人格（主人权限）：
   - `切换人格：角色A`（或 `换人设：角色A`）
   - `人格库` 看有哪些
   - `你的人格` 看当前生效
   - `恢复默认` 撤销

## 密钥

密钥同样只在 `qqbot/bot/.env.group`（已忽略），模板见 `qqbot/bot/.env.group.example`。
