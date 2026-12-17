# ReAct 智能体问答系统

基于 **ReAct（Reasoning + Acting）** 范式的智能问答项目：让大模型通过多轮「思考 → 调用工具 → 观察结果」自主决策回答问题，并把每一步推理过程实时可视化。提供命令行与 Web 两种交互入口，共用同一套核心逻辑。

## 技术栈

Python · OpenAI SDK（DashScope 兼容模式）· FastAPI · SSE（流式推送）· python-dotenv · HTML/JavaScript

## 项目结构

```
06_ReAct/
├── .env                  # 本地配置（API_KEY / BASE_URL / MODEL_NAME，不入库）
├── requirements.txt      # 依赖清单
├── backend/
│   ├── react_agent.py    # 核心：ReAct 生成器、工具集、prompt、JSON 解析
│   ├── main.py           # Web 服务：FastAPI + SSE + 静态托管（端口 8880）
│   └── 01_ReAct实现.py    # 命令行入口
├── frontend/
│   └── index.html        # 推理过程可视化页面
└── test/
    └── test01.py         # 第三方接口调试脚本
```

## 快速开始

### 1. 安装依赖

```bash
pip install -r requirements.txt
```

### 2. 配置 `.env`

在项目根目录新建 `.env`（已被 `.gitignore` 排除，不会上传）：

```ini
API_KEY = '你的密钥'
BASE_URL = "https://dashscope.aliyuncs.com/compatible-mode/v1"
MODEL_NAME = 'qwen3.8-flash'
```

> 注意：`MODEL_NAME` 必须是**普通文本模型**（如 `qwen-plus`、`qwen-flash`、`qwen3.8-flash`）。`-realtime` 类实时语音模型走 WebSocket 接口，不支持 `chat.completions.create`，会报 500。

### 3. 运行

**Web 可视化版（推荐）**

```bash
cd backend
python main.py
```

浏览器打开 <http://127.0.0.1:8880/>，输入问题即可看到思考、行动、观察、最终答案的流式展示。

**命令行版**

```bash
cd backend
python 01_ReAct实现.py                        # 默认问题
python 01_ReAct实现.py "帮我查一下微博热榜"   # 自定义问题
```

## 核心设计

- **`react_stream()` 生成器**：ReAct 循环逐步产出 `step` / `observation` / `final` / `error` 四类事件。生成器是流式可视化的前提——边产边推，前端无需等待整轮结束。每轮把历史上下文回灌 prompt，实现多轮推理。
- **单一数据源**：命令行入口与 Web 服务共用 `react_stream()`，各自只负责"如何展示"，避免重复实现、行为不一致。
- **异步兼容**：`main.py` 用 `asyncio.to_thread` 把同步阻塞的模型/HTTP 调用卸载到线程池，避免阻塞事件循环，支持并发请求。
- **统一工具注册**：所有工具集中在 `TOOLS` 字典，新增工具只需写一个函数并注册，同时更新 prompt 中的工具说明。

### 内置工具

| 工具 | 作用 | 类型 |
|---|---|---|
| `get_month` | 获取当前月份 | 本地 |
| `get_holidays` | 查询指定月份节假日 | 本地 |
| `get_weather` | 查询城市天气 | uapis.cn API |
| `get_hotboard` | 查询平台实时热榜（微博/知乎/B站/抖音） | uapis.cn API |
| `answer_book` | 主观问题的答案之书 | uapis.cn API |
| `query_user` | 通过 UID 查询 B站用户信息 | uapis.cn API |

## 项目说明（简历向）

### 背景

大语言模型参数是静态的，无法获取实时信息、也无法调用外部能力，单独使用时容易产生幻觉。本项目基于 ReAct 范式，构建一个能通过多轮「思考→调用工具→观察结果」自主决策的问答智能体，并把推理过程可视化，让"思考链路"可观测、可调试。

### 实现过程

1. 将 ReAct 循环实现为生成器 `react_stream()`，按步产出四类事件，每轮回灌历史上下文。
2. 基于 FastAPI 提供 SSE 流式接口，配合 `asyncio.to_thread` 保证并发；同源托管前端页面。
3. 命令行与 Web 双入口复用同一套生成器逻辑，做到单一数据源。
4. 使用 python-dotenv 管理配置，`.gitignore` 隔离密钥，接口错误统一容错。

### 遇到的问题

| 问题 | 解决 |
|---|---|
| 依赖的 QQ 信息接口被官方下架，返回错误 JSON 导致 `KeyError` | 替换为 B站用户信息接口，改用 `.get()` 取值并先判断错误码 |
| 会话"直接退出、无任何输出" | 定位到 main 守卫被混入 HTML 实体 `&#8203;`（不可见字符）导致条件恒为 False，用字节级检查确认并清除 |
| 调用 realtime 实时语音模型报 500 | 查明该类模型不支持普通对话 API，更换为常规文本模型 |
| 历史记忆不回灌，模型多轮原地打转 | 将 history 拼接移入循环内每轮重算，修复推理不推进问题 |

### 达到的目标

- 完整实现 ReAct 多轮工具调用链路，能自主组合工具回答复合问题。
- 通过 SSE 实现推理过程实时可视化，前端逐步展示思考、行动、观察与最终答案。
- 核心逻辑单一数据源，双端行为一致；新增工具只需注册即可扩展。
- 项目开源，可直接运行演示。

## 安全说明

`.env` 含真实密钥，已通过 `.gitignore` 排除，任何情况下都不要提交到仓库，也不要把密钥硬编码进 `.py` 文件。
