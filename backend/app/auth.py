"""Sign-in, sessions and the one access check (API-P0-016)."""

import hashlib
import secrets
from datetime import timedelta

from fastapi import APIRouter, HTTPException, Request, Response
from pydantic import BaseModel, Field
from sqlalchemy import delete, or_, select
from sqlalchemy.orm import Session as DbSession

from app import passwords
from app.models import Session, User, now
from app.users import USERNAME_PATTERN, find_user

# everything else needs a signed-in user, including routes added later
PUBLIC = {
    ("GET", "/api/health"),
    ("POST", "/api/sessions"),
    ("GET", "/api/sessions/current"),
    ("DELETE", "/api/sessions/current"),
}

IDLE_LIMIT = timedelta(days=7)
TOTAL_LIMIT = timedelta(days=30)
LOCK_AFTER = 5
LOCK_TIME = timedelta(minutes=5)
REFUSED = "Wrong username or password, or too many attempts. Wait a few minutes and try again."

router = APIRouter(prefix="/api/sessions")


class SignIn(BaseModel):
    username: str = Field(pattern=USERNAME_PATTERN)
    password: str = Field(min_length=1, max_length=passwords.MAX_LENGTH)


def _cookie_name(request):
    # cookies are shared between ports, so each copy of the app has its own name
    return f"tj_session_{request.app.state.settings.env_name}"


def _hash(token):
    return hashlib.sha256(token.encode()).hexdigest()


def _token_hash(request):
    token = request.cookies.get(_cookie_name(request))
    return _hash(token) if token else None


def signed_in_user(request):
    token_hash = _token_hash(request)
    if not token_hash:
        return None
    with DbSession(request.app.state.engine, expire_on_commit=False) as db:
        row = db.execute(
            select(Session, User)
            .join(User, User.id == Session.owner_id)
            .where(Session.token_hash == token_hash)
        ).first()
        if not row:
            return None
        session, user = row
        current = now()
        if session.expires_at <= current or session.last_seen_at <= current - IDLE_LIMIT:
            return None
        if current - session.last_seen_at > timedelta(minutes=1):
            session.last_seen_at = current
            db.commit()
        return user


def require_sign_in(request: Request):
    # imported here: the agent check builds on the user model and this module's list
    from app.agents import access

    request.state.agent = None
    if access.key_in_address(request):
        raise HTTPException(400, "Send an agent key in the Authorization header, not the address.")
    if (request.method, request.scope["route"].path) in PUBLIC:
        return
    if access.sent_key(request):
        request.state.user, request.state.agent = access.agent_from(request)
        return
    user = signed_in_user(request)
    if not user:
        raise HTTPException(401, "Sign in first.")
    request.state.user = user


@router.post("")
def sign_in(body: SignIn, request: Request, response: Response):
    settings = request.app.state.settings
    with DbSession(request.app.state.engine) as db:
        # the row lock makes attempts on one account take turns, so the count is exact
        user = find_user(db, body.username, lock=True)
        password_hash = user.password_hash if user else passwords.dummy_hash()
        correct = passwords.verify(password_hash, body.password)
        current = now()
        locked = bool(user and user.locked_until and user.locked_until > current)
        if not user or not correct or locked:
            if user and not locked:
                user.failed_count += 1
                if user.failed_count >= LOCK_AFTER:
                    user.failed_count, user.locked_until = 0, current + LOCK_TIME
                db.commit()
            raise HTTPException(401, REFUSED)
        user.failed_count, user.locked_until = 0, None
        db.execute(
            delete(Session).where(
                or_(
                    Session.expires_at <= current,
                    Session.last_seen_at <= current - IDLE_LIMIT,
                    Session.token_hash == _token_hash(request),
                )
            )
        )
        token = secrets.token_urlsafe(32)
        db.add(
            Session(
                token_hash=_hash(token),
                owner_id=user.id,
                last_seen_at=current,
                expires_at=current + TOTAL_LIMIT,
            )
        )
        username = user.username
        db.commit()
    response.set_cookie(
        _cookie_name(request),
        token,
        max_age=int(TOTAL_LIMIT.total_seconds()),
        httponly=True,
        samesite="strict",
        secure=settings.cookie_secure,
        path="/",
    )
    return {"username": username}


@router.get("/current")
def current_session(request: Request):
    user = signed_in_user(request)
    return {"username": user.username if user else None}


@router.delete("/current", status_code=204)
def sign_out(request: Request, response: Response):
    token_hash = _token_hash(request)
    if token_hash:
        with DbSession(request.app.state.engine) as db:
            db.execute(delete(Session).where(Session.token_hash == token_hash))
            db.commit()
    response.delete_cookie(
        _cookie_name(request),
        path="/",
        httponly=True,
        samesite="strict",
        secure=request.app.state.settings.cookie_secure,
    )
