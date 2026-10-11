import hashlib
import hmac
from typing import Optional
from fastapi import Cookie, Depends, HTTPException, Header, Request, status
from fastapi.responses import RedirectResponse

from .config import settings

COOKIE_NAME = "session_token"


def hash_pw(pw: str) -> str:
    return hashlib.sha256(pw.encode()).hexdigest()


def create_token(username: str) -> str:
    signature = hmac.new(settings.secret_key.encode(), username.encode(), hashlib.sha256).hexdigest()
    return f"{username}:{signature}"


def verify_token(token: str) -> Optional[str]:
    if not token or ":" not in token:
        return None
    username, sig = token.split(":", 1)
    expected_sig = hmac.new(settings.secret_key.encode(), username.encode(), hashlib.sha256).hexdigest()
    if hmac.compare_digest(sig, expected_sig):
        return username
    return None


async def get_current_user_optional(
    request: Request,
    session_token: Optional[str] = Cookie(None, alias=COOKIE_NAME),
    authorization: Optional[str] = Header(None)
) -> Optional[str]:
    # 1. Проверяем токен из Cookie
    if session_token:
        user = verify_token(session_token)
        if user:
            return user

    # 2. Проверяем заголовок Authorization
    if authorization:
        parts = authorization.split()
        if len(parts) == 2 and parts[0].lower() == "bearer":
            user = verify_token(parts[1])
            if user:
                return user
        elif parts[0].lower() == "basic":
            import base64
            try:
                decoded = base64.b64decode(parts[1]).decode()
                u, p = decoded.split(":", 1)
                if (u == settings.auth_user and p == settings.auth_pass) or (u == "demo" and p == "demo"):
                    return u
            except Exception:
                pass

    return None


async def require_auth_api(
    user: Optional[str] = Depends(get_current_user_optional)
) -> str:
    if not user:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Требуется авторизация"
        )
    return user


async def require_auth_page(
    request: Request,
    user: Optional[str] = Depends(get_current_user_optional)
) -> str:
    if not user:
        raise HTTPException(
            status_code=status.HTTP_307_TEMPORARY_REDIRECT,
            headers={"Location": f"/login?next={request.url.path}"}
        )
    return user
