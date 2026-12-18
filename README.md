# DevAgent

一个跑在本机的开发智能体：能写前端、能写后端、能调连接器，还带一个技能市场。

它不是模型，是套在模型外面的执行外壳——你给它一个本地或云端模型（Ollama / 任何 OpenAI 兼容接口），它负责把「看一眼现状 → 写代码 → 跑起来验证 → 告诉你改了什么」这条路走完。

## 它实际能干什么

- **写前端**：生成完整可打开的 HTML/CSS/JS，或往已有工程里加页面
- **写后端**：生成可启动的服务、路由、数据库表，并真的 `run_cmd` 起一次看结果
- **先看再改**：动手前列目录、读文件，不凭空假设文件存在
- **要人点头**：写文件、执行命令、调部署 CLI 都会先弹确认，拒绝就换路子
- **技能市场**：扫描本机已装的 `SKILL.md`，开关决定哪些进系统提示词
- **连接器**：把 Tiana 这类本机 CLI 暴露成工具，没装就直说不可用，不编造成功

## 快速开始

```bash
# 1 确认本机有模型（Ollama 为例）
ollama list

# 2 起服务
python app.py
# DevAgent 启动： http://127.0.0.1:7878

# 3 浏览器打开 http://127.0.0.1:7878
```

零第三方依赖，只有 Python 3.8+ 标准库。

### 换模型

全部走环境变量，重启生效：

```bash
# 本地 Ollama（默认）
DEVAGENT_BASE_URL=http://127.0.0.1:11434/v1
DEVAGENT_MODEL=qwen2.5:7b

# 任何 OpenAI 兼容网关
DEVAGENT_BASE_URL=https://api.deepseek.com
DEVAGENT_MODEL=deepseek-flash
DEVAGENT_API_KEY=sk-...
```

工作区在 `workspace/`，工具的所有读写都被钉死在这个目录里，越界直接报错。

## 它是怎么跑起来的

```
浏览器 (web/index.html)
   │  POST /api/chat  → SSE 流
   ▼
app.py            路由、会话、审批转发
   ▼
agent.py          主循环：模型输出 → 解析工具块 → 审批 → 执行 → 回喂
   ├── llm_client.py   OpenAI 兼容调用
   ├── teacher.py      导师蒸馏：生成样本、检索式少样本注入
   ├── tools.py        文件/命令/Tiana/ask_teacher，路径沙箱 + 命令白名单
   └── skills.py       扫描 SKILL.md、启停、注入提示词
```

模型不靠 function calling，靠约定文本协议：

````
```tool
{"tool": "write_file", "args": {"path": "web/index.html", "content": "<html>…"}}
```
````

这样 7B 的本地模型也能用——它对 schema 的遵守不如大模型，但对"输出这段文本"这件事基本稳。解析器宽容处理 ` ```tool `、` ```json ` 和裸 JSON 三种写法，因为实测模型经常不听话。

## 技能市场

市场的本质是**不复制技能、只记录开关**：

1. 扫描 `config.json` 里的 `skill_roots`（默认扫 Doubao 的 `.skills` 目录）
2. 读每个 `SKILL.md` 的 frontmatter，取 `name` / `description`
3. 开关状态存 `data/state.json`
4. 开启的技能，正文截断后拼进系统提示词

好处是原技能目录只读不写，技能更新了这边自动跟着变；代价是上下文会被撑满，所以每个技能只截前三段。

`config.json` 示例：

```json
{
  "skill_roots": [
    "C:/Users/you/AppData/Local/Doubao/.skills",
    "C:/Users/you/.agents/skills"
  ]
}
```

## 连接器

| 连接器 | 探测方式 | 用途 |
|---|---|---|
| Tiana | `which tiana` | 部署、托管、发布 |
| GitHub | `which git` | 提交、推送 |
| Ollama | 内置 | 本地模型 |

连接器就是一层薄封装：把 CLI 调用的 stdout/stderr 原样还给模型。**没有安装就返回明确错误**，让模型知道此路不通，而不是编一个"部署成功"。

## 导师模式：拿大模型当老师，把小模型教会

本机 7B 干活，云端大模型示范。**这是蒸馏，不是训练权重**——先把话说清楚：

- 免费 API 只能当老师，帮你生成高质量样本；它不会让本机模型变强一个档位
- 真要改权重，得拿 `data/distill/*.jsonl` 去微调（需要 GPU），本仓库不替你做这件事
- DevAgent 现在的做法是**检索式复用**：把老师给的示范挑两条塞进上下文，让 7B 照着抄

默认老师是 **DeepSeek V4.1 Flash**（模型名 `deepseek-flash`，2026-09-10 发布，552B MoE，权重 MIT 开源）。

### 生成样本

```bash
export DEVAGENT_TEACHER_API_KEY=sk-...      # DeepSeek 官方或任意兼容网关的 key

python teacher.py --task "写一个 Flask 记账接口，带 SQLite 和分页" --n 5
# 已生成 5 条样本：data/distill/20261218-2240-写一个-Flask-记账接口.jsonl
```

同一任务会给 5 份不同视角的示范（最简版 / 生产版 / 教学版 / 面试版 / 零依赖版），比要 5 份一模一样的答案有用。

### 它怎么被用起来

| 位置 | 行为 |
|---|---|
| 新会话开头 | `teacher.few_shot()` 按关键词重合挑 2 条样本注入上下文 |
| 主循环 | 模型可以调 `ask_teacher` 工具，现场问老师要思路 |
| 产出格式 | `messages` 三段式，LLaMA-Factory / Unsloth 直接吃 |

```bash
DEVAGENT_TEACHER_BASE_URL=https://api.deepseek.com/v1
DEVAGENT_TEACHER_MODEL=deepseek-flash
DEVAGENT_TEACHER_API_KEY=sk-...
```

服务端也开了接口：`GET /api/teacher`（状态）、`POST /api/teacher/distill`（`{"task":"…","n":3}` 起后台任务）、`GET /api/teacher/samples`（看已有样本）。

### 想用免费额度的网关

这些是社区里的免费额度聚合/中转项目，接进来只需改 `base_url` 和 key，稳定性自负：

| 项目 | 形态 | 说明 |
|---|---|---|
| `chatanywhere/GPT_API_free` | GitHub | 注册绑 GitHub 免费用，含 DeepSeek 系列，国内直连 |
| `tashfeenahmed/freellmapi` | GitHub / 自托管 | 把十几家免费额度聚成一个 `/v1`，带路由和限流 |
| `freebuff-gateway` | PyPI | 本地代理，主用 freebuff，回落 OpenRouter 免费层和本地 Ollama |
| `keylessai` | npm / Workers | 无需 key 的 OpenAI 兼容端点，只适合试跑 |

它们本质是「别人的 key 池」或「免费层拼盘」，随时可能限流、改规则。**要长期跑，还是给 DeepSeek 官方充几块钱最稳。**

## 安全边界

这是给别人跑代码的东西，边界必须先说清：

- 文件读写限制在 `workspace/`，`../` 穿越会被拒绝
- 命令只允许 `python/pip/node/npm/npx/git/pytest` 开头
- 写文件和执行命令必须人工点"允许"，180 秒不点按拒绝处理
- 服务只绑 `127.0.0.1`，不对外暴露

**这些是防止误操作的护栏，不是安全沙箱。** 别把它挂公网，别在有敏感凭据的机器上让它无人值守跑。

## 已知限制

- 7B 级模型的多步工具调用会跑偏，建议配 `qwen3-coder:30b` 或更强的模型
- 没有上下文压缩，长会话会顶到模型窗口上限
- 审批是阻塞式的，一个会话同时只能有一个待确认操作
- 技能注入是全文截断，没有做相关性检索

## 路线图

- [ ] 技能按需检索（现在全量注入，撑上下文）
- [ ] 会话持久化到 sqlite
- [ ] 前端预览服务（写完自动起一个端口）
- [ ] 工具调用的结构化重试（解析失败时提示模型重发）

## 协议

MIT。随便用，出事别找我。
