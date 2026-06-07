from __future__ import annotations

import os
from datetime import datetime
from typing import List, Optional

from ..tools.redis_tool import RedisTool
from .session_state import ChatMessage, MessageRole, TripConversationState


class RedisSessionStore:
    """基于 Redis 的会话状态存储。

    注意：
    - 它是多轮对话恢复的真相来源。
    - MemoryTool working 只作为运行中短期语义辅助，不用于恢复完整状态。
    """

    def __init__(
        self,
        redis_tool: Optional[RedisTool] = None,
        ttl_seconds: Optional[int] = None,
    ):
        self.redis_tool = redis_tool or RedisTool(key_prefix="travel_assistant_v2")
        self.ttl_seconds = self._resolve_ttl(ttl_seconds)

    @staticmethod
    def _resolve_ttl(ttl_seconds: Optional[int]) -> Optional[int]:
        if ttl_seconds is not None:
            return ttl_seconds

        raw = os.getenv("TRAVEL_SESSION_TTL_SECONDS", "604800")
        try:
            value = int(raw)
            return value if value > 0 else None
        except ValueError:
            return 604800

    @staticmethod
    def _state_key(user_id: str, session_id: str) -> str:
        return f"sessions:{user_id}:{session_id}:state"

    @staticmethod
    def _user_sessions_key(user_id: str) -> str:
        return f"users:{user_id}:sessions"

    def load(self, user_id: str, session_id: str) -> Optional[TripConversationState]:
        data = self.redis_tool.get_json(self._state_key(user_id, session_id))
        if not data:
            return None
        return TripConversationState(**data)

    def load_or_create(self, user_id: str, session_id: str) -> TripConversationState:
        state = self.load(user_id=user_id, session_id=session_id)
        if state:
            return state

        now = datetime.now().isoformat()
        state = TripConversationState(
            user_id=user_id,
            session_id=session_id,
            created_at=now,
            updated_at=now,
        )
        self.save(state)
        return state

    def save(self, state: TripConversationState) -> None:
        state.updated_at = datetime.now().isoformat()

        self.redis_tool.set_json(
            key=self._state_key(state.user_id, state.session_id),
            value=state.model_dump(mode="json"),
            ttl=self.ttl_seconds,
        )

        self._record_user_session(state.user_id, state.session_id)

    def append_message(
        self,
        user_id: str,
        session_id: str,
        role: MessageRole,
        content: str,
        metadata: Optional[dict] = None,
    ) -> TripConversationState:
        state = self.load_or_create(user_id=user_id, session_id=session_id)
        state.messages.append(
            ChatMessage(
                role=role,
                content=content,
                created_at=datetime.now().isoformat(),
                metadata=metadata or {},
            )
        )
        self.save(state)
        return state

    def delete(self, user_id: str, session_id: str) -> bool:
        deleted = self.redis_tool.delete(self._state_key(user_id, session_id))
        return deleted > 0

    def list_user_sessions(self, user_id: str) -> List[str]:
        data = self.redis_tool.get_json(self._user_sessions_key(user_id))
        if not data:
            return []
        return data.get("sessions", [])
    
    def _record_user_session(self, user_id: str, session_id: str) -> None:
        sessions = self.list_user_sessions(user_id)
        if session_id not in sessions:
            sessions.append(session_id)
        self.redis_tool.set_json(
            key=self._user_sessions_key(user_id),
            value={"sessions": sessions},
            ttl=self.ttl_seconds,
        )

    def get_latest_session(self, user_id: str) -> Optional[TripConversationState]:
        sessions = self.list_user_sessions(user_id)
        for session_id in reversed(sessions):
            state = self.load(user_id, session_id)
            if state and not state.finalized:
                return state
        return None