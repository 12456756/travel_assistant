# 多智能体 AI Agent 框架与智能旅行助手

## 项目简介

`MyFrame` 是一个用于构建 AI Agent 应用的轻量级多智能体框架。项目以“Agent 核心抽象 + 工具调用 + 记忆系统 + RAG 检索增强 + 协议适配 + DAG 编排”为主线，并在此基础上实现了一个完整的智能旅行助手。

该项目既可以作为 AI Agent 框架的学习与二次开发基础，也可以作为求职作品集项目，展示在大模型应用工程化、多智能体协作、RAG、向量数据库、图数据库、状态管理和后端 API 设计方面的实践能力。

## 项目定位

本项目不是单一的聊天机器人，而是一个具备工程化结构的 Agent 应用框架，主要包含两部分：

1. **底层 Agent 框架**
   - 提供 Agent、LLM、Message、Tool、Memory、Protocol 等通用模块。
   - 支持后续扩展更多智能体、工具、模型供应商和通信协议。

2. **上层业务 Demo：智能旅行助手**
   - 基于框架能力实现多轮旅行规划对话。
   - 支持用户意图识别、槽位抽取、会话状态管理、行程规划和知识库问答。
   - 提供 FastAPI 后端接口和前端交互页面。

## 核心亮点

### 1. 模块化 Agent 框架设计

项目将 Agent 应用拆分为多个可复用模块，包括：

- `core/`：Agent 核心抽象、LLM 适配、消息结构、响应对象、异常处理。
- `tools/`：工具基类、工具注册表、内置工具、工具调用响应封装。
- `memory/`：工作记忆、语义记忆、情节记忆、感知记忆、RAG 和存储层。
- `protocols/`：MCP、A2A、ANP 等协议适配实现。
- `agent_mesh/`：DAG 编排和 API 封装。
- `travel_assistant_v2/`：完整业务 Demo。

### 2. 统一 LLM 调用层

框架封装了统一的 LLM 客户端，支持通过环境变量配置模型名称、API Key、Base URL 和超时时间。项目当前主要面向 OpenAI-compatible API，也可以接入 DeepSeek、Qwen、Kimi、智谱、Ollama 等兼容接口。

### 3. 工具调用系统

项目提供工具基类、工具注册机制和内置工具，便于 Agent 调用外部能力，例如：

- 搜索工具
- 计算工具
- 记忆工具
- RAG 工具
- Redis 工具
- 协议封装工具

这种设计便于将 Agent 从“纯文本生成”扩展为“可调用工具并完成任务”的应用。

### 4. 记忆系统与 RAG

项目实现了多层记忆和检索增强能力：

- 工作记忆：保存当前任务上下文。
- 语义记忆：保存长期知识。
- 情节记忆：保存历史事件和交互记录。
- 文档存储：支持知识文档管理。
- 向量存储：集成 Qdrant。
- 图数据库存储：集成 Neo4j。
- RAG Pipeline：支持知识库检索增强回答。

### 5. 智能旅行助手

`travel_assistant_v2` 是基于该框架实现的完整应用，包含：

- 多轮对话接口
- 用户会话管理
- 意图识别
- 槽位抽取
- 行程草稿维护
- 行程版本管理
- Redis 会话持久化
- 旅行知识库
- 前端聊天页面

## 技术栈

- 编程语言：Python
- Web 框架：FastAPI
- 数据校验：Pydantic、Pydantic Settings
- 大模型接口：OpenAI-compatible API
- 会话状态：Redis
- 向量数据库：Qdrant
- 图数据库：Neo4j
- NLP 工具：spaCy
- 前端：HTML、CSS、JavaScript
- 架构能力：Multi-Agent、RAG、Tool Calling、DAG Orchestration、Protocol Adapter

## 目录结构

```text
My_frame/
├── agents/                    # Agent 示例与实现
├── agent_mesh/                # DAG 编排与 API 层
│   ├── API/
│   └── DAG/
├── context/                   # 上下文构建模块
├── core/                      # Agent 框架核心模块
│   ├── agent.py               # Agent 抽象
│   ├── llm.py                 # LLM 统一调用层
│   ├── llm_adapters.py        # LLM 适配器
│   ├── message.py             # 消息结构
│   └── config.py              # 配置管理
├── memory/                    # 记忆系统与 RAG
│   ├── rag/
│   ├── storage/
│   └── types/
├── protocols/                 # MCP / A2A / ANP 协议实现
├── tools/                     # 工具系统
│   ├── builtin/
│   ├── base.py
│   └── registry.py
├── travel_assistant_v2/       # 智能旅行助手 Demo
│   ├── app/
│   │   ├── agents/            # 领域专家 Agent
│   │   ├── api/               # FastAPI 路由与应用入口
│   │   ├── conversion/        # 多轮对话、意图、槽位、策略
│   │   ├── orchestrator/      # 编排与旅行规划 Pipeline
│   │   ├── rag/               # 旅行知识库与检索服务
│   │   ├── schemas/           # 数据结构定义
│   │   └── tools/             # Redis 等业务工具
│   ├── frontend/              # 前端页面
│   ├── data/                  # 运行时数据目录占位
│   └── scripts/               # Demo 脚本
├── .env.example               # 环境变量示例
├── .gitignore                 # Git 忽略规则
├── requirements.txt           # Python 依赖
└── README.md
```

## 快速开始

### 1. 克隆项目

```bash
git clone https://github.com/12456756/travel_assistant.git
cd travel_assistant
```

如果是本地首次上传到 GitHub，可以先进入当前项目目录：

```bash
cd My_frame
```

### 2. 创建虚拟环境

Windows PowerShell：

```bash
python -m venv .venv
.venv\Scripts\Activate.ps1
```

macOS / Linux：

```bash
python -m venv .venv
source .venv/bin/activate
```

### 3. 安装依赖

```bash
pip install -r requirements.txt
```

如果需要使用 spaCy 模型，请通过命令安装：

```bash
python -m spacy download en_core_web_sm
python -m spacy download zh_core_web_sm
```

### 4. 配置环境变量

复制 `.env.example` 为 `.env`：

Windows PowerShell：

```bash
Copy-Item .env.example .env
```

macOS / Linux：

```bash
cp .env.example .env
```

然后在 `.env` 中填写自己的 API Key 和服务地址。

注意：`.env` 中包含真实密钥，不能提交到 GitHub。

### 5. 启动 Redis

智能旅行助手使用 Redis 保存会话状态。可以使用本地 Redis，也可以使用 Docker：

```bash
docker run --name myframe-redis -p 6379:6379 -d redis:latest
```

如果 Redis 设置了密码，需要同步修改 `.env` 中的 `REDIS_URL`。

### 6. 启动后端服务

在项目根目录运行：

```bash
uvicorn travel_assistant_v2.app.api.main:app --reload --host 0.0.0.0 --port 8000
```

启动成功后，访问健康检查接口：

```bash
curl http://127.0.0.1:8000/trip/v1/health
```

返回状态正常后，即可调用旅行助手接口。

### 7. 打开前端页面

直接在浏览器中打开：

```text
travel_assistant_v2/frontend/index.html
```

前端默认后端地址为：

```text
http://127.0.0.1:8000
```

如果后端地址发生变化，可以在页面中修改 API Base，或检查 `travel_assistant_v2/frontend/app.js` 中的默认配置。

## API 使用示例

### 健康检查

```bash
curl http://127.0.0.1:8000/trip/v1/health
```

### 发送多轮对话消息

```bash
curl -X POST http://127.0.0.1:8000/trip/v1/conversation/chat \
  -H "Content-Type: application/json" \
  -d '{"user_id":"demo-user","session_id":"demo-session","message":"我想去杭州玩三天，帮我规划一下"}'
```

### 查询会话状态

```bash
curl http://127.0.0.1:8000/trip/v1/conversation/sessions/demo-user/demo-session
```

### 查询用户会话列表

```bash
curl http://127.0.0.1:8000/trip/v1/conversation/users/demo-user/sessions
```

## 环境变量说明

项目通过 `.env` 管理配置。请参考 `.env.example`。

常用配置包括：

```text
OPENAI_API_KEY         # OpenAI 或兼容接口 API Key
OPENAI_BASE_URL        # OpenAI-compatible Base URL
MODEL_NAME             # 模型名称，例如 deepseek-chat、gpt-4o-mini 等
TAVILY_API_KEY         # Tavily 搜索 API Key
SERPAPI_API_KEY        # SerpAPI Key
WEATHER_API_KEY        # 天气服务 API Key
AMAP_API_KEY           # 高德地图 API Key
QDRANT_URL             # Qdrant 服务地址
QDRANT_API_KEY         # Qdrant API Key
NEO4J_URI              # Neo4j 地址
NEO4J_USERNAME         # Neo4j 用户名
NEO4J_PASSWORD         # Neo4j 密码
EMBED_API_KEY          # Embedding 模型 API Key
EMBED_BASE_URL         # Embedding 服务地址
REDIS_URL              # Redis 连接地址
```

## GitHub 上传前注意事项

如果你将本项目作为公开项目，请务必注意以下事项。

### 1. 不要提交真实 `.env`

`.env` 文件中通常包含 API Key、数据库密码、Redis 密码等敏感信息，必须通过 `.gitignore` 忽略。

提交前请检查：

```bash
git status
```

确认列表中没有 `.env`。

### 2. 不要提交大模型文件夹

`models/` 下的 spaCy 模型不建议上传 GitHub。原因：

- 不是项目核心代码。
- 文件较多，影响仓库体积。
- 可以通过命令重新下载。

推荐在 README 中说明安装方式即可。

### 3. 不要提交本地缓存和运行时数据

以下内容一般不应上传：

- `__pycache__/`
- `.venv/`
- `.pytest_cache/`
- 本地数据库文件
- 本地向量库文件
- 日志文件
- IDE 私有配置

### 4. 如果密钥已经泄露

如果曾经把 `.env` 上传到 GitHub，即使后来删除，也需要：

1. 立即删除或吊销旧 API Key。
2. 重新生成新的 API Key。
3. 清理 Git 历史中的敏感信息。
4. 再重新提交安全版本。

## 许可证

本项目当前用于学习、实验和求职作品展示。如果后续用于正式开源或商业用途，建议补充明确的开源许可证。
