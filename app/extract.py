"""文档解析：把 .docx / .doc / .txt / .md 统一转成纯文本。"""

from __future__ import annotations

import io
import subprocess
import tempfile
from pathlib import Path

SUPPORTED = {".docx", ".doc", ".txt", ".md", ".markdown", ".csv"}


class ExtractError(Exception):
    """解析失败，消息可直接展示给用户。"""


def _decode_bytes(data: bytes) -> str:
    for enc in ("utf-8-sig", "utf-8", "gb18030", "big5"):
        try:
            return data.decode(enc)
        except UnicodeDecodeError:
            continue
    return data.decode("utf-8", errors="replace")


def _read_docx(path: Path) -> str:
    from docx import Document

    doc = Document(str(path))
    parts: list[str] = []

    for para in doc.paragraphs:
        if para.text.strip():
            parts.append(para.text.strip())

    for table in doc.tables:
        for row in table.rows:
            cells = [c.text.strip() for c in row.cells]
            if any(cells):
                parts.append(" | ".join(cells))

    return "\n".join(parts)


def _convert_doc_to_docx(src: Path, dst: Path) -> None:
    """用本机安装的 Microsoft Word（COM）把 .doc 转成 .docx。"""
    # 16 = wdFormatDocumentDefault（.docx）
    # 注意：Close(0) 在此版本 Word 的 COM 绑定下会抛 PSReference 异常，
    # 虽然文件已保存成功，却会让整个脚本返回非零，因此改用 Saved + Close()。
    script = f"""
$ErrorActionPreference = 'Stop'
$word = New-Object -ComObject Word.Application
$word.Visible = $false
try {{
    $doc = $word.Documents.Open('{src}', $false, $true)
    $doc.SaveAs2('{dst}', 16)
    $doc.Saved = $true
    $doc.Close()
}} finally {{
    $word.Quit()
}}
"""
    try:
        proc = subprocess.run(
            ["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-Command", script],
            capture_output=True,
            text=True,
            timeout=180,
        )
    except subprocess.TimeoutExpired as exc:
        raise ExtractError("Word 转换超时，请把文件另存为 .docx 后重试") from exc

    # 以「是否真的生成了 .docx」为准，而不是仅看返回码
    if not dst.exists():
        detail = (proc.stderr or proc.stdout or "").strip()[:300]
        raise ExtractError(
            "无法读取该 .doc 文件（可能缺少 Word 或文件已损坏）。"
            "请用 Word 打开后另存为 .docx 再上传。" + (f"\n系统信息：{detail}" if detail else "")
        )


def extract_text(filename: str, data: bytes) -> str:
    suffix = Path(filename).suffix.lower()
    if suffix not in SUPPORTED:
        raise ExtractError(
            f"不支持的文件类型：{suffix or '(无扩展名)'}。"
            "目前支持 .docx / .doc / .txt / .md / .csv"
        )
    if not data:
        raise ExtractError("文件内容为空")

    if suffix in {".txt", ".md", ".markdown", ".csv"}:
        return _decode_bytes(data).strip()

    with tempfile.TemporaryDirectory() as tmp:
        tmp_dir = Path(tmp)

        if suffix == ".docx":
            target = tmp_dir / "source.docx"
            target.write_bytes(data)
            try:
                return _read_docx(target).strip()
            except ExtractError:
                raise
            except Exception as exc:  # noqa: BLE001
                raise ExtractError(f"解析 .docx 失败：{exc}") from exc

        # .doc → 先转成 .docx
        src = tmp_dir / "source.doc"
        dst = tmp_dir / "converted.docx"
        src.write_bytes(data)
        _convert_doc_to_docx(src, dst)
        try:
            return _read_docx(dst).strip()
        except Exception as exc:  # noqa: BLE001
            raise ExtractError(f"解析转换后的文档失败：{exc}") from exc
