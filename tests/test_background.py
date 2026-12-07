"""Tests for background task manager, lifecycle, retries, and cancellation."""

from __future__ import annotations

import time
from pathlib import Path
import pytest

from void_ai.background.job_queue import JobStatus
from void_ai.background.task_manager import BackgroundTaskManager
from void_ai.database.connection import DatabaseConnection
from void_ai.database.initialization import initialize_database


@pytest.fixture
def task_mgr(tmp_path: Path) -> BackgroundTaskManager:
    db = initialize_database(tmp_path / "bg_test.db")
    mgr = BackgroundTaskManager(max_workers=2, db=db)
    yield mgr
    mgr.shutdown(wait=False)


def test_submit_and_complete_task(task_mgr: BackgroundTaskManager) -> None:
    def sample_work(x: int, y: int) -> int:
        return x + y

    job = task_mgr.submit_task("addition", sample_work, args=(10, 20))
    # Wait for completion
    timeout = 5.0
    start = time.time()
    while job.status != JobStatus.COMPLETED and (time.time() - start) < timeout:
        time.sleep(0.05)

    assert job.status == JobStatus.COMPLETED
    assert job.result == 30
    assert job.completed_at is not None


def test_task_cancellation(task_mgr: BackgroundTaskManager) -> None:
    def slow_work() -> None:
        time.sleep(1.0)

    job = task_mgr.submit_task("slow_work", slow_work)
    assert task_mgr.cancel_task(job.job_id) is True
    time.sleep(0.1)
    assert job.is_cancelled is True


def test_error_isolation_and_retries(task_mgr: BackgroundTaskManager) -> None:
    attempts = [0]

    def failing_work() -> None:
        attempts[0] += 1
        raise ValueError("Simulated computation failure")

    job = task_mgr.submit_task("failing_task", failing_work, max_retries=2)
    timeout = 5.0
    start = time.time()
    while job.status != JobStatus.FAILED and (time.time() - start) < timeout:
        time.sleep(0.05)

    assert job.status == JobStatus.FAILED
    assert attempts[0] >= 2
    assert "Simulated computation failure" in (job.error_message or "")
