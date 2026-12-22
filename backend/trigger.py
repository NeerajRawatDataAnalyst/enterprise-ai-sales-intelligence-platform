"""Starts the data pipeline: in this process locally, as a Cloud Run job in the cloud."""
from __future__ import annotations

import logging
import threading
from collections.abc import Callable

from core.config import Settings
from core.engine import Engine
from pipelines.ingestion.landing import Landing
from pipelines.runner import Pipeline, PipelineBusy

log = logging.getLogger("trigger")


class LocalTrigger:
    def __init__(self, engine: Engine, landing: Landing, on_done: Callable[[], None]) -> None:
        self.engine, self.landing, self.on_done = engine, landing, on_done
        self._thread: threading.Thread | None = None

    @property
    def running(self) -> bool:
        return bool(self._thread and self._thread.is_alive())

    def start(self, reason: str) -> str:
        if self.running:
            raise PipelineBusy("a pipeline run is already in progress")

        def work() -> None:
            try:
                Pipeline(self.engine, self.landing).run(reason)
            except PipelineBusy:
                log.warning("pipeline already running")
            finally:
                self.on_done()

        self._thread = threading.Thread(target=work, name="pipeline", daemon=True)
        self._thread.start()
        return "started"

    def wait(self, timeout: float = 120) -> None:
        if self._thread:
            self._thread.join(timeout)


class CloudRunJobTrigger:
    running = False  # Cloud Run holds the state; the runs table shows progress

    def __init__(self, job: str, session: object = None) -> None:
        self.job, self._session = job, session

    def start(self, reason: str) -> str:
        if self._session is None:
            import google.auth
            from google.auth.transport.requests import AuthorizedSession

            creds, _ = google.auth.default(scopes=["https://www.googleapis.com/auth/cloud-platform"])
            self._session = AuthorizedSession(creds)
        r = self._session.post(f"https://run.googleapis.com/v2/{self.job}:run", json={}, timeout=15)  # type: ignore[attr-defined]
        r.raise_for_status()
        return "submitted"


def make_trigger(s: Settings, engine: Engine, landing: Landing, on_done: Callable[[], None]) -> LocalTrigger | CloudRunJobTrigger:
    return CloudRunJobTrigger(s.pipeline_job) if s.pipeline_job else LocalTrigger(engine, landing, on_done)
