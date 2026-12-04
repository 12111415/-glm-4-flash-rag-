# RAG 智能客服

基于 RAG（检索增强生成）的智能客服网站：把公司政策、FAQ、产品说明等文档喂进知识库，客户提问时先从知识库检索相关片段，再交给大模型基于**这些片段**作答，避免瞎编。

![界面](docs/screenshot.png)

## 功能

| 模块 | 说明 |
|---|---|
| 📄 文档上传 | 支持 `.doc`（自动调用本机 Word 转换）/ `.docx` / `.txt` / `.md` / `.csv`，支持拖拽 |
| ✍️ 文本入库 | 直接把通知、条款、FAQ 粘贴进页面保存 |
| 💬 智能问答 | 输入问题 → 向量检索 + 交叉编码器重排 → GLM 生成回答 |
| 📎 引用溯源 | 每条回答可展开查看命中的原始片段、来源文档与相关度 |
| 🗂️ 知识库管理 | 查看已入库文档与块数、一键清空；同名文档重复上传自动覆盖 |
| 💾 持久化 | 向量库存于 `data/chroma`，重启服务不丢失 |

## 快速开始

**前置**：已安装 [uv](https://docs.astral.sh/uv/)。本项目不使用系统 Python，全部依赖装在 `.venv` 里。

```powershell
cd C:\Users\pzm\Documents\rag-customer-service

# 1) 配置密钥（首次）
copy .env.example .env
#    然后编辑 .env，填入 LLM_API_KEY

# 2) 安装依赖
uv sync

# 3) 启动
uv run uvicorn app.main:app --host 127.0.0.1 --port 8000
```

浏览器打开 <http://127.0.0.1:8000> 即可。

也可以直接**双击 `启动智能客服.bat`**（自动装依赖、开浏览器、起服务）。

## 配置项（`.env`）

```ini
LLM_API_KEY=e5e7...你的密钥
LLM_BASE_URL=https://open.bigmodel.cn/api/paas/v4
LLM_MODEL=glm-4-flash

# 可选
ENABLE_RERANK=1      # 关闭重排可提速（1 开 / 0 关）
CHUNK_SIZE=400       # 切块字符数
RECALL_TOP_K=8       # 召回数量
FINAL_TOP_K=4        # 送入大模型的片段数
```

只要对方是 **OpenAI 兼容接口**，改这三行即可换模型（DeepSeek、通义、硅基流动、Kimi 等）。

## 目录结构

```
rag-customer-service/
├── app/
│   ├── config.py       # 配置与路径
│   ├── rag_engine.py   # 核心：切块 → 向量化 → 检索 → 重排 → 生成
│   ├── extract.py      # 文档解析（.docx / .doc / 纯文本）
│   └── main.py         # FastAPI 接口
├── static/index.html   # 单页前端
├── data/chroma/        # 向量库（自动生成，不入库）
├── .env                # 密钥（已 gitignore，切勿提交）
└── pyproject.toml
```

## 接口

| 方法 | 路径 | 说明 |
|---|---|---|
| GET | `/api/health` | 健康检查 + 统计 |
| GET | `/api/kb` | 知识库列表 |
| POST | `/api/kb/text` | 文本入库 `{title, content}` |
| POST | `/api/kb/upload` | 文件上传（multipart `file`） |
| DELETE | `/api/kb` | 清空知识库 |
| POST | `/api/chat` | 提问 `{question, top_k?}` → `{answer, contexts[]}` |

交互式文档：启动后访问 <http://127.0.0.1:8000/docs>

## 技术栈

- **后端**：FastAPI + Uvicorn
- **向量库**：ChromaDB（本地持久化，余弦距离）
- **嵌入模型**：`shibing624/text2vec-base-chinese`（768 维，本地推理）
- **重排模型**：`cross-encoder/mmarco-mMiniLMv2-L12-H384-v1`（本地推理）
- **大模型**：智谱 `glm-4-flash`（OpenAI 兼容协议）

## 常见问题

**Q：上传 `.doc` 报错"无法读取"？**
`.doc` 依赖本机安装的 Microsoft Word 做格式转换。没装 Word 的话，请用 WPS/Word 打开后「另存为 .docx」再上传——`.docx` 是纯文件解析，不需要 Word。

**Q：第一次提问很慢？**
首次请求要加载嵌入模型（约 100 MB）和重排模型（约 470 MB），会下载/加载十几秒。之后常驻内存，响应通常在 1–3 秒。模型缓存在 `%USERPROFILE%\.cache\huggingface`。

**Q：回答不准？**
1. 检查知识库是否真的有相关条款；
2. 调小 `CHUNK_SIZE`（如 300）让切块更细；
3. 调大 `FINAL_TOP_K`（如 6）多给几条参考；
4. 确认 `ENABLE_RERANK=1` 已开启。

**Q：提示大模型调用失败？**
多为密钥失效或余额不足。到 [智谱控制台](https://open.bigmodel.cn) 检查 API Key 与额度。

## 安全提醒

- `.env` 内含真实密钥，**已被 `.gitignore` 排除**。分享代码前请确认没把它带上。
- 本项目仅供学习/内部演示；对外提供服务前请补充鉴权、限流与内容审核。
