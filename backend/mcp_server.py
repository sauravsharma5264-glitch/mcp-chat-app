"""
MCP Server implementation exposing tools to the MCP Client.
Features:
- SQLite Database Inspector & Query Runner (pre-populated with sample ecommerce data)
- System Time Tool
- Local Document Reader
- Math & Unit Calculator
"""

import os
import sys
import json
import sqlite3
import datetime
from pathlib import Path

# Try importing FastMCP from the official MCP SDK
try:
    from mcp.server.fastmcp import FastMCP
    mcp = FastMCP("LocalToolsServer")
    FAST_MCP_AVAILABLE = True
except ImportError:
    FAST_MCP_AVAILABLE = False
    mcp = None

DB_PATH = Path(__file__).parent / "app.db"
DOCS_DIR = Path(__file__).parent / "documents"


def init_sample_database():
    """Initializes a sample SQLite database with products, users, and orders if not present."""
    DOCS_DIR.mkdir(parents=True, exist_ok=True)
    sample_doc = DOCS_DIR / "company_policy.txt"
    if not sample_doc.exists():
        sample_doc.write_text(
            "Return Policy: Customers can return unopened items within 30 days for a full refund.\n"
            "Shipping Policy: Standard shipping takes 3-5 business days. Express shipping takes 1-2 business days.\n"
            "Warranty: All electronics have a 1-year limited warranty.",
            encoding="utf-8"
        )

    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()

    cursor.execute("""
        CREATE TABLE IF NOT EXISTS products (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL,
            category TEXT NOT NULL,
            price REAL NOT NULL,
            stock INTEGER NOT NULL
        )
    """)

    cursor.execute("""
        CREATE TABLE IF NOT EXISTS customers (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL,
            email TEXT UNIQUE NOT NULL,
            city TEXT NOT NULL
        )
    """)

    cursor.execute("""
        CREATE TABLE IF NOT EXISTS orders (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            customer_id INTEGER,
            product_id INTEGER,
            quantity INTEGER,
            total_amount REAL,
            order_date TEXT,
            FOREIGN KEY (customer_id) REFERENCES customers(id),
            FOREIGN KEY (product_id) REFERENCES products(id)
        )
    """)

    # Seed data if empty
    cursor.execute("SELECT COUNT(*) FROM products")
    if cursor.fetchone()[0] == 0:
        products = [
            ("Wireless Noise-Cancelling Headphones", "Electronics", 149.99, 45),
            ("Mechanical RGB Keyboard", "Accessories", 89.99, 120),
            ("Ultra-Wide 34-inch Monitor", "Electronics", 499.99, 18),
            ("Ergonomic Mesh Chair", "Furniture", 229.50, 25),
            ("USB-C Multi-Port Hub", "Accessories", 39.99, 210),
            ("Smart Fitness Watch", "Wearables", 179.00, 60),
            ("Stainless Steel Water Bottle", "Lifestyle", 24.99, 150),
        ]
        cursor.executemany("INSERT INTO products (name, category, price, stock) VALUES (?, ?, ?, ?)", products)

        customers = [
            ("Alice Smith", "alice@example.com", "San Francisco"),
            ("Bob Jones", "bob@example.com", "New York"),
            ("Charlie Brown", "charlie@example.com", "Austin"),
            ("Diana Prince", "diana@example.com", "Seattle"),
        ]
        cursor.executemany("INSERT INTO customers (name, email, city) VALUES (?, ?, ?)", customers)

        orders = [
            (1, 1, 1, 149.99, "2026-08-15"),
            (2, 3, 1, 499.99, "2026-08-18"),
            (1, 5, 2, 79.98, "2026-08-20"),
            (3, 2, 1, 89.99, "2026-08-22"),
            (4, 6, 1, 179.00, "2026-08-25"),
        ]
        cursor.executemany("INSERT INTO orders (customer_id, product_id, quantity, total_amount, order_date) VALUES (?, ?, ?, ?, ?)", orders)

    conn.commit()
    conn.close()


# Tool definitions
def query_database_tool(sql_query: str) -> str:
    """
    Executes a read-only SQL SELECT query against the local SQLite database.
    Tables available: 'products' (id, name, category, price, stock),
    'customers' (id, name, email, city), and 'orders' (id, customer_id, product_id, quantity, total_amount, order_date).
    """
    cleaned = sql_query.strip().rstrip(";")
    # Basic read-only safety
    upper_query = cleaned.upper()
    if not upper_query.startswith("SELECT") and not upper_query.startswith("PRAGMA") and not upper_query.startswith("EXPLAIN"):
        return "Error: Only read-only SELECT queries are permitted for safety."

    try:
        conn = sqlite3.connect(DB_PATH)
        conn.row_factory = sqlite3.Row
        cursor = conn.cursor()
        cursor.execute(cleaned)
        rows = cursor.fetchall()
        conn.close()

        if not rows:
            return "Query executed successfully. 0 rows returned."

        data = [dict(row) for row in rows]
        return json.dumps(data, indent=2)
    except Exception as e:
        return f"Database query error: {str(e)}"


def get_current_time_tool(timezone: str = "UTC") -> str:
    """
    Returns the current date, time, and day of the week.
    """
    now = datetime.datetime.now(datetime.timezone.utc)
    return json.dumps({
        "utc_time": now.strftime("%Y-%m-%d %H:%M:%S UTC"),
        "iso_format": now.isoformat(),
        "day_of_week": now.strftime("%A"),
        "requested_timezone": timezone
    })


def read_local_file_tool(filename: str) -> str:
    """
    Reads a text file from the local server documents directory (e.g. 'company_policy.txt').
    """
    safe_name = os.path.basename(filename)
    target = DOCS_DIR / safe_name
    if not target.exists():
        available = [f.name for f in DOCS_DIR.glob("*") if f.is_file()]
        return f"Error: File '{safe_name}' not found. Available files: {available}"

    try:
        content = target.read_text(encoding="utf-8")
        return f"Contents of {safe_name}:\n\n{content}"
    except Exception as e:
        return f"Error reading file: {str(e)}"


def calculate_math_tool(expression: str) -> str:
    """
    Evaluates a safe mathematical expression (e.g. '149.99 * 0.85' or 'sqrt(144) + 25').
    """
    import math
    safe_dict = {
        "abs": abs, "round": round, "min": min, "max": max,
        "sum": sum, "pow": pow, "sqrt": math.sqrt, "sin": math.sin,
        "cos": math.cos, "tan": math.tan, "pi": math.pi, "e": math.e
    }
    try:
        # Restricted eval for security
        result = eval(expression, {"__builtins__": {}}, safe_dict)
        return json.dumps({"expression": expression, "result": result})
    except Exception as e:
        return f"Calculation error: {str(e)}"


# If FastMCP is available, register tools with decorators
if FAST_MCP_AVAILABLE and mcp is not None:
    @mcp.tool()
    def query_database(sql_query: str) -> str:
        """
        Executes a read-only SQL SELECT query against the local SQLite database.
        Tables: products (id, name, category, price, stock), customers (id, name, email, city), orders.
        """
        return query_database_tool(sql_query)

    @mcp.tool()
    def get_current_time(timezone: str = "UTC") -> str:
        """Returns the current date, time, and day of the week."""
        return get_current_time_tool(timezone)

    @mcp.tool()
    def read_local_file(filename: str) -> str:
        """Reads a text file from the local server documents directory (e.g., 'company_policy.txt')."""
        return read_local_file_tool(filename)

    @mcp.tool()
    def calculate_math(expression: str) -> str:
        """Evaluates a mathematical expression (e.g., '149.99 * 0.85' or 'sqrt(144) + 25')."""
        return calculate_math_tool(expression)


if __name__ == "__main__":
    init_sample_database()
    if FAST_MCP_AVAILABLE and mcp is not None:
        mcp.run()
    else:
        print("FastMCP not installed yet. Run pip install mcp to enable stdio server.", file=sys.stderr)
        sys.exit(1)
