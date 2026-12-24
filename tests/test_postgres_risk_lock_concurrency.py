"""Real PostgreSQL concurrency coverage for Argentai risk-budget advisory locks."""

from concurrent.futures import ThreadPoolExecutor
from threading import Event
from time import sleep

import pytest
from sqlalchemy import create_engine, text

from app.core.config import settings


def test_postgres_advisory_lock_serializes_competing_risk_reservations():
    """A second transaction must wait until the first reservation commits."""
    database_url = settings.database_url
    if not database_url.startswith(
        ("postgres://", "postgresql://", "postgresql+psycopg://")
    ):
        pytest.skip("A PostgreSQL DATABASE_URL is required for this integration test.")

    if database_url.startswith("postgres://"):
        database_url = database_url.replace(
            "postgres://", "postgresql+psycopg://", 1
        )
    elif database_url.startswith("postgresql://"):
        database_url = database_url.replace(
            "postgresql://", "postgresql+psycopg://", 1
        )

    engine = create_engine(
        database_url,
        pool_size=4,
        max_overflow=0,
        pool_pre_ping=True,
    )
    lock_key = "argentai-risk:DEMO:UGX"
    first_lock_acquired = Event()
    second_lock_attempting = Event()

    def first_transaction():
        with engine.connect() as connection:
            transaction = connection.begin()
            try:
                connection.execute(
                    text("SELECT pg_advisory_xact_lock(hashtext(:lock_key))"),
                    {"lock_key": lock_key},
                )
                backend_pid = connection.scalar(text("SELECT pg_backend_pid()"))
                first_lock_acquired.set()
                assert second_lock_attempting.wait(timeout=5)
                # Keep the transaction open while the second connection attempts
                # the same lock. This is the contention window under test.
                sleep(0.5)
                finished_at = connection.scalar(text("SELECT clock_timestamp()"))
                transaction.commit()
                return backend_pid, finished_at
            except Exception:
                transaction.rollback()
                raise

    def second_transaction():
        assert first_lock_acquired.wait(timeout=5)
        with engine.connect() as connection:
            transaction = connection.begin()
            try:
                backend_pid = connection.scalar(text("SELECT pg_backend_pid()"))
                second_lock_attempting.set()
                attempted_at = connection.scalar(text("SELECT clock_timestamp()"))
                connection.execute(
                    text("SELECT pg_advisory_xact_lock(hashtext(:lock_key))"),
                    {"lock_key": lock_key},
                )
                acquired_at = connection.scalar(text("SELECT clock_timestamp()"))
                transaction.commit()
                return backend_pid, attempted_at, acquired_at
            except Exception:
                transaction.rollback()
                raise

    try:
        with ThreadPoolExecutor(max_workers=2) as executor:
            first = executor.submit(first_transaction)
            second = executor.submit(second_transaction)
            first_pid, first_finished_at = first.result(timeout=15)
            second_pid, second_attempted_at, second_acquired_at = second.result(
                timeout=15
            )

        assert first_pid != second_pid
        assert second_attempted_at < first_finished_at
        assert second_acquired_at >= first_finished_at
    finally:
        engine.dispose()
