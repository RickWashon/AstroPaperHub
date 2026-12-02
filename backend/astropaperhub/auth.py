"""Single-use invitations and revocable server-side sessions for local pilot users."""
import hashlib
import secrets
from datetime import datetime, timedelta, timezone
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from fastapi.security import APIKeyCookie
from pydantic import BaseModel, ConfigDict, SecretStr, Field
from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from .db import get_session
from .models import User, LoginInvitation, LoginSession

COOKIE = 'aph_session'
SESSION_SECONDS = 7 * 24 * 60 * 60
# Current deployment is loopback only via SSH. No wildcard or reflected origins.
LOCAL_ORIGINS = {f'http://{host}:{port}' for host in ('localhost', '127.0.0.1') for port in (5173, 8000)}
router = APIRouter(prefix='/api/auth', tags=['identity'])
cookie_auth = APIKeyCookie(name=COOKIE, auto_error=False)


def digest(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def issue_invitation(session: Session, handle: str) -> str:
    user = session.scalar(select(User).where(User.handle == handle))
    if user is None:
        user = User(handle=handle, created_at=datetime.now(timezone.utc))
        session.add(user)
        session.flush()
    session.execute(delete(LoginInvitation).where(LoginInvitation.user_id == user.id))
    token = secrets.token_urlsafe(32)
    session.add(LoginInvitation(token_hash=digest(token), user_id=user.id,
        expires_at=datetime.now(timezone.utc) + timedelta(hours=24)))
    return token


def require_origin(request: Request):
    if request.headers.get('origin') not in LOCAL_ORIGINS:
        raise HTTPException(403, 'Untrusted or missing request origin')


def current_user(token: Annotated[str | None, Depends(cookie_auth)],
                 session: Annotated[Session, Depends(get_session)]) -> User:
    user = session.scalar(select(User).join(LoginSession).where(
        LoginSession.token_hash == digest(token or ''),
        LoginSession.expires_at > datetime.now(timezone.utc)))
    if user is None:
        raise HTTPException(401, 'Login required')
    return user


class UserView(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    handle: str


class InvitationLogin(BaseModel):
    model_config = ConfigDict(extra='forbid')
    token: SecretStr = Field(min_length=43, max_length=43)


@router.post('/login', response_model=UserView, dependencies=[Depends(require_origin)])
def login(payload: InvitationLogin, request: Request, response: Response,
          session: Annotated[Session, Depends(get_session)]):
    user_id = session.scalar(delete(LoginInvitation).where(
        LoginInvitation.token_hash == digest(payload.token.get_secret_value()),
        LoginInvitation.expires_at > datetime.now(timezone.utc)).returning(LoginInvitation.user_id))
    if user_id is None:
        raise HTTPException(401, 'Invitation invalid, expired or already used')
    # Rotate an existing browser session rather than leaving it usable.
    old = request.cookies.get(COOKIE)
    if old:
        session.execute(delete(LoginSession).where(LoginSession.token_hash == digest(old)))
    token = secrets.token_urlsafe(32)
    session.add(LoginSession(token_hash=digest(token), user_id=user_id,
        expires_at=datetime.now(timezone.utc) + timedelta(seconds=SESSION_SECONDS)))
    user = session.get(User, user_id)
    session.commit()
    response.set_cookie(COOKIE, token, max_age=SESSION_SECONDS, httponly=True,
        secure=False, samesite='strict', path='/api')  # Local HTTP over an SSH tunnel only.
    response.headers['Cache-Control'] = 'no-store'
    return user


@router.get('/me', response_model=UserView)
def me(user: Annotated[User, Depends(current_user)]):
    return user


@router.post('/logout', status_code=204, dependencies=[Depends(require_origin)])
def logout(request: Request, response: Response, session: Annotated[Session, Depends(get_session)]):
    session.execute(delete(LoginSession).where(LoginSession.token_hash == digest(request.cookies.get(COOKIE, ''))))
    session.commit()
    response.delete_cookie(COOKIE, path='/api', httponly=True, samesite='strict')
    response.headers['Cache-Control'] = 'no-store'
