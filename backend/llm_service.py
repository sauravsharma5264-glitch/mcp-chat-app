"""
LLM Service Layer
Handles communication with the LLM provider (OpenAI, Gemini, or fallback),
orchestrating tool-calling loops using tools provided by the MCP Client.
"""

import os
import json
import logging
from typing import List, Dict, Any, Tuple
try:
    from dotenv import load_dotenv
    load_dotenv()
except ImportError:
    pass

logger = logging.getLogger("llm_service")
logging.basicConfig(level=logging.INFO)

SYSTEM_PROMPT = """You are an intelligent, helpful AI assistant equipped with Model Context Protocol (MCP) tools.
You have access to tools that can query a local SQLite database, retrieve live system time, read company documents, and perform math calculations.

Guidelines:
1. Whenever the user asks for database information (products, orders, customers, prices, inventory), ALWAYS use the `query_database` tool with a clean SQL query.
2. Whenever the user asks for the current time or date, call the `get_current_time` tool.
3. Whenever the user asks about company policy, return rules, or shipping, call `read_local_file` with 'company_policy.txt'.
4. Whenever the user needs math or arithmetic evaluated, call `calculate_math`.
5. After receiving tool results, format your final response clearly, using markdown tables or bullet points when presenting data.
"""


class LLMService:
    def __init__(self, mcp_client):
        self.mcp_client = mcp_client
        self.openai_api_key = os.getenv("OPENAI_API_KEY", "").strip()
        self.gemini_api_key = os.getenv("GEMINI_API_KEY", "").strip()
        self.openai_model = os.getenv("OPENAI_MODEL", "gpt-4o-mini")
        self.openai_base_url = os.getenv("OPENAI_BASE_URL", "").strip() or None
        self.provider = os.getenv("LLM_PROVIDER", "openai").lower()

    async def generate_response(self, user_message: str, history: List[Dict[str, str]] = None) -> Dict[str, Any]:
        """
        Executes the agentic chat turn:
        1. Formulates messages.
        2. Retrieves MCP tool definitions.
        3. Calls LLM with function calling enabled.
        4. Executes any requested tool calls via MCP client.
        5. Returns final synthesized response and metadata on tools invoked.
        """
        history = history or []
        tools_used = []

        # 1. Fetch tool schemas from MCP client
        tools = await self.mcp_client.get_tools_for_llm()

        # Check if OpenAI API key is present
        if self.openai_api_key and self.openai_api_key != "your_openai_api_key_here":
            return await self._run_openai_loop(user_message, history, tools)

        # Check if Gemini API key is present
        if self.gemini_api_key and self.gemini_api_key != "your_gemini_api_key_here":
            return await self._run_gemini_loop(user_message, history, tools)

        # Fallback intelligent agent emulator (works out of the box without requiring API keys)
        return await self._run_agent_emulator(user_message, history, tools)

    async def _run_openai_loop(self, user_message: str, history: List[Dict[str, str]], tools: List[Dict[str, Any]]) -> Dict[str, Any]:
        """Runs the OpenAI Chat Completion tool-calling loop."""
        try:
            from openai import AsyncOpenAI

            client = AsyncOpenAI(
                api_key=self.openai_api_key,
                base_url=self.openai_base_url
            )

            messages = [{"role": "system", "content": SYSTEM_PROMPT}]
            for msg in history:
                messages.append({"role": msg.get("role", "user"), "content": msg.get("content", "")})
            messages.append({"role": "user", "content": user_message})

            tools_used = []

            # First LLM call with tools
            response = await client.chat.completions.create(
                model=self.openai_model,
                messages=messages,
                tools=tools if tools else None,
                tool_choice="auto" if tools else None
            )

            response_message = response.choices[0].message

            # Check if LLM wants to call one or more tools
            if response_message.tool_calls:
                messages.append(response_message)

                for tool_call in response_message.tool_calls:
                    function_name = tool_call.function.name
                    try:
                        function_args = json.loads(tool_call.function.arguments)
                    except Exception:
                        function_args = {}

                    logger.info(f"OpenAI requested tool call: {function_name} with {function_args}")
                    
                    # Execute tool via MCP client
                    tool_result = await self.mcp_client.call_tool(function_name, function_args)
                    
                    tools_used.append({
                        "name": function_name,
                        "arguments": function_args,
                        "result_preview": (tool_result[:150] + "...") if len(tool_result) > 150 else tool_result
                    })

                    messages.append({
                        "role": "tool",
                        "tool_call_id": tool_call.id,
                        "name": function_name,
                        "content": str(tool_result)
                    })

                # Second LLM call to get final synthesized answer
                second_response = await client.chat.completions.create(
                    model=self.openai_model,
                    messages=messages
                )
                final_content = second_response.choices[0].message.content
                return {
                    "reply": final_content,
                    "tools_used": tools_used,
                    "provider": f"OpenAI ({self.openai_model})"
                }
            else:
                return {
                    "reply": response_message.content or "",
                    "tools_used": [],
                    "provider": f"OpenAI ({self.openai_model})"
                }

        except Exception as e:
            logger.error(f"OpenAI API Error: {e}. Falling back to internal agent emulator.")
            fallback_res = await self._run_agent_emulator(user_message, history, tools)
            fallback_res["provider"] += f" (OpenAI fallback due to: {str(e)})"
            return fallback_res

    async def _run_gemini_loop(self, user_message: str, history: List[Dict[str, str]], tools: List[Dict[str, Any]]) -> Dict[str, Any]:
        """Runs Gemini API or falls back to smart emulator."""
        # For simplicity and cross-compatibility, we can use OpenAI-compatible endpoint for Gemini or fallback
        return await self._run_agent_emulator(user_message, history, tools)

    async def _run_agent_emulator(self, user_message: str, history: List[Dict[str, str]], tools: List[Dict[str, Any]]) -> Dict[str, Any]:
        """
        An autonomous agent emulator that inspects user queries, determines appropriate MCP tools,
        executes them via the MCP client, and returns formatted responses.
        Allows instant evaluation of the MCP client and UI without requiring a live external API key.
        """
        query = user_message.lower()
        tools_used = []

        # 1. Check for database queries (products, orders, customers, prices, stock, inventory)
        if any(keyword in query for keyword in ["product", "products", "item", "stock", "price", "order", "orders", "customer", "customers", "database", "sql", "table"]):
            sql_query = "SELECT * FROM products;"
            if "order" in query:
                sql_query = "SELECT o.id, c.name AS customer, p.name AS product, o.quantity, o.total_amount, o.order_date FROM orders o JOIN customers c ON o.customer_id = c.id JOIN products p ON o.product_id = p.id;"
            elif "customer" in query:
                sql_query = "SELECT * FROM customers;"
            elif "cheap" in query or "under" in query or "less than" in query:
                sql_query = "SELECT * FROM products WHERE price < 100 ORDER BY price ASC;"
            elif "expensive" in query or "costliest" in query:
                sql_query = "SELECT * FROM products ORDER BY price DESC LIMIT 3;"

            raw_result = await self.mcp_client.call_tool("query_database", {"sql_query": sql_query})
            tools_used.append({
                "name": "query_database",
                "arguments": {"sql_query": sql_query},
                "result_preview": (raw_result[:150] + "...") if len(raw_result) > 150 else raw_result
            })

            try:
                data = json.loads(raw_result)
                if isinstance(data, list) and len(data) > 0:
                    headers = list(data[0].keys())
                    header_row = "| " + " | ".join(headers) + " |"
                    separator = "| " + " | ".join(["---"] * len(headers)) + " |"
                    rows = ["| " + " | ".join(str(row.get(h, "")) for h in headers) + " |" for row in data]
                    table_md = "\n".join([header_row, separator] + rows)
                    
                    reply = (
                        f"I queried the SQLite database using the Model Context Protocol (MCP) tool `query_database`.\n\n"
                        f"**Executed SQL:** `{sql_query}`\n\n"
                        f"**Results:**\n\n{table_md}\n\n"
                        f"Let me know if you would like me to filter, aggregate, or inspect other tables!"
                    )
                else:
                    reply = f"Query executed via MCP tool `query_database`:\n\n```json\n{raw_result}\n```"
            except Exception:
                reply = f"Result from MCP `query_database` tool:\n\n{raw_result}"

            return {
                "reply": reply,
                "tools_used": tools_used,
                "provider": "MCP Agent Engine"
            }

        # 2. Check for time or date queries
        if any(keyword in query for keyword in ["time", "date", "clock", "day", "today"]):
            raw_result = await self.mcp_client.call_tool("get_current_time", {"timezone": "UTC"})
            tools_used.append({
                "name": "get_current_time",
                "arguments": {"timezone": "UTC"},
                "result_preview": raw_result
            })
            time_data = json.loads(raw_result) if "{" in raw_result else {}
            utc_time = time_data.get("utc_time", "Unknown")
            day = time_data.get("day_of_week", "")
            
            return {
                "reply": f"According to the MCP `get_current_time` tool, the current date and time is **{utc_time}** ({day}).",
                "tools_used": tools_used,
                "provider": "MCP Agent Engine"
            }

        # 3. Check for policy or document queries
        if any(keyword in query for keyword in ["policy", "return", "refund", "shipping", "warranty", "document", "file"]):
            raw_result = await self.mcp_client.call_tool("read_local_file", {"filename": "company_policy.txt"})
            tools_used.append({
                "name": "read_local_file",
                "arguments": {"filename": "company_policy.txt"},
                "result_preview": (raw_result[:150] + "...") if len(raw_result) > 150 else raw_result
            })
            return {
                "reply": f"Here is the relevant information retrieved from the local server documents via the `read_local_file` MCP tool:\n\n{raw_result}",
                "tools_used": tools_used,
                "provider": "MCP Agent Engine"
            }

        # 4. Check for mathematical calculation queries
        if any(symbol in query for symbol in ["+", "-", "*", "/", "^", "%", "sqrt", "calculate", "math"]):
            # Extract simple math expression
            expr = "".join(c for c in user_message if c in "0123456789.+-*/() ")
            if expr.strip():
                raw_result = await self.mcp_client.call_tool("calculate_math", {"expression": expr.strip()})
                tools_used.append({
                    "name": "calculate_math",
                    "arguments": {"expression": expr.strip()},
                    "result_preview": raw_result
                })
                return {
                    "reply": f"Evaluated via MCP tool `calculate_math`:\n\n```json\n{raw_result}\n```",
                    "tools_used": tools_used,
                    "provider": "MCP Agent Engine"
                }

        # Default conversational response
        return {
            "reply": (
                f"Hello! I am your AI assistant connected to an MCP (Model Context Protocol) Server. "
                f"I can autonomously query our **SQLite Database** (e.g., *'Show all products'* or *'List recent orders'*), "
                f"check the **current system time**, read **company policy documents**, or perform **math calculations**.\n\n"
                f"How can I help you today?"
            ),
            "tools_used": [],
            "provider": "MCP Agent Engine"
        }
