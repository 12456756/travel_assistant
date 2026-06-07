import asyncio
import uuid
import logging
from datetime import datetime
from typing import Optional, Dict, Any
from fastapi import FastAPI, BackgroundTasks, HTTPException
from pydantic import BaseModel, Field

# --- 配置日志 ---
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s - [%(levelname)s] - %(message)s"
)
logger = logging.getLogger("AgentMesh-API")

app = FastAPI(
    title="旅行规划",
    description="根据天气、路程、酒店与预算进行旅行规划",
    version="0.1.0"
)

# --- 数据模型 (API 契约) ---
class TaskRequest(BaseModel):
    query: str = Field(..., description="用户的提问或任务指令")
    # 未来可以在这里扩展: priority, tenant_id, session_id 等

class TaskSubmitResponse(BaseModel):
    task_id: str
    status: str
    message: str

class TaskStatusResponse(BaseModel):
    task_id: str
    status: str  # pending, running, completed, failed
    created_at: str
    updated_at: str
    result: Optional[Any] = None
    error: Optional[str] = None

# --- 内存状态存储 (Stage 0 临时方案，替代 Redis/DB) ---
# 格式: { "uuid": {"status": "...", "result": "...", ...} }
_TASK_STORE: Dict[str, Dict[str, Any]] = {}


# --- 模拟 Agent 核心执行逻辑 (后台任务) ---
async def mock_agent_execution(task_id: str, query: str):
    """模拟 Agent 处理任务的过程"""
    try:
        # 1. 状态更新为执行中
        _TASK_STORE[task_id]["status"] = "running"
        _TASK_STORE[task_id]["updated_at"] = datetime.now().isoformat()
        logger.info(f"Task {task_id} started running. Query: {query}")

        # 2. 模拟 LLM 或 Agent 网络的耗时操作 (例如网络请求、生成、RAG检索等)
        # 这里用 asyncio.sleep 模拟耗时 5 秒
        await asyncio.sleep(5)
        
        # 3. 模拟执行结果
        mock_result = {
            "answer": f"这是对 '{query}' 的模拟回答",
            "steps": ["检索知识库", "调用工具", "生成总结"] # 预留给 Trace 的坑位
        }

        # 4. 状态更新为已完成
        _TASK_STORE[task_id]["status"] = "completed"
        _TASK_STORE[task_id]["result"] = mock_result
        _TASK_STORE[task_id]["updated_at"] = datetime.now().isoformat()
        logger.info(f"Task {task_id} completed successfully.")

    except Exception as e:
        # 5. 异常处理：状态更新为失败
        _TASK_STORE[task_id]["status"] = "failed"
        _TASK_STORE[task_id]["error"] = str(e)
        _TASK_STORE[task_id]["updated_at"] = datetime.now().isoformat()
        logger.error(f"Task {task_id} failed: {e}")


# --- API 路由 ---

@app.post("/tasks", response_model=TaskSubmitResponse)
async def submit_task(request: TaskRequest, background_tasks: BackgroundTasks):
    """
    提交一个 Agent 任务 (异步)
    """
    task_id = str(uuid.uuid4())
    now = datetime.now().isoformat()
    
    # 初始化任务状态
    _TASK_STORE[task_id] = {
        "status": "pending",
        "created_at": now,
        "updated_at": now,
        "result": None,
        "error": None
    }
    
    # 将实际的 Agent 运行逻辑扔进后台任务队列，立刻给客户端返回 ID
    background_tasks.add_task(mock_agent_execution, task_id, request.query)
    
    logger.info(f"Task {task_id} accepted and queued.")
    
    return TaskSubmitResponse(
        task_id=task_id,
        status="pending",
        message="Task accepted and queued for processing."
    )


@app.get("/tasks/{task_id}", response_model=TaskStatusResponse)
async def get_task_status(task_id: str):
    """
    查询任务状态与结果
    """
    task_info = _TASK_STORE.get(task_id)
    if not task_info:
        raise HTTPException(status_code=404, detail="Task not found")
        
    return TaskStatusResponse(
        task_id=task_id,
        **task_info
    )
