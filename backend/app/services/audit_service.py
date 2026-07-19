from typing import Optional

from sqlalchemy.orm import Session

from app.db.models import AuditLog
from app.utils.json import dumps


def audit(
    db: Session,
    user_id: Optional[int],
    action: str,
    course_id: Optional[int] = None,
    entity_type: Optional[str] = None,
    entity_id: Optional[int] = None,
    before=None,
    after=None,
) -> None:
    db.add(
        AuditLog(
            user_id=user_id,
            course_id=course_id,
            entity_type=entity_type,
            entity_id=entity_id,
            action=action,
            before_json=dumps(before) if before is not None else None,
            after_json=dumps(after) if after is not None else None,
        )
    )
