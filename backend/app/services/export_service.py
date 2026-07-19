import csv
import json
import zipfile
from pathlib import Path
from tempfile import TemporaryDirectory

from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import settings
from app.db.models import Chapter, Course, Document, EvidenceLink, ExportJob, GraphVersion, KnowledgePoint, KnowledgeRelation, User
from app.schemas.export import ExportRequest
from app.services.audit_service import audit


def _cypher_escape(value):
    return str(value or "").replace("\\", "\\\\").replace('"', '\\"').replace("\n", "\\n")


def create_export(db: Session, user: User, course: Course, payload: ExportRequest) -> ExportJob:
    version = db.get(GraphVersion, payload.version_id)
    if version is None or version.course_id != course.id:
        raise HTTPException(status_code=404, detail="GRAPH_VERSION_NOT_FOUND")
    if payload.format not in {"json", "csv", "cypher"}:
        raise HTTPException(status_code=400, detail="UNSUPPORTED_EXPORT_FORMAT")

    settings.export_dir.mkdir(parents=True, exist_ok=True)
    base = settings.export_dir / "course_{}".format(course.id)
    base.mkdir(parents=True, exist_ok=True)
    file_path = base / "version_{}_export.{}".format(version.id, "zip" if payload.format == "csv" else payload.format)

    kps = db.execute(
        select(KnowledgePoint).where(
            KnowledgePoint.course_id == course.id,
            KnowledgePoint.version_id == version.id,
            KnowledgePoint.is_deleted == False,
        )
    ).scalars().all()
    relations = db.execute(
        select(KnowledgeRelation).where(
            KnowledgeRelation.course_id == course.id,
            KnowledgeRelation.version_id == version.id,
            KnowledgeRelation.is_deleted == False,
        )
    ).scalars().all()
    chapters = db.execute(
        select(Chapter).where(
            Chapter.course_id == course.id,
            Chapter.version_id == version.id,
        )
    ).scalars().all()
    if not payload.include_pending:
        kps = [kp for kp in kps if kp.status == "approved"]
        relations = [rel for rel in relations if rel.status == "approved"]
        chapters = [ch for ch in chapters if ch.status == "approved"]
    documents = db.execute(select(Document).where(Document.course_id == course.id)).scalars().all()
    evidence = db.execute(select(EvidenceLink).where(EvidenceLink.course_id == course.id, EvidenceLink.version_id == version.id)).scalars().all()

    if payload.format == "json":
        data = {
            "schema_version": "1.0",
            "course": {"id": course.id, "course_code": course.course_code, "course_name": course.course_name},
            "graph_version": {"id": version.id, "version_code": version.version_code, "status": version.status},
            "chapters": [
                {
                    "id": ch.chapter_code,
                    "title": ch.title,
                    "level": ch.level,
                    "parent_id": ch.parent_id,
                    "order_index": ch.order_index,
                    "status": ch.status,
                }
                for ch in chapters
            ],
            "knowledge_points": [
                {
                    "id": kp.kp_code,
                    "name": kp.name,
                    "definition": kp.definition,
                    "difficulty": kp.difficulty,
                    "importance": kp.importance,
                    "status": kp.status,
                    "confidence": kp.confidence,
                }
                for kp in kps
            ],
            "relations": [
                {
                    "id": rel.relation_code,
                    "source": rel.source_code,
                    "target": rel.target_code,
                    "type": rel.relation_type,
                    "description": rel.description,
                    "status": rel.status,
                    "confidence": rel.confidence,
                }
                for rel in relations
            ],
            "documents": [{"id": doc.id, "file_name": doc.file_name, "file_type": doc.file_type} for doc in documents],
            "evidence": [
                {"entity_type": ev.entity_type, "entity_id": ev.entity_id, "document_id": ev.document_id, "chunk_id": ev.chunk_id, "quote": ev.quote}
                for ev in evidence
            ]
            if payload.include_evidence
            else [],
        }
        file_path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    elif payload.format == "cypher":
        lines = ['MERGE (c:Course {id: "%s"}) SET c.name = "%s";' % (_cypher_escape(course.course_code), _cypher_escape(course.course_name))]
        for ch in chapters:
            lines.append(
                'MERGE (ch:Chapter {id: "%s"}) SET ch.title = "%s", ch.level = %d;'
                % (_cypher_escape(ch.chapter_code), _cypher_escape(ch.title), ch.level)
            )
        for kp in kps:
            lines.append(
                'MERGE (kp:KnowledgePoint {id: "%s"}) SET kp.name = "%s", kp.definition = "%s";'
                % (_cypher_escape(kp.kp_code), _cypher_escape(kp.name), _cypher_escape(kp.definition))
            )
        for rel in relations:
            if rel.source_type == "chapter" and rel.target_type == "knowledge_point":
                lines.append(
                    'MATCH (ch:Chapter {id: "%s"}), (kp:KnowledgePoint {id: "%s"}) MERGE (ch)-[:%s]->(kp);'
                    % (_cypher_escape(rel.source_code), _cypher_escape(rel.target_code), rel.relation_type)
                )
            elif rel.source_type == "knowledge_point" and rel.target_type == "knowledge_point":
                lines.append(
                    'MATCH (a:KnowledgePoint {id: "%s"}), (b:KnowledgePoint {id: "%s"}) MERGE (a)-[:%s]->(b);'
                    % (_cypher_escape(rel.source_code), _cypher_escape(rel.target_code), rel.relation_type)
                )
        file_path.write_text("\n".join(lines), encoding="utf-8")
    else:
        with TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            with (tmp_path / "nodes.csv").open("w", newline="", encoding="utf-8") as fh:
                writer = csv.writer(fh)
                writer.writerow(["id", "label", "type", "name", "definition", "level", "difficulty", "importance", "status", "confidence"])
                for ch in chapters:
                    writer.writerow([ch.chapter_code, ch.title, "Chapter", ch.title, "", ch.level, "", "", ch.status, ch.confidence])
                for kp in kps:
                    writer.writerow([kp.kp_code, kp.name, "KnowledgePoint", kp.name, kp.definition, "", kp.difficulty, kp.importance, kp.status, kp.confidence])
            with (tmp_path / "edges.csv").open("w", newline="", encoding="utf-8") as fh:
                writer = csv.writer(fh)
                writer.writerow(["id", "source", "target", "type", "description", "status", "confidence"])
                for rel in relations:
                    writer.writerow([rel.relation_code, rel.source_code, rel.target_code, rel.relation_type, rel.description, rel.status, rel.confidence])
            with zipfile.ZipFile(file_path, "w", zipfile.ZIP_DEFLATED) as zf:
                zf.write(tmp_path / "nodes.csv", "nodes.csv")
                zf.write(tmp_path / "edges.csv", "edges.csv")

    job = ExportJob(course_id=course.id, version_id=version.id, requested_by=user.id, format=payload.format, file_path=str(file_path))
    db.add(job)
    audit(db, user.id, "export_graph", course.id, "export_job", None, after={"format": payload.format})
    db.commit()
    db.refresh(job)
    return job
