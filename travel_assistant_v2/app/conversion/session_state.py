from __future__ import annotations

from enum import Enum
from typing import Any, Dict, List, Optional

from pydantic import BaseModel, Field

from ..schemas import TripPlan


class ConversationStage(str, Enum):
    IDLE = "idle"
    COLLECTING_REQUIREMENTS = "collecting_requirements"
    READY_TO_PLAN = "ready_to_plan"
    PLANNING = "planning"
    PLAN_READY = "plan_ready"
    REFINING_PLAN = "refining_plan"
    ANSWERING_QUESTION = "answering_question"
    COMPLETED = "completed"


class MessageRole(str, Enum):
    USER = "user"
    ASSISTANT = "assistant"
    SYSTEM = "system"


class ChatMessage(BaseModel):
    role: MessageRole
    content: str
    created_at: str
    metadata: Dict[str, Any] = Field(default_factory=dict)


class TripRequestDraft(BaseModel):
    city: Optional[str] = None
    start_date: Optional[str] = None
    end_date: Optional[str] = None
    travel_days: Optional[int] = None
    transportation: Optional[str] = None
    accommodation: Optional[str] = None
    preferences: List[str] = Field(default_factory=list)
    free_text_input: Optional[str] = None

    def missing_required_fields(self) -> List[str]:
        missing: List[str] = []

        if not self.city:
            missing.append("city")

        if not self.travel_days and not (self.start_date and self.end_date):
            missing.append("travel_days_or_dates")

        if not self.preferences:
            missing.append("preferences")

        if not self.accommodation:
            missing.append("accommodation")

        if not self.transportation:
            missing.append("transportation")

        return missing

    def is_ready_for_planning(self) -> bool:
        return len(self.missing_required_fields()) == 0


class PlanVersion(BaseModel):
    version_id: int
    plan: Dict[str, Any]
    user_instruction: str = ""
    created_at: str


class TripConversationState(BaseModel):
    user_id: str
    session_id: str
    created_at: str = ""
    updated_at: str = ""
    stage: ConversationStage = ConversationStage.IDLE

    draft: TripRequestDraft = Field(default_factory=TripRequestDraft)
    messages: List[ChatMessage] = Field(default_factory=list)

    latest_plan: Optional[Dict[str, Any]] = None
    plan_versions: List[PlanVersion] = Field(default_factory=list)

    memory_context: str = ""
    rag_context: str = ""

    pending_question: Optional[str] = None
    pending_fields: List[str] = Field(default_factory=list)

    should_finalize: bool = False
    finalized: bool = False

    metadata: Dict[str, Any] = Field(default_factory=dict)

    def compact_messages_text(self, limit: int = 12) -> str:
        recent = self.messages[-limit:]
        return "\n".join(f"{m.role.value}: {m.content}" for m in recent)