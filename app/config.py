"""项目配置：路径、模型、API 参数集中在此。"""

import os
from pathlib import Path

from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent.parent
load_dotenv(BASE_DIR / ".env")

DATA_DIR = BASE_DIR / "data"
DATA_DIR.mkdir(parents=True, exist_ok=True)

CHROMA_DIR = DATA_DIR / "chroma"
CHROMA_DIR.mkdir(parents=True, exist_ok=True)

# ===== 大模型（OpenAI 兼容接口，默认智谱 GLM）=====
LLM_API_KEY = os.getenv("LLM_API_KEY", "")
LLM_BASE_URL = os.getenv("LLM_BASE_URL", "https://open.bigmodel.cn/api/paas/v4")
LLM_MODEL = os.getenv("LLM_MODEL", "glm-4-flash")

# ===== 向量与重排模型（本地运行，首次需联网下载）=====
EMBED_MODEL = os.getenv("EMBED_MODEL", "shibing624/text2vec-base-chinese")
RERANK_MODEL = os.getenv("RERANK_MODEL", "cross-encoder/mmarco-mMiniLMv2-L12-H384-v1")
ENABLE_RERANK = os.getenv("ENABLE_RERANK", "1") == "1"

# ===== 切块参数 =====
CHUNK_SIZE = int(os.getenv("CHUNK_SIZE", "400"))
CHUNK_OVERLAP = int(os.getenv("CHUNK_OVERLAP", "60"))

# ===== 检索参数 =====
RECALL_TOP_K = int(os.getenv("RECALL_TOP_K", "8"))
FINAL_TOP_K = int(os.getenv("FINAL_TOP_K", "4"))
