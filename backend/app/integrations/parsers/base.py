import re
from dataclasses import dataclass
from typing import Dict, List, Optional, Tuple


@dataclass
class ParsedBlock:
    text: str
    page_number: Optional[int] = None
    slide_number: Optional[int] = None
    paragraph_index: Optional[int] = None
    chapter_title: Optional[str] = None
    metadata: Dict[str, object] = None
    element_type: str = "text"
    bbox: Optional[Tuple[float, float, float, float]] = None
    asset_bytes: Optional[bytes] = None
    asset_extension: Optional[str] = None
    mime_type: Optional[str] = None
    ocr_text: Optional[str] = None
    description: Optional[str] = None
    parser_name: str = "native"


_SENTENCE_SEPS = re.compile(r"(\n\n|\n|。|！|？|；|\.|!|\?)")


def _find_split_point(text: str, end: int, min_chunk: int, max_lookback: int = 150) -> int:
    segment = text[max(min_chunk, end - max_lookback):end]
    for sep in ["\n\n", "\n", "。", "；", ".", "!", "?"]:
        idx = segment.rfind(sep)
        if idx != -1:
            candidate = max(min_chunk, end - max_lookback) + idx + len(sep)
            if candidate > min_chunk and candidate < end:
                return candidate
    return end


def split_text(text: str, chunk_size: int = 900, overlap: int = 120) -> List[str]:
    text = "\n".join(line.strip() for line in text.splitlines() if line.strip())
    if not text:
        return []
    chunks = []
    start = 0
    while start < len(text):
        end = min(len(text), start + chunk_size)
        if end < len(text):
            split_at = _find_split_point(text, end, start)
            if split_at > start:
                end = split_at
        chunks.append(text[start:end].strip())
        if end >= len(text):
            break
        start = max(end - overlap, start + 1)
    return [chunk for chunk in chunks if chunk]
