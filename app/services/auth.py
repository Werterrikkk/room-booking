import asyncio
import hashlib
import secrets
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

from argon2 import PasswordHasher
from argon2.exceptions import VerifyMismatchError
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.errors import Forbidden, Unauthorized
from app.models import User
from app.repositories import users
from app.schemas import TokenRequest, TokenResponse

hasher = PasswordHasher()


def digest(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def require_admin(user: User) -> None:
    if not user.is_admin:
        raise Forbidden("Операция доступна только администратору")


@dataclass
class AuthService:
    sessions: async_sessionmaker[AsyncSession]

    async def login(self, data: TokenRequest) -> TokenResponse:
        async with self.sessions() as db:
            user = await users.by_name(db, data.username)
        if user is None:
            raise Unauthorized()
        try:
            await asyncio.to_thread(
                hasher.verify, user.password_hash, data.password.get_secret_value()
            )
        except VerifyMismatchError as exc:
            raise Unauthorized() from exc

        token = secrets.token_urlsafe(32)
        expires_at = datetime.now(UTC) + timedelta(hours=12)
        async with self.sessions.begin() as db:
            await users.issue_token(db, user.id, digest(token), expires_at)
        return TokenResponse(access_token=token)

    async def authenticate(self, token: str) -> User:
        async with self.sessions() as db:
            user = await users.by_token(db, digest(token))
        if user is None:
            raise Unauthorized()
        return user
