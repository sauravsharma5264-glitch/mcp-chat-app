"""
MCP Client Layer
Manages connection to the Model Context Protocol (MCP) server over stdio.
Discovers tools, formats them for LLM function calling, and executes tool invocations with timeout handling.
"""

import os
import sys
import json
import asyncio
import logging
from typing import List, Dict, Any, Optional
from pathlib import Path

logger = logging.getLogger("mcp_client")
logging.basicConfig(level=logging.INFO)

# Path setup
BASE_DIR = Path(__file__).resolve().parent

class MCPClientManager:
    """
    Manages communication with an MCP Server.
    Supports official MCP SDK stdio client with graceful fallback and timeouts.
    """

    def __init__(self, command: str = "python", script_path: str = "mcp_server.py", timeout_seconds: float = 10.0):
        self.command = command
        self.script_path = str(BASE_DIR / script_path) if not os.path.isabs(script_path) else script_path
        self.timeout_seconds = timeout_seconds
        self._session = None
        self._exit_stack = None
        self._tools_cache: List[Dict[str, Any]] = []
        self._connected = False

    async def connect(self) -> bool:
        """
        Establishes an async connection to the MCP Server over stdio.
        Returns True if connected successfully, False otherwise.
        """
        try:
            from mcp import ClientSession, StdioServerParameters
            from mcp.client.stdio import stdio_client
            from contextlib import AsyncExitStack

            server_params = StdioServerParameters(
                command=sys.executable if self.command == "python" else self.command,
                args=[self.script_path],
                env={**os.environ}
            )

            self._exit_stack = AsyncExitStack()
            
            # Connect with timeout
            async with asyncio.timeout(self.timeout_seconds):
                stdio_transport = await self._exit_stack.enter_async_context(stdio_client(server_params))
                read_stream, write_stream = stdio_transport
                self._session = await self._exit_stack.enter_async_context(ClientSession(read_stream, write_stream))
                await self._session.initialize()
                self._connected = True
                logger.info("Successfully connected to MCP Server.")
                return True

        except asyncio.TimeoutError:
            logger.error(f"Timeout ({self.timeout_seconds}s) while connecting to MCP Server.")
            self._connected = False
            return False
        except Exception as e:
            logger.warning(f"Could not connect to MCP Server via stdio: {e}. Falling back to internal tool adapter.")
            self._connected = False
            return False

    async def get_tools_for_llm(self) -> List[Dict[str, Any]]:
        """
        Fetches tools from the MCP server and converts them to OpenAI-compatible function calling schemas.
        """
        # If connected via MCP SDK session
        if self._connected and self._session:
            try:
                async with asyncio.timeout(self.timeout_seconds):
                    tools_result = await self._session.list_tools()
                    openai_tools = []
                    for tool in tools_result.tools:
                        openai_tools.append({
                            "type": "function",
                            "function": {
                                "name": tool.name,
                                "description": tool.description or "",
                                "parameters": tool.inputSchema if hasattr(tool, "inputSchema") and tool.inputSchema else {
                                    "type": "object",
                                    "properties": {},
                                    "required": []
                                }
                            }
                        })
                    self._tools_cache = openai_tools
                    return openai_tools
            except Exception as e:
                logger.error(f"Error fetching tools from MCP session: {e}")

        # Fallback tool definitions (guarantees system resilience if MCP server is offline)
        return self._get_fallback_tool_definitions()

    async def call_tool(self, tool_name: str, arguments: Dict[str, Any]) -> str:
        """
        Invokes an MCP tool with timeout and error handling.
        """
        logger.info(f"Invoking MCP tool: '{tool_name}' with args: {arguments}")

        # If connected to live MCP Server session
        if self._connected and self._session:
            try:
                async with asyncio.timeout(self.timeout_seconds):
                    result = await self._session.call_tool(tool_name, arguments)
                    
                    # Process MCP content items
                    output_parts = []
                    for content in result.content:
                        if hasattr(content, "text"):
                            output_parts.append(content.text)
                        else:
                            output_parts.append(str(content))
                    return "\n".join(output_parts) if output_parts else "Tool executed with empty response."

            except asyncio.TimeoutError:
                logger.error(f"Timeout executing tool '{tool_name}' after {self.timeout_seconds} seconds.")
                return json.dumps({
                    "error": "MCP_TIMEOUT",
                    "message": f"Tool '{tool_name}' timed out after {self.timeout_seconds} seconds. MCP server may be busy or unreachable."
                })
            except Exception as e:
                logger.error(f"Error executing MCP tool '{tool_name}': {e}")
                return json.dumps({
                    "error": "MCP_EXECUTION_ERROR",
                    "message": f"Failed to execute tool '{tool_name}': {str(e)}"
                })

        # Internal fallback runner if stdio transport isn't active
        return await self._call_fallback_tool(tool_name, arguments)

    def _get_fallback_tool_definitions(self) -> List[Dict[str, Any]]:
        """Returns standard schemas for the tools provided by mcp_server.py."""
        return [
            {
                "type": "function",
                "function": {
                    "name": "query_database",
                    "description": "Executes a read-only SQL SELECT query against the local SQLite database. Available tables: products (id, name, category, price, stock), customers (id, name, email, city), orders (id, customer_id, product_id, quantity, total_amount, order_date).",
                    "parameters": {
                        "type": "object",
                        "properties": {
                            "sql_query": {
                                "type": "string",
                                "description": "The read-only SQL SELECT query to execute, e.g., 'SELECT * FROM products WHERE price < 100'"
                            }
                        },
                        "required": ["sql_query"]
                    }
                }
            },
            {
                "type": "function",
                "function": {
                    "name": "get_current_time",
                    "description": "Returns the current live UTC date, time, and day of the week.",
                    "parameters": {
                        "type": "object",
                        "properties": {
                            "timezone": {
                                "type": "string",
                                "description": "Timezone name, default UTC."
                            }
                        }
                    }
                }
            },
            {
                "type": "function",
                "function": {
                    "name": "read_local_file",
                    "description": "Reads a document or policy file from the local server documents directory (e.g. 'company_policy.txt').",
                    "parameters": {
                        "type": "object",
                        "properties": {
                            "filename": {
                                "type": "string",
                                "description": "Name of the file to read, e.g. 'company_policy.txt'"
                            }
                        },
                        "required": ["filename"]
                    }
                }
            },
            {
                "type": "function",
                "function": {
                    "name": "calculate_math",
                    "description": "Evaluates a mathematical expression safely (e.g., '149.99 * 0.85' or 'sqrt(144) + 25').",
                    "parameters": {
                        "type": "object",
                        "properties": {
                            "expression": {
                                "type": "string",
                                "description": "Math expression string to evaluate."
                            }
                        },
                        "required": ["expression"]
                    }
                }
            }
        ]

    async def _call_fallback_tool(self, tool_name: str, arguments: Dict[str, Any]) -> str:
        """Direct fallback execution using mcp_server functions."""
        try:
            import mcp_server
            mcp_server.init_sample_database()

            if tool_name == "query_database":
                return mcp_server.query_database_tool(arguments.get("sql_query", ""))
            elif tool_name == "get_current_time":
                return mcp_server.get_current_time_tool(arguments.get("timezone", "UTC"))
            elif tool_name == "read_local_file":
                return mcp_server.read_local_file_tool(arguments.get("filename", ""))
            elif tool_name == "calculate_math":
                return mcp_server.calculate_math_tool(arguments.get("expression", ""))
            else:
                return json.dumps({"error": f"Unknown tool: '{tool_name}'"})
        except Exception as e:
            return json.dumps({"error": f"Fallback tool execution error: {str(e)}"})

    async def close(self):
        """Closes the MCP session and sub-processes."""
        if self._exit_stack:
            try:
                await self._exit_stack.aclose()
            except Exception as e:
                logger.warning(f"Error during MCP client shutdown: {e}")
        self._connected = False

    @property
    def is_connected(self) -> bool:
        return self._connected
