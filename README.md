# Modular Full-Stack MCP Chat Application

A modern, full-stack agentic chat application built with **FastAPI**, **Tailwind CSS**, and the **Model Context Protocol (MCP)**. This system allows a Large Language Model (LLM) to autonomously discover, invoke, and synthesize context from external tools (including a local SQLite database, system time, company documents, and a calculation engine).

---

## 🏗️ Architecture Overview

The repository strictly separates backend and frontend concerns into dedicated modules:

```text
project-root/
├── backend/
│   ├── main.py              # FastAPI application, CORS middleware, REST endpoints
│   ├── llm_service.py       # LLM provider orchestration & iterative tool-calling loop
│   ├── mcp_client.py        # Asynchronous MCP Client managing stdio transport & tool execution
│   ├── mcp_server.py        # FastMCP Server exposing SQLite, filesystem, time & math tools
│   ├── requirements.txt     # Python dependencies
│   ├── .env.example         # Template for environment variables
│   └── .env                 # Local configuration & API keys (do not commit)
├── frontend/
│   ├── index.html           # HTML5 UI structure (fixed header, scrollable chat, sticky input)
│   ├── css/
│   │   └── styles.css       # Tailwind CSS custom styling & animations
│   └── js/
│       └── chat_logic.js    # Asynchronous fetch client, DOM rendering & MCP tool indicators
└── README.md                # Project documentation & run guide
```

---

## ⚡ Key Features

- **Model Context Protocol (MCP) Client**: Dynamically connects to MCP server instances over `stdio` transport, discovers tool schemas at runtime, and executes tool calls with built-in timeout handling.
- **Agentic Tool-Calling Loop**: The backend iteratively coordinates between the LLM and the MCP client to resolve multi-step queries (e.g. LLM generates SQL -> MCP queries SQLite -> LLM formats final answer).
- **Graceful Error Handling & Fallbacks**: Edge-case protection if the MCP server is down or times out.
- **Custom Modern UI**: Styled with Tailwind CSS, distinct user (right) and assistant (left) message cards, interactive MCP tool badges displaying parameters and output previews, and responsive layouts.

---

## 🚀 Quick Start Guide

### 1. Prerequisites
- **Python 3.10+**
- **pip** (Python package manager)
- Modern web browser (Chrome, Edge, Firefox, Safari)

---

### 2. Backend Setup & Startup

1. **Navigate to the backend directory:**
   ```bash
   cd backend
   ```

2. **Create and activate a virtual environment (optional but recommended):**
   ```bash
   # Windows (PowerShell)
   python -m venv venv
   .\venv\Scripts\Activate.ps1

   # macOS / Linux
   python3 -m venv venv
   source venv/bin/activate
   ```

3. **Install dependencies:**
   ```bash
   pip install -r requirements.txt
   ```

4. **Configure Environment Variables:**
   Copy `.env.example` to `.env` and optionally set your OpenAI or Gemini API key:
   ```bash
   cp .env.example .env
   ```
   *Note: If you do not provide an external API key, the built-in resilient MCP Agent Engine handles tool calling locally for zero-config testing!*

5. **Start the FastAPI Backend:**
   ```bash
   uvicorn main:app --reload --host 127.0.0.1 --port 8000
   ```
   The backend will start at `http://127.0.0.1:8000`. You can visit `http://127.0.0.1:8000/docs` to view the interactive Swagger API documentation.

---

### 3. Serving the Frontend

You can serve the frontend files using any static file server or by opening `index.html` directly in your browser:

#### Option A: Python HTTP Server (Recommended)
From the project root:
```bash
# Navigate to frontend folder
cd frontend

# Start a simple HTTP server
python -m http.server 3000
```
Then open your browser and navigate to:
```text
http://127.0.0.1:3000
```

#### Option B: Direct Browser Open / VS Code Live Server
Simply double-click or open `frontend/index.html` in your web browser.

---

## 🛠️ MCP Tools Included

The included `mcp_server.py` provides the following tools:

| Tool Name | Description | Example Query |
|---|---|---|
| `query_database` | Runs read-only SQL queries against SQLite (`products`, `orders`, `customers` tables) | *"Show products under $100"* |
| `get_current_time` | Fetches live UTC timestamp and day of week | *"What is the current time?"* |
| `read_local_file` | Reads documents from the server directory (`company_policy.txt`) | *"What is the return policy?"* |
| `calculate_math` | Safely evaluates arithmetic expressions | *"Calculate 149.99 * 0.85"* |

---

## 📡 API Endpoints

- `POST /api/chat`: Accepts `{ "message": str, "history": list }` and returns `{ "reply": str, "tools_used": list, "provider": str }`.
- `GET /api/tools`: Discovers and returns all registered MCP tools and JSON schemas.
- `GET /api/health`: Health status of the backend and MCP connection.

---

## 🛡️ Edge Cases & Resiliency

- **MCP Server Timeout**: Managed via `MCP_TIMEOUT_SECONDS` (default: 10s). If a tool exceeds the timeout, the backend catches the exception and returns a graceful message rather than crashing.
- **Read-Only Database Safety**: The SQLite query tool restricts operations to `SELECT` and `PRAGMA` to prevent accidental database modification.
- **CORS Handling**: FastAPI `CORSMiddleware` is configured to allow requests from any frontend port or `file://` origin.
