"""
FastAPI Main Application
Defines REST API routes for chat, MCP tool inspection, and health status.
Includes CORS middleware, lifespan management for MCP client, and error handling.
"""

import os
import sys
import logging
from typing import List, Dict, Any, Optional
from contextlib import asynccontextmanager

from fastapi import FastAPI, HTTPException, status
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field

try:
    from dotenv import load_dotenv
    load_dotenv()
except ImportError:
    pass

from mcp_client import MCPClientManager
from llm_service import LLMService

# Setup logging
logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(name)s: %(message)s")
logger = logging.getLogger("fastapi_main")

# Initialize managers
mcp_cmd = os.getenv("MCP_SERVER_COMMAND", "python")
mcp_script = os.getenv("MCP_SERVER_ARGS", "mcp_server.py")
mcp_timeout = float(os.getenv("MCP_TIMEOUT_SECONDS", "10.0"))

mcp_client = MCPClientManager(command=mcp_cmd, script_path=mcp_script, timeout_seconds=mcp_timeout)
llm_service = LLMService(mcp_client=mcp_client)


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Lifecycle manager for startup and shutdown events."""
    logger.info("Initializing MCP Client connection on startup...")
    connected = await mcp_client.connect()
    if connected:
        logger.info("MCP Client connected successfully.")
    else:
        logger.info("MCP Client initialized in resilient tool-adapter mode.")
    
    yield

    logger.info("Closing MCP Client connection...")
    await mcp_client.close()


app = FastAPI(
    title="Modular MCP Chat API",
    description="FastAPI Backend connecting an LLM to Model Context Protocol (MCP) tools.",
    version="1.0.0",
    lifespan=lifespan
)

# CORS Middleware to allow requests from the custom HTML/Tailwind frontend
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


# Request and Response Models
class MessageItem(BaseModel):
    role: str = Field(..., description="Role of the speaker: 'user' or 'assistant'")
    content: str = Field(..., description="Text content of the message")


class ChatRequest(BaseModel):
    message: str = Field(..., description="The user's message")
    history: Optional[List[MessageItem]] = Field(default=[], description="Past conversation history")


class ToolInvocation(BaseModel):
    name: str
    arguments: Dict[str, Any]
    result_preview: str


class ChatResponse(BaseModel):
    reply: str
    tools_used: List[ToolInvocation] = []
    provider: Optional[str] = "MCP Agent"


# API Endpoints
@app.get("/api/health")
async def health_check():
    """Health check endpoint to verify backend and MCP server status."""
    return {
        "status": "healthy",
        "mcp_connected": mcp_client.is_connected,
        "llm_provider": llm_service.provider,
        "openai_configured": bool(llm_service.openai_api_key and llm_service.openai_api_key != "your_openai_api_key_here")
    }


@app.get("/api/tools")
async def list_available_tools():
    """Returns all available MCP tools."""
    try:
        tools = await mcp_client.get_tools_for_llm()
        return {
            "count": len(tools),
            "tools": tools
        }
    except Exception as e:
        logger.error(f"Error fetching tools: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to retrieve tools from MCP server: {str(e)}"
        )


@app.post("/api/chat", response_model=ChatResponse)
async def chat_endpoint(payload: ChatRequest):
    """
    Main chat endpoint. Receives a user prompt, coordinates with the LLM,
    executes any requested MCP tools, and returns the final AI response.
    """
    if not payload.message or not payload.message.strip():
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Message cannot be empty.")

    try:
        # Convert history items to dict format
        history_dicts = [{"role": item.role, "content": item.content} for item in payload.history]
        
        # Process chat turn via LLM Service & MCP Client
        result = await llm_service.generate_response(
            user_message=payload.message.strip(),
            history=history_dicts
        )

        return ChatResponse(
            reply=result.get("reply", ""),
            tools_used=result.get("tools_used", []),
            provider=result.get("provider", "MCP Agent")
        )

    except Exception as e:
        logger.exception(f"Unhandled error in /api/chat: {e}")
        # Graceful error handling for edge cases (e.g. MCP timeout or connection dropped)
        return ChatResponse(
            reply=f"⚠️ Notice: An error occurred while processing your request with the MCP Server: {str(e)}. Please check backend logs or retry.",
            tools_used=[],
            provider="Error Handler"
        )


if __name__ == "__main__":
    import uvicorn
    host = os.getenv("HOST", "127.0.0.1")
    port = int(os.getenv("PORT", "8000"))
    uvicorn.run("main:app", host=host, port=port, reload=True)
