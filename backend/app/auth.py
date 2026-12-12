import hashlib
import os
import secrets
from datetime import timedelta

import jwt
from argon2 import PasswordHasher
from argon2.exceptions import VerificationError
from fastapi import Depends, HTTPException, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from redis import Redis
from sqlalchemy import select

from .db import DB, Session, User, audit, now, uid

ROLES = {
    "Administrator": {"view", "operate", "request", "approve", "security", "identity", "audit", "configure"},
    "Cloud Analyst": {"view", "operate", "request"},
    "Integration Engineer": {"view", "operate", "request", "configure"},
    "Security Analyst": {"view", "security", "audit"},
    "Operations Manager": {"view", "approve", "audit", "operate"},
    "Read-Only Auditor": {"view", "audit"},
}
hasher = PasswordHasher()
bearer = HTTPBearer(auto_error=False)
cache = Redis.from_url(os.environ["REDIS_URL"])
jwt_key = os.environ["JWT_SECRET"]


def hash_token(token):
    return hashlib.sha256(token.encode()).hexdigest()


def throttle(request: Request, scope, limit, seconds):
    peer = request.client.host if request.client else "unknown"
    key = f"rate:{scope}:{peer}:{int(now().timestamp()) // seconds}"
    with cache.pipeline() as pipe:
        pipe.incr(key)
        pipe.expire(key, seconds)
        count, _ = pipe.execute()
    if count > limit:
        with DB.begin() as db:
            audit(db, peer, "rate_limited", scope, "security")
        raise HTTPException(429, "Request limit exceeded")


def issue(db, user):
    token = secrets.token_urlsafe(48)
    session = Session(id=uid(), username=user.username, digest=hash_token(token),
                      expires=now() + timedelta(days=1))
    db.add(session)
    access = jwt.encode({"sub": user.username, "sid": session.id, "iss": "qualisync",
                         "aud": "qualisync-api", "exp": now() + timedelta(minutes=15)},
                        jwt_key, algorithm="HS256")
    return {"access_token": access, "refresh_token": token, "token_type": "bearer",
            "username": user.username, "role": user.role,
            "permissions": sorted(ROLES[user.role])}


def login(db, username, password):
    user = db.get(User, username)
    try:
        valid = hasher.verify(user.password_hash if user else DUMMY, password)
    except VerificationError:
        valid = False
    if user and user.active and valid:
        user = db.get(User, username, with_for_update=True, populate_existing=True)
        if not user.active:
            return None
        audit(db, user.username, "login_success", "session", "security")
        return issue(db, user)
    audit(db, username, "login_failed", "session", "security")


DUMMY = hasher.hash(secrets.token_urlsafe(32))


def rotate(db, token):
    digest = hash_token(token)
    username = db.scalar(select(Session.username).where(Session.digest == digest))
    if username is None:
        return None
    user = db.get(User, username, with_for_update=True)
    session = db.scalar(select(Session).where(Session.digest == digest).with_for_update())
    if session is None or session.revoked or session.expires <= now():
        return None
    session.revoked = True
    return issue(db, user) if user.active else None


def authenticated(credentials: HTTPAuthorizationCredentials | None = Depends(bearer)):
    try:
        if credentials is None:
            raise jwt.InvalidTokenError()
        claims = jwt.decode(credentials.credentials, jwt_key, algorithms=["HS256"],
                            issuer="qualisync", audience="qualisync-api",
                            options={"require": ["exp", "sub", "sid"]})
        with DB() as db:
            session = db.get(Session, claims["sid"])
            user = db.get(User, claims["sub"])
            if (session and session.username == claims["sub"] and not session.revoked
                    and session.expires > now() and user and user.active):
                return user
    except jwt.InvalidTokenError:
        pass
    with DB.begin() as db:
        audit(db, "anonymous", "unauthenticated_request", "api", "security")
    raise HTTPException(401, "Authentication required", headers={"WWW-Authenticate": "Bearer"})


def require(permission):
    def permitted(request: Request, user: User = Depends(authenticated)):
        if permission in ROLES[user.role]:
            return user
        with DB.begin() as db:
            audit(db, user.username, "permission_denied", request.url.path[:160], "security")
        raise HTTPException(403, "Insufficient permissions")
    return permitted
