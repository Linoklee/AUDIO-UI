#登录认证和权限检查；校验令牌，判断管理员身份，检查过期
import hashlib
import secrets
from collections.abc import Generator
from datetime import UTC, datetime, timedelta
from typing import Annotated

from fastapi import Depends, HTTPException, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session

from app.models import AccessSession, Participant
from app.schemas import SessionRead

bearer = HTTPBearer(auto_error=False)


def get_db(request: Request) -> Generator[Session]:
    with request.app.state.session_factory() as db:
        yield db


# FastAPI 看到 Db 参数时，会为这次请求提供数据库会话。
Db = Annotated[Session, Depends(get_db)]


def password_hash(password: str, salt: str | None = None) -> str:
    """研究密码只保存摘要，不保存明文。"""
    salt = salt or secrets.token_hex(16)
    digest = hashlib.scrypt(password.encode(), salt=bytes.fromhex(salt), n=16384, r=8, p=1)
    return f"scrypt${salt}${digest.hex()}"


def verify_password(password: str, encoded: str) -> bool:
    _, salt, _digest = encoded.split("$")
    return secrets.compare_digest(password_hash(password, salt), encoded)


def token_hash(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def session_expired(auth: AccessSession) -> bool:
    return auth.expires_at <= datetime.now(UTC)


def issue_session(db: Session, role: str, participant: Participant | None = None):
    """发放令牌，后续请求用令牌识别角色和参与者。"""
    token = secrets.token_urlsafe(32)
    expires = datetime.now(UTC) + timedelta(hours=8 if role == "manager" else 168)
    db.add(
        AccessSession(
            token_hash=token_hash(token),
            role=role,
            participant_id=participant.id if participant else None,
            expires_at=expires,
        )
    )
    return SessionRead(
        access_token=token,
        expires_at=expires,
        uid=participant.uid if participant else None,
        study_id=participant.study_id if participant else None,
    )


def authenticated(
    db: Db,
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer)],
) -> AccessSession:
    auth = db.get(AccessSession, token_hash(credentials.credentials)) if credentials else None
    if auth is None or session_expired(auth):
        raise HTTPException(
            401, "Missing, invalid or expired session", headers={"WWW-Authenticate": "Bearer"}
        )
    return auth


Authenticated = Annotated[AccessSession, Depends(authenticated)]


def manager_session(auth: Authenticated) -> AccessSession:
    """管理接口要求管理者身份。"""
    if auth.role != "manager":
        raise HTTPException(403, "Study manager access required")
    return auth


Manager = Annotated[AccessSession, Depends(manager_session)]


def current_participant(auth: Authenticated, db: Db) -> Participant:
    if auth.role != "participant":
        raise HTTPException(403, "Participant session required")
    return db.get(Participant, auth.participant_id)


CurrentParticipant = Annotated[Participant, Depends(current_participant)]
