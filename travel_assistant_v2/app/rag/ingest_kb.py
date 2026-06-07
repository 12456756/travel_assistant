from __future__ import annotations

import argparse
from pathlib import Path
from typing import Iterable

from .service import DEFAULT_TRAVEL_RAG_KB_DIR, DEFAULT_TRAVEL_RAG_NAMESPACE, TravelRAGService


SUPPORTED_FILE_SUFFIXES = {
    ".pdf",
    ".docx",
    ".doc",
    ".xlsx",
    ".xls",
    ".pptx",
    ".ppt",
    ".md",
    ".txt",
    ".html",
    ".htm",
    ".csv",
    ".json",
}


def iter_kb_files(kb_dir: Path) -> Iterable[Path]:
    for path in kb_dir.rglob("*"):
        if path.is_file() and path.suffix.lower() in SUPPORTED_FILE_SUFFIXES:
            yield path


def ingest_kb_dir(
    kb_dir: str | Path = DEFAULT_TRAVEL_RAG_KB_DIR,
    namespace: str = DEFAULT_TRAVEL_RAG_NAMESPACE,
) -> str:
    kb_path = Path(kb_dir)
    kb_path.mkdir(parents=True, exist_ok=True)

    files = list(iter_kb_files(kb_path))
    if not files:
        return f"未发现可导入文档: {kb_path}"

    rag_service = TravelRAGService(namespace=namespace, knowledge_base_path=kb_path)
    result = rag_service.ingest_documents(files)
    stats = rag_service.stats()

    return f"{result}\n\n当前知识库状态:\n{stats}"


def main() -> None:
    parser = argparse.ArgumentParser(description="Ingest travel assistant RAG documents.")
    parser.add_argument(
        "--kb-dir",
        default=str(DEFAULT_TRAVEL_RAG_KB_DIR),
        help="Directory containing RAG documents.",
    )
    parser.add_argument(
        "--namespace",
        default=DEFAULT_TRAVEL_RAG_NAMESPACE,
        help="RAG namespace.",
    )
    args = parser.parse_args()

    print(ingest_kb_dir(kb_dir=args.kb_dir, namespace=args.namespace))


if __name__ == "__main__":
    main()