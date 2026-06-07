from __future__ import annotations

from enum import Enum
from typing import List

from pydantic import BaseModel

from .intent import UserIntent
from .session_state import ConversationStage, TripConversationState


class ConversationAction(str, Enum):
    # 当前信息不足，需要继续向用户提问补充信息
    ASK_FOLLOWUP = "ask_followup"
    # 信息已经完整，执行完整行程规划
    RUN_FULL_PLANNING = "run_full_planning"
    # 基于已有行程进行局部修改或优化
    REFINE_EXISTING_PLAN = "refine_existing_plan"
    # 回答旅游知识类问题（城市、景点、美食、交通等）
    ANSWER_TRAVEL_KNOWLEDGE = "answer_travel_knowledge"
    # 回答用户对当前行程方案的疑问
    ANSWER_PLAN_QUESTION = "answer_plan_question"
    # 确认并结束当前规划会话
    FINALIZE_SESSION = "finalize_session"
    # 普通闲聊，不触发规划流程
    CHITCHAT = "chitchat"
    # 恢复历史会话或继续未完成的规划任务
    RECOVER_SESSION = "recover_session"


class PolicyDecision(BaseModel):
    action: ConversationAction
    reason: str = ""
    missing_fields: List[str] = []
    requires_pipeline: bool = False
    use_rag: bool = False
    use_existing_plan: bool = False


class ConversationPolicy:
    """多轮对话决策层。

    这里不做 LLM 生成，只做流程判断。
    """

    def decide(
        self,
        state: TripConversationState,
        intent: UserIntent,
        user_message: str,
    ) -> PolicyDecision:
        if state.finalized:
            return PolicyDecision(
                action=ConversationAction.RECOVER_SESSION,
                reason="当前会话已经结束，需要恢复或开启新会话。",
            )

        if intent == UserIntent.FINALIZE_SESSION:
            return PolicyDecision(
                action=ConversationAction.FINALIZE_SESSION,
                reason="用户明确结束或保存本次规划。",
            )

        if intent == UserIntent.CONFIRM_PLAN and state.latest_plan:
            return PolicyDecision(
                action=ConversationAction.FINALIZE_SESSION,
                reason="用户确认当前计划。",
            )

        if intent == UserIntent.ASK_TRAVEL_KNOWLEDGE:
            return PolicyDecision(
                action=ConversationAction.ANSWER_TRAVEL_KNOWLEDGE,
                reason="用户在询问目的地知识或攻略。",
                use_rag=True,
            )

        if intent == UserIntent.ASK_ABOUT_PLAN:
            if state.latest_plan:
                return PolicyDecision(
                    action=ConversationAction.ANSWER_PLAN_QUESTION,
                    reason="用户在询问当前计划。",
                    use_existing_plan=True,
                    use_rag=True,
                )
            return PolicyDecision(
                action=ConversationAction.ASK_FOLLOWUP,
                reason="用户询问计划，但当前还没有计划，需要先收集需求。",
                missing_fields=state.draft.missing_required_fields(),
            )

        if intent == UserIntent.MODIFY_PLAN:
            if state.latest_plan:
                if self._is_major_change(user_message):
                    return PolicyDecision(
                        action=ConversationAction.RUN_FULL_PLANNING,
                        reason="用户提出大范围修改，需要重新完整规划。",
                        requires_pipeline=True,
                        use_rag=True,
                    )

                return PolicyDecision(
                    action=ConversationAction.REFINE_EXISTING_PLAN,
                    reason="用户提出局部修改，优先基于现有计划改写。",
                    use_existing_plan=True,
                    use_rag=True,
                )

            missing = state.draft.missing_required_fields()
            if missing:
                return PolicyDecision(
                    action=ConversationAction.ASK_FOLLOWUP,
                    reason="用户提出修改，但当前没有可修改计划，继续收集需求。",
                    missing_fields=missing,
                )

            return PolicyDecision(
                action=ConversationAction.RUN_FULL_PLANNING,
                reason="当前没有计划但需求完整，直接生成计划。",
                requires_pipeline=True,
                use_rag=True,
            )

        if intent in [UserIntent.NEW_TRIP, UserIntent.PROVIDE_INFO]:
            missing = state.draft.missing_required_fields()
            if missing:
                return PolicyDecision(
                    action=ConversationAction.ASK_FOLLOWUP,
                    reason="旅行需求仍不完整，需要追问。",
                    missing_fields=missing,
                )

            return PolicyDecision(
                action=ConversationAction.RUN_FULL_PLANNING,
                reason="旅行需求已经完整，可以生成计划。",
                requires_pipeline=True,
                use_rag=True,
            )

        if state.stage == ConversationStage.PLAN_READY and state.latest_plan:
            return PolicyDecision(
                action=ConversationAction.ANSWER_PLAN_QUESTION,
                reason="已有计划，默认围绕计划进行回应。",
                use_existing_plan=True,
                use_rag=True,
            )

        return PolicyDecision(
            action=ConversationAction.CHITCHAT,
            reason="无法明确识别任务型意图，进行引导式回应。",
        )

    @staticmethod
    def _is_major_change(user_message: str) -> bool:
        major_keywords = [
            "换城市",
            "改成北京",
            "改成上海",
            "换目的地",
            "多玩几天",
            "少玩几天",
            "改日期",
            "换日期",
            "重新规划",
            "全部重来",
            "不要这个方案",
        ]
        return any(keyword in user_message for keyword in major_keywords)