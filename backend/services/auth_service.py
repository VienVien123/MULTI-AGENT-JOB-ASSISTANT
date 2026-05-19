from __future__ import annotations

import hashlib, hmac, secrets
from datetime import datetime, timezone
from typing import Literal
from uuid import uuid4

from fastapi import Depends, HTTPException, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from backend.database.models import User, Session as DBSession

UserRole = Literal["candidate", "hr"]
security = HTTPBearer(auto_error=False)


class RegisterRequest(BaseModel):
    email: str = Field(min_length=3, max_length=255)
    password: str = Field(min_length=6, max_length=128)
    full_name: str | None = Field(default=None, max_length=100)
    role: UserRole = "candidate"


class LoginRequest(BaseModel):
    email: str = Field(min_length=3, max_length=255)
    password: str = Field(min_length=1, max_length=128)


class AuthUser(BaseModel):
    user_id: str
    email: str
    full_name: str | None = None
    role: UserRole
    created_at: str


class AuthResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    user: AuthUser


class AuthService:
    def __init__(self, db: Session):
        self.db = db

    def register(self, body: RegisterRequest) -> AuthResponse:
        email = body.email.lower().strip()
        if self.db.query(User).filter(User.email == email).first():
            raise HTTPException(status_code=409, detail="Email already registered.")

        user = User(
            user_id=str(uuid4()),
            email=email,
            password_hash=self._hash_password(body.password),
            full_name=body.full_name,
            role=body.role,
        )
        self.db.add(user)
        self.db.commit()
        self.db.refresh(user)
        return self._create_auth_response(user)

    def login(self, body: LoginRequest) -> AuthResponse:
        email = body.email.lower().strip()
        user = self.db.query(User).filter(User.email == email).first()
        if not user or not self._verify_password(body.password, user.password_hash):
            raise HTTPException(status_code=401, detail="Invalid email or password.")
        return self._create_auth_response(user)

    def logout(self, token: str) -> None:
        self.db.query(DBSession).filter(DBSession.token == token).delete()
        self.db.commit()

    def get_user_by_token(self, token: str) -> AuthUser:
        session = self.db.query(DBSession).filter(DBSession.token == token).first()
        if not session:
            raise HTTPException(status_code=401, detail="Invalid or expired token.")
        user = self.db.query(User).filter(User.user_id == session.user_id).first()
        if not user:
            raise HTTPException(status_code=401, detail="Invalid or expired token.")
        return self._to_auth_user(user)

    def _create_auth_response(self, user: User) -> AuthResponse:
        token = secrets.token_urlsafe(32)
        self.db.add(DBSession(token=token, user_id=user.user_id))
        self.db.commit()
        return AuthResponse(access_token=token, user=self._to_auth_user(user))

    @staticmethod
    def _to_auth_user(user: User) -> AuthUser:
        return AuthUser(
            user_id=user.user_id,
            email=user.email,
            full_name=user.full_name,
            role=user.role,
            created_at=user.created_at.isoformat() if user.created_at else "",
        )

    @staticmethod
    def _hash_password(password: str) -> str:
        salt = secrets.token_hex(16)
        digest = hashlib.pbkdf2_hmac("sha256", password.encode(), salt.encode(), 120_000).hex()
        return f"{salt}:{digest}"

    @staticmethod
    def _verify_password(password: str, password_hash: str) -> bool:
        try:
            salt, expected = password_hash.split(":", 1)
        except ValueError:
            return False
        actual = hashlib.pbkdf2_hmac("sha256", password.encode(), salt.encode(), 120_000).hex()
        return hmac.compare_digest(actual, expected)


def get_auth_service(request: Request) -> AuthService:
    return AuthService(db=request.app.state.db())


def get_current_user(
    request: Request,
    credentials: HTTPAuthorizationCredentials | None = Depends(security),
) -> AuthUser:
    if not credentials:
        raise HTTPException(status_code=401, detail="Missing bearer token.")
    return get_auth_service(request).get_user_by_token(credentials.credentials)


def require_hr(current_user: AuthUser = Depends(get_current_user)) -> AuthUser:
    if current_user.role != "hr":
        raise HTTPException(status_code=403, detail="HR role required.")
    return current_user

def require_candidate(current_user: AuthUser = Depends(get_current_user)) -> AuthUser:
    if current_user.role != "candidate":
        raise HTTPException(status_code=403, detail="Candidate role required.")
    return current_user

