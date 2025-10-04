from langgraph.graph import StateGraph, START, END
from dotenv import load_dotenv
from langchain_openai import ChatOpenAI
from langchain_core.messages import BaseMessage, HumanMessage
from langgraph.checkpoint.sqlite import SqliteSaver
from langgraph.prebuilt import ToolNode, tools_condition
from langchain_community.tools import DuckDuckGoSearchRun
from langchain_core.tools import tool
from langgraph.graph.message import add_messages
from typing import TypedDict, Annotated
import sqlite3
import requests

load_dotenv()

llm = ChatOpenAI()

# --- Tools ---
# 1. DuckDuckGoSearch tool
search_tool = DuckDuckGoSearchRun(region="us-en")

# 2. Calculator tool
@tool
def calculator(first_num: float, second_num: float, operation: str) -> dict:
    """
    Perform a basic arithmetic operation on two numbers.
    Supported operations: add, sub, mul, div
    """
    try:
        if operation == "add":
            result = first_num + second_num
        elif operation == "sub":
            result = first_num - second_num
        elif operation == "mul":
            result = first_num * second_num
        elif operation == "div":
            if second_num == 0:
                return {"error": "Division by zero is not allowed"}
            result = first_num / second_num
        else:
            return {"error": f"Unsupported operation '{operation}'"}

        return {"first_num": first_num, "second_num": second_num, "operation": operation, "result": result}
    except Exception as e:
        return {"error": str(e)}

# 3. Get stock prices
@tool
def get_stock_price(symbol: str) -> dict:
    """
    Fetch latest stock price for a given symbol (e.g. 'AAPL', 'TSLA') 
    using Alpha Vantage with API key in the URL.
    """
    url = f"https://www.alphavantage.co/query?function=GLOBAL_QUOTE&symbol={symbol}&apikey=C9PE94QUEW9VWGFM"
    r = requests.get(url)
    return r.json()

tools = [search_tool, get_stock_price, calculator]
llm_with_tools = llm.bind_tools(tools)


# --- Define a state
class ChatState(TypedDict):
    messages: Annotated[list[BaseMessage], add_messages]

# --- Chat node
def chat_node(state:ChatState) -> ChatState:
    message = state['messages']
    response = llm_with_tools.invoke(message)
    return {"messages": [response]}

tool_node = ToolNode(tools)

# --- Checkpointer
conn = sqlite3.connect(database='chatbot.db', check_same_thread=False)
checkpointer = SqliteSaver(conn=conn)

# --- NEW: threads metadata table (title, created_at) ---
with conn:
    conn.execute("""
    CREATE TABLE IF NOT EXISTS threads_meta (
        thread_id TEXT PRIMARY KEY,
        title TEXT DEFAULT 'New chat',
        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
    )
    """)


def upsert_thread_meta(thread_id: str, title: str | None = None):
    with conn:
        conn.execute(
            "INSERT OR IGNORE INTO threads_meta (thread_id, title) VALUES (?, COALESCE(?, 'New chat'))",
            (str(thread_id), title),
        )
        if title:
            conn.execute("UPDATE threads_meta SET title=? WHERE thread_id=?", (title, str(thread_id)))


def set_thread_title(thread_id: str, title: str):
    with conn:
        conn.execute("UPDATE threads_meta SET title=? WHERE thread_id=?", (title, str(thread_id)))


def get_threads():
    # Prefer meta table; fallback to whatever’s in checkpoints
    rows = conn.execute(
        "SELECT thread_id, COALESCE(title,'New chat') FROM threads_meta ORDER BY created_at DESC"
    ).fetchall()
    threads = [{"id": r[0], "title": r[1]} for r in rows]
    if threads:
        return threads

    # Fallback (rare, first run without meta): derive titles from first human msg
    seen = set()
    threads = []
    for cp in checkpointer.list(None):
        tid = cp.config["configurable"]["thread_id"]
        if tid in seen:
            continue
        seen.add(tid)
        state = chatbot.get_state(config={"configurable": {"thread_id": tid}})
        title = "New chat"
        for m in state.values.get("messages", []):
            if isinstance(m, HumanMessage):
                title = (m.content or "New chat").strip()
                break
        threads.append({"id": str(tid), "title": title[:60]})
        upsert_thread_meta(str(tid), title[:60])
    return threads

def delete_thread(thread_id: str):
    tid = str(thread_id)
    with conn:
        # Wipe checkpoints for this thread
        conn.execute("DELETE FROM checkpoints WHERE thread_id=?", (tid,))
        # conn.execute("DELETE FROM checkpoint_writes WHERE thread_id=?", (tid,))
        # conn.execute("DELETE FROM checkpoint_blobs WHERE thread_id=?", (tid,))
        conn.execute("DELETE FROM threads_meta WHERE thread_id=?", (tid,))


# graph
graph = StateGraph(ChatState)
graph.add_node('chat_node', chat_node)
graph.add_node("tools", tool_node)

graph.add_edge(START, 'chat_node')
graph.add_conditional_edges("chat_node",tools_condition)
graph.add_edge('tools', 'chat_node')
# graph.add_edge('chat_node', END)

chatbot = graph.compile(checkpointer=checkpointer)
