from fastapi import APIRouter, Depends, Request
from fastapi.security import HTTPAuthorizationCredentials

from backend.services.auth_service import (
    AuthService,
    AuthUser,
    LoginRequest,
    RegisterRequest,
    get_current_user,
    security,
)

router = APIRouter(prefix="/auth", tags=["Auth"])


def _auth(request: Request) -> AuthService:
    return AuthService(db=request.app.state.db())


@router.post("/register")
async def register(request: Request, body: RegisterRequest):
    result = _auth(request).register(body)
    return {"success": True, "data": result.model_dump()}


@router.post("/login")
async def login(request: Request, body: LoginRequest):
    result = _auth(request).login(body)
    return {"success": True, "data": result.model_dump()}


@router.post("/logout")
async def logout(
    request: Request,
    credentials: HTTPAuthorizationCredentials = Depends(security),
):
    token = credentials.credentials if credentials else ""
    _auth(request).logout(token)
    return {"success": True, "message": "Logged out."}


@router.get("/me")
async def me(current_user: AuthUser = Depends(get_current_user)):
    return {"success": True, "data": current_user.model_dump()}
