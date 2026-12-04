"""RAG 引擎：文档切块 → 向量化 → Chroma 检索 → 重排 → GLM 生成回答。"""

from __future__ import annotations

import threading
import uuid
from typing import Any, Dict, List

import chromadb
from openai import OpenAI
from sentence_transformers import CrossEncoder, SentenceTransformer

from . import config

SYSTEM_PROMPT = (
    "你是一名专业、耐心的企业智能客服。"
    "请严格依据【参考资料】回答客户问题；资料中没有的信息不要编造，"
    "如果资料确实无法回答，就礼貌说明并建议客户联系人工客服。"
    "回答使用简体中文，条理清晰，必要时用分点列出。"
)


class RagEngine:
    """线程安全的全局单例（模型加载很重，只做一次）。"""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._embedder: SentenceTransformer | None = None
        self._reranker: CrossEncoder | None = None

        self._client = chromadb.PersistentClient(path=str(config.CHROMA_DIR))
        self._collection = self._client.get_or_create_collection(
            name="knowledge",
            metadata={"hnsw:space": "cosine"},
        )

        self._llm = (
            OpenAI(api_key=config.LLM_API_KEY, base_url=config.LLM_BASE_URL)
            if config.LLM_API_KEY
            else None
        )

    # ---------- 模型懒加载 ----------

    @property
    def embedder(self) -> SentenceTransformer:
        if self._embedder is None:
            with self._lock:
                if self._embedder is None:
                    self._embedder = SentenceTransformer(config.EMBED_MODEL)
        return self._embedder

    @property
    def reranker(self) -> CrossEncoder | None:
        if not config.ENABLE_RERANK:
            return None
        if self._reranker is None:
            with self._lock:
                if self._reranker is None:
                    self._reranker = CrossEncoder(config.RERANK_MODEL)
        return self._reranker

    # ---------- 切块 ----------

    @staticmethod
    def chunk_text(text: str) -> List[str]:
        """按段落聚合切块，超长段落再按窗口滑切。"""
        text = text.replace("\r\n", "\n").replace("\r", "\n")
        paragraphs = [p.strip() for p in text.split("\n") if p.strip()]

        chunks: List[str] = []
        buf = ""
        for p in paragraphs:
            if len(p) > config.CHUNK_SIZE:
                if buf:
                    chunks.append(buf)
                    buf = ""
                step = max(1, config.CHUNK_SIZE - config.CHUNK_OVERLAP)
                for i in range(0, len(p), step):
                    piece = p[i : i + config.CHUNK_SIZE]
                    if piece.strip():
                        chunks.append(piece.strip())
                    if i + config.CHUNK_SIZE >= len(p):
                        break
                continue

            if len(buf) + len(p) + 1 <= config.CHUNK_SIZE:
                buf = f"{buf}\n{p}" if buf else p
            else:
                if buf:
                    chunks.append(buf)
                buf = p

        if buf:
            chunks.append(buf)
        return [c for c in chunks if len(c.strip()) >= 2]

    # ---------- 入库 ----------

    def ingest(self, name: str, text: str) -> Dict[str, Any]:
        chunks = self.chunk_text(text)
        if not chunks:
            raise ValueError("内容为空，或切块后没有有效文本")

        vectors = self.embedder.encode(chunks, normalize_embeddings=True).tolist()

        with self._lock:
            # 同名文档重复上传 → 覆盖旧数据
            try:
                self._collection.delete(where={"source": name})
            except Exception:
                pass

            self._collection.add(
                ids=[str(uuid.uuid4()) for _ in chunks],
                documents=chunks,
                embeddings=vectors,
                metadatas=[{"source": name} for _ in chunks],
            )

        return {"source": name, "chars": len(text), "chunks": len(chunks)}

    # ---------- 检索 ----------

    def retrieve(self, question: str, top_k: int | None = None) -> List[Dict[str, Any]]:
        if self._collection.count() == 0:
            return []

        query_vec = self.embedder.encode([question], normalize_embeddings=True).tolist()
        res = self._collection.query(
            query_embeddings=query_vec,
            n_results=min(config.RECALL_TOP_K, max(1, self._collection.count())),
            include=["documents", "metadatas", "distances"],
        )

        docs = res["documents"][0]
        metas = res["metadatas"][0]
        dists = res["distances"][0]

        candidates = [
            {
                "text": doc,
                "source": (meta or {}).get("source", "未知来源"),
                "score": round(1.0 - float(dist), 4),
            }
            for doc, meta, dist in zip(docs, metas, dists)
        ]

        limit = top_k or config.FINAL_TOP_K

        reranker = self.reranker
        if reranker is not None and len(candidates) > 1:
            pairs = [(question, c["text"]) for c in candidates]
            scores = reranker.predict(pairs)
            for c, s in zip(candidates, scores):
                c["rerank"] = round(float(s), 4)
            candidates.sort(key=lambda x: x["rerank"], reverse=True)

        return candidates[:limit]

    # ---------- 生成 ----------

    def answer(self, question: str, contexts: List[Dict[str, Any]]) -> str:
        if self._llm is None:
            raise RuntimeError("未配置 LLM_API_KEY，请检查 .env 文件")

        if contexts:
            ref_block = "\n\n".join(
                f"[片段{i + 1}｜来源：{c['source']}]\n{c['text']}"
                for i, c in enumerate(contexts)
            )
        else:
            ref_block = "（知识库中暂未检索到相关内容）"

        user_prompt = (
            f"【参考资料】\n{ref_block}\n\n"
            f"【客户问题】\n{question}\n\n"
            "请依据参考资料作答。"
        )

        resp = self._llm.chat.completions.create(
            model=config.LLM_MODEL,
            messages=[
                {"role": "system", "content": SYSTEM_PROMPT},
                {"role": "user", "content": user_prompt},
            ],
            temperature=0.3,
        )
        return resp.choices[0].message.content or ""

    # ---------- 知识库管理 ----------

    def list_sources(self) -> List[Dict[str, Any]]:
        data = self._collection.get(include=["metadatas"])
        counter: Dict[str, int] = {}
        for meta in data.get("metadatas") or []:
            src = (meta or {}).get("source", "未知来源")
            counter[src] = counter.get(src, 0) + 1
        return [
            {"source": k, "chunks": v} for k, v in sorted(counter.items())
        ]

    def clear(self) -> None:
        with self._lock:
            existing = self._collection.get(include=[])
            ids = existing.get("ids") or []
            if ids:
                self._collection.delete(ids=ids)

    def stats(self) -> Dict[str, Any]:
        return {
            "chunks": self._collection.count(),
            "documents": len(self.list_sources()),
            "llm_model": config.LLM_MODEL,
            "embed_model": config.EMBED_MODEL,
            "rerank_enabled": config.ENABLE_RERANK,
        }


engine = RagEngine()
