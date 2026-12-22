"""Who may use the platform. Access is default-deny: a valid Google account is not enough, it must be registered here."""
from __future__ import annotations

import threading
import time
from datetime import UTC, datetime
from typing import Any

from core.engine import Engine
from core.rbac import Principal, Role

DEMO_USERS = [  # local development only; the domain is reserved and cannot receive mail
    ("admin@grdg.example", "Avery Admin", Role.ADMIN, "*"),
    ("leader@grdg.example", "Logan Leadership", Role.LEADERSHIP, "*"),
    ("manager.uk@grdg.example", "Morgan Manager (UK and Germany)", Role.SALES_MANAGER, "GB,DE"),
    ("analyst@grdg.example", "Ari Analyst", Role.ANALYST, "*"),
]
_COLS = "email, display_name, role, markets, active, session_version, updated_by, updated_at"


def to_principal(row: dict[str, Any]) -> Principal:
    markets = None if row["markets"] == "*" else tuple(m for m in (row["markets"] or "").split(",") if m)
    return Principal(row["email"], Role(row["role"]), row["display_name"] or row["email"], markets)


class UserStore:
    def __init__(self, engine: Engine, ttl: float = 30) -> None:
        self.engine, self.ttl = engine, ttl
        self._cache: dict[str, tuple[float, dict[str, Any] | None]] = {}
        self._lock = threading.Lock()

    def get(self, email: str) -> dict[str, Any] | None:
        email = email.lower()
        hit = self._cache.get(email)
        if hit and time.monotonic() - hit[0] < self.ttl:
            return hit[1]
        rows = self.engine.query(f"SELECT {_COLS} FROM ops.app_users WHERE email = @email", {"email": email})
        self._cache[email] = (time.monotonic(), rows[0] if rows else None)
        return rows[0] if rows else None

    def list(self) -> list[dict[str, Any]]:
        return self.engine.query(f"SELECT {_COLS} FROM ops.app_users ORDER BY email")

    def save(self, email: str, name: str, role: Role, markets: str, active: bool, by: str) -> dict[str, Any]:
        """Insert or update. Any change ends the user's existing sessions."""
        email = email.lower()
        with self._lock:
            self.engine.execute(
                """MERGE ops.app_users t USING (SELECT @email AS email) s ON t.email = s.email
                WHEN MATCHED THEN UPDATE SET display_name = @name, role = @role, markets = @markets, active = @active,
                  session_version = t.session_version + 1, updated_by = @by, updated_at = @at
                WHEN NOT MATCHED THEN INSERT (email, display_name, role, markets, active, session_version, updated_by, updated_at)
                  VALUES (@email, @name, @role, @markets, @active, 1, @by, @at)""",
                {"email": email, "name": name, "role": str(role), "markets": markets, "active": active, "by": by, "at": datetime.now(UTC)})
            self._cache.pop(email, None)
        return self.get(email)  # type: ignore[return-value]

    def end_sessions(self, email: str) -> None:
        self.engine.execute("UPDATE ops.app_users SET session_version = session_version + 1 WHERE email = @email", {"email": email.lower()})
        self._cache.pop(email.lower(), None)

    def seed_demo(self) -> None:
        for email, name, role, markets in DEMO_USERS:
            if not self.get(email):
                self.save(email, name, role, markets, True, "seed")
