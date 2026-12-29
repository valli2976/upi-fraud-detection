"""Password hashing, JWT and roles."""
import hashlib
import hmac
import os
from datetime import timedelta

import jwt
from fastapi import Depends, HTTPException
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from api.db import Audit, Session, User, now

bearer = HTTPBearer(auto_error=False)


def secret() -> str:
    value = os.getenv("JWT_SECRET", "")
    if len(value) < 32:
        raise RuntimeError("Set JWT_SECRET to at least 32 random characters")
    return value


def hash_password(password: str, salt: bytes | None = None) -> str:
    salt = salt or os.urandom(16)
    digest = hashlib.scrypt(password.encode(), salt=salt, n=2**14, r=8, p=1)
    return f"{salt.hex()}:{digest.hex()}"


def check_password(password: str, stored: str) -> bool:
    salt = bytes.fromhex(stored.split(":")[0])
    return hmac.compare_digest(hash_password(password, salt), stored)


def audit(username: str, action: str, detail: str = "") -> None:
    with Session() as session:
        session.add(Audit(username=username, action=action, detail=detail[:300]))
        session.commit()


def seed_users() -> None:
    """Create or update the accounts named in environment variables."""
    for role in ("admin", "analyst"):
        password = os.getenv(f"{role.upper()}_PASSWORD")
        if not password:
            continue
        if len(password) < 12:
            raise RuntimeError(f"{role.upper()}_PASSWORD needs at least 12 characters")
        with Session() as session:
            session.merge(User(username=role, password_hash=hash_password(password), role=role))
            session.commit()


def token_for(user: User) -> str:
    return jwt.encode({"sub": user.username, "exp": now() + timedelta(hours=1)},
                      secret(), algorithm="HS256")


def require(*roles: str):
    def check(credentials: HTTPAuthorizationCredentials | None = Depends(bearer)) -> User:
        if credentials is None:
            raise HTTPException(401, "Sign in required")
        try:
            claims = jwt.decode(credentials.credentials, secret(), algorithms=["HS256"],
                                options={"require": ["exp", "sub"]})
        except jwt.InvalidTokenError:
            raise HTTPException(401, "Invalid or expired token")
        with Session() as session:
            user = session.get(User, claims["sub"])
        if user is None or user.role not in roles:
            raise HTTPException(403, "Not allowed")
        return user
    return check
