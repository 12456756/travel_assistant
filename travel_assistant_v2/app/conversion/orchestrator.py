from __future__ import annotations

from datetime import datetime, timedelta
from typing import Any, Dict, Optional

from core.llm import HelloAgentLLM
from tools.builtin.memory_tool import MemoryTool

from ..orchestrator.pipeline import TravelAssistantPipeline
from ..rag import TravelRAGService
from ..schemas import TripRequest
from .intent import IntentDetector, UserIntent
from .policy import ConversationAction, ConversationPolicy
from .redis_session_store import RedisSessionStore
from .response_builder import ConversationResponseBuilder
from .session_state import ChatMessage, ConversationStage, MessageRole, PlanVersion, TripConversationState
from .slot_extractor import TripSlotExtractor
from .summarizer import ConversationSummarizer


class ConversationOrchestrator:
    def __init__(
        self,
        session_store: Optional[RedisSessionStore] = None,
        pipeline: Optional[TravelAssistantPipeline] = None,
        rag_service: Optional[TravelRAGService] = None,
        llm: Optional[HelloAgentLLM] = None,
    ):
        self.session_store = session_store or RedisSessionStore()
        self.rag_service = rag_service or TravelRAGService()
        self.pipeline = pipeline or TravelAssistantPipeline(rag_service=self.rag_service, record_memory=False)
        self.llm = llm or HelloAgentLLM()

        self.intent_detector = IntentDetector(llm=self.llm)
        self.slot_extractor = TripSlotExtractor(llm=self.llm)
        self.policy = ConversationPolicy()
        self.response_builder = ConversationResponseBuilder(llm=self.llm)
        self.summarizer = ConversationSummarizer(llm=self.llm)

    def chat(
        self,
        user_id: str,
        session_id: str,
        message: str,
    ) -> Dict[str, Any]:
        state = self.session_store.load_or_create(user_id=user_id, session_id=session_id)
        memory_tool = self._resolve_memory_tool(user_id, session_id)

        self._append_message(state, MessageRole.USER, message)

        conversation_summary = self.summarizer.short_state_summary(state)
        intent_result = self.intent_detector.detect(message, conversation=state.compact_messages_text(limit=10), conversation_summary = conversation_summary)

        if intent_result.intent in [
            UserIntent.NEW_TRIP,
            UserIntent.PROVIDE_INFO,
            UserIntent.MODIFY_PLAN,
        ]:
            state.draft = self.slot_extractor.update_draft(state.draft, message, recent_messages=state.compact_messages_text(limit=10),)

        decision = self.policy.decide(
            state=state,
            intent=intent_result.intent,
            user_message=message,
        )

        self._safe_write_working_memory(memory_tool, message)

        if decision.action == ConversationAction.ASK_FOLLOWUP:
            state.stage = ConversationStage.COLLECTING_REQUIREMENTS
            state.pending_fields = decision.missing_fields or state.draft.missing_required_fields()
            reply = self.response_builder.build_followup_question(state)

        elif decision.action == ConversationAction.RUN_FULL_PLANNING:
            reply = self._run_full_planning(state, memory_tool, message)

        elif decision.action == ConversationAction.REFINE_EXISTING_PLAN:
            reply = self._refine_existing_plan(state, memory_tool, message)

        elif decision.action == ConversationAction.ANSWER_TRAVEL_KNOWLEDGE:
            reply = self._answer_travel_knowledge(state, message)

        elif decision.action == ConversationAction.ANSWER_PLAN_QUESTION:
            reply = self._answer_plan_question(state, message)

        elif decision.action == ConversationAction.FINALIZE_SESSION:
            reply = self._finalize_session(state, memory_tool)

        elif decision.action == ConversationAction.RECOVER_SESSION:
            reply = (
                "这次会话已经完成并保存了。如果你想继续修改，我可以基于之前的结果开启一个新的会话；"
                "如果你想重新规划，也可以直接告诉我新的目的地和要求。"
            )

        else:
            reply = self.response_builder.build_chitchat_or_guidance(state)

        self._append_message(state, MessageRole.ASSISTANT, reply)
        self.session_store.save(state)

        return {
            "user_id": state.user_id,
            "session_id": state.session_id,
            "stage": state.stage.value,
            "intent": intent_result.model_dump(),
            "decision": decision.model_dump(),
            "message": reply,
            "draft": state.draft.model_dump(),
            "latest_plan": state.latest_plan,
            "plan_versions": [item.model_dump() for item in state.plan_versions],
            "pending_fields": state.pending_fields,
            "finalized": state.finalized,
        }

    def _run_full_planning(
        self,
        state: TripConversationState,
        memory_tool: MemoryTool,
        user_instruction: str,
    ) -> str:
        state.stage = ConversationStage.PLANNING

        trip_request = self._draft_to_trip_request(state)
        result = self.pipeline.run(
            request=trip_request,
            memory_tool=memory_tool,
            rag_service=self.rag_service,
        )

        state.latest_plan = result.get("planner_parsed")
        state.stage = ConversationStage.PLAN_READY

        if state.latest_plan:
            self._append_plan_version(state, state.latest_plan, user_instruction)

        return self.response_builder.build_plan_ready_response(state, result)

    def _refine_existing_plan(
        self,
        state: TripConversationState,
        memory_tool: MemoryTool,
        user_instruction: str,
    ) -> str:
        state.stage = ConversationStage.REFINING_PLAN

        # 第一版：如果还没有局部改写接口，先把修改要求合并进 free_text_input 后全量重跑。
        # 后续你可以替换成 self._llm_refine_plan(...) 只调用 planner 改写。
        # if state.draft.free_text_input:
        #     state.draft.free_text_input += f"；用户修改要求：{user_instruction}"
        # else:
        #     state.draft.free_text_input = f"用户修改要求：{user_instruction}"

        trip_request = self._draft_to_trip_request(state)
        result = self.pipeline.run(
            request=trip_request,
            memory_tool=memory_tool,
            rag_service=self.rag_service,
        )

        state.latest_plan = result.get("planner_parsed")
        state.stage = ConversationStage.PLAN_READY

        if state.latest_plan:
            self._append_plan_version(state, state.latest_plan, user_instruction)

        return self.response_builder.build_plan_modified_response(
            state=state,
            pipeline_result=result,
            user_instruction=user_instruction,
        )

    def _answer_travel_knowledge(
        self,
        state: TripConversationState,
        question: str,
    ) -> str:
        state.stage = ConversationStage.ANSWERING_QUESTION

        rag_context = ""
        if state.draft.city:
            request = self._draft_to_trip_request_with_defaults(state)
            rag_context = self.rag_service.retrieve_context(
                request=request,
                limit=5,
                max_chars=2200,
            )

        state.rag_context = rag_context

        return self.response_builder.build_travel_knowledge_answer(
            question=question,
            rag_context=rag_context,
            state=state,
        )

    def _answer_plan_question(
        self,
        state: TripConversationState,
        question: str,
    ) -> str:
        state.stage = ConversationStage.ANSWERING_QUESTION

        rag_context = ""
        if state.draft.city:
            request = self._draft_to_trip_request_with_defaults(state)
            rag_context = self.rag_service.retrieve_context(
                request=request,
                limit=3,
                max_chars=1200,
            )

        return self.response_builder.build_plan_question_answer(
            question=question,
            state=state,
            rag_context=rag_context,
        )

    def _finalize_session(
        self,
        state: TripConversationState,
        memory_tool: MemoryTool,
    ) -> str:
        state.stage = ConversationStage.COMPLETED
        state.finalized = True
        state.should_finalize = True

        episode_summary = self.summarizer.build_episode_summary(state)

        memory_tool.execute(
            action="add",
            content=episode_summary,
            memory_type="episodic",
            importance=0.85,
            source="travel_assistant_v2_conversation",
            tags=["travel_conversation", state.draft.city or "unknown"],
        )

        # 按你的要求：semantic 目前先不用。
        return self.response_builder.build_finalize_response(state, episode_summary)

    def _draft_to_trip_request(self, state: TripConversationState) -> TripRequest:
        draft = state.draft
        travel_days = draft.travel_days or self._infer_days(draft.start_date, draft.end_date) or 3
        start_date = draft.start_date or self._infer_start_date()
        end_date = draft.end_date or self._infer_end_date(start_date, travel_days)

        return TripRequest(
            user_id=state.user_id,
            session_id=state.session_id,
            city=draft.city or "杭州",
            start_date=start_date,
            end_date=end_date,
            travel_days=travel_days,
            transportation=draft.transportation or "地铁+步行",
            accommodation=draft.accommodation or "经济型",
            preferences=draft.preferences or ["经典景点", "美食"],
            free_text_input=draft.free_text_input or "",
        )

    def _draft_to_trip_request_with_defaults(self, state: TripConversationState) -> TripRequest:
        return self._draft_to_trip_request(state)

    @staticmethod
    def _append_message(
        state: TripConversationState,
        role: MessageRole,
        content: str,
        metadata: Optional[dict] = None,
    ) -> None:
        state.messages.append(
            ChatMessage(
                role=role,
                content=content,
                created_at=datetime.now().isoformat(),
                metadata=metadata or {},
            )
        )

    @staticmethod
    def _append_plan_version(
        state: TripConversationState,
        plan: Dict[str, Any],
        user_instruction: str,
    ) -> None:
        state.plan_versions.append(
            PlanVersion(
                version_id=len(state.plan_versions) + 1,
                plan=plan,
                user_instruction=user_instruction,
                created_at=datetime.now().isoformat(),
            )
        )

    @staticmethod
    def _resolve_memory_tool(user_id: str, session_id: str) -> MemoryTool:
        return MemoryTool(
            user_id=user_id,
            session_id=session_id,
            memory_types=["working", "episodic"],
        )

    @staticmethod
    def _safe_write_working_memory(memory_tool: MemoryTool, user_message: str) -> None:
        try:
            memory_tool.execute(
                action="add",
                content=f"用户本轮对话补充：{user_message}",
                memory_type="working",
                importance=0.5,
                source="travel_assistant_v2_conversation",
            )
        except Exception:
            # working memory 是辅助，不影响主流程。
            pass

    @staticmethod
    def _infer_start_date() -> str:
        return datetime.now().strftime("%Y-%m-%d")

    @staticmethod
    def _infer_end_date(start_date: str, travel_days: int) -> str:
        start = datetime.strptime(start_date, "%Y-%m-%d")
        end = start + timedelta(days=max(travel_days - 1, 0))
        return end.strftime("%Y-%m-%d")

    @staticmethod
    def _infer_days(start_date: Optional[str], end_date: Optional[str]) -> Optional[int]:
        if not start_date or not end_date:
            return None
        try:
            start = datetime.strptime(start_date, "%Y-%m-%d")
            end = datetime.strptime(end_date, "%Y-%m-%d")
            return max((end - start).days + 1, 1)
        except Exception:
            return None