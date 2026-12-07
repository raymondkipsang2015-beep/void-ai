"""Thread-safe background task manager with persistence, cancellation, and retries."""

from __future__ import annotations

import threading
import time
from concurrent.futures import Future, ThreadPoolExecutor
from datetime import datetime
from typing import Any, Callable, Dict, List, Optional

from void_ai.background.job_queue import BackgroundJob, JobStatus
from void_ai.database.connection import DatabaseConnection, get_connection
from void_ai.database.models import BackgroundJobRecord
from void_ai.database.repositories import BackgroundJobRepository
from void_ai.diagnostics.logging_config import get_logger

logger = get_logger("background.task_manager")


class BackgroundTaskManager:
    """Manages asynchronous job dispatching, thread pool execution, and lifecycle."""

    def __init__(
        self,
        max_workers: int = 4,
        db: Optional[DatabaseConnection] = None,
    ) -> None:
        self.max_workers = max_workers
        self.db = db or get_connection()
        self.repo = BackgroundJobRepository(self.db)
        self._executor = ThreadPoolExecutor(
            max_workers=self.max_workers, thread_name_prefix="void_bg_worker"
        )
        self._jobs: dict[str, BackgroundJob] = {}
        self._futures: dict[str, Future[Any]] = {}
        self._lock = threading.Lock()
        self._is_shutdown = False

    def submit_task(
        self,
        job_type: str,
        target: Callable[..., Any],
        args: tuple[Any, ...] = (),
        kwargs: Optional[dict[str, Any]] = None,
        max_retries: int = 3,
        job_id: Optional[str] = None,
    ) -> BackgroundJob:
        """Register and submit a background task for immediate or queued execution."""
        if self._is_shutdown:
            raise RuntimeError("Cannot submit tasks: BackgroundTaskManager is shut down.")

        job = BackgroundJob(
            job_type=job_type,
            target=target,
            args=args,
            kwargs=kwargs or {},
            max_retries=max_retries,
        )
        if job_id:
            job.job_id = job_id

        # Prevent duplicate execution
        with self._lock:
            if job.job_id in self._jobs and self._jobs[job.job_id].status in (
                JobStatus.PENDING,
                JobStatus.RUNNING,
            ):
                logger.warning(f"Job {job.job_id} is already queued or running.")
                return self._jobs[job.job_id]

            self._jobs[job.job_id] = job

        # Persist initial record in database
        record = BackgroundJobRecord(
            id=job.job_id,
            job_type=job.job_type,
            status=job.status.value,
            created_at=job.created_at,
            max_retries=job.max_retries,
        )
        try:
            self.repo.create(record)
        except Exception as e:
            logger.error(f"Failed to record background job {job.job_id} in DB: {e}")

        # Dispatch execution
        future = self._executor.submit(self._run_job_wrapper, job)
        with self._lock:
            self._futures[job.job_id] = future

        logger.info(f"Submitted background task '{job.job_type}' (ID: {job.job_id})")
        return job

    def _run_job_wrapper(self, job: BackgroundJob) -> Any:
        """Internal worker wrapper providing safe execution, retries, and error isolation."""
        if job.is_cancelled:
            job.status = JobStatus.CANCELLED
            job.completed_at = datetime.utcnow().isoformat()
            self._persist_status(job)
            return None

        job.status = JobStatus.RUNNING
        job.started_at = datetime.utcnow().isoformat()
        self._persist_status(job)

        while True:
            if job.is_cancelled:
                job.status = JobStatus.CANCELLED
                job.completed_at = datetime.utcnow().isoformat()
                self._persist_status(job)
                logger.info(f"Task {job.job_id} was cancelled before/during execution.")
                return None

            try:
                # Pass cancel_event to target if target expects it
                result = job.target(*job.args, **job.kwargs)
                job.result = result
                job.status = JobStatus.COMPLETED
                job.completed_at = datetime.utcnow().isoformat()
                self._persist_status(job, result={"output": str(result)[:500]})
                logger.info(f"Background task {job.job_id} ({job.job_type}) completed successfully.")
                return result

            except Exception as e:
                job.retry_count += 1
                job.error_message = str(e)
                logger.warning(
                    f"Background task {job.job_id} attempt {job.retry_count}/{job.max_retries} failed: {e}"
                )

                if job.retry_count <= job.max_retries and not job.is_cancelled:
                    time.sleep(0.5 * job.retry_count)  # Exponential backoff
                    continue
                else:
                    job.status = JobStatus.FAILED
                    job.completed_at = datetime.utcnow().isoformat()
                    self._persist_status(job, error_message=str(e))
                    logger.error(f"Background task {job.job_id} permanently failed: {e}")
                    return None

    def _persist_status(
        self,
        job: BackgroundJob,
        error_message: Optional[str] = None,
        result: Optional[dict[str, Any]] = None,
    ) -> None:
        try:
            self.repo.update_status(
                job_id=job.job_id,
                status=job.status.value,
                started_at=job.started_at,
                completed_at=job.completed_at,
                error_message=error_message or job.error_message,
                result=result,
            )
        except Exception as e:
            logger.error(f"Failed to update job status for {job.job_id}: {e}")

    def cancel_task(self, job_id: str) -> bool:
        """Cancel a pending or running task."""
        with self._lock:
            job = self._jobs.get(job_id)
            if not job:
                return False
            job.cancel()
            future = self._futures.get(job_id)
            if future and not future.done():
                future.cancel()
            return True

    def get_job(self, job_id: str) -> Optional[BackgroundJob]:
        with self._lock:
            return self._jobs.get(job_id)

    def get_active_count(self) -> int:
        with self._lock:
            return sum(
                1 for j in self._jobs.values() if j.status in (JobStatus.PENDING, JobStatus.RUNNING)
            )

    def shutdown(self, wait: bool = True) -> None:
        """Shut down the background task manager gracefully."""
        self._is_shutdown = True
        logger.info("Shutting down BackgroundTaskManager...")
        with self._lock:
            for job in self._jobs.values():
                if job.status in (JobStatus.PENDING, JobStatus.RUNNING):
                    job.cancel()
        self._executor.shutdown(wait=wait, cancel_futures=True)
        logger.info("BackgroundTaskManager shutdown complete.")


_GLOBAL_TASK_MANAGER: Optional[BackgroundTaskManager] = None


def get_task_manager() -> BackgroundTaskManager:
    """Retrieve singleton BackgroundTaskManager."""
    global _GLOBAL_TASK_MANAGER
    if _GLOBAL_TASK_MANAGER is None:
        from void_ai.config.settings import get_settings
        settings = get_settings()
        _GLOBAL_TASK_MANAGER = BackgroundTaskManager(max_workers=settings.background_workers)
    return _GLOBAL_TASK_MANAGER
