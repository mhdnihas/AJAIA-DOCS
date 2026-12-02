"""Convert uploaded files into HTML that the editor turns into a document.

Supported: .txt, .md/.markdown, .docx (max 2 MB). The editor parses this HTML
into its own schema (Quill), which drops any tag/attribute it doesn't know,
so imported content can't inject scripts into the page.
"""

from __future__ import annotations

import html
import io
import os

import mammoth
import markdown as md

MAX_UPLOAD_BYTES = 2 * 1024 * 1024
SUPPORTED = {".txt", ".md", ".markdown", ".docx"}


class ImportError_(ValueError):
    """Raised for user-facing import problems (bad type, too large, unreadable)."""


def title_from_filename(filename: str) -> str:
    base = os.path.splitext(os.path.basename(filename or ""))[0].strip()
    return (base or "Imported document")[:200]


def _decode_text(data: bytes) -> str:
    for enc in ("utf-8-sig", "utf-16"):
        try:
            return data.decode(enc)
        except UnicodeDecodeError:
            continue
    raise ImportError_("File is not valid UTF-8 text.")


def file_to_html(filename: str, data: bytes) -> str:
    ext = os.path.splitext(filename or "")[1].lower()
    if ext not in SUPPORTED:
        raise ImportError_(
            f"Unsupported file type '{ext or 'none'}'. Supported: .txt, .md, .docx"
        )
    if len(data) == 0:
        raise ImportError_("File is empty.")
    if len(data) > MAX_UPLOAD_BYTES:
        raise ImportError_("File is larger than 2 MB.")

    if ext == ".txt":
        text = _decode_text(data)
        paras = text.replace("\r\n", "\n").split("\n")
        return "".join(f"<p>{html.escape(p) or '<br>'}</p>" for p in paras)

    if ext in (".md", ".markdown"):
        # Escape raw HTML in markdown source; only markdown syntax becomes markup.
        # ('<' only, so '>' blockquotes and '&' entities still work.)
        text = _decode_text(data).replace("<", "&lt;")
        return md.markdown(text, extensions=["sane_lists"])

    try:
        result = mammoth.convert_to_html(io.BytesIO(data))
    except Exception as exc:  # corrupt / not really a docx
        raise ImportError_("Could not read .docx file.") from exc
    return result.value
