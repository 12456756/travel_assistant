from __future__ import annotations
import json
import os
import sys
from pathlib import Path
from typing import Any, Dict, Optional

from dotenv import load_dotenv
load_dotenv()

# 允许直接用 python travel_assistant_v2/scripts/demo_conversation.py 运行
PROJECT_ROOT = Path(__file__).resolve().parents[2]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from travel_assistant_v2.app.conversion.orchestrator import ConversationOrchestrator
from travel_assistant_v2.app.conversion.redis_session_store import RedisSessionStore
from travel_assistant_v2.app.tools.redis_tool import RedisTool



def print_round_result(result: Dict[str, Any], show_debug: bool = True) -> None:
    """打印本轮 assistant 回复；可选打印调试状态。"""
    print("\nAssistant:")
    print(result.get("message", ""))
    if not show_debug:
        return
    print("\n--- Debug State ---")
    print(f"stage: {result.get('stage')}")
    print(f"intent: {result.get('intent', {}).get('intent')}")
    print(f"decision: {result.get('decision', {}).get('action')}")
    print(f"pending_fields: {result.get('pending_fields')}")
    print(f"finalized: {result.get('finalized')}")
    draft = result.get("draft") or {}
    compact_draft = {
        "city": draft.get("city"),
        "start_date": draft.get("start_date"),
        "end_date": draft.get("end_date"),
        "travel_days": draft.get("travel_days"),
        "transportation": draft.get("transportation"),
        "accommodation": draft.get("accommodation"),
        "preferences": draft.get("preferences"),
        "free_text_input": draft.get("free_text_input"),
    }
    print("draft:")
    print(json.dumps(compact_draft, ensure_ascii=False, indent=2))
    latest_plan = result.get("latest_plan")
    print(f"latest_plan_exists: {latest_plan is not None}")
    print(f"plan_versions_count: {len(result.get('plan_versions') or [])}")
    print("-------------------")


def print_help() -> None:
    print("\n可用命令：")
    print("  /help      查看帮助")
    print("  /debug     开启/关闭调试信息")
    print("  /state     从 Redis 读取并打印当前会话状态摘要")
    print("  /reset     删除当前 Redis 会话状态，重新开始")
    print("  /exit      退出")
    print("\n其他任意输入都会作为用户消息发给旅行助手。\n")


def print_loaded_state(session_store: RedisSessionStore, user_id: str, session_id: str) -> None:
    state = session_store.load(user_id=user_id, session_id=session_id)
    print("\n--- Redis Session State ---")
    if not state:
        print("当前 Redis 中没有这个会话。")
        print("---------------------------")
        return
    print(f"user_id: {state.user_id}")
    print(f"session_id: {state.session_id}")
    print(f"stage: {state.stage}")
    print(f"finalized: {state.finalized}")
    print(f"messages_count: {len(state.messages)}")
    print(f"plan_versions_count: {len(state.plan_versions)}")
    print(f"latest_plan_exists: {state.latest_plan is not None}")
    print("draft:")
    print(json.dumps(state.draft.model_dump(mode="json"), ensure_ascii=False, indent=2))
    print("---------------------------")


def prompt_with_default(label: str, default: str) -> str:
    value = input(f"{label} [{default}]: ").strip()
    return value or default


def main() -> None:
    """命令行交互式多轮对话 demo。
    运行前确保：
    1. Redis Docker 容器已启动
    2. REDIS_URL 正确，例如 redis://localhost:6379/0
    3. LLM 相关环境变量已配置，否则意图识别/规划可能失败
    """
    os.environ.setdefault("REDIS_URL", "redis://localhost:6379/0")
    os.environ.setdefault("TRAVEL_SESSION_TTL_SECONDS", "604800")
    redis_tool = RedisTool()
    print(f"REDIS_URL: {redis_tool.redis_url}")
    print(f"Redis ping: {redis_tool.ping()}")

    user_id = prompt_with_default("请输入 user_id", "demo_user")
    session_id = prompt_with_default("请输入 session_id", "demo_session")
    session_store = RedisSessionStore(redis_tool=redis_tool)
    orchestrator = ConversationOrchestrator(session_store=session_store)
    show_debug = True
    print("\n旅行助手交互 demo 已启动。")
    print("直接输入你的旅行需求即可，例如：我想去杭州玩三天，喜欢美食和历史文化。")
    print_help()

    while True:
        try:
            message = input("\nYou: ").strip()
        except (KeyboardInterrupt, EOFError):
            print("\n已退出。")
            break
        if not message:
            continue
        if message == "/exit":
            print("已退出。")
            break
        if message == "/help":
            print_help()
            continue
        if message == "/debug":
            show_debug = not show_debug
            print(f"调试信息已{'开启' if show_debug else '关闭'}。")
            continue

        if message == "/state":
            print_loaded_state(session_store, user_id, session_id)
            continue
        if message == "/reset":
            deleted = session_store.delete(user_id=user_id, session_id=session_id)
            print("当前会话已删除。" if deleted else "当前 Redis 中没有可删除的会话。")
            continue
        try:
            result = orchestrator.chat(
                user_id=user_id,
                session_id=session_id,
                message=message,
            )
        except Exception as exc:
            print("\n调用旅行助手失败：")
            print(str(exc))
            continue

        print_round_result(result, show_debug=show_debug)


if __name__ == "__main__":
    main()