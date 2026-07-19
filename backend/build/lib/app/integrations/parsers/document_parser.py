import re
from pathlib import Path
from typing import List

from app.integrations.parsers.base import ParsedBlock, split_text


def _guess_chapter(text: str) -> str:
    for line in text.splitlines()[:8]:
        value = line.strip()
        if re.match(r"^(第[一二三四五六七八九十\d]+[章节]|Chapter\s+\d+|\d+(\.\d+)*\s+).+", value, re.I):
            return value[:120]
    return None


class DocumentParser:
    def parse(self, path: Path, file_type: str) -> List[ParsedBlock]:
        if file_type == "pdf":
            return self._parse_pdf(path)
        if file_type == "docx":
            return self._parse_docx(path)
        if file_type == "pptx":
            return self._parse_pptx(path)
        if file_type in {"txt", "md"}:
            return self._parse_text(path)
        raise ValueError("UNSUPPORTED_FILE_TYPE")

    def _parse_text(self, path: Path) -> List[ParsedBlock]:
        text = path.read_text(encoding="utf-8", errors="ignore")
        blocks = []
        for idx, chunk in enumerate(split_text(text)):
            blocks.append(ParsedBlock(text=chunk, paragraph_index=idx + 1, chapter_title=_guess_chapter(chunk), metadata={}))
        return blocks

    def _parse_pdf(self, path: Path) -> List[ParsedBlock]:
        import fitz

        blocks = []
        with fitz.open(path) as doc:
            for page_index, page in enumerate(doc):
                text = page.get_text("text")
                for chunk in split_text(text):
                    blocks.append(
                        ParsedBlock(
                            text=chunk,
                            page_number=page_index + 1,
                            chapter_title=_guess_chapter(chunk),
                            metadata={"page_index": page_index},
                        )
                    )
        return blocks

    def _parse_docx(self, path: Path) -> List[ParsedBlock]:
        from docx import Document

        doc = Document(str(path))
        blocks = []
        paragraph_index = 0
        buffer = []
        current_title = None
        for paragraph in doc.paragraphs:
            text = paragraph.text.strip()
            if not text:
                continue
            paragraph_index += 1
            guessed = _guess_chapter(text)
            if guessed:
                current_title = guessed
            buffer.append(text)
            joined = "\n".join(buffer)
            if len(joined) >= 900:
                for chunk in split_text(joined):
                    blocks.append(
                        ParsedBlock(
                            text=chunk,
                            paragraph_index=paragraph_index,
                            chapter_title=current_title or _guess_chapter(chunk),
                            metadata={},
                        )
                    )
                buffer = []
        if buffer:
            for chunk in split_text("\n".join(buffer)):
                blocks.append(ParsedBlock(text=chunk, paragraph_index=paragraph_index, chapter_title=current_title, metadata={}))
        return blocks

    def _parse_pptx(self, path: Path) -> List[ParsedBlock]:
        from pptx import Presentation

        presentation = Presentation(str(path))
        blocks = []
        for slide_index, slide in enumerate(presentation.slides):
            texts = []
            for shape in slide.shapes:
                if hasattr(shape, "text") and shape.text.strip():
                    texts.append(shape.text.strip())
            content = "\n".join(texts)
            for chunk in split_text(content):
                blocks.append(
                    ParsedBlock(
                        text=chunk,
                        slide_number=slide_index + 1,
                        chapter_title=_guess_chapter(chunk),
                        metadata={"slide_index": slide_index},
                    )
                )
        return blocks
