from __future__ import annotations

from functools import lru_cache
from typing import Any, Dict, List, Optional

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from travel_assistant_v2.app.conversion.orchestrator import ConversationOrchestrator
from travel_assistant_v2.app.conversion.redis_session_store import RedisSessionStore
from travel_assistant_v2.app.tools.redis_tool import RedisTool


router = APIRouter(prefix="/trip/v1", tags=["travel-conversation"])


class ChatRequest(BaseModel):
    user_id: str = Field(..., description="用户 ID")
    session_id: str = Field(..., description="会话 ID")
    message: str = Field(..., min_length=1, description="用户输入消息")


class ChatResponse(BaseModel):
    user_id: str
    session_id: str
    stage: str
    intent: Dict[str, Any]
    decision: Dict[str, Any]
    message: str
    draft: Dict[str, Any]
    latest_plan: Optional[Dict[str, Any]] = None
    plan_versions: List[Dict[str, Any]]
    pending_fields: List[str]
    finalized: bool


class SessionStateResponse(BaseModel):
    user_id: str
    session_id: str
    stage: str
    draft: Dict[str, Any]
    messages: List[Dict[str, Any]]
    latest_plan: Optional[Dict[str, Any]] = None
    plan_versions: List[Dict[str, Any]]
    pending_fields: List[str]
    finalized: bool
    metadata: Dict[str, Any]


class UserSessionsResponse(BaseModel):
    user_id: str
    sessions: List[str]


class DeleteSessionResponse(BaseModel):
    user_id: str
    session_id: str
    deleted: bool


class HealthResponse(BaseModel):
    status: str
    redis: bool
    redis_url: str


@lru_cache(maxsize=1)
def get_redis_tool() -> RedisTool:
    return RedisTool()


@lru_cache(maxsize=1)
def get_session_store() -> RedisSessionStore:
    return RedisSessionStore(redis_tool=get_redis_tool())


@lru_cache(maxsize=1)
def get_orchestrator() -> ConversationOrchestrator:
    return ConversationOrchestrator(session_store=get_session_store())


@router.get("/health", response_model=HealthResponse)
def health() -> HealthResponse:
    redis_tool = get_redis_tool()
    try:
        redis_ok = redis_tool.ping()
    except Exception:
        redis_ok = False

    return HealthResponse(
        status="ok" if redis_ok else "degraded",
        redis=redis_ok,
        redis_url=redis_tool.redis_url,
    )


@router.post("/conversation/chat", response_model=ChatResponse)
def chat(request: ChatRequest) -> ChatResponse:
    orchestrator = get_orchestrator()

    try:
        result = orchestrator.chat(
            user_id=request.user_id,
            session_id=request.session_id,
            message=request.message,
        )
    except Exception as exc:
        raise HTTPException(
            status_code=500,
            detail=f"旅行助手调用失败: {str(exc)}",
        ) from exc

    return ChatResponse(**result)


@router.get(
    "/conversation/sessions/{user_id}/{session_id}",
    response_model=SessionStateResponse,
)
def get_session_state(user_id: str, session_id: str) -> SessionStateResponse:
    store = get_session_store()
    state = store.load(user_id=user_id, session_id=session_id)

    if not state:
        raise HTTPException(
            status_code=404,
            detail="会话不存在或已过期",
        )

    return SessionStateResponse(
        user_id=state.user_id,
        session_id=state.session_id,
        stage=state.stage.value,
        draft=state.draft.model_dump(mode="json"),
        messages=[item.model_dump(mode="json") for item in state.messages],
        latest_plan=state.latest_plan,
        plan_versions=[item.model_dump(mode="json") for item in state.plan_versions],
        pending_fields=state.pending_fields,
        finalized=state.finalized,
        metadata=state.metadata,
    )


@router.get(
    "/conversation/users/{user_id}/sessions",
    response_model=UserSessionsResponse,
)
def list_user_sessions(user_id: str) -> UserSessionsResponse:
    store = get_session_store()
    sessions = store.list_user_sessions(user_id=user_id)
    return UserSessionsResponse(user_id=user_id, sessions=sessions)


@router.delete(
    "/conversation/sessions/{user_id}/{session_id}",
    response_model=DeleteSessionResponse,
)
def delete_session(user_id: str, session_id: str) -> DeleteSessionResponse:
    store = get_session_store()
    deleted = store.delete(user_id=user_id, session_id=session_id)

    return DeleteSessionResponse(
        user_id=user_id,
        session_id=session_id,
        deleted=deleted,
    )