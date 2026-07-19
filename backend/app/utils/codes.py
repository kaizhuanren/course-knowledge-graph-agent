from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.models import CodeSequence, Course


def next_code(db: Session, course: Course, entity_type: str) -> str:
    sequence = db.execute(
        select(CodeSequence).where(
            CodeSequence.course_id == course.id,
            CodeSequence.entity_type == entity_type,
        )
    ).scalar_one_or_none()
    if sequence is None:
        sequence = CodeSequence(course_id=course.id, entity_type=entity_type, next_value=1)
        db.add(sequence)
        db.flush()
    value = sequence.next_value
    sequence.next_value += 1
    db.flush()
    if entity_type == "V":
        return "{}-V{:03d}".format(course.course_code, value)
    return "{}-{}-{:03d}".format(course.course_code, entity_type, value)
