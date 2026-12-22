"""Audit trail: every sign-in, data access, tool call and admin change. Written to logs and ops.audit_log."""
from __future__ import annotations

import json
import logging
from datetime import UTC, datetime
from typing import Any

from core.engine import Engine
from core.logs import request_id
from core.rbac import Principal

log = logging.getLogger("audit")


class Audit:
    def __init__(self, engine: Engine) -> None:
        self.engine = engine

    def write(self, actor: Principal | str, action: str, target: str = "", outcome: str = "ok", **detail: Any) -> None:
        email, role = (actor.email, str(actor.role)) if isinstance(actor, Principal) else (actor, "")
        row = {"event_time": datetime.now(UTC), "actor": email, "role": role, "action": action, "target": target[:200], "outcome": outcome,
               "detail": json.dumps(detail, default=str)[:2000], "request_id": request_id.get()}
        log.info(action, extra={"fields": {k: v for k, v in row.items() if k != "event_time"}})
        try:
            self.engine.append("ops.audit_log", row)
        except Exception:  # the log line above is the durable copy; a warehouse hiccup must not break the request
            log.exception("audit row could not be stored")

    def recent(self, limit: int = 200) -> list[dict[str, Any]]:
        return self.engine.query("SELECT event_time, actor, role, action, target, outcome, detail, request_id FROM ops.audit_log ORDER BY event_time DESC LIMIT @n", {"n": limit})
