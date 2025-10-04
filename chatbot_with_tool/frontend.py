import streamlit as st
from backend import chatbot, get_threads
from langchain_core.messages import HumanMessage, AIMessage, ToolMessage
import utility as uf


# **************************************** Session Setup ******************************
if 'message_history' not in st.session_state:
    st.session_state['message_history'] = []

if 'thread_id' not in st.session_state:
    st.session_state['thread_id'] = uf.generate_thread_id()

if 'chat_threads' not in st.session_state:
    st.session_state['chat_threads'] = get_threads()

uf.add_thread(st.session_state['thread_id'])

# **************************************** Sidebar UI *********************************
st.sidebar.title('My Chatbot')
if st.sidebar.button("New Chat", use_container_width=True):
    uf.reset_chat()
    st.rerun()

st.sidebar.header('My Conversations')


choices = [t["id"] for t in st.session_state["chat_threads"]]
labels = {t["id"]: t["title"] for t in st.session_state["chat_threads"]}

if choices:
    selected = st.sidebar.radio(
        "Select a chat",
        options=choices,
        format_func=lambda tid: labels.get(tid, tid),
        index=max(0, choices.index(st.session_state["thread_id"])) if st.session_state["thread_id"] in choices else 0,
        key="selected_thread_radio",
    )

    # Switch thread if changed
    if selected != st.session_state["thread_id"]:
        st.session_state["thread_id"] = selected
        messages = uf.load_conversation(selected)
        temp = []
        for msg in messages:
            role = "user" if isinstance(msg, HumanMessage) else "assistant"
            temp.append({"role": role, "content": msg.content})
        st.session_state["message_history"] = temp

    # Rename current chat
    current_title = labels.get(st.session_state["thread_id"], "New chat")
    new_title = st.sidebar.text_input("Rename chat", value=current_title, key="rename_input")
    col1, col2 = st.sidebar.columns(2)
    if col1.button("Save name", use_container_width=True):
        uf.rename_thread(st.session_state["thread_id"], new_title.strip() or "New chat")
        st.rerun()

    # Delete current chat
    if col2.button("🗑 Delete", type="secondary", use_container_width=True):
        uf.delete_thread(st.session_state["thread_id"])
        # move to newest or reset if none left
        threads = get_threads()
        if threads:
            st.session_state["thread_id"] = threads[0]["id"]
            st.session_state["message_history"] = []
        else:
            uf.reset_chat()
        st.rerun()
else:
    st.sidebar.info("No conversations yet. Start a new chat!")

# **************************************** Main UI ************************************
# loading the conversation history
for message in st.session_state['message_history']:
    with st.chat_message(message['role']):
        st.text(message['content'])

user_input = st.chat_input('Type here')

if user_input:
    # first add the message to message_history
    st.session_state['message_history'].append({'role': 'user', 'content': user_input})
    with st.chat_message('user'):
        st.text(user_input)

    threads = get_threads()
    label_map = {t["id"]: t["title"] for t in threads}
    if label_map.get(st.session_state["thread_id"], "New chat") in ("", "New chat"):
        uf.rename_thread(st.session_state["thread_id"], user_input.strip()[:60])

    CONFIG = {
        "configurable": {"thread_id": st.session_state["thread_id"]},
        "metadata": { "thread_id": st.session_state["thread_id"] },
        "run_name": "chat_turn",
    }

     # first add the message to message_history
    with st.chat_message("assistant"):
        # Use a mutable holder so the generator can set/modify it
        status_holder = {"box": None}

        def ai_only_stream():
            for message_chunk, metadata in chatbot.stream(
                {"messages": [HumanMessage(content=user_input)]},
                config=CONFIG,
                stream_mode="messages"
            ):
                # Lazily create & update the SAME status container when any tool runs
                if isinstance(message_chunk, ToolMessage):
                    tool_name = getattr(message_chunk, "name", "tool")
                    if status_holder["box"] is None:
                        status_holder["box"] = st.status(
                            f"🔧 Using `{tool_name}` …", expanded=True
                        )
                    else:
                        status_holder["box"].update(
                            label=f"🔧 Using `{tool_name}` …",
                            state="running",
                            expanded=True,
                        )

                # Stream ONLY assistant tokens
                if isinstance(message_chunk, AIMessage):
                    yield message_chunk.content


        ai_message = st.write_stream(ai_only_stream())

    st.session_state['message_history'].append({'role': 'assistant', 'content': ai_message})
