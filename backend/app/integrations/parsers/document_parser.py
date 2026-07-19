import re
from pathlib import Path
from typing import List

from app.core.config import settings
from app.integrations.parsers.base import ParsedBlock, split_text
from app.integrations.parsers.external import ExternalDocumentParser


def _guess_chapter(text: str) -> str:
    for line in text.splitlines()[:8]:
        value = line.strip()
        if re.match(r"^(第[一二三四五六七八九十\d]+[章节]|Chapter\s+\d+|\d+(\.\d+)*\s+).+", value, re.I):
            return value[:120]
    return None


class DocumentParser:
    def parse(self, path: Path, file_type: str) -> List[ParsedBlock]:
        if settings.document_parser_backend != "native":
            try:
                return ExternalDocumentParser().parse(path)
            except Exception:
                # Keep uploads usable if the optional parser service is unavailable.
                pass
        if file_type == "pdf":
            return self._parse_pdf(path)
        if file_type == "docx":
            return self._parse_docx(path)
        if file_type == "pptx":
            return self._parse_pptx(path)
        if file_type in {"txt", "md"}:
            return self._parse_text(path)
        if file_type in {"png", "jpg", "jpeg", "webp"}:
            return self._parse_image(path, file_type)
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
                page_number = page_index + 1
                text = page.get_text("text")
                if len(text.strip()) < settings.scanned_page_text_threshold:
                    ocr_text = ""
                    try:
                        text_page = page.get_textpage_ocr(language="chi_sim+eng", dpi=200, full=True)
                        ocr_text = page.get_text("text", textpage=text_page)
                    except Exception:
                        pass
                    pixmap = page.get_pixmap(matrix=fitz.Matrix(1.5, 1.5), alpha=False)
                    blocks.append(
                        ParsedBlock(
                            text=ocr_text,
                            ocr_text=ocr_text or None,
                            page_number=page_number,
                            chapter_title=_guess_chapter(ocr_text),
                            metadata={"page_index": page_index, "scanned_page": True},
                            element_type="page_image",
                            bbox=(0.0, 0.0, float(page.rect.width), float(page.rect.height)),
                            asset_bytes=pixmap.tobytes("png"),
                            asset_extension="png",
                            mime_type="image/png",
                        )
                    )
                    continue

                paragraph_index = 0
                for raw_block in page.get_text("blocks", sort=True):
                    block_text = str(raw_block[4] or "").strip()
                    if not block_text:
                        continue
                    paragraph_index += 1
                    for chunk in split_text(block_text):
                        blocks.append(
                            ParsedBlock(
                                text=chunk,
                                page_number=page_number,
                                paragraph_index=paragraph_index,
                                chapter_title=_guess_chapter(chunk),
                                metadata={"page_index": page_index},
                                element_type="text",
                                bbox=tuple(float(value) for value in raw_block[:4]),
                            )
                        )
                seen_xrefs = set()
                for image_info in page.get_images(full=True):
                    xref = int(image_info[0])
                    if xref in seen_xrefs:
                        continue
                    seen_xrefs.add(xref)
                    extracted = doc.extract_image(xref)
                    rects = page.get_image_rects(xref)
                    rect = rects[0] if rects else None
                    extension = extracted.get("ext", "png")
                    blocks.append(
                        ParsedBlock(
                            text="",
                            page_number=page_number,
                            paragraph_index=paragraph_index + len(seen_xrefs),
                            metadata={"page_index": page_index, "xref": xref},
                            element_type="figure",
                            bbox=tuple(rect) if rect else None,
                            asset_bytes=extracted.get("image"),
                            asset_extension=extension,
                            mime_type="image/{}".format("jpeg" if extension in {"jpg", "jpeg"} else extension),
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
        for table_index, table in enumerate(doc.tables, start=1):
            rows = [" | ".join(cell.text.strip() for cell in row.cells) for row in table.rows]
            table_text = "\n".join(row for row in rows if row.strip(" |"))
            if table_text:
                blocks.append(
                    ParsedBlock(
                        text=table_text,
                        paragraph_index=paragraph_index + table_index,
                        chapter_title=current_title,
                        metadata={"table_index": table_index},
                        element_type="table",
                    )
                )
        image_index = 0
        for part in doc.part.related_parts.values():
            if not getattr(part, "content_type", "").startswith("image/"):
                continue
            image_index += 1
            extension = Path(str(part.partname)).suffix.lstrip(".") or "png"
            blocks.append(
                ParsedBlock(
                    text="",
                    paragraph_index=paragraph_index + len(doc.tables) + image_index,
                    metadata={"image_index": image_index},
                    element_type="figure",
                    asset_bytes=part.blob,
                    asset_extension=extension,
                    mime_type=part.content_type,
                )
            )
        if buffer:
            for chunk in split_text("\n".join(buffer)):
                blocks.append(ParsedBlock(text=chunk, paragraph_index=paragraph_index, chapter_title=current_title, metadata={}))
        return blocks

    def _parse_pptx(self, path: Path) -> List[ParsedBlock]:
        from pptx import Presentation
        from pptx.enum.shapes import MSO_SHAPE_TYPE

        presentation = Presentation(str(path))
        blocks = []
        for slide_index, slide in enumerate(presentation.slides):
            for shape_index, shape in enumerate(slide.shapes, start=1):
                bbox = (float(shape.left), float(shape.top), float(shape.left + shape.width), float(shape.top + shape.height))
                if shape.shape_type == MSO_SHAPE_TYPE.PICTURE:
                    image = shape.image
                    blocks.append(
                        ParsedBlock(
                            text="",
                            slide_number=slide_index + 1,
                            paragraph_index=shape_index,
                            metadata={"slide_index": slide_index, "shape_index": shape_index},
                            element_type="figure",
                            bbox=bbox,
                            asset_bytes=image.blob,
                            asset_extension=image.ext,
                            mime_type=image.content_type,
                        )
                    )
                    continue
                if getattr(shape, "has_table", False):
                    rows = [" | ".join(cell.text.strip() for cell in row.cells) for row in shape.table.rows]
                    content = "\n".join(row for row in rows if row.strip(" |"))
                    element_type = "table"
                else:
                    content = shape.text.strip() if hasattr(shape, "text") else ""
                    element_type = "chart" if getattr(shape, "has_chart", False) else "text"
                for chunk in split_text(content):
                    blocks.append(
                        ParsedBlock(
                            text=chunk,
                            slide_number=slide_index + 1,
                            paragraph_index=shape_index,
                            chapter_title=_guess_chapter(chunk),
                            metadata={"slide_index": slide_index, "shape_index": shape_index},
                            element_type=element_type,
                            bbox=bbox,
                        )
                    )
        return blocks

    def _parse_image(self, path: Path, file_type: str) -> List[ParsedBlock]:
        ocr_text = ""
        try:
            import fitz

            with fitz.open(path) as doc:
                page = doc[0]
                text_page = page.get_textpage_ocr(language="chi_sim+eng", dpi=200, full=True)
                ocr_text = page.get_text("text", textpage=text_page)
        except Exception:
            pass
        mime_subtype = "jpeg" if file_type in {"jpg", "jpeg"} else file_type
        return [
            ParsedBlock(
                text=ocr_text,
                ocr_text=ocr_text or None,
                page_number=1,
                paragraph_index=1,
                element_type="image",
                asset_bytes=path.read_bytes(),
                asset_extension=file_type,
                mime_type="image/{}".format(mime_subtype),
                metadata={"standalone_image": True},
            )
        ]
