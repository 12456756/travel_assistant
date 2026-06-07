from __future__ import annotations

import json
from typing import Optional

from core.llm import HelloAgentLLM

from .session_state import TripRequestDraft


class TripSlotExtractor:
    def __init__(self, llm: Optional[HelloAgentLLM] = None):
        self.llm = llm or HelloAgentLLM()

    def update_draft(
        self,
        draft: TripRequestDraft,
        user_message: str,
        recent_messages: str = "",
    ) -> TripRequestDraft:
        prompt = [
            {
                "role": "system",
                "content": (
                    "你是旅行需求信息抽取专家。"
                    "请结合已有草稿、最近对话记录和用户新消息，抽取旅行规划字段，并合并到已有草稿。"
                    "只能返回 JSON，不要输出解释。"
                    "如果用户没有提到某字段，保留原值。"
                    "最近对话记录很重要：用户的新消息可能是在回答助手上一轮追问。"
                    "不要把住宿、交通、体验偏好混在一起；要根据语义归入最合适字段。"
                ),
            },
            {
                "role": "user",
                "content": f"""
最近对话记录：
{recent_messages or "无"}
                
已有草稿：
{json.dumps(draft.model_dump(mode='json'), ensure_ascii=False)}

用户新消息：
{user_message}

请返回 JSON：
{{
  "city": "城市或 null",
  "start_date": "YYYY-MM-DD 或 null",
  "end_date": "YYYY-MM-DD 或 null",
  "travel_days": 整数或 null,
  "transportation": "交通偏好或 null",
  "accommodation": "住宿偏好或 null",
  "preferences": ["偏好1", "偏好2"],
  "free_text_input": "额外要求或 null"
}}

注意：
1. preferences 要合并去重。
2. 如果用户说“便宜点”“预算低”，accommodation 可推断为“经济型”。
3. 如果用户说“不想太累”，free_text_input 应记录。
4. 如果用户没有日期但说“三天两晚”，travel_days=3。
""",
            },
        ]

        try:
            raw = self.llm.invoke(prompt)
            data = json.loads(raw.content)
            return self._merge(draft, data)
        except Exception:
            return self._fallback_update(draft, user_message)

    @staticmethod
    def _extract_json(text: str) -> dict:
        start = text.find("{")
        end = text.rfind("}") + 1
        if start < 0 or end <= start:
            raise ValueError("no json found")
        return json.loads(text[start:end])

    @staticmethod
    def _merge(draft: TripRequestDraft, data: dict) -> TripRequestDraft:
        old = draft.model_dump()

        for key in ["city", "start_date", "end_date", "travel_days", "transportation", "accommodation", "free_text_input"]:
            value = data.get(key)
            if value not in [None, "", []]:
                old[key] = value

        old_prefs = old.get("preferences") or []
        new_prefs = data.get("preferences") or []
        merged_prefs = []
        for item in [*old_prefs, *new_prefs]:
            if item and item not in merged_prefs:
                merged_prefs.append(item)
        old["preferences"] = merged_prefs

        return TripRequestDraft(**old)

    @staticmethod
    def _fallback_update(draft: TripRequestDraft, user_message: str) -> TripRequestDraft:
        text = user_message.strip()

        known_cities = ["杭州", "北京", "上海", "成都", "重庆", "南京", "苏州", "西安", "广州", "厦门"]
        for city in known_cities:
            if city in text:
                draft.city = city

        if "三天" in text or "3天" in text:
            draft.travel_days = 3
        elif "两天" in text or "2天" in text:
            draft.travel_days = 2
        elif "四天" in text or "4天" in text:
            draft.travel_days = 4

        preference_map = ["历史文化", "美食", "自然风景", "亲子", "情侣", "小众", "拍照", "博物馆", "寺庙", "轻松"]
        for pref in preference_map:
            if pref in text and pref not in draft.preferences:
                draft.preferences.append(pref)

        if any(word in text for word in ["经济", "便宜", "预算低", "省钱"]):
            draft.accommodation = "经济型"

        if any(word in text for word in ["地铁", "步行"]):
            draft.transportation = "地铁+步行"

        return draft