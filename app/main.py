"""FastAPI 后端：知识库入库、检索、问答。"""

from __future__ import annotations

import logging
from pathlib import Path
from typing import List, Optional

from fastapi import FastAPI, File, HTTPException, UploadFile
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from . import config
from .extract import ExtractError, extract_text
from .rag_engine import engine

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
logger = logging.getLogger("rag")

BASE_DIR = Path(__file__).resolve().parent.parent
STATIC_DIR = BASE_DIR / "static"

app = FastAPI(title="RAG 智能客服", version="1.0.0")


# ---------------- 数据模型 ----------------


class TextIn(BaseModel):
    title: Optional[str] = Field(default=None, description="文档标题，留空自动命名")
    content: str = Field(..., description="要入库的文本内容")


class ChatIn(BaseModel):
    question: str
    top_k: Optional[int] = None


class SourceItem(BaseModel):
    text: str
    source: str
    score: float


class ChatOut(BaseModel):
    answer: str
    contexts: List[SourceItem]


# ---------------- 页面 ----------------


@app.get("/")
def index() -> FileResponse:
    return FileResponse(STATIC_DIR / "index.html")


app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")


# ---------------- 接口 ----------------


@app.get("/api/health")
def health() -> dict:
    return {"ok": True, **engine.stats()}


@app.get("/api/kb")
def list_kb() -> dict:
    sources = engine.list_sources()
    return {"sources": sources, **engine.stats()}


@app.post("/api/kb/text")
def add_text(payload: TextIn) -> dict:
    content = (payload.content or "").strip()
    if not content:
        raise HTTPException(status_code=400, detail="请先输入要入库的文本内容")

    title = (payload.title or "").strip()
    if not title:
        title = f"粘贴文本-{len(engine.list_sources()) + 1}"
    if not title.endswith(".txt"):
        title = f"{title}.txt"

    try:
        result = engine.ingest(title, content)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception as exc:  # noqa: BLE001
        logger.exception("文本入库失败")
        raise HTTPException(status_code=500, detail=f"入库失败：{exc}") from exc

    logger.info("文本入库成功：%s（%s 块）", title, result["chunks"])
    return {"ok": True, **result}


@app.post("/api/kb/upload")
async def upload(file: UploadFile = File(...)) -> dict:
    filename = file.filename or "未命名文件"
    data = await file.read()

    try:
        text = extract_text(filename, data)
    except ExtractError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    if not text.strip():
        raise HTTPException(status_code=400, detail="文件里没有解析到任何文字内容")

    try:
        result = engine.ingest(filename, text)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception as exc:  # noqa: BLE001
        logger.exception("文件入库失败")
        raise HTTPException(status_code=500, detail=f"入库失败：{exc}") from exc

    logger.info("文件入库成功：%s（%s 块）", filename, result["chunks"])
    return {"ok": True, **result}


@app.delete("/api/kb")
def clear_kb() -> dict:
    engine.clear()
    return {"ok": True, "message": "知识库已清空"}


@app.post("/api/chat", response_model=ChatOut)
def chat(payload: ChatIn) -> ChatOut:
    question = (payload.question or "").strip()
    if not question:
        raise HTTPException(status_code=400, detail="请输入你的问题")

    try:
        contexts = engine.retrieve(question, payload.top_k or config.FINAL_TOP_K)
    except Exception as exc:  # noqa: BLE001
        logger.exception("检索失败")
        raise HTTPException(status_code=500, detail=f"检索失败：{exc}") from exc

    try:
        answer = engine.answer(question, contexts)
    except RuntimeError as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc
    except Exception as exc:  # noqa: BLE001
        logger.exception("生成回答失败")
        raise HTTPException(status_code=502, detail=f"大模型调用失败：{exc}") from exc

    return ChatOut(
        answer=answer,
        contexts=[SourceItem(**c) for c in contexts],
    )
