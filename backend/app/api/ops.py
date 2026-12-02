"""Admin tools: users, roles and endpoints, logs, issues and system health."""

from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response
from sqlalchemy.orm import Session

from app.core.db import get_db
from app.core.deps import require_role
from app.models import User
from app.schemas.ai import AIConfigIn, AIConfigOut, AIHealth, ModelList, ModelListIn
from app.schemas.auth import Message
from app.schemas.ops import (
    AccessOut,
    IssueDetail,
    IssueList,
    IssueUpdate,
    LogList,
    ManagedUser,
    PasswordReset,
    SystemOut,
    UserCreate,
    UserList,
    UserUpdate,
)
from app.services import ai_config
from app.services import ops as svc

router = APIRouter(prefix="/admin", tags=["admin"])
admin = require_role("admin")
ERRORS = {400: {"model": Message}, 404: {"model": Message}}


def fail(e: svc.OpsError) -> HTTPException:
    return HTTPException(e.status_code, e.message)


# ---------------------------------------------------------------- users
@router.get("/users", response_model=UserList)
def users(q: str = "", role: Literal["student", "faculty", "admin"] | None = None,
          active: bool | None = None, page: int = Query(1, ge=1),
          page_size: int = Query(20, ge=1, le=svc.MAX_PAGE),
          db: Session = Depends(get_db), _: User = Depends(admin)):
    return svc.list_users(db, q, role, active, page, page_size)


@router.post("/users", response_model=ManagedUser, status_code=201, responses={**ERRORS, 409: {"model": Message}})
def create_user(body: UserCreate, db: Session = Depends(get_db), me: User = Depends(admin)):
    try:
        return svc.create_user(db, me, body.name, body.email, body.role, body.password)
    except svc.OpsError as e:
        raise fail(e) from e


@router.put("/users/{user_id}", response_model=ManagedUser, responses=ERRORS)
def update_user(user_id: str, body: UserUpdate, db: Session = Depends(get_db), me: User = Depends(admin)):
    try:
        return svc.update_user(db, me, user_id, body.name, body.role, body.is_active)
    except svc.OpsError as e:
        raise fail(e) from e


@router.post("/users/{user_id}/password", status_code=204, responses=ERRORS)
def reset_password(user_id: str, body: PasswordReset, db: Session = Depends(get_db), me: User = Depends(admin)):
    try:
        svc.reset_password(db, me, user_id, body.password)
    except svc.OpsError as e:
        raise fail(e) from e
    return Response(status_code=204)


# ---------------------------------------------------------------- roles and endpoints
@router.get("/access", response_model=AccessOut)
def access(request: Request, hours: int = Query(24, ge=1, le=720), db: Session = Depends(get_db),
           _: User = Depends(admin)):
    return svc.access_overview(db, request.app.state.routers, hours)


# ---------------------------------------------------------------- logs
@router.get("/logs", response_model=LogList)
def logs(level: Literal["INFO", "WARNING", "ERROR", "CRITICAL"] | None = None,
         kind: Literal["requests", "events"] | None = None, q: str = "", request_id: str = "",
         path: str = "", min_status: int | None = Query(None, ge=100, le=599), user_id: str = "",
         source: Literal["api", "worker", "judge"] | None = None, minutes: int | None = Query(None, ge=1, le=43200),
         page: int = Query(1, ge=1), page_size: int = Query(50, ge=1, le=svc.MAX_PAGE),
         db: Session = Depends(get_db), _: User = Depends(admin)):
    return svc.list_logs(db, level=level, kind=kind, q=q, request_id_=request_id, path=path,
                         min_status=min_status, user_id=user_id, source=source, minutes=minutes,
                         page=page, page_size=page_size)


# ---------------------------------------------------------------- issues
@router.get("/issues", response_model=IssueList)
def issues(status: Literal["open", "resolved", "ignored"] | None = None, q: str = "",
           page: int = Query(1, ge=1), page_size: int = Query(20, ge=1, le=svc.MAX_PAGE),
           db: Session = Depends(get_db), _: User = Depends(admin)):
    return svc.list_issues(db, status, q, page, page_size)


@router.get("/issues/{issue_id}", response_model=IssueDetail, responses=ERRORS)
def issue(issue_id: str, db: Session = Depends(get_db), _: User = Depends(admin)):
    try:
        return svc.issue_detail(db, issue_id)
    except svc.OpsError as e:
        raise fail(e) from e


@router.put("/issues/{issue_id}", response_model=IssueDetail, responses=ERRORS)
def update_issue(issue_id: str, body: IssueUpdate, db: Session = Depends(get_db), me: User = Depends(admin)):
    try:
        return svc.update_issue(db, me, issue_id, body.status, body.note)
    except svc.OpsError as e:
        raise fail(e) from e


# ---------------------------------------------------------------- system
@router.get("/system", response_model=SystemOut)
def system(db: Session = Depends(get_db), _: User = Depends(admin)):
    return svc.system(db)


# ---------------------------------------------------------------- AI provider and models


def _ai_fail(e: ai_config.AIConfigError) -> HTTPException:
    return HTTPException(e.status_code, e.message)


@router.get("/ai", response_model=AIConfigOut)
def get_ai(db: Session = Depends(get_db), _: User = Depends(admin)):
    """The provider and models in use. API keys are never returned, only whether one is set."""
    return ai_config.view(db)


@router.put("/ai", response_model=AIConfigOut, responses=ERRORS)
def put_ai(body: AIConfigIn, db: Session = Depends(get_db), user: User = Depends(admin)):
    """Switch provider or models. Applies to the next model call, including queued jobs."""
    try:
        return ai_config.update(db, user, **body.model_dump())
    except ai_config.AIConfigError as e:
        raise _ai_fail(e) from e


@router.post("/ai/models", response_model=ModelList, responses={**ERRORS, 502: {"model": Message}})
def ai_models(body: ModelListIn, db: Session = Depends(get_db), _: User = Depends(admin)):
    """Models a provider offers, to fill the pickers. Works before the choice is saved."""
    try:
        return {"models": ai_config.list_models(db, body.provider, body.base_url, body.api_key)}
    except ai_config.AIConfigError as e:
        raise _ai_fail(e) from e


@router.post("/ai/test", response_model=AIHealth, responses=ERRORS)
def ai_test(body: AIConfigIn, db: Session = Depends(get_db), _: User = Depends(admin)):
    """Check a candidate provider: reachable, key accepted, chosen models offered."""
    try:
        return ai_config.test(db, body.provider, body.base_url, body.api_key, body.text_model,
                              body.vision_model, body.embed_model)
    except ai_config.AIConfigError as e:
        raise _ai_fail(e) from e
