"""Local account, password, and session storage for the web studio.

Responsibility: provide optional local accounts with PBKDF2 password hashing,
opaque server-side sessions, CSRF tokens, and login throttling.
Workflow: FastAPI auth routes/dependencies; owner IDs flow into job manifests.
Inputs: email/password, session tokens, cookies, and configuration.
Outputs: public user records, authenticated session records, and CSRF values.
Interacts with: API app, web-job manager, SQLite under artifacts/web.

This is a local-first auth layer, not an enterprise identity system. Passwords
and session tokens are never stored or logged in plaintext.
"""

from __future__ import annotations

import hashlib
import hmac
import re
import secrets
import sqlite3
import threading
import time
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from pathlib import Path

PBKDF2_ITERATIONS = 390_000
_DUMMY_SALT = b"\x00" * 16
SESSION_COOKIE = "lecture_session"
CSRF_COOKIE = "lecture_csrf"
_EMAIL = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


class AuthError(ValueError):
    """Generic auth failure safe to return to clients."""


@dataclass(frozen=True, slots=True)
class PublicUser:
    user_id: str
    email: str
    created_at: str

    def to_dict(self) -> dict[str, str]:
        return {
            "user_id": self.user_id,
            "email": self.email,
            "created_at": self.created_at,
        }


@dataclass(frozen=True, slots=True)
class SessionUser:
    user: PublicUser
    csrf_token: str
    expires_at: str


class LoginRateLimiter:
    def __init__(self, *, max_attempts: int = 5, window_seconds: float = 900.0) -> None:
        self.max_attempts = max_attempts
        self.window_seconds = window_seconds
        self._attempts: dict[str, list[float]] = {}
        self._lock = threading.Lock()

    def _prune(self, key: str, now: float) -> list[float]:
        values = [value for value in self._attempts.get(key, []) if now - value < self.window_seconds]
        if values:
            self._attempts[key] = values
        else:
            self._attempts.pop(key, None)
        return values

    def check(self, key: str) -> bool:
        now = time.time()
        with self._lock:
            return len(self._prune(key, now)) < self.max_attempts

    def fail(self, key: str) -> None:
        now = time.time()
        with self._lock:
            values = self._prune(key, now)
            values.append(now)
            self._attempts[key] = values

    def reset(self, key: str) -> None:
        with self._lock:
            self._attempts.pop(key, None)


class AuthStore:
    def __init__(self, database_path: Path | str, *, session_hours: float = 12.0) -> None:
        self.path = Path(database_path).expanduser().resolve()
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.session_hours = session_hours
        self._lock = threading.RLock()
        self._connection = sqlite3.connect(
            self.path, check_same_thread=False, isolation_level=None
        )
        self._connection.row_factory = sqlite3.Row
        with self._lock:
            self._connection.execute("PRAGMA journal_mode=WAL")
            self._connection.execute("PRAGMA foreign_keys=ON")
            self._connection.executescript(
                """
                CREATE TABLE IF NOT EXISTS users (
                    user_id TEXT PRIMARY KEY,
                    email TEXT NOT NULL UNIQUE,
                    password_hash TEXT NOT NULL,
                    salt TEXT NOT NULL,
                    iterations INTEGER NOT NULL,
                    created_at TEXT NOT NULL,
                    is_active INTEGER NOT NULL DEFAULT 1
                );
                CREATE TABLE IF NOT EXISTS sessions (
                    session_hash TEXT PRIMARY KEY,
                    user_id TEXT NOT NULL,
                    csrf_token TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    expires_at TEXT NOT NULL,
                    FOREIGN KEY(user_id) REFERENCES users(user_id) ON DELETE CASCADE
                );
                CREATE INDEX IF NOT EXISTS sessions_user ON sessions(user_id);
                CREATE INDEX IF NOT EXISTS sessions_expiry ON sessions(expires_at);
                """
            )

    @staticmethod
    def normalize_email(email: str) -> str:
        value = (email or "").strip().casefold()
        if len(value) > 320 or not _EMAIL.fullmatch(value):
            raise AuthError("Enter a valid email address.")
        return value

    @staticmethod
    def _hash_password(password: str, salt: bytes, iterations: int) -> str:
        digest = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, iterations)
        return digest.hex()

    @staticmethod
    def _validate_password(password: str) -> None:
        if not isinstance(password, str) or len(password) < 10:
            raise AuthError("Password must be at least 10 characters.")
        if len(password) > 512:
            raise AuthError("Password is too long.")

    def register(self, email: str, password: str) -> PublicUser:
        normalized = self.normalize_email(email)
        self._validate_password(password)
        salt = secrets.token_bytes(16)
        iterations = PBKDF2_ITERATIONS
        password_hash = self._hash_password(password, salt, iterations)
        user_id = f"usr_{secrets.token_hex(12)}"
        created_at = datetime.now(timezone.utc).isoformat()
        with self._lock:
            try:
                self._connection.execute(
                    "INSERT INTO users(user_id,email,password_hash,salt,iterations,created_at,is_active) VALUES (?,?,?,?,?,?,1)",
                    (user_id, normalized, password_hash, salt.hex(), iterations, created_at),
                )
            except sqlite3.IntegrityError as exc:
                raise AuthError("An account with that email already exists.") from exc
        return PublicUser(user_id=user_id, email=normalized, created_at=created_at)

    def authenticate(self, email: str, password: str) -> PublicUser | None:
        try:
            normalized = self.normalize_email(email)
        except AuthError:
            return None
        with self._lock:
            row = self._connection.execute(
                "SELECT * FROM users WHERE email=? AND is_active=1", (normalized,)
            ).fetchone()
        if row is None:
            # Keep the failed-login path close to the existing-account path so
            # timing does not reveal whether the account exists.
            self._hash_password(password or "", _DUMMY_SALT, PBKDF2_ITERATIONS)
            return None
        calculated = self._hash_password(
            password or "", bytes.fromhex(row["salt"]), int(row["iterations"])
        )
        if not hmac.compare_digest(calculated, row["password_hash"]):
            return None
        return PublicUser(
            user_id=row["user_id"],
            email=row["email"],
            created_at=row["created_at"],
        )

    def create_session(self, user: PublicUser) -> tuple[str, SessionUser]:
        token = secrets.token_urlsafe(32)
        csrf = secrets.token_urlsafe(24)
        session_hash = hashlib.sha256(token.encode()).hexdigest()
        now = datetime.now(timezone.utc)
        expires = now + timedelta(hours=self.session_hours)
        with self._lock:
            self._connection.execute(
                "INSERT INTO sessions(session_hash,user_id,csrf_token,created_at,expires_at) VALUES (?,?,?,?,?)",
                (session_hash, user.user_id, csrf, now.isoformat(), expires.isoformat()),
            )
            self._connection.execute("DELETE FROM sessions WHERE expires_at < ?", (now.isoformat(),))
        return token, SessionUser(user=user, csrf_token=csrf, expires_at=expires.isoformat())

    def get_session(self, token: str | None) -> SessionUser | None:
        if not token:
            return None
        session_hash = hashlib.sha256(token.encode()).hexdigest()
        now = datetime.now(timezone.utc).isoformat()
        with self._lock:
            row = self._connection.execute(
                "SELECT s.*, u.email, u.created_at AS user_created_at FROM sessions s JOIN users u ON u.user_id=s.user_id WHERE s.session_hash=? AND s.expires_at>? AND u.is_active=1",
                (session_hash, now),
            ).fetchone()
        if row is None:
            return None
        return SessionUser(
            user=PublicUser(
                user_id=row["user_id"],
                email=row["email"],
                created_at=row["user_created_at"],
            ),
            csrf_token=row["csrf_token"],
            expires_at=row["expires_at"],
        )

    def delete_session(self, token: str | None) -> None:
        if not token:
            return
        session_hash = hashlib.sha256(token.encode()).hexdigest()
        with self._lock:
            self._connection.execute("DELETE FROM sessions WHERE session_hash=?", (session_hash,))

    def create_user(self, email: str, password: str) -> PublicUser:
        return self.register(email, password)


__all__ = [
    "AuthError",
    "AuthStore",
    "CSRF_COOKIE",
    "LoginRateLimiter",
    "PublicUser",
    "SESSION_COOKIE",
    "SessionUser",
]
