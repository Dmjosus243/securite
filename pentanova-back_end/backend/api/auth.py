from collections import defaultdict, deque
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from hashlib import scrypt
from hmac import compare_digest
from secrets import token_bytes
from time import monotonic

from fastapi import Depends, HTTPException, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from jose import JWTError, jwt

from backend.config import Settings
from backend.db.models import Role

ROLES = {"viewer": 0, "analyst": 1, "admin": 2}
scheme = HTTPBearer(auto_error=False)


@dataclass(frozen=True)
class User:
    username: str
    role: Role


def password_hash(password: str, salt: bytes | None = None) -> str:
    salt = salt if salt is not None else token_bytes(16)
    digest = scrypt(password.encode(), salt=salt, n=16384, r=8, p=1)
    return f"{salt.hex()}:{digest.hex()}"


DUMMY_HASH = password_hash("dummy-account")


def matches_password(password: str, expected: str) -> bool:
    salt, _, _ = expected.partition(":")
    return compare_digest(password_hash(password, bytes.fromhex(salt)), expected)


def issue_token(user: User, secret: str) -> str:
    now = datetime.now(UTC)
    return jwt.encode(
        {"sub": user.username, "role": user.role, "iat": now,
         "exp": now + timedelta(hours=1), "aud": "kengela", "iss": "kengela"},
        secret, algorithm="HS256",
    )


def authenticate(token: str, settings: Settings) -> User:
    if not token or len(token) > 4096:
        raise HTTPException(401, "Identifiants invalides")
    try:
        claims = jwt.decode(
            token, settings.jwt_secret, algorithms=["HS256"], issuer="kengela",
            audience="kengela", options={"require_exp": True, "require_sub": True},
        )
    except JWTError as exc:
        raise HTTPException(401, "Jeton invalide ou expiré") from exc
    if claims.get("role") not in ROLES or not claims["sub"]:
        raise HTTPException(401, "Jeton invalide ou expiré")
    return User(claims["sub"], claims["role"])


def require_role(minimum: Role):
    def require(
        request: Request,
        credentials: HTTPAuthorizationCredentials | None = Depends(scheme),
    ) -> User:
        user = authenticate(credentials.credentials if credentials else "", request.app.state.settings)
        if ROLES[user.role] < ROLES[minimum]:
            raise HTTPException(403, "Rôle insuffisant")
        return user

    return require


class RateLimiter:
    def __init__(self):
        self.requests: dict[tuple[str, str], deque[float]] = defaultdict(deque)
        self.sweep_at = 0.0

    def check(self, bucket: str, key: str, limit: int) -> None:
        now = monotonic()
        cutoff = now - 60
        if now >= self.sweep_at:
            self.requests = defaultdict(
                deque, {k: v for k, v in self.requests.items() if v[-1] > cutoff}
            )
            self.sweep_at = now + 60
        timestamps = self.requests[bucket, key]
        while timestamps and timestamps[0] <= cutoff:
            timestamps.popleft()
        if len(timestamps) >= limit:
            raise HTTPException(429, "Limite de requêtes atteinte", headers={"Retry-After": "60"})
        timestamps.append(now)
