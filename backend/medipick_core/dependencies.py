"""
MediPick Core — FastAPI auth dependency shared by both backends.

get_current_user: Bearer JWT → active User. One behaviour everywhere:
  * missing header          → 401 TOKEN_MISSING
  * expired / invalid token → 401 TOKEN_EXPIRED / TOKEN_INVALID
  * scope "challenge"       → 403 CHALLENGE_REQUIRED (finish the security challenge first)
  * any other non-full scope→ 401 TOKEN_INVALID
  * inactive user           → 403 ACCOUNT_SUSPENDED
App-specific dependencies (staff context, customer profile) stay in each backend.
"""
from __future__ import annotations

import uuid

from fastapi import Depends
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from jose import ExpiredSignatureError, JWTError
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from medipick_core.database import get_db
from medipick_core.exceptions import MediPickException
from medipick_core.models.user import User
from medipick_core.security import decode_access_token

bearer_scheme = HTTPBearer(auto_error=False, description="Access token from the sign-in endpoint")


async def get_current_user(
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
    db: AsyncSession = Depends(get_db),
) -> User:
    if credentials is None:
        raise MediPickException("TOKEN_MISSING", 401, "Authorization header is required.")
    try:
        payload = decode_access_token(credentials.credentials)
    except ExpiredSignatureError:
        raise MediPickException("TOKEN_EXPIRED", 401, "Your session has expired. Please sign in again.")
    except JWTError:
        raise MediPickException("TOKEN_INVALID", 401, "Invalid or expired access token.")

    scope = payload.get("scope", "full")
    if scope == "challenge":
        raise MediPickException(
            "CHALLENGE_REQUIRED", 403, "Security challenge required. Complete surname verification first."
        )
    if scope != "full":
        raise MediPickException("TOKEN_INVALID", 401, "This token cannot be used here.")

    try:
        user_id = uuid.UUID(str(payload.get("sub")))
    except ValueError:
        raise MediPickException("TOKEN_INVALID", 401, "Token payload is malformed.")

    user = (await db.execute(select(User).where(User.id == user_id))).scalar_one_or_none()
    if user is None:
        raise MediPickException("TOKEN_INVALID", 401, "User not found.")
    if not user.is_active:
        raise MediPickException("ACCOUNT_SUSPENDED", 403, "This account has been suspended.")
    return user
