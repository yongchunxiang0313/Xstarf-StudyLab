import uuid
from typing import Any

from fastapi import APIRouter, Depends, Response

from api.deps import Auth, get_auth, unit_of_work
from api.schemas import ConfirmIn, CourseIn
from services import backup, courses
from services.workspace import course_out, workspace

router = APIRouter(prefix="/api/v1", tags=["courses"])


@router.get("/workspace")
def get_workspace(auth: Auth = Depends(get_auth)) -> dict[str, Any]:
    with unit_of_work(auth) as ctx:
        return workspace(ctx)


@router.post("/workspace/reset", status_code=204)
def reset_workspace(_: ConfirmIn, auth: Auth = Depends(get_auth)) -> Response:
    with unit_of_work(auth) as ctx:
        backup.clear_workspace(ctx)
    return Response(status_code=204)


@router.post("/workspace/demo", status_code=201)
def add_demo(auth: Auth = Depends(get_auth)) -> dict[str, Any]:
    with unit_of_work(auth) as ctx:
        backup.add_demo(ctx)
        return workspace(ctx)


@router.delete("/workspace/demo", status_code=204)
def remove_demo(auth: Auth = Depends(get_auth)) -> Response:
    with unit_of_work(auth) as ctx:
        backup.remove_demo(ctx)
    return Response(status_code=204)


@router.get("/courses")
def list_courses(auth: Auth = Depends(get_auth)) -> list[dict[str, Any]]:
    with unit_of_work(auth) as ctx:
        return [course_out(c) for c in courses.list_courses(ctx)]


@router.post("/courses", status_code=201)
def create_course(body: CourseIn, auth: Auth = Depends(get_auth)) -> dict[str, Any]:
    with unit_of_work(auth) as ctx:
        return course_out(courses.create_course(ctx, **body.model_dump()))


@router.put("/courses/{course_id}")
def update_course(course_id: uuid.UUID, body: CourseIn, auth: Auth = Depends(get_auth)) -> dict[str, Any]:
    with unit_of_work(auth) as ctx:
        return course_out(courses.update_course(ctx, course_id, **body.model_dump()))


@router.delete("/courses/{course_id}", status_code=204)
def delete_course(course_id: uuid.UUID, auth: Auth = Depends(get_auth)) -> Response:
    with unit_of_work(auth) as ctx:
        courses.delete_course(ctx, course_id)
    return Response(status_code=204)
