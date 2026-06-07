from __future__ import annotations

import json
from datetime import datetime
from typing import Any, Dict, List, Optional, Sequence
from dotenv import load_dotenv
load_dotenv()

from ..schemas import TripRequest, TripPlan
from .constants import DEFAULT_TARGETS, NODE_PLANNER
from .trip_dag import run_trip_dag, TripDagRunResult
from ..agents.expert_bundle import TripExpertBundle, build_default_expert_bundle
from tools.builtin.memory_tool import MemoryTool
from ..rag import TravelRAGService


class TravelAssistantPipeline:
    """travel_assistant_v2 主入口：DAG 编排 + 可扩展能力槽位。"""

    def __init__(
        self,
        expert_bundle: Optional[TripExpertBundle] = None,
        rag_service: Optional[TravelRAGService] = None,
        record_memory: bool = True,
    ):
        self.expert_bundle = expert_bundle or build_default_expert_bundle()
        self.rag_service = rag_service or TravelRAGService()
        self.record_memory = record_memory

    def run(
        self,
        request: TripRequest,
        targets: Sequence[str] = DEFAULT_TARGETS,
        memory_tool: Optional[MemoryTool] = None,
        rag_service: Optional[TravelRAGService] = None,
    ) -> Dict[str, Any]:
        
        resolved_memory_tool = memory_tool or self._resolve_memory_tool(request.user_id, request.session_id)
        resolved_rag_service = rag_service or self.rag_service
        session_id = request.session_id or f"session_{datetime.now().strftime('%Y%m%d_%H%M%S')}"

        memory_context = self._search_memory_context(resolved_memory_tool, request)
        rag_context = self._search_rag_context(resolved_rag_service, request)

        dag_result: TripDagRunResult = run_trip_dag(
            expert_bundle=self.expert_bundle,
            request=request,
            memory_tool=resolved_memory_tool,
            targets=targets,
            memory_context=memory_context,
            rag_context=rag_context,
        )

        planner_output = dag_result.outputs.get(NODE_PLANNER, "")
        parsed = self._parse_response(planner_output)

        if self.record_memory:
            self._record_run_memories(
                memory_tool=resolved_memory_tool,
                request=request,
                planner_output=planner_output,
                parsed_plan=parsed,
            )

        return {
            "request": request.model_dump(),
            "targets": list(targets),
            "outputs": dag_result.outputs,
            "timings": dag_result.timings,
            "planner_parsed": parsed.model_dump(),
            "memory": {
                "user_id": request.user_id,
                "session_id": session_id,
                "context_used": bool(memory_context),
                "injected_memory_tool": memory_tool is not None,
            },
            "rag": {
                "context_used": bool(rag_context),
                "injected_rag_service": rag_service is not None,
                "namespace": resolved_rag_service.namespace,
            },
        }

    @staticmethod
    def _parse_response(response: str) -> TripPlan:
        """
        解析Agent响应
        
        Args:
            response: Agent响应文本
            request: 原始请求
            
        Returns:
            旅行计划
        """
        try:
            # 尝试从响应中提取JSON
            # 查找JSON代码块
            if "```json" in response:
                json_start = response.find("```json") + 7
                json_end = response.find("```", json_start)
                json_str = response[json_start:json_end].strip()
            elif "```" in response:
                json_start = response.find("```") + 3
                json_end = response.find("```", json_start)
                json_str = response[json_start:json_end].strip()
            elif "{" in response and "}" in response:
                # 直接查找JSON对象
                json_start = response.find("{")
                json_end = response.rfind("}") + 1
                json_str = response[json_start:json_end]
            else:
                raise ValueError("响应中未找到JSON数据")
            
            # 解析JSON
            data = json.loads(json_str)
            
            # 转换为TripPlan对象
            trip_plan = TripPlan(**data)
            
            return trip_plan
            
        except Exception as e:
            print(f"⚠️  解析响应失败: {str(e)}")
            return e

    @staticmethod
    def _search_rag_context(rag_service: TravelRAGService, request: TripRequest) -> str:
        try:
            return rag_service.retrieve_context(request=request, limit=5, max_chars=2200)
        except Exception as exc:
            print(f"⚠️  RAG 检索失败: {str(exc)}")
            return ""

    def _resolve_memory_tool(self, user_id: str, session_id: str) -> MemoryTool:
        return MemoryTool(user_id=user_id, session_id=session_id, memory_types=["working", "episodic"])

    @staticmethod
    def _search_memory_context(memory_tool: MemoryTool, request: TripRequest) -> str:
        query = " ".join(
            [
                request.city,
                request.accommodation,
                " ".join(request.preferences) if request.preferences else "",
                request.free_text_input or "",
            ]
        ).strip()

        if not query:
            return ""

        return memory_tool.execute(
            action="search",
            query=query,
            memory_types=["episodic"],
            limit=5,
        )

    @classmethod
    def _record_run_memories(
        cls,
        memory_tool: MemoryTool,
        request: TripRequest,
        planner_output: str,
        parsed_plan: Optional[TripPlan],
    ) -> None:
        """任务完成后沉淀长期记忆。
        - episodic: 记录本次旅行规划事件摘要和结构化上下文。
        - semantic: 记录用户长期偏好的候选事实，不保存完整规划结果。
        """

        episode_summary = cls._build_episode_summary(request, parsed_plan, planner_output)
        episode_context = cls._build_episode_context(request)
        episode_outcome = cls._build_episode_outcome(parsed_plan, planner_output)

        memory_tool.execute(
            action="add",
            content=episode_summary,
            memory_type="episodic",
            importance=0.75,
            context=episode_context,
            outcome=episode_outcome,
            participants=["trip_attraction", "trip_weather", "trip_hotel", "trip_planner"],
            tags=["travel_plan", request.city, *request.preferences],
            source="travel_assistant_v2",
        )

    @classmethod
    def _build_episode_summary(
        cls,
        request: TripRequest,
        parsed_plan: Optional[TripPlan],
        planner_output: str,
    ) -> str:
        preference_text = "、".join(request.preferences) if request.preferences else "无"
        if parsed_plan:
            attraction_names = cls._extract_attraction_names(parsed_plan, limit=8)
            hotel_names = cls._extract_hotel_names(parsed_plan, limit=3)
            budget_total = parsed_plan.budget.total if parsed_plan.budget else None
            parts = [
                f"完成一次{request.city}旅行规划。",
                f"用户计划 {request.start_date} 至 {request.end_date} 出行，天数={request.travel_days}。",
                f"交通方式={request.transportation}，住宿偏好={request.accommodation}，偏好={preference_text}。",
            ]
            if request.free_text_input:
                parts.append(f"额外要求={request.free_text_input}。")
            if hotel_names:
                parts.append(f"推荐住宿包括：{'、'.join(hotel_names)}。")
            if attraction_names:
                parts.append(f"核心景点包括：{'、'.join(attraction_names)}。")
            if budget_total is not None:
                parts.append(f"预算总计约 {budget_total} 元。")
            if parsed_plan.overall_suggestions:
                parts.append(f"总体建议：{parsed_plan.overall_suggestions[:300]}")
            return "".join(parts)
        
        return (
            f"完成一次{request.city}旅行规划。用户计划 {request.start_date} 至 {request.end_date} 出行，"
            f"天数={request.travel_days}，交通方式={request.transportation}，住宿偏好={request.accommodation}，"
            f"偏好={preference_text}，额外要求={request.free_text_input or '无'}。"
            f"规划摘要：{planner_output[:800]}"
        )
    
    @staticmethod
    def _build_episode_context(request: TripRequest) -> Dict[str, Any]:
        return {
            "city": request.city,
            "start_date": request.start_date,
            "end_date": request.end_date,
            "travel_days": request.travel_days,
            "transportation": request.transportation,
            "accommodation": request.accommodation,
            "preferences": request.preferences,
            "free_text_input": request.free_text_input or "",
        }

    @classmethod
    def _build_episode_outcome(
        cls,
        parsed_plan: Optional[TripPlan],
        planner_output: str,
    ) -> Dict[str, Any]:
        if not parsed_plan:
            return {
                "status": "completed_unparsed",
                "raw_summary": planner_output[:800],
            }
        return {
            "status": "completed",
            "city": parsed_plan.city,
            "start_date": parsed_plan.start_date,
            "end_date": parsed_plan.end_date,
            "days_count": len(parsed_plan.days),
            "hotel_names": cls._extract_hotel_names(parsed_plan, limit=5),
            "attraction_names": cls._extract_attraction_names(parsed_plan, limit=12),
            "budget_total": parsed_plan.budget.total if parsed_plan.budget else None,
            "overall_suggestions": parsed_plan.overall_suggestions[:500] if parsed_plan.overall_suggestions else "",
        }
    
    @staticmethod
    def _extract_hotel_names(plan: TripPlan, limit: int = 5) -> List[str]:
        names: List[str] = []
        for day in plan.days:
            if day.hotel and day.hotel.name and day.hotel.name not in names:
                names.append(day.hotel.name)
            if len(names) >= limit:
                break
        return names

    @staticmethod
    def _extract_attraction_names(plan: TripPlan, limit: int = 10) -> List[str]:
        names: List[str] = []
        for day in plan.days:
            for attraction in day.attractions:
                if attraction.name and attraction.name not in names:
                    names.append(attraction.name)
                if len(names) >= limit:
                    return names
        return names
