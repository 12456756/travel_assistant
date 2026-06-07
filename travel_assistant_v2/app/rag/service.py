from __future__ import annotations

from dataclasses import dataclass
from typing import Iterable, Optional

from tools.builtin.rag_tool import RAGTool

from ..schemas import TripRequest


DEFAULT_TRAVEL_RAG_NAMESPACE = "travel"
DEFAULT_TRAVEL_RAG_KB_DIR = "./travel_assistant_v2/app/rag/kb_docs"


@dataclass
class TravelRAGQuery:
    """旅行知识库检索请求。"""

    city: str
    preferences: list[str]
    accommodation: str = ""
    transportation: str = ""
    free_text_input: str = ""

    def to_query_text(self) -> str:
        parts = [
            self.city,
            "旅行攻略",
            " ".join(self.preferences),
            self.accommodation,
            self.transportation,
            self.free_text_input,
        ]
        return " ".join(part for part in parts if part).strip()


class TravelRAGService:
    """travel_assistant_v2 的 RAG 适配层。

    这里不重新实现 RAG，只封装项目外已实现的 RAGTool，统一 namespace、
    查询构造和结果降噪，供 pipeline / 多轮对话层复用。
    """

    def __init__(
        self,
        rag_tool: Optional[RAGTool] = None,
        namespace: str = DEFAULT_TRAVEL_RAG_NAMESPACE,
        knowledge_base_path: str = DEFAULT_TRAVEL_RAG_KB_DIR,
        collection_name: str = "travel_assistant_v2_knowledge_base",
    ):
        self.namespace = namespace
        self.rag_tool = rag_tool or RAGTool(
            knowledge_base_path=knowledge_base_path,
            collection_name=collection_name,
            rag_namespace=namespace,
        )

    @classmethod
    def from_trip_request(
        cls,
        request: TripRequest,
        rag_tool: Optional[RAGTool] = None,
        namespace: str = DEFAULT_TRAVEL_RAG_NAMESPACE,
    ) -> "TravelRAGService":
        return cls(rag_tool=rag_tool, namespace=namespace)

    def build_query(self, request: TripRequest) -> str:
        return TravelRAGQuery(
            city=request.city,
            preferences=list(request.preferences or []),
            accommodation=request.accommodation or "",
            transportation=request.transportation or "",
            free_text_input=request.free_text_input or "",
        ).to_query_text()

    def retrieve_context(
        self,
        request: TripRequest,
        limit: int = 5,
        max_chars: int = 2200,
    ) -> str:
        """基于 TripRequest 检索旅行知识库上下文。"""
        query = self.build_query(request)
        if not query:
            return ""

        context = self.rag_tool.get_relevant_context(
            query=query,
            limit=limit,
            max_chars=max_chars,
            namespace=self.namespace,
        )
        if not context or context.startswith("获取上下文失败"):
            return ""
        return context.strip()

    def ingest_document(self, file_path: str) -> str:
        return self.rag_tool.add_document(file_path=file_path, namespace=self.namespace)

    def ingest_documents(self, file_paths: Iterable[str]) -> str:
        return self.rag_tool.add_documents_batch(list(file_paths), namespace=self.namespace)

    def ingest_text(self, text: str, document_id: Optional[str] = None) -> str:
        return self.rag_tool.add_text(text=text, namespace=self.namespace, document_id=document_id)

    def search(self, query: str, limit: int = 5) -> str:
        return self.rag_tool.search(query=query, namespace=self.namespace, limit=limit)

    def stats(self) -> str:
        return self.rag_tool.run({"action": "stats", "namespace": self.namespace})