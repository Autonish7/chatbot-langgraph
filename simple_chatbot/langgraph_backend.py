from langgraph.graph import StateGraph, START, END
from dotenv import load_dotenv
from langchain_openai import ChatOpenAI
from langchain_core.messages import BaseMessage
from langgraph.checkpoint.memory import InMemorySaver
from langgraph.graph.message import add_messages
from typing import TypedDict, Annotated

load_dotenv()

llm = ChatOpenAI()

# Define a state
class ChatState(TypedDict):
    messages: Annotated[list[BaseMessage], add_messages]

# Chat node
def chat_node(state:ChatState) -> ChatState:
    message = state['messages']
    response = llm.invoke(message)
    return {"messages": [response]}

# Checkpointer
checkpointer = InMemorySaver()

# graph
graph = StateGraph(ChatState)
graph.add_node('chat_node', chat_node)

graph.add_edge(START, 'chat_node')
graph.add_edge('chat_node', END)

chatbot = graph.compile(checkpointer=checkpointer)