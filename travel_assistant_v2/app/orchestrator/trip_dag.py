from __future__ import annotations

import asyncio
from dataclasses import dataclass
import time
from typing import Any, Dict, Sequence

from agent_mesh.DAG.base import BaseExecutor, DAGOrchestrator, NodeSpec, WorkflowContext
from ..agents.expert_bundle import TripExpertBundle
from .constants import (
    NODE_ATTRACTION,
    NODE_HOTEL,
    NODE_PLANNER,
    NODE_WEATHER,
)
from .context_builder import TripContextBuilder
from ..schemas import TripRequest
from tools.builtin.memory_tool import MemoryTool


@dataclass
class TripDagRunResult:
    outputs: Dict[str, Any]
    trace: list[dict]
    timings: Dict[str, float]


class TripNodeExecutor(BaseExecutor):
    def __init__(
        self,
        expert_bundle: TripExpertBundle,
        context_builder: TripContextBuilder,
        memory_tool: MemoryTool,
    ):
        self.bundle = expert_bundle
        self.builder = context_builder
        self.memory_tool = memory_tool

    @staticmethod
    def _snapshot_messages(agent: Any) -> list[dict]:
        value = getattr(agent, '_history', None)
        if isinstance(value, list):
            normalized: list[dict] = []
            for mes in value:
                normalized.append({
                    "role": str(mes.role),
                    "content": str(mes.content),
                })
            return normalized
        return []

    def _write_working_messages(self, node_id: str, messages: list[dict]) -> None:
        for idx, msg in enumerate(messages):
            role = msg.get("role", "") or "unknown"
            content = (msg.get("content", "") or "").strip()
            if not content:
                continue
            self.memory_tool.execute(
                action="add",
                content=f"[{node_id}][{role}][{idx}]:{content}",
                memory_type="working",
                importance=0.45,
                message_role=role,
                node_id=node_id,
                message_index=idx,
            )

    def _run_and_capture_dialogue(self, node_id: str, agent: Any, msg: str) -> str:
        before = self._snapshot_messages(agent)
        result = agent.run(msg)
        after = self._snapshot_messages(agent)

        if after and len(after) >= len(before):
            delta = after[len(before):]
            self._write_working_messages(node_id=node_id, messages=delta)
        elif after:
            self._write_working_messages(node_id=node_id, messages=after)

        return result

    def _read_working_context(self, query: str, limit: int = 3) -> str:
        return self.memory_tool.execute(
            action="search",
            query=query,
            memory_type="working",
            limit=limit,
        )

    async def _timed_run(self, context: WorkflowContext, node_id: str, fn, msg: str) -> Any:
        start = time.perf_counter()
        try:
            return await asyncio.to_thread(fn, msg)
        finally:
            elapsed = time.perf_counter() - start
            context.set_result(f"_timing__{node_id}", elapsed)

    async def execute(self, spec: NodeSpec, context: WorkflowContext) -> Any:
        if spec.node_id == NODE_ATTRACTION:
            msg = self.builder.attraction_user_message()
            return await self._timed_run(
                context,
                NODE_ATTRACTION,
                lambda user_msg: self._run_and_capture_dialogue(NODE_ATTRACTION, self.bundle.attraction_agent, user_msg),
                msg,
            )

        if spec.node_id == NODE_WEATHER:
            msg = self.builder.weather_user_message()
            return await self._timed_run(
                context,
                NODE_WEATHER,
                lambda user_msg: self._run_and_capture_dialogue(NODE_WEATHER, self.bundle.weather_agent, user_msg),
                msg,
            )

        if spec.node_id == NODE_HOTEL:
            msg = self.builder.hotel_user_message()
            return await self._timed_run(
                context,
                NODE_HOTEL,
                lambda user_msg: self._run_and_capture_dialogue(NODE_HOTEL, self.bundle.hotel_agent, user_msg),
                msg,
            )

        if spec.node_id == NODE_PLANNER:
            attractions = str(context.get_result(NODE_ATTRACTION) or "")
            weather = str(context.get_result(NODE_WEATHER) or "")
            hotels = str(context.get_result(NODE_HOTEL) or "")

            attraction_working = self._read_working_context(f"{NODE_ATTRACTION} 景点", limit=4)
            weather_working = self._read_working_context(f"{NODE_WEATHER} 天气", limit=4)
            hotel_working = self._read_working_context(f"{NODE_HOTEL} 酒店", limit=4)

            working_sections = []
            if attraction_working:
                working_sections.append(f"[景点协作]\n{attraction_working}")
            if weather_working:
                working_sections.append(f"[天气协作]\n{weather_working}")
            if hotel_working:
                working_sections.append(f"[酒店协作]\n{hotel_working}")
            working_hint = "\n\n".join(working_sections)

            msg = self.builder.planner_user_message(
                attractions=attractions,
                weather=weather,
                hotels=hotels,
                working_context=working_hint,
            )
            return await self._timed_run(
                context,
                NODE_PLANNER,
                lambda user_msg: self._run_and_capture_dialogue(NODE_PLANNER, self.bundle.planner_agent, user_msg),
                msg,
            )

        raise ValueError(f"未知节点: {spec.node_id}")


def _build_orchestrator(
    expert_bundle: TripExpertBundle,
    request: TripRequest,
    memory_tool: MemoryTool,
    memory_context: str = "",
    rag_context: str = "",
) -> tuple[DAGOrchestrator, WorkflowContext]:
    orchestrator = DAGOrchestrator()

    # 全部节点使用同一执行器，按 node_id 分发
    shared_executor = TripNodeExecutor(
        expert_bundle=expert_bundle,
        context_builder=TripContextBuilder(request=request, memory_context=memory_context, rag_context=rag_context),
        memory_tool=memory_tool,
    )

    nodes = [
        NodeSpec(node_id=NODE_ATTRACTION, node_type='agent', dependencies=[]),
        NodeSpec(node_id=NODE_WEATHER, node_type='agent', dependencies=[]),
        NodeSpec(node_id=NODE_HOTEL, node_type='agent', dependencies=[]),
        NodeSpec(node_id=NODE_PLANNER, node_type='agent', dependencies=[NODE_ATTRACTION, NODE_WEATHER, NODE_HOTEL],),
    ]

    for node in nodes:
        orchestrator.add_node(node)
    
    orchestrator.register_executor('agent', shared_executor)

    context = WorkflowContext(user_input=request.model_dump())
    return orchestrator, context


async def run_trip_dag_async(
    expert_bundle: TripExpertBundle,
    request: TripRequest,
    memory_tool: MemoryTool,
    targets: Sequence[str] = (NODE_PLANNER,),
    memory_context: str = "",
    rag_context: str = "",
) -> TripDagRunResult:
    orchestrator, context = _build_orchestrator(
        expert_bundle=expert_bundle,
        request=request,
        memory_tool=memory_tool,
        memory_context=memory_context,
        rag_context=rag_context,
    )

    total_start = time.perf_counter()
    await orchestrator.run_targets(context=context, targets=list(targets))
    total_elapsed = time.perf_counter() - total_start

    outputs = {
        node_id: context.get_result(node_id)
        for node_id in [NODE_ATTRACTION, NODE_WEATHER, NODE_HOTEL, NODE_PLANNER]
        if context.get_result(node_id) is not None
    }

    timings = {
        "total": total_elapsed,
        NODE_ATTRACTION: float(context.get_result(f"_timing__{NODE_ATTRACTION}") or 0.0),
        NODE_WEATHER: float(context.get_result(f"_timing__{NODE_WEATHER}") or 0.0),
        NODE_HOTEL: float(context.get_result(f"_timing__{NODE_HOTEL}") or 0.0),
        NODE_PLANNER: float(context.get_result(f"_timing__{NODE_PLANNER}") or 0.0),
    }
    timings["parallel_stage"] = max(timings[NODE_ATTRACTION], timings[NODE_WEATHER], timings[NODE_HOTEL])
    timings["parallel_sum"] = timings[NODE_ATTRACTION] + timings[NODE_WEATHER] + timings[NODE_HOTEL]
    timings["orchestration_overhead"] = max(0.0, timings["total"] - timings["parallel_stage"] - timings[NODE_PLANNER])

    return TripDagRunResult(outputs=outputs, trace=context.trace, timings=timings)


def run_trip_dag(
    expert_bundle: TripExpertBundle,
    request: TripRequest,
    memory_tool: MemoryTool,
    targets: Sequence[str] = (NODE_PLANNER,),
    memory_context: str = "",
    rag_context: str = "",
) -> TripDagRunResult:
    return asyncio.run(
        run_trip_dag_async(
            expert_bundle=expert_bundle,
            request=request,
            memory_tool=memory_tool,
            targets=targets,
            memory_context=memory_context,
            rag_context=rag_context,
        )
    )
