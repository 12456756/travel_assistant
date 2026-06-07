from __future__ import annotations

import json
from typing import Optional

from core.llm import HelloAgentLLM

from .session_state import TripConversationState


class ConversationSummarizer:
    """会话摘要器。

    当前策略：
    - 对话中不依赖 semantic。
    - 会话结束后只写 episodic。
    """

    def __init__(self, llm: Optional[HelloAgentLLM] = None):
        self.llm = llm or HelloAgentLLM()

    def short_state_summary(self, state: TripConversationState) -> str:
        parts = [
            f"阶段：{state.stage.value}",
            f"目的地：{state.draft.city}",
            f"出行天数：{state.draft.travel_days}",
            f"时间区间：{state.draft.start_date}至{state.draft.end_date}",
            f"偏好：{','.join(state.draft.preferences)}",
            f"住宿：{state.draft.accommodation}",
            f"交通{state.draft.transportation}",
            f"已生成计划：{state.latest_plan is not None}",
        ]
        return "\n".join(parts)

    def build_episode_summary(self, state: TripConversationState) -> str:
        fallback = self._fallback_episode_summary(state)

        prompt = [
            {
                "role": "system",
                "content": (
                    "你是旅行助手的会话摘要模块。"
                    "请把一次旅行规划对话总结成可长期保存的 episodic memory。"
                    "要求：准确、简洁、保留用户需求、最终方案、重要修改和结果。"
                    "不要输出 JSON。"
                ),
            },
            {
                "role": "user",
                "content": f"""
旅行草稿：
{json.dumps(state.draft.model_dump(mode="json"), ensure_ascii=False)}

最终计划：
{json.dumps(state.latest_plan, ensure_ascii=False)[:8000] if state.latest_plan else "无"}

最近对话：
{state.compact_messages_text(limit=30)}

请生成一段 300 字以内的中文摘要。
""",
            },
        ]

        try:
            result = self.llm.invoke(prompt)
            result = result.content.strip()
            return result or fallback
        except Exception:
            return fallback

    def _fallback_episode_summary(self, state: TripConversationState) -> str:
        draft = state.draft
        parts = [
            f"用户完成了一次{draft.city or '未知目的地'}旅行规划对话。",
        ]

        if draft.start_date or draft.end_date:
            parts.append(f"出行时间为{draft.start_date or '未知'}至{draft.end_date or '未知'}。")

        if draft.travel_days:
            parts.append(f"计划游玩{draft.travel_days}天。")

        if draft.preferences:
            parts.append(f"用户偏好：{'、'.join(draft.preferences)}。")

        if draft.accommodation:
            parts.append(f"住宿偏好：{draft.accommodation}。")

        if draft.transportation:
            parts.append(f"交通偏好：{draft.transportation}。")

        if draft.free_text_input:
            parts.append(f"额外要求：{draft.free_text_input}。")

        if state.latest_plan:
            plan = state.latest_plan
            budget = plan.get("budget") or {}
            total = budget.get("total")
            days = plan.get("days") or []

            attraction_names = []
            for day in days:
                for item in day.get("attractions", []):
                    name = item.get("name")
                    if name and name not in attraction_names:
                        attraction_names.append(name)

            if attraction_names:
                parts.append(f"最终计划核心景点包括：{'、'.join(attraction_names[:8])}。")

            if total is not None:
                parts.append(f"预算总计约{total}元。")

        return "".join(parts)