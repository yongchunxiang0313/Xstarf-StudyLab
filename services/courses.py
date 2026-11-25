import uuid

from sqlalchemy import select

from infrastructure.database.models import Course, Material
from services.context import ServiceContext
from services.errors import InvalidInput


def _clean(name: str, code: str, semester: str, description: str) -> dict[str, str]:
    name = name.strip()
    if not 1 <= len(name) <= 150:
        raise InvalidInput("Course names must be 1–150 characters.")
    fields = {"code": code.strip(), "semester": semester.strip(), "description": description.strip()}
    limits = {"code": 40, "semester": 60, "description": 2000}
    for key, limit in limits.items():
        if len(fields[key]) > limit:
            raise InvalidInput(f"Course {key} must be at most {limit} characters.")
    return {"name": name, **fields}


def list_courses(ctx: ServiceContext) -> list[Course]:
    return list(
        ctx.db.scalars(
            select(Course).where(Course.owner_id == ctx.user_id).order_by(Course.created_at, Course.id)
        )
    )


def create_course(
    ctx: ServiceContext,
    *,
    name: str,
    code: str = "",
    semester: str = "",
    description: str = "",
    is_demo: bool = False,
    legacy_id: str | None = None,
) -> Course:
    course = Course(
        owner_id=ctx.user_id,
        is_demo=is_demo,
        legacy_id=legacy_id,
        **_clean(name, code, semester, description),
    )
    ctx.db.add(course)
    ctx.db.flush()
    return course


def update_course(
    ctx: ServiceContext, course_id: uuid.UUID, *, name: str, code: str, semester: str, description: str
) -> Course:
    course = ctx.owned(Course, course_id, "Course")
    for key, value in _clean(name, code, semester, description).items():
        setattr(course, key, value)
    ctx.db.flush()
    return course


def delete_course(ctx: ServiceContext, course_id: uuid.UUID) -> None:
    course = ctx.owned(Course, course_id, "Course")
    keys = list(
        ctx.db.scalars(
            select(Material.storage_key).where(
                Material.course_id == course.id,
                Material.owner_id == ctx.user_id,
                Material.storage_key.is_not(None),
            )
        )
    )
    ctx.db.delete(course)
    ctx.db.flush()
    schedule_blob_deletes(ctx, [k for k in keys if k])


def schedule_blob_deletes(ctx: ServiceContext, keys: list[str]) -> None:
    storage = ctx.storage
    for key in keys:
        ctx.after_commit.append(lambda key=key: storage.delete(key))
