"""Persistent background worker pool for asynchronous evidence processing jobs (Stage 2)."""

from __future__ import annotations

import logging
import threading
import uuid
from concurrent.futures import Future, ThreadPoolExecutor
from datetime import datetime, timezone

from sqlalchemy.orm import Session, sessionmaker

from app.core.config import Settings, get_settings
from app.db.session import get_session_factory
from app.models import EvidenceProcessingJob, ProcessingJobStatus, User
from app.services.processing_service import _run_job_loop

logger = logging.getLogger(__name__)


class EvidenceJobWorker:
    """ThreadPool-backed persistent job runner decoupled from FastAPI request lifecycles."""

    def __init__(self, max_workers: int = 2) -> None:
        self._max_workers = max_workers
        self._lock = threading.Lock()
        self._executor: ThreadPoolExecutor | None = None
        self._active_futures: dict[uuid.UUID, Future[None]] = {}

    def _get_executor(self) -> ThreadPoolExecutor:
        with self._lock:
            if self._executor is None:
                self._executor = ThreadPoolExecutor(
                    max_workers=self._max_workers,
                    thread_name_prefix="cs-evidence-worker",
                )
            return self._executor

    def submit_job(
        self,
        *,
        case_id: uuid.UUID,
        officer_id: uuid.UUID,
        job_id: uuid.UUID,
        session_factory: sessionmaker[Session] | None = None,
        settings: Settings | None = None,
    ) -> Future[None]:
        cfg = settings or get_settings()
        factory = session_factory or get_session_factory(cfg.database_url)

        def _execute() -> None:
            try:
                with factory() as db:
                    officer = db.get(User, officer_id)
                    if officer is None:
                        job = db.get(EvidenceProcessingJob, job_id)
                        if job is not None:
                            job.status = ProcessingJobStatus.FAILED.value
                            job.error_summary = "Initiating officer account is unavailable."
                            job.completed_at = datetime.now(timezone.utc)
                            db.commit()
                        return
                    _run_job_loop(
                        db,
                        case_id=case_id,
                        officer=officer,
                        job_id=job_id,
                        settings=cfg,
                    )
            except Exception:
                logger.exception("Background evidence job %s failed unexpectedly", job_id)
                try:
                    with factory() as db:
                        job = db.get(EvidenceProcessingJob, job_id)
                        if job is not None and job.status in {
                            ProcessingJobStatus.QUEUED.value,
                            ProcessingJobStatus.RUNNING.value,
                        }:
                            job.status = ProcessingJobStatus.FAILED.value
                            job.error_summary = "Unexpected background processing failure. Retry or review logs."
                            job.completed_at = datetime.now(timezone.utc)
                            db.commit()
                except Exception:
                    pass
            finally:
                with self._lock:
                    self._active_futures.pop(job_id, None)

        with self._lock:
            if self._executor is None:
                self._executor = ThreadPoolExecutor(
                    max_workers=self._max_workers,
                    thread_name_prefix="cs-evidence-worker",
                )
            fut = self._executor.submit(_execute)
            self._active_futures[job_id] = fut
        return fut

    def get_future(self, job_id: uuid.UUID) -> Future[None] | None:
        with self._lock:
            return self._active_futures.get(job_id)

    def shutdown(self, wait: bool = False) -> None:
        with self._lock:
            if self._executor is not None:
                self._executor.shutdown(wait=wait)
                self._executor = None
            self._active_futures.clear()


evidence_job_worker = EvidenceJobWorker()
