from __future__ import annotations

import json
from enum import Enum
from typing import Optional

from pydantic import BaseModel

from core.llm import HelloAgentLLM


class UserIntent(str, Enum):
    NEW_TRIP = "new_trip"                          # 开始全新新的计划生成
    PROVIDE_INFO = "provide_info"                  # 用户提供了额外的信息
    MODIFY_PLAN = "modify_plan"                    # 更改原来的计划
    ASK_ABOUT_PLAN = "ask_about_plan"              # 询问当前的计划
    ASK_TRAVEL_KNOWLEDGE = "ask_travel_knowledge"  # 询问旅行的相关知识
    CONFIRM_PLAN = "confirm_plan"                  # 确认本次计划完成
    FINALIZE_SESSION = "finalize_session"          # 结束规划流程
    CHITCHAT = "chitchat"                          # 闲聊
    UNKNOWN = "unknown"                            # 无法判断


class IntentResult(BaseModel):
    intent: UserIntent
    confidence: float = 0.0
    reason: str = ""


class IntentDetector:
    def __init__(self, llm: Optional[HelloAgentLLM] = None):
        self.llm = llm or HelloAgentLLM()

    def detect(self, user_message: str, conversation: str = "", conversation_summary: str = "",) -> IntentResult:
        prompt = [
            {
                "role": "system",
                "content": """# 角色设定

你是旅行助手的意图识别模块。

你的任务是根据：当前旅行状态、最近对话、用户最新消息。判断用户意图。
判断时必须优先参考当前旅行状态，不要仅根据用户单句话判断。

**要求：**
- 只返回 JSON 和判断理由
- 不要输出Markdown、代码块或额外内容。
- 你需要根据“用户消息”和“已有对话摘要”判断用户意图。
---

# 可选intent定义
- new_trip：用户明确提出一个新的旅行规划需求，例如新的目的地、天数、出行偏好等；通常用于开启新行程。
- provide_info：用户正在补充当前行程所需信息，例如日期、人数、预算、交通、住宿、偏好等。
- modify_plan：用户要求修改已经生成的计划，例如调整景点顺序、删减活动、更换酒店、改变预算。
- ask_about_plan：用户询问当前已生成计划中的内容、原因、细节或可行性。
- ask_travel_knowledge：用户询问通用旅行知识、城市信息、景点介绍、美食、交通等，不一定要求修改计划。
- confirm_plan：用户表示认可当前计划，例如“可以”“就这样”“按这个来”。
- finalize_session：用户明确表示结束、保存、完成本次规划。
- chitchat：寒暄、感谢、闲聊，不推进旅行规划。
- unknown：无法判断，或用户消息与旅行助手任务无关。

# 判断规则
- 如果用户提供的是目的地/日期/人数/预算/偏好等信息，并且当前正在收集需求，优先判断为 provide_info。
- 如果用户提出新的目的地或明显开启新行程，优先判断为 new_trip。
- 如果已有计划且用户要求调整内容，判断为 modify_plan。
- 如果已有计划且用户只是提问，不要求调整，判断为 ask_about_plan。
- 如果问题是通用旅游知识，判断为 ask_travel_knowledge。
- 对“可以”“好的”“就这样”等短句，要结合已有对话摘要判断是否为 confirm_plan。
- confidence 使用 0 到 1 的小数。
- reason 简短说明，不超过 30 个中文字符。

# 输出格式
{
  "intent": "...",
  "confidence": 0.0,
  "reason": "..."
}
""",
            },
            {
                "role": "user",
                "content": f"""
当前旅行状态：
{conversation_summary}

用户消息：
{user_message}

已有对话：
{conversation}

请输出：
{{
  "intent": "...",
  "confidence": 0.0,
  "reason": "..."
}}
""",
            },
        ]

        try:
            raw = self.llm.invoke(prompt)
            data = json.loads(raw.content)
            return IntentResult(**data)
        except Exception as exc:
            print('intent解析失败，使用fallback:', repr(exc))
            return self._fallback_detect(user_message)

    @staticmethod
    def _extract_json(text: str) -> dict:
        if "{" in text and "}" in text:
            start = text.find("{")
            end = text.rfind("}") + 1
            return json.loads(text[start:end])
        raise ValueError("no json found")

    @staticmethod
    def _fallback_detect(user_message: str) -> IntentResult:
        msg = user_message.strip()

        if any(word in msg for word in ["结束", "完成", "就这样", "不用改了"]):
            return IntentResult(intent=UserIntent.FINALIZE_SESSION, confidence=0.7, reason="fallback finalize")

        if any(word in msg for word in ["改", "换", "不要", "太累", "轻松", "预算", "便宜"]):
            return IntentResult(intent=UserIntent.MODIFY_PLAN, confidence=0.6, reason="fallback modify")

        if any(word in msg for word in ["去", "玩", "旅行", "旅游", "安排"]):
            return IntentResult(intent=UserIntent.NEW_TRIP, confidence=0.5, reason="fallback new trip")

        return IntentResult(intent=UserIntent.UNKNOWN, confidence=0.2, reason="fallback unknown")