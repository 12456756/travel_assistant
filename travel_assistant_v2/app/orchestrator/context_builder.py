from __future__ import annotations

from dataclasses import dataclass

from ..schemas import TripRequest


@dataclass
class TripContextBuilder:
    request: TripRequest
    memory_context: str = ""
    rag_context: str = ""

    def _prefs_text(self) -> str:
        if not self.request.preferences:
            return "无"
        return "、".join(self.request.preferences)

    def _memory_text(self) -> str:
        if not self.memory_context:
            return "无"
        return self.memory_context
    
    def _rag_text(self) -> str:
        if not self.rag_context:
            return "无"
        return self.rag_context

    def _base_trip_brief(self) -> str:
        return (
            f"城市: {self.request.city}\n"
            f"日期: {self.request.start_date} 至 {self.request.end_date}\n"
            f"天数: {self.request.travel_days}\n"
            f"交通方式: {self.request.transportation}\n"
            f"住宿偏好: {self.request.accommodation}\n"
            f"偏好: {self._prefs_text()}\n"
            f"历史记忆: {self._memory_text()}\n"
        )

    def attraction_user_message(self) -> str:
        keyword = self.request.preferences[0] if self.request.preferences else "景点"
        return (
            f"请搜索{self.request.city}与“{keyword}”相关的优质景点，返回名称、地址、建议停留时长、亮点和费用。\n"
            f"可参考旅行知识库中的攻略和避坑信息，但景点真实性、地址、坐标等以工具搜索结果为准。\n"
            f"旅行知识库参考:\n{self._rag_text()}\n"
            f"补充信息:\n{self._base_trip_brief()}"
        )

    def weather_user_message(self) -> str:
        return (
            f"请查询{self.request.city}在 {self.request.start_date} 到 {self.request.end_date} 的天气。\n"
            f"请给出按天的天气概览、出行风险、穿衣建议。\n"
            f"补充信息:\n{self._base_trip_brief()}"
        )

    def hotel_user_message(self) -> str:
        return (
            f"请推荐{self.request.city}的{self.request.accommodation}酒店候选。\n"
            f"要求：交通便利、靠近主要游览区域，给出推荐理由。\n"
            f"可参考旅行知识库中的住宿区域建议，但酒店真实性、地址、坐标等以工具搜索结果为准。\n"
            f"旅行知识库参考:\n{self._rag_text()}\n"
            f"补充信息:\n{self._base_trip_brief()}"
        )

    def planner_user_message(
        self,
        attractions: str,
        weather: str,
        hotels: str,
        working_context: str = "",
    ) -> str:
        extra = f"\n##额外要求\n{self.request.free_text_input}" if self.request.free_text_input else ""
        working_section = f"\n---\n\n## Agent协作上下文\n\n{working_context}\n" if working_context else ""

        return f"""
# 旅行规划任务

请基于以下信息，生成 {self.request.city} 的
{self.request.travel_days} 天旅行计划。

---

## 基础信息

{self._base_trip_brief()}

---

## 旅行知识库参考

{self._rag_text()}

---

## 景点信息

{attractions}

---

## 天气信息

{weather}

---

## 酒店信息

{hotels}

---

{working_section}

# 输出要求

1. 每天安排 2~3 个景点
2. 动线合理，减少往返
3. 每天包含早餐/午餐/晚餐建议
4. 每天给出住宿建议
5. 返回完整的JSON格式数据
6. 景点的经纬度坐标要真实准确
7. 优先参考旅行知识库中的攻略、避坑、住宿区域和路线建议，但景点、酒店、天气等实时信息仍以工具返回为准

{extra}
"""