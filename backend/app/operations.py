from typing import Literal
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field
from sqlalchemy import select, update
from sqlalchemy.dialects.postgresql import insert

from .auth import ROLES, require
from .db import AccessRequest, DB, Deployment, Notification, Session, User, audit, now

router = APIRouter()


def notify(db, recipient, event, target):
    db.add(Notification(recipient=recipient, event=event, target=target))


def notify_approvers(db, requester, target):
    approver_roles = [role for role, permissions in ROLES.items() if "approve" in permissions]
    recipients = db.scalars(select(User.username).where(
        User.active.is_(True), User.role.in_(approver_roles), User.username != requester
    ))
    for recipient in recipients:
        notify(db, recipient, "Recovery approval requested", target)


def notification_result(row):
    return {"id": row.id, "event": row.event, "target": row.target,
            "created": row.created, "read_at": row.read_at}


@router.get("/notifications")
def notifications(offset: int = Query(0, ge=0), limit: int = Query(50, ge=1, le=100),
                  user=Depends(require("view"))):
    with DB() as db:
        rows = db.scalars(select(Notification).where(Notification.recipient == user.username)
                          .order_by(Notification.created.desc(), Notification.id).offset(offset).limit(limit))
        return [notification_result(row) for row in rows]


@router.post("/notifications/{identifier}/read")
def mark_read(identifier: UUID, user=Depends(require("view"))):
    with DB.begin() as db:
        row = db.scalar(select(Notification).where(Notification.id == str(identifier),
                        Notification.recipient == user.username).with_for_update())
        if row is None:
            raise HTTPException(404, "Notification not found")
        if row.read_at is None:
            row.read_at = now()
        return notification_result(row)


class DeploymentEvidence(BaseModel):
    environment: Literal["local", "ci", "azure-lab"]
    version: str = Field(min_length=1, max_length=80)
    commit: str = Field(pattern=r"^[0-9a-f]{40}$")
    pipeline: str = Field(min_length=1, max_length=120)
    status: Literal["Passed", "Failed"]
    validation: str = Field(min_length=1, max_length=500)


def deployment_result(row):
    return {field: getattr(row, field) for field in
            ("id", "environment", "version", "commit", "pipeline", "status", "validation", "actor", "created")}


@router.get("/deployments")
def deployments(offset: int = Query(0, ge=0), limit: int = Query(50, ge=1, le=100),
                user=Depends(require("view"))):
    with DB() as db:
        rows = db.scalars(select(Deployment).order_by(Deployment.created.desc(), Deployment.id)
                          .offset(offset).limit(limit))
        return [deployment_result(row) for row in rows]


@router.post("/deployments", status_code=201)
def report_deployment(body: DeploymentEvidence, user=Depends(require("identity"))):
    with DB.begin() as db:
        row = Deployment(**body.model_dump(), actor=user.username)
        db.add(row)
        db.flush()
        audit(db, user.username, "deployment_validation_recorded", row.id)
        return deployment_result(row)


class RoleRequest(BaseModel):
    role: Literal["Cloud Analyst", "Integration Engineer", "Security Analyst",
                  "Operations Manager", "Read-Only Auditor"]
    reason: str = Field(min_length=10, max_length=500)


class RoleDecision(BaseModel):
    decision: Literal["Approved", "Denied"]


def access_result(row):
    return {field: getattr(row, field) for field in
            ("id", "requester", "requested_role", "reason", "status", "reviewer", "created", "reviewed")}


@router.get("/access-requests")
def access_requests(limit: int = Query(50, ge=1, le=100), user=Depends(require("view"))):
    query = select(AccessRequest).order_by(AccessRequest.created.desc(), AccessRequest.id).limit(limit)
    if "identity" not in ROLES[user.role]:
        query = query.where(AccessRequest.requester == user.username)
    with DB() as db:
        return [access_result(row) for row in db.scalars(query)]


@router.post("/access-requests", status_code=201)
def request_access(body: RoleRequest, user=Depends(require("view"))):
    with DB.begin() as db:
        requester = db.get(User, user.username, with_for_update=True)
        if not requester.active or requester.role in (body.role, "Administrator"):
            raise HTTPException(409, "The requested role change is unavailable")
        row = db.scalar(insert(AccessRequest)
                        .values(requester=user.username, requested_role=body.role, reason=body.reason)
                        .on_conflict_do_nothing().returning(AccessRequest))
        if row is None:
            raise HTTPException(409, "A role request is already pending")
        audit(db, user.username, "access_requested", row.id, "security")
        return access_result(row)


@router.post("/access-requests/{identifier}/decision")
def decide_access(identifier: UUID, body: RoleDecision, user=Depends(require("identity"))):
    with DB.begin() as db:
        row = db.get(AccessRequest, str(identifier), with_for_update=True)
        if row is None:
            raise HTTPException(404, "Access request not found")
        if row.status != "Pending":
            raise HTTPException(409, "The access request has already been reviewed")
        if row.requester == user.username:
            raise HTTPException(403, "A different administrator must review this request")
        requester = db.get(User, row.requester, with_for_update=True)
        if body.decision == "Approved":
            if not requester.active or requester.role == "Administrator":
                raise HTTPException(409, "The account is ineligible for a role change")
            requester.role = row.requested_role
            db.execute(update(Session).where(Session.username == requester.username).values(revoked=True))
        row.status = body.decision
        row.reviewer = user.username
        row.reviewed = now()
        audit(db, user.username, f"access_request_{row.status.lower()}", row.id, "security")
        notify(db, requester.username, f"Access request {row.status.lower()}", row.id)
        return access_result(row)
