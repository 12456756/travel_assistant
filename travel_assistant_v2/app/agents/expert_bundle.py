from __future__ import annotations

from dataclasses import dataclass

from agents.Simple_agent import Simpleagent
from core import Config, HelloAgentLLM
from tools import ToolRegistry, MCPTool
from .agent_system_prompt import ATTRACTION_AGENT_PROMPT, WEATHER_AGENT_PROMPT, HOTEL_AGENT_PROMPT, PLANNER_AGENT_PROMPT
from ..config import get_settings


_setting = None

@dataclass
class TripExpertBundle:
    attraction_agent: Simpleagent
    weather_agent: Simpleagent
    hotel_agent: Simpleagent
    planner_agent: Simpleagent


def _build_shared_llm() -> HelloAgentLLM:
    return HelloAgentLLM()


def _build_shared_registry() -> ToolRegistry:
    toolregistry = ToolRegistry()

    global _setting
    _setting = get_settings()

    amap_tool = MCPTool(
        name="amap",
        description="高德地图服务",
        server_command=["C:/ana/anaconda/envs/pytorch/python.exe", "-m", "amap_mcp_server"],
        env={"AMAP_MAPS_API_KEY": _setting.amap_api_key},
        auto_expand=True
    )

    toolregistry.register_tool(amap_tool)

    return toolregistry


def build_default_expert_bundle() -> TripExpertBundle:
    llm = _build_shared_llm()
    registry = _build_shared_registry()
    cfg = Config()

    attraction_agent = Simpleagent(
        name="attraction_agent",
        llm=llm,
        config=cfg,
        tool_registry=registry,
        system_prompt=ATTRACTION_AGENT_PROMPT,
        enable_tool_calling=True,
    )
    weather_agent = Simpleagent(
        name="weather_agent",
        llm=llm,
        config=cfg,
        tool_registry=registry,
        system_prompt=WEATHER_AGENT_PROMPT,
        enable_tool_calling=True,
    )
    hotel_agent = Simpleagent(
        name="hotel_agent",
        llm=llm,
        config=cfg,
        tool_registry=registry,
        system_prompt=HOTEL_AGENT_PROMPT,
        enable_tool_calling=True,
    )
    planner_agent = Simpleagent(
        name="planner_agent",
        llm=llm,
        config=cfg,
        tool_registry=registry,
        system_prompt=PLANNER_AGENT_PROMPT,
        enable_tool_calling=True,
    )

    return TripExpertBundle(
        attraction_agent=attraction_agent,
        weather_agent=weather_agent,
        hotel_agent=hotel_agent,
        planner_agent=planner_agent,
    )

if __name__ == "__main__":
    registry = _build_shared_registry()