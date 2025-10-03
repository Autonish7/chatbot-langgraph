import uuid
import streamlit as st
from langgraph_sqlite_backend import chatbot, get_threads, upsert_thread_meta, set_thread_title, delete_thread as _delete_thread

def generate_thread_id():
    thread_id = uuid.uuid4()
    return thread_id


def add_thread(thread_id: str, title: str | None = None):
    upsert_thread_meta(thread_id, title)
    if "chat_threads" not in st.session_state:
        st.session_state["chat_threads"] = []
    if thread_id not in [t["id"] for t in st.session_state["chat_threads"]]:
        st.session_state["chat_threads"] = get_threads()


def reset_chat():
    tid = generate_thread_id()
    st.session_state["thread_id"] = tid
    st.session_state["message_history"] = []
    add_thread(tid, "New chat")


def load_conversation(thread_id):
    state = chatbot.get_state(config={'configurable': {'thread_id': thread_id}})
    # Check if messages key exists in state values, return empty list if not
    return state.values.get('messages', [])


def rename_thread(thread_id: str, title: str):
    set_thread_title(thread_id, title)
    st.session_state["chat_threads"] = get_threads()


def delete_thread(thread_id: str):
    _delete_thread(thread_id)
    st.session_state["chat_threads"] = get_threads()