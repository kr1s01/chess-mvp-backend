from __future__ import annotations

from datetime import UTC, datetime, timedelta

from fastapi import HTTPException, status
from sqlalchemy import or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.security import (
    SecurityError,
    create_access_token,
    create_refresh_token,
    decode_token,
    get_password_hash,
    hash_refresh_token,
    verify_password,
)
from app.db.models.user import RefreshToken, User
from app.schemas.auth import AuthResponse, LoginRequest, RegisterRequest, TokenPair
from app.schemas.user import UserRead


class AuthService:
    def __init__(self, db: AsyncSession) -> None:
        self.db = db
        self.settings = get_settings()

    async def register(self, payload: RegisterRequest) -> AuthResponse:
        normalized_email = payload.email.strip().lower()
        stmt = select(User).where(or_(User.username == payload.username, User.email == normalized_email))
        existing = await self.db.scalar(stmt)
        if existing:
            raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Username or email already exists")

        user = User(
            username=payload.username,
            email=normalized_email,
            password_hash=get_password_hash(payload.password),
            rating=self.settings.default_rating,
        )
        self.db.add(user)
        try:
            await self.db.flush()
            tokens = await self._issue_tokens(user)
            await self.db.commit()
        except IntegrityError as exc:
            await self.db.rollback()
            raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Username or email already exists") from exc
        await self.db.refresh(user)

        return AuthResponse(user=UserRead.model_validate(user), tokens=tokens)

    async def login(self, payload: LoginRequest) -> AuthResponse:
        normalized_email = payload.email.strip().lower()
        user = await self.db.scalar(select(User).where(User.email == normalized_email))
        if not user or not verify_password(payload.password, user.password_hash):
            raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid credentials")

        if not user.is_active:
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="User is inactive")

        tokens = await self._issue_tokens(user)
        await self.db.commit()
        return AuthResponse(user=UserRead.model_validate(user), tokens=tokens)

    async def refresh(self, refresh_token: str) -> TokenPair:
        try:
            decode_token(refresh_token, expected_type="refresh")
        except SecurityError as exc:
            raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail=str(exc)) from exc

        async with self.db.begin():
            token_hash = hash_refresh_token(refresh_token)
            stmt = (
                select(RefreshToken)
                .where(RefreshToken.token_hash == token_hash, RefreshToken.revoked_at.is_(None))
                .with_for_update()
            )
            token_row = await self.db.scalar(stmt)
            now = datetime.now(UTC)
            if not token_row or token_row.expires_at <= now:
                raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Refresh token is invalid or expired")

            token_row.revoked_at = now
            user = await self.db.get(User, token_row.user_id)
            if not user or not user.is_active:
                raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="User is not available")

            tokens = await self._issue_tokens(user)
        return tokens

    async def logout(self, current_user: User, refresh_token: str) -> None:
        token_hash = hash_refresh_token(refresh_token)
        token_row = await self.db.scalar(
            select(RefreshToken).where(RefreshToken.token_hash == token_hash, RefreshToken.revoked_at.is_(None))
        )
        if not token_row:
            return
        if token_row.user_id != current_user.id:
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Cannot revoke another user's token")
        token_row.revoked_at = datetime.now(UTC)
        await self.db.commit()

    async def _issue_tokens(self, user: User) -> TokenPair:
        access_token = create_access_token(str(user.id))
        refresh_token = create_refresh_token(str(user.id))

        expires_at = datetime.now(UTC) + timedelta(days=self.settings.refresh_token_expire_days)
        token_row = RefreshToken(user_id=user.id, token_hash=hash_refresh_token(refresh_token), expires_at=expires_at)
        self.db.add(token_row)

        return TokenPair(access_token=access_token, refresh_token=refresh_token)
