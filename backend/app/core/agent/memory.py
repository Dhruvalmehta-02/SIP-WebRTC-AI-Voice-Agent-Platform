"""Conversation memory backed by Redis via LangChain."""

from langchain.memory import ConversationBufferMemory
from langchain_community.chat_message_histories import RedisChatMessageHistory

from app.config import settings


def build_memory(session_id: str) -> ConversationBufferMemory:
    history = RedisChatMessageHistory(
        session_id=session_id,
        url=settings.REDIS_URL,
        ttl=settings.SESSION_TTL_SECONDS,
    )
    return ConversationBufferMemory(
        memory_key="chat_history",
        chat_memory=history,
        return_messages=True,
    )
