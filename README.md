# DevAgent

一个跑在本机的开发智能体：能写前端、能写后端、能调连接器，还带一个技能市场。

它不是模型，是套在模型外面的执行外壳——你给它一个本地或云端模型（Ollama / 任何 OpenAI 兼容接口），它负责把「看一眼现状 → 写代码 → 跑起来验证 → 告诉你改了什么」这条路走完。

## 视频（英文）

三条一分钟左右的英文介绍片，画面由代码渲染，配音是合成语音：

| 片名 | 时长 | 链接 |
| --- | --- | --- |
| 为什么把 AI 编程助手搬回本地 | 0:54 | https://youtu.be/PuKkzbgRABg |
| 拿大模型当老师，训自己的模型要花多少 | 0:30 | https://youtu.be/5TfzNape8Pc |
| 一个 markdown 文件给智能体加新技能 | 0:27 | https://youtu.be/tLr2jQJi6OU |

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
   ├── make_dataset.py 蒸馏样本 → 干净训练集
   ├── finetune.py     LoRA 微调，产出可进仓库的小适配器
   ├── models/         Modelfile（构建 devagent-teacher）+ 训练产物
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

1. 扫描 `config.json` 里的 `skill_roots`；没写就扫默认顺序：**先扫仓库自带的 `skills/`**，再扫 Doubao 的 `.skills` 目录、`~/.agents/skills`
2. 读每个 `SKILL.md` 的 frontmatter，取 `name` / `description`
3. 开关状态存 `data/state.json`
4. 开启的技能，正文截断后拼进系统提示词

好处是原技能目录只读不写，技能更新了这边自动跟着变；代价是上下文会被撑满，所以每个技能只截前三段。

### 自定义技能（加一个能力不用改代码）

仓库自带三个技能，就是"自定义技能"该怎么写的示例：

| 技能 | 干什么 |
|---|---|
| `skills/english-video/` | 一条功能 → 40–65 秒英文宣传片（写剧本、配音、渲染、打 AI 标识） |
| `skills/teacher-distill/` | 让大模型当老师，为本地模型生产训练样本并清洗成数据集 |
| `skills/release-check/` | 推送前自检：语法、导入、接口冒烟、密钥泄露、大文件 |

加自己的技能：

```bash
python skills.py new my-skill "一句话说明它什么时候用"   # 在 skills/ 下生成骨架
python skills.py list                                   # 看扫到了哪些
python skills.py on my-skill                            # 打开，它就从下一次对话开始进提示词
```

`SKILL.md` 只要 frontmatter 的 `name` / `description`，正文写清「什么时候用 / 怎么做 / 边界 / 产出」四段就够用——和 Claude Skills、豆包技能是同一套写法，写一份两边都能用。

`config.json` 示例：

```json
{
  "skill_roots": [
    "skills",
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
- 真要改权重，得拿 `data/dataset/*.jsonl` 去微调：仓库里的 `finetune.py` 就是干这个的，有卡就能跑
- 没卡也能往前走一步：把老师的答题规范固化成本机模型（见下面「训练」一节）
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

`teacher.py` 内置了四套网关预设，用 `DEVAGENT_TEACHER_GATEWAY` 切，也可以只覆盖 `BASE_URL` / `MODEL`：

| 预设 | base_url | 模型 | key |
|---|---|---|---|
| `deepseek`（默认） | `https://api.deepseek.com/v1` | `deepseek-flash` | 官方 key |
| `chatanywhere` | `https://api.chatanywhere.tech/v1` | `deepseek-chat` | 在 GitHub 项目 `chatanywhere/GPT_API_free` 的 README 里自助领，免费额度 |
| `openrouter` | `https://openrouter.ai/api/v1` | `deepseek/deepseek-chat-v3.1:free` | 注册建 key，带 `:free` 的型号不花钱 |
| `ollama` | `http://127.0.0.1:11434/v1` | `deepseek-r1:32b` | 不需要 |

```bash
python teacher.py --gateways                       # 列出预设
DEVAGENT_TEACHER_GATEWAY=chatanywhere python teacher.py --probe   # 看这个网关到底有哪些模型
```

`--probe` 很有用：模型名写错时它会直接说"不在列表里"，省得你怀疑是 key 的问题。

这些免费网关本质是「别人的 key 池」或「免费层拼盘」，随时可能限流、改规则。**要长期跑，还是给 DeepSeek 官方充几块钱最稳。**

## 训练：把老师教的东西变成你自己的模型

仓库里的 AI 出厂时**没有训练过**——它是个壳，靠调用模型干活。这个仓库现在带了三样能改这件事的东西：

| 文件 | 是什么 |
|---|---|
| `data/dataset/devagent-teacher-demo.jsonl` | 真实蒸馏出来的训练集：6 条、13131 字，老师是本机 `deepseek-r1:32b` |
| `models/Modelfile` | 把蒸馏出来的答题规范固化成本机模型 `devagent-teacher`（不用显卡、不用下载权重） |
| `finetune.py` | LoRA 微调脚本，真改权重；有 GPU 时几分钟，纯 CPU 也能跑只是慢 |

### 一、先看训练集长什么样

```bash
python make_dataset.py     # data/distill/*.jsonl → data/dataset/*.jsonl（过滤空回答、去重）
python teacher.py --list   # 看已有多少条
```

每条都是标准三段式 `system / user / assistant`，LLaMA-Factory、Unsloth、trl 都能直接吃。

### 二、把规范固化成模型（无卡方案）

```bash
ollama create devagent-teacher -f models/Modelfile
ollama run devagent-teacher "写一个 Flask 记账接口，SQLite 存数据，支持增删查"
```

基座是 `qwen2.5:7b`，`SYSTEM` 里写死了「想法 → 文件 → 验证」的输出结构、禁止省略代码、副作用先确认这些规矩。实测同一句任务 10.8 秒出结果，格式和老师给的一致。

让 DevAgent 用它：

```bash
export DEVAGENT_BASE_URL=http://127.0.0.1:11434/v1
export DEVAGENT_MODEL=devagent-teacher
```

**这是"行为固化"，不是改权重。** 它继承的是老师的答题纪律，不是老师的知识量。

### 三、真改权重（LoRA）

```bash
python finetune.py --data data/dataset/devagent-teacher-demo.jsonl \
                   --out models/devagent-0.5b-lora --epochs 2
```

- 基座 `Qwen/Qwen2.5-0.5B-Instruct`，LoRA `r=8`，7 个投影层全挂，训练完产出 `adapter_model.safetensors` + `TRAINED.json`（记着基座、样本数、token 数、loss 曲线对应的步数）
- 加载：`PeftModel.from_pretrained(base, "models/devagent-0.5b-lora")`，和基座合并后就是你的模型
- 为什么仓库里放适配器不放整模型：0.5B 的 fp32 权重约 2 GB，GitHub 单文件卡 100 MB，推不上去；适配器十几 MB，进仓库没压力。要发整模型走 HuggingFace 或 Release，别塞 git

## 安全边界

这是给别人跑代码的东西，边界必须先说清：

- 文件读写限制在 `workspace/`，`../` 穿越会被拒绝
- 命令只允许 `python/pip/node/npm/npx/git/pytest` 开头
- 写文件和执行命令必须人工点"允许"，180 秒不点按拒绝处理
- 服务只绑 `127.0.0.1`，不对外暴露

**这些是防止误操作的护栏，不是安全沙箱。** 别把它挂公网，别在有敏感凭据的机器上让它无人值守跑。

## 已知限制

- 7B 级模型的多步工具调用会跑偏，建议配 `qwen3-coder:30b` 或更强的模型
- **仓库里没有权重**：`models/Modelfile` 是个模型定义（几 KB），LoRA 适配器要用 `finetune.py` 自己练；作者本机没有 NVIDIA 显卡，权重下载也被限速（942 MB 的基座 24 线程跑 4 分钟只下到 0.9 MB），所以没有随仓库发布的适配器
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
