from html import escape

import streamlit as st

from rag.assistant import ask, make_assistant
from rag.guardrails import redact

st.set_page_config(page_title="HR & IT Assistant", page_icon=":material/support_agent:")

st.html("""
<style>
.block-container {padding-top: 3.5rem; max-width: 52rem;}
.question {font-size: 1.2rem; font-weight: 650; color: #006C60;}
.answer {white-space: pre-line; line-height: 1.55;}
.source {font-size: .9rem; border-top: 1px solid #CBDDD6; padding-top: .8rem; color: #45645E;}
</style>
""")

examples = {
    "Set up VPN": "How do I set up the company VPN?",
    "My balance": "How many annual leave days do I have left?",
    "Carryover": "Can I carry over all my remaining leave?",
    "Lost laptop": "What should I do if I lose my company laptop?",
}


def show_answer(question, answer):
    with st.container(border=True):
        st.html(f'<div class="question">{escape(question)}</div>')
        body, _, sources = answer.partition("\nSources\n")
        st.html(f'<div class="answer">{escape(body)}</div>')
        if sources:
            st.html(
                f'<div class="source answer">Policy source  {escape(sources)}</div>'
            )


if "assistant" not in st.session_state:
    st.session_state.assistant = make_assistant()
    st.session_state.history = []

history = st.session_state.history
with st.container(horizontal=True, vertical_alignment="center"):
    st.badge("Local demo", icon=":material/lock:", color="green")
    st.caption("Sample employee account")
    if st.button("Clear history", type="tertiary", icon=":material/delete_sweep:"):
        history.clear()

st.title("HR & IT Assistant", anchor=False)
with st.container():
    question = st.chat_input("Ask about a policy or your leave balance", max_chars=500)
with st.container(horizontal=True):
    for label, prompt in examples.items():
        if st.button(label, width="stretch"):
            question = prompt

if question and question.strip():
    with st.spinner("Checking your request…"):
        answer = ask(st.session_state.assistant, question)
    history.insert(0, (redact(question), answer))

if history:
    show_answer(*history[0])
    if len(history) > 1:
        with st.expander("Previous questions"):
            for item in history[1:]:
                show_answer(*item)
else:
    st.caption(
        "Try a sample question or type your own. This demo uses fictional records."
    )
