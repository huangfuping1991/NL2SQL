# NL2SQL Agent Learning Demo

这是一个用于理解“报表迁移 + Data Agent”如何落地的学习型 demo。它不追求企业级完整度，重点展示：

- Direct LLM：直接让模型迁移 SQL，观察它为什么不可靠。
- Migration Agent：模型负责规划、调用工具、读取反馈、纠错。
- Data Agent：用户先选系统/schema/table，模型只能基于当前表元数据生成问数 SQL。

## 项目结构

```text
backend/   FastAPI 后端、Agent loop、工具、本地样例库
frontend/  React + Vite 前端、三 tab、Agent Trace Viewer
```

## 后端启动

```powershell
cd backend
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
copy ..\.env.example .env
uvicorn app.main:app --reload --port 8000
```

也可以直接运行：

```powershell
cd backend
.\run_server.ps1
```

启动后打开 `http://127.0.0.1:8000/`，这个地址内置了一个无需 Node 的学习界面。

如果暂时没有模型 API Key，后端会自动使用 mock LLM，仍然可以跑通 Agent 流程。

如果要接真模型，在 `backend/.env` 或系统环境变量中配置：

```text
OPENAI_API_KEY=你的 key
OPENAI_BASE_URL=https://你的 OpenAI-compatible 地址/v1
OPENAI_MODEL=你的模型名
```

## 前端启动

```powershell
cd frontend
npm install
npm run dev
```

然后打开 Vite 输出的本地地址，通常是 `http://localhost:5173`。

如果本机暂时没有 Node/npm，直接使用后端内置页面即可；`frontend/` 是 React + Vite 版本源码。

## 学习建议

1. 先用 Direct LLM 跑一条 Oracle SQL，看模型是否会忽略字段、视图或执行约束。
2. 再用 Migration Agent 跑同一条 SQL，观察 trace 中的元数据查询、字段校验、执行失败和自修正。
3. 最后用 Data Agent 选择不同表问同一个问题，理解为什么银行问数不能让模型全库自由选表。
