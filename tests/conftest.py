"""Run database-backed pytest cases against a disposable SQLite database."""

import gc
import os
import sys
import tempfile
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT / "backend"))

_TEST_DATABASE_DIRECTORY = tempfile.TemporaryDirectory(
    prefix="fixora_pytest_",
    ignore_cleanup_errors=True,
)
os.environ["SERVICEMATE_DATABASE_PATH"] = str(
    Path(_TEST_DATABASE_DIRECTORY.name) / "fixora_test.db"
)
os.environ["SERVICEMATE_LOG_PATH"] = str(
    Path(_TEST_DATABASE_DIRECTORY.name) / "servicemate-test.jsonl"
)

from app import database as db


def pytest_sessionfinish(session, exitstatus):
    """Release SQLite references before removing the temporary database."""
    gc.collect()
    _TEST_DATABASE_DIRECTORY.cleanup()
