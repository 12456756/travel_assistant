import asyncio
import time
from datetime import datetime
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import Dict, List, Any, Optional, Set


# =========================================================
# Workflow Context
# =========================================================

class WorkflowContext:
    """
    全局上下文:
    - 节点共享状态
    - memory/message/trace 都可挂这里
    """

    def __init__(self, user_input: Optional[Dict[str, Any]] = None):
        # 用户输入（只读语义）
        self.input: Dict[str, Any] = user_input or {}

        # 每个节点的输出（DAG标准化）
        self.node_outputs: Dict[str, Any] = {}

        # 跨节点共享数据（显式声明）
        self.shared: Dict[str, Any] = {}

        # trace（执行过程记录）
        self.trace: List[dict] = []

        # messages（LLM history）
        self.messages: List[dict] = []

    def set_result(self, node_id: str, result: Any):
        self.node_outputs[node_id] = result

    def get_result(self, node_id: str):
        return self.node_outputs.get(node_id)

    def put_shared(self, key: str, value: Any):
        self.shared[key] = value

    def get_shared(self, key: str):
        return self.shared.get(key)

    def add_trace(self, record: dict):
        record["timestamp"] = datetime.utcnow().isoformat()
        self.trace.append(record)

    def get_input(self, key: str, default=None):
        return self.input.get(key, default)
    

# =========================================================
# Node Specification
# =========================================================

@dataclass
class NodeSpec:
    """
    节点定义
    """
    node_id: str
    node_type: str
    dependencies: List[str] = field(default_factory=list)
    config: Dict[str, Any] = field(default_factory=dict)


# =========================================================
# Executor Interface
# =========================================================

class BaseExecutor(ABC):
    """
    所有执行器统一接口
    接收:节点与context
    输出:result
    """

    @abstractmethod
    async def execute(
        self,
        spec: NodeSpec,
        context: WorkflowContext
    ) -> Any:
        pass


# =========================================================
# DAG Orchestrator
# =========================================================

class DAGOrchestrator:

    def __init__(self):

        self.nodes: Dict[str, NodeSpec] = {}
        self.executors: Dict[str, BaseExecutor] = {}

        self.status: Dict[str, str] = {}
        self.tasks: Dict[str, asyncio.Task] = {}

    def add_node(self, spec: NodeSpec):

        self.nodes[spec.node_id] = spec

    def register_executor(
        self,
        node_type: str,
        executor: BaseExecutor
    ):
        self.executors[node_type] = executor

    def _closure_for_node(self, node_id: str, acc: Set[str]) -> None:
        """将 node_id 及其全部依赖（递归）加入 acc。"""
        if node_id in acc:
            return
        spec = self.nodes.get(node_id)
        if spec is None:
            raise KeyError(f"未知节点 id={node_id}，请先 add_node")
        for dep in spec.dependencies:
            self._closure_for_node(dep, acc)
        acc.add(node_id)

    def active_nodes_for_targets(self, targets: List[str]) -> Set[str]:
        """给定若干目标节点，返回需要实际调度的节点集合（目标 + 传递依赖）。"""
        acc: Set[str] = set()
        for t in targets:
            self._closure_for_node(t, acc)
        return acc

    async def run_targets(
        self,
        context: WorkflowContext,
        targets: List[str],
    ) -> None:
        """
        仅调度与 targets 相关的子图：每个 target 及其依赖闭包内的节点会创建任务；
        未出现在闭包内的已注册节点不会运行（便于按任务裁剪扩展节点）。
        """
        if not targets:
            raise ValueError("targets 不能为空")
        targets = list(dict.fromkeys(targets))
        active = self.active_nodes_for_targets(targets)
        self.tasks = {}
        self.status = {}
        for node_id in active:
            spec = self.nodes[node_id]
            self.status[node_id] = "pending"
            self.tasks[node_id] = asyncio.create_task(
                self._run_node(spec, context)
            )
        await asyncio.gather(*[self.tasks[t] for t in targets])

    async def _run_node(
        self,
        spec: NodeSpec,
        context: WorkflowContext
    ):

        # 等待依赖
        if spec.dependencies:
            await asyncio.gather(*[
                self.tasks[dep]
                for dep in spec.dependencies
            ])

        print(f"🚀 [{spec.node_id}] 开始执行")

        self.status[spec.node_id] = "running"

        start = time.time()

        try:

            executor = self.executors[spec.node_type]

            result = await executor.execute(spec, context)

            context.set_result(spec.node_id, result)

            self.status[spec.node_id] = "completed"

            cost = time.time() - start

            context.add_trace({
                "node": spec.node_id,
                "cost": cost,
                "status": "completed"
            })

            print(
                f"✅ [{spec.node_id}] 完成 "
                f"({cost:.2f}s)"
            )

            return result

        except Exception as e:

            self.status[spec.node_id] = "failed"

            context.add_trace({
                "node": spec.node_id,
                "status": "failed",
                "error": str(e)
            })

            raise e

    async def run(
        self,
        context: WorkflowContext,
        end_node: str
    ):
        """兼容旧 API：等价于只以 end_node 为目标运行子图。"""
        await self.run_targets(context, [end_node])
