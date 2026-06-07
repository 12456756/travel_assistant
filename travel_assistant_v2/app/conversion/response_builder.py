from __future__ import annotations

import json
from typing import Any, Dict, List, Optional

from core.llm import HelloAgentLLM

from .session_state import TripConversationState


class ConversationResponseBuilder:
    """负责构造自然、人性化的对话回复。"""

    def __init__(self, llm: Optional[HelloAgentLLM] = None):
        self.llm = llm or HelloAgentLLM()

    def build_followup_question(self, state: TripConversationState) -> str:
        missing = state.pending_fields or state.draft.missing_required_fields()

        known_parts = []
        if state.draft.city:
            known_parts.append(f"目的地是{state.draft.city}")
        if state.draft.travel_days:
            known_parts.append(f"计划玩{state.draft.travel_days}天")
        if state.draft.start_date and state.draft.end_date:
            known_parts.append(f"时间是{state.draft.start_date}到{state.draft.end_date}")
        if state.draft.preferences:
            known_parts.append(f"偏好是{'、'.join(state.draft.preferences)}")
        if state.draft.accommodation:
            known_parts.append(f"住宿偏好是{state.draft.accommodation}")
        if state.draft.transportation:
            known_parts.append(f"交通方式是{state.draft.transportation}")

        known_text = "，".join(known_parts) if known_parts else "我可以先帮你把旅行规划搭起来"

        questions: List[str] = []

        if "city" in missing:
            questions.append("你想去哪个城市或目的地？")

        if "travel_days_or_dates" in missing:
            questions.append("你大概准备玩几天？如果有具体出发和返程日期，也可以直接告诉我。")

        if "preferences" in missing:
            questions.append("你更偏好哪类体验？比如历史文化、美食、自然风景、亲子、拍照、轻松慢游等。")

        if "accommodation" in missing:
            questions.append("住宿更偏经济型、舒适型还是高端型？")

        if "transportation" in missing:
            questions.append("出行更倾向公共交通和步行，还是可以接受打车或包车？")

        question_text = "\n".join(f"{idx + 1}. {q}" for idx, q in enumerate(questions))

        return (
            f"好的，{known_text}。\n\n"
            f"为了让旅行计划更贴合你，我还想确认几个信息：\n\n"
            f"{question_text}\n\n"
            f"如果你不想细选，我也可以按“经济型住宿 + 地铁步行 + 经典景点和美食”的默认方式继续。"
        )

    def build_plan_ready_response(
        self,
        state: TripConversationState,
        pipeline_result: Dict[str, Any],
    ) -> str:
        plan = state.latest_plan
        if not plan:
            error = pipeline_result.get("planner_parse_error") or "计划解析失败"
            return (
                "我已经尝试生成行程，但结构化解析时遇到了一点问题。\n"
                f"原因：{error}\n\n"
                "你可以让我重新生成一次，或者补充更明确的偏好。"
            )

        city = plan.get("city") or state.draft.city or "目的地"
        days = plan.get("days", [])
        budget = plan.get("budget") or {}
        total = budget.get("total")

        day_summaries = []
        for day in days[:5]:
            date = day.get("date", "")
            desc = day.get("description", "")
            attractions = day.get("attractions", [])
            names = [item.get("name") for item in attractions if item.get("name")]
            line = f"- {date}：{'、'.join(names[:3])}"
            if desc:
                line += f"\n  {desc[:120]}..."
            day_summaries.append(line)

        budget_text = f"预算约 {total} 元" if total is not None else "预算已在详细计划中估算"

        return (
            f"我已经为你生成了一版{city}旅行计划。\n\n"
            f"整体安排如下：\n"
            f"{chr(10).join(day_summaries)}\n\n"
            f"整体{budget_text}，不含往返大交通。\n\n"
            f"你可以继续告诉我：\n"
            f"- “第二天轻松一点”\n"
            f"- “不要某个景点”\n"
            f"- “预算再低一些”\n"
            f"- “换成亲子路线”\n"
            f"- “就按这个保存”"
        )

    def build_plan_modified_response(
        self,
        state: TripConversationState,
        pipeline_result: Dict[str, Any],
        user_instruction: str,
    ) -> str:
        if not state.latest_plan:
            return self.build_plan_ready_response(state, pipeline_result)

        return (
            f"好的，我已经根据你的要求进行了调整：{user_instruction}\n\n"
            f"我保留了原计划中比较顺路和高价值的部分，同时重新平衡了动线、体力和预算。\n"
            f"你可以在右侧计划卡片里查看新版行程，也可以继续告诉我哪里还想改。"
        )

    def build_refined_plan_response(
        self,
        state: TripConversationState,
        refined_plan: Dict[str, Any],
        user_instruction: str,
    ) -> str:
        city = refined_plan.get("city") or state.draft.city or "这次旅行"

        return (
            f"好的，我已经按“{user_instruction}”调整了{city}行程。\n\n"
            f"这次我优先做了局部优化，没有完全推翻原路线，所以整体节奏会更连贯。\n"
            f"如果你愿意，我还可以继续帮你比较“原版”和“新版”的差异。"
        )

    def build_travel_knowledge_answer(
        self,
        question: str,
        rag_context: str,
        state: TripConversationState,
    ) -> str:
        prompt = [
            {
                "role": "system",
                "content": (
                    "你是一个友好的旅行顾问。"
                    "请基于知识库上下文回答用户问题。"
                    "如果上下文不足，请坦诚说明，并给出保守建议。"
                    "不要编造实时价格、开放时间或预约政策。"
                ),
            },
            {
                "role": "user",
                "content": f"""
用户问题：
{question}

当前旅行草稿：
{json.dumps(state.draft.model_dump(mode="json"), ensure_ascii=False)}

知识库上下文：
{rag_context or "无"}

请用自然、简洁、有帮助的方式回答。
""",
            },
        ]

        try:
            raw = self.llm.invoke(prompt)
            return raw.content.strip()
        except Exception:
            if rag_context:
                return f"我查到一些相关攻略信息：\n\n{rag_context[:800]}"
            return "这个问题我暂时没有查到足够可靠的知识库信息，建议以官方公告或景区实时信息为准。"

    def build_plan_question_answer(
        self,
        question: str,
        state: TripConversationState,
        rag_context: str = "",
    ) -> str:
        if not state.latest_plan:
            return "当前还没有生成完整行程。你可以先告诉我目的地、天数、偏好和住宿交通方式，我再帮你规划。"

        prompt = [
            {
                "role": "system",
                "content": (
                    "你是旅行计划解释助手。"
                    "请基于当前计划回答用户问题。"
                    "回答要具体、自然，不要直接输出大段 JSON。"
                ),
            },
            {
                "role": "user",
                "content": f"""
用户问题：
{question}

当前计划：
{json.dumps(state.latest_plan, ensure_ascii=False)[:8000]}

补充知识库上下文：
{rag_context or "无"}

请回答用户。
""",
            },
        ]

        try:
            raw = self.llm.invoke(prompt)
            return raw.content.strip()
        except Exception:
            return "我可以基于当前计划继续解释，不过刚才生成回答时遇到了一点问题。你可以换个问法，比如问“哪一天最累”或“预算主要花在哪里”。"

    def build_finalize_response(
        self,
        state: TripConversationState,
        episode_summary: str,
    ) -> str:
        city = state.draft.city or "这次旅行"
        return (
            f"好的，我已经帮你保存这次{city}旅行规划。\n\n"
            f"之后你再回来时，我可以参考这次的偏好和安排继续帮你调整。\n\n"
            f"本次摘要：\n{episode_summary}"
        )

    def build_chitchat_or_guidance(self, state: TripConversationState) -> str:
        if state.latest_plan:
            return (
                "我还在这次旅行规划里。你可以继续问我路线、预算、住宿、景点取舍，"
                "也可以直接说“帮我修改第二天”或“就按这个保存”。"
            )

        return (
            "我可以帮你做多轮旅行规划。你可以这样告诉我：\n\n"
            "“我想去杭州玩三天，喜欢历史文化和美食，住经济型，地铁步行。”"
        )