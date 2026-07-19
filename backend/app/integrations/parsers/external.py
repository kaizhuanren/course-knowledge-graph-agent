import base64
from pathlib import Path
from typing import List

import httpx

from app.core.config import settings
from app.integrations.parsers.base import ParsedBlock


class ExternalDocumentParser:
    """Adapter for a self-hosted MinerU/PP-Structure gateway.

    The gateway accepts multipart field ``file`` and returns
    ``{"elements": [...]}``. Each element may contain text, type, page/slide,
    bbox, parser_name and optional base64 asset data.
    """

    def parse(self, path: Path) -> List[ParsedBlock]:
        if not settings.document_parser_url:
            raise RuntimeError("DOCUMENT_PARSER_URL_NOT_CONFIGURED")
        with path.open("rb") as file_handle, httpx.Client(timeout=300) as client:
            response = client.post(
                settings.document_parser_url,
                files={"file": (path.name, file_handle, "application/octet-stream")},
                data={"backend": settings.document_parser_backend},
            )
            response.raise_for_status()
        payload = response.json()
        elements = payload.get("elements", payload if isinstance(payload, list) else [])
        result = []
        for item in elements:
            asset_data = item.get("asset_base64")
            result.append(
                ParsedBlock(
                    text=item.get("text", ""),
                    page_number=item.get("page_number"),
                    slide_number=item.get("slide_number"),
                    paragraph_index=item.get("order_index"),
                    chapter_title=item.get("chapter_title"),
                    metadata=item.get("metadata", {}),
                    element_type=item.get("element_type", "text"),
                    bbox=tuple(item["bbox"]) if item.get("bbox") else None,
                    asset_bytes=base64.b64decode(asset_data) if asset_data else None,
                    asset_extension=item.get("asset_extension"),
                    mime_type=item.get("mime_type"),
                    ocr_text=item.get("ocr_text"),
                    description=item.get("description"),
                    parser_name=item.get("parser_name", settings.document_parser_backend),
                )
            )
        return result
