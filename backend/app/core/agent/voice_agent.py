"""
LangChain 1.x agent powered by Groq (free tier).
Uses create_agent + in-memory checkpointer keyed by session_id.
"""
import logging
import re
from datetime import datetime
from functools import lru_cache

from langchain.agents import create_agent
from langchain_core.messages import AIMessage, HumanMessage
from langchain_groq import ChatGroq
from langgraph.checkpoint.memory import MemorySaver

from app.config import settings
from app.core.agent.prompts import SYSTEM_PROMPT
from app.core.agent.tools import get_agent_tools

log = logging.getLogger(__name__)

_checkpointer = MemorySaver()


def _sanitize_response(text: str) -> str:
    text = re.sub(r"<function[^>]*>.*?</function>", "", text, flags=re.DOTALL)
    text = re.sub(r"<function=\w+>\{.*?\}", "", text)
    return text.strip()


def _extract_response(messages: list) -> str:
    """Find the last clean AI message (skip tool-call-only messages)."""
    for msg in reversed(messages):
        if not isinstance(msg, AIMessage):
            continue
        content = msg.content
        if isinstance(content, list):
            content = " ".join(
                block.get("text", "") if isinstance(block, dict) else str(block)
                for block in content
            )
        text = _sanitize_response(str(content or ""))
        if text and "<function" not in text:
            return text
    return ""


@lru_cache(maxsize=256)
def _build_agent_graph():
    llm = ChatGroq(
        model=settings.LLM_MODEL,
        temperature=0.4,
        groq_api_key=settings.GROQ_API_KEY,
    )
    system = SYSTEM_PROMPT.format(
        date_time=datetime.now().strftime("%Y-%m-%d %H:%M")
    )
    return create_agent(
        model=llm,
        tools=get_agent_tools(),
        system_prompt=system,
        checkpointer=_checkpointer,
    )


async def run_agent(session_id: str, user_input: str) -> str:
    agent = _build_agent_graph()
    config = {"configurable": {"thread_id": session_id}}

    try:
        result = await agent.ainvoke(
            {"messages": [HumanMessage(content=user_input)]},
            config=config,
        )
        messages = result.get("messages", [])
        response = _extract_response(messages) or "I'm sorry, I didn't understand that."
    except Exception as exc:
        log.error("[AGENT] Error session=%s: %s", session_id, exc)
        response = "I'm having trouble processing that right now. Could you repeat?"

    log.info("[AGENT] session=%s response=%s...", session_id, response[:80])
    return response
