from dataclasses import dataclass
from typing import Dict, List, Optional


@dataclass
class ParsedBlock:
    text: str
    page_number: Optional[int] = None
    slide_number: Optional[int] = None
    paragraph_index: Optional[int] = None
    chapter_title: Optional[str] = None
    metadata: Dict[str, object] = None


def split_text(text: str, chunk_size: int = 900, overlap: int = 120) -> List[str]:
    text = "\n".join(line.strip() for line in text.splitlines() if line.strip())
    if not text:
        return []
    chunks = []
    start = 0
    while start < len(text):
        end = min(len(text), start + chunk_size)
        chunks.append(text[start:end].strip())
        if end == len(text):
            break
        start = max(end - overlap, start + 1)
    return [chunk for chunk in chunks if chunk]
