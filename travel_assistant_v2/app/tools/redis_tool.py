from __future__ import annotations

import json
import os
from typing import Any, Dict, List, Optional

import redis

from tools.base import Tool, ToolParameter


class RedisTool(Tool):
    """Redis 工具封装。

    用于 session 状态、临时缓存、计划版本等持久化存储。
    这个工具主要供系统内部调用，不建议直接注册给旅行规划 agent。
    """

    def __init__(
        self,
        redis_url: Optional[str] = None,
        key_prefix: str = "travel_assistant_v2",
        decode_responses: bool = True,
    ):
        super().__init__(
            name="redis",
            description="Redis key-value storage tool for session and cache management.",
        )
        self.redis_url = redis_url or os.getenv("REDIS_URL", "redis://localhost:6379/0")
        self.key_prefix = key_prefix.rstrip(":")
        self.client = redis.Redis.from_url(
            self.redis_url,
            decode_responses=decode_responses,
        )

    def _key(self, key: str) -> str:
        key = key.lstrip(":")
        return f"{self.key_prefix}:{key}"

    def get_parameters(self) -> List[ToolParameter]:
        return [
            ToolParameter(
                name="action",
                type="string",
                description="操作类型：get, set, delete, exists, expire, ttl, keys",
                required=True,
            ),
            ToolParameter(
                name="key",
                type="string",
                description="Redis key",
                required=False,
            ),
            ToolParameter(
                name="value",
                type="object",
                description="要保存的值",
                required=False,
            ),
            ToolParameter(
                name="ttl",
                type="integer",
                description="过期时间，单位秒",
                required=False,
            ),
            ToolParameter(
                name="pattern",
                type="string",
                description="keys 查询模式",
                required=False,
            ),
        ]

    def run(self, parameters: Dict[str, Any]) -> str:
        action = parameters.get("action")

        try:
            if action == "get":
                return self.get(parameters["key"])

            if action == "set":
                self.set(
                    key=parameters["key"],
                    value=parameters.get("value"),
                    ttl=parameters.get("ttl"),
                )
                return "OK"

            if action == "delete":
                deleted = self.delete(parameters["key"])
                return str(deleted)

            if action == "exists":
                return str(self.exists(parameters["key"]))

            if action == "expire":
                result = self.expire(parameters["key"], int(parameters["ttl"]))
                return str(result)

            if action == "ttl":
                return str(self.ttl(parameters["key"]))

            if action == "keys":
                pattern = parameters.get("pattern", "*")
                return json.dumps(self.keys(pattern), ensure_ascii=False)

            return f"Unsupported Redis action: {action}"

        except Exception as exc:
            return f"RedisTool error: {str(exc)}"

    def get(self, key: str) -> Optional[str]:
        return self.client.get(self._key(key))

    def get_json(self, key: str) -> Optional[Dict[str, Any]]:
        raw = self.get(key)
        if not raw:
            return None
        return json.loads(raw)

    def set(self, key: str, value: Any, ttl: Optional[int] = None) -> None:
        redis_key = self._key(key)
        if isinstance(value, str):
            payload = value
        else:
            payload = json.dumps(value, ensure_ascii=False)

        if ttl and ttl > 0:
            self.client.set(redis_key, payload, ex=ttl)
        else:
            self.client.set(redis_key, payload)

    def set_json(self, key: str, value: Dict[str, Any], ttl: Optional[int] = None) -> None:
        self.set(key=key, value=value, ttl=ttl)

    def delete(self, key: str) -> int:
        return int(self.client.delete(self._key(key)))

    def exists(self, key: str) -> bool:
        return bool(self.client.exists(self._key(key)))

    def expire(self, key: str, ttl: int) -> bool:
        return bool(self.client.expire(self._key(key), ttl))

    def ttl(self, key: str) -> int:
        return int(self.client.ttl(self._key(key)))

    def keys(self, pattern: str = "*") -> List[str]:
        full_pattern = self._key(pattern)
        prefix = f"{self.key_prefix}:"
        result = self.client.keys(full_pattern)
        return [item.removeprefix(prefix) for item in result]

    def ping(self) -> bool:
        return bool(self.client.ping())