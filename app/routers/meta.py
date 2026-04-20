from fastapi import APIRouter, Depends, Request

from app.core.auth import audit_log, current_user, require_admin
from app.core.options import add_department, add_position, delete_department, delete_position, list_departments, list_org_units, list_positions
from app.schemas import OptionNamePayload

router = APIRouter(tags=["meta"])


@router.get("/api/meta/options")
def get_options(user=Depends(current_user)) -> dict:
    _ = user
    return {
        "positions": list_positions(),
        "departments": list_departments(),
        "org_units": list_org_units(),
    }


@router.post("/api/meta/positions")
def create_position(payload: OptionNamePayload, request: Request, user=Depends(current_user)) -> dict:
    require_admin(user)
    add_position(payload.name)
    audit_log(user["id"], "POSITION_CREATED", {"name": payload.name.strip()}, request.client.host if request.client else None)
    return {"message": "Должность добавлена"}


@router.delete("/api/meta/positions")
def remove_position(payload: OptionNamePayload, request: Request, user=Depends(current_user)) -> dict:
    require_admin(user)
    delete_position(payload.name)
    audit_log(user["id"], "POSITION_DELETED", {"name": payload.name.strip()}, request.client.host if request.client else None)
    return {"message": "Должность удалена"}


@router.post("/api/meta/departments")
def create_department(payload: OptionNamePayload, request: Request, user=Depends(current_user)) -> dict:
    require_admin(user)
    add_department(payload.name)
    audit_log(user["id"], "DEPARTMENT_CREATED", {"name": payload.name.strip()}, request.client.host if request.client else None)
    return {"message": "Отдел добавлен"}


@router.delete("/api/meta/departments")
def remove_department(payload: OptionNamePayload, request: Request, user=Depends(current_user)) -> dict:
    require_admin(user)
    delete_department(payload.name)
    audit_log(user["id"], "DEPARTMENT_DELETED", {"name": payload.name.strip()}, request.client.host if request.client else None)
    return {"message": "Отдел удален"}
