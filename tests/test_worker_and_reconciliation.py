from datetime import datetime, timezone
import json
from typing import Any
from uuid import UUID

import boto3
from moto import mock_aws
import psycopg
import pytest

from ledger.archiver import S3PayloadArchiver
from ledger.config import MIGRATIONS_DIR, get_conninfo
from ledger.migrate import apply_migrations
from ledger.processor import get_account_balance
from ledger.reconciliation import run_reconciliation
import ledger.worker as worker_module
from ledger.worker import process_sqs_batch

FIXED_SENT_AT = datetime(2026, 11, 29, 12, 0, 0, tzinfo=timezone.utc)
FIXED_DATE_PARTITION = "2026-11-29"
TEST_BUCKET = "test-ledger-archive"


@pytest.fixture(scope="session")
def migrated_db() -> str:
    conninfo = get_conninfo()
    apply_migrations(conninfo, MIGRATIONS_DIR)
    return conninfo


@pytest.fixture
def db_conn(migrated_db: str):
    """Provide a clean PostgreSQL connection with empty ledger tables per test."""
    conn = psycopg.connect(migrated_db)
    with conn.transaction():
        conn.execute("TRUNCATE TABLE ledger_entries, transactions, accounts CASCADE;")
    try:
        yield conn
    finally:
        conn.close()


@pytest.fixture
def s3_env(monkeypatch: pytest.MonkeyPatch):
    """Spin up an in-memory moto S3 bucket with dummy AWS credentials (works 100% offline)."""
    monkeypatch.setenv("AWS_ACCESS_KEY_ID", "testing")
    monkeypatch.setenv("AWS_SECRET_ACCESS_KEY", "testing")
    monkeypatch.setenv("AWS_SECURITY_TOKEN", "testing")
    monkeypatch.setenv("AWS_SESSION_TOKEN", "testing")
    monkeypatch.setenv("AWS_DEFAULT_REGION", "us-east-1")

    with mock_aws():
        s3_client = boto3.client("s3", region_name="us-east-1")
        s3_client.create_bucket(Bucket=TEST_BUCKET)
        archiver = S3PayloadArchiver(bucket_name=TEST_BUCKET, s3_client=s3_client)
        yield s3_client, TEST_BUCKET, archiver


def _create_account(
    conn: psycopg.Connection,
    account_code: str,
    owner_name: str,
    status: str = "ACTIVE",
    currency: str = "USD",
) -> UUID:
    with conn.transaction():
        row = conn.execute(
            """
            INSERT INTO accounts (account_code, owner_name, account_type, currency, status)
            VALUES (%s, %s, 'ASSET', %s, %s)
            RETURNING id
            """,
            (account_code, owner_name, currency, status),
        ).fetchone()
    assert row is not None
    return row[0]


def _sqs_record(
    message_id: str,
    body: str | dict[str, Any],
    sent_at: datetime = FIXED_SENT_AT,
) -> dict[str, Any]:
    raw_body = body if isinstance(body, str) else json.dumps(body)
    return {
        "messageId": message_id,
        "body": raw_body,
        "attributes": {
            "SentTimestamp": str(int(sent_at.timestamp() * 1000)),
        },
    }


def _list_s3_keys(s3_client: Any, bucket: str) -> set[str]:
    resp = s3_client.list_objects_v2(Bucket=bucket)
    return {obj["Key"] for obj in resp.get("Contents", [])}


def test_mixed_batch_isolation_and_clean_reconciliation(
    db_conn: psycopg.Connection,
    s3_env: tuple[Any, str, S3PayloadArchiver],
) -> None:
    """Milestone 5.1 & 5.3 (clean): mixed SQS batch isolates failures and reconciles cleanly."""
    s3_client, bucket, archiver = s3_env

    alice = _create_account(db_conn, "ACC-ALICE", "Alice")
    bob = _create_account(db_conn, "ACC-BOB", "Bob")
    frozen = _create_account(db_conn, "ACC-FROZEN", "Frozen User", status="FROZEN")

    valid_payload_1 = {
        "idempotency_key": "tx-valid-001",
        "source_account_id": str(alice),
        "destination_account_id": str(bob),
        "amount_minor": 5000,
        "currency": "USD",
        "description": "First valid transfer",
    }
    valid_payload_2 = {
        "idempotency_key": "tx-valid-002",
        "source_account_id": str(alice),
        "destination_account_id": str(bob),
        "amount_minor": 2500,
        "currency": "USD",
        "description": "Second valid transfer",
    }
    frozen_payload = {
        "idempotency_key": "tx-frozen-001",
        "source_account_id": str(alice),
        "destination_account_id": str(frozen),
        "amount_minor": 1000,
        "currency": "USD",
        "description": "Should permanently reject",
    }

    event = {
        "Records": [
            _sqs_record("msg-1", valid_payload_1),
            _sqs_record("msg-2", valid_payload_2),
            _sqs_record("msg-3-dup", valid_payload_1),  # Exact duplicate of msg-1
            _sqs_record("msg-4-frozen", frozen_payload),
            _sqs_record("msg-5-bad-json", "{not valid json"),
        ]
    }

    response = process_sqs_batch(event=event, conn=db_conn, archiver=archiver)

    # 1. Partial batch failure contract: ONLY the malformed message fails.
    assert response == {"batchItemFailures": [{"itemIdentifier": "msg-5-bad-json"}]}

    # 2. Only the 2 unique valid transfers moved money ($50 + $25 = $75).
    assert get_account_balance(db_conn, alice) == -7500
    assert get_account_balance(db_conn, bob) == 7500
    assert get_account_balance(db_conn, frozen) == 0

    # 3. Frozen transfer recorded as REJECTED with a reason and zero ledger entries.
    rejected_row = db_conn.execute(
        """
        SELECT status, rejection_reason
        FROM transactions
        WHERE idempotency_key = 'tx-frozen-001'
        """
    ).fetchone()
    assert rejected_row is not None
    assert rejected_row[0] == "REJECTED"
    assert "InactiveAccountError" in rejected_row[1]

    # 4. S3 holds 4 deterministic keys (duplicate overwrote tx-valid-001 cleanly).
    expected_keys = {
        f"raw/dt={FIXED_DATE_PARTITION}/tx-valid-001.json",
        f"raw/dt={FIXED_DATE_PARTITION}/tx-valid-002.json",
        f"raw/dt={FIXED_DATE_PARTITION}/tx-frozen-001.json",
        f"raw/dt={FIXED_DATE_PARTITION}/malformed/msg-5-bad-json.json",
    }
    assert _list_s3_keys(s3_client, bucket) == expected_keys

    # 5. Clean reconciliation confirms ledger health and S3 intake == POSTED + REJECTED + DLQ.
    report = run_reconciliation(
        conn=db_conn,
        s3_client=s3_client,
        s3_bucket=bucket,
        date_partition=FIXED_DATE_PARTITION,
    )
    assert report.healthy is True
    assert report.unbalanced_or_incomplete_posted_ids == []
    assert report.non_posted_with_entries_ids == []
    assert report.stuck_received_ids == []

    totals_by_status = {(row.status, row.currency): row for row in report.status_totals}
    assert totals_by_status[("POSTED", "USD")].transaction_count == 2
    assert totals_by_status[("POSTED", "USD")].total_volume_minor == 7500
    assert totals_by_status[("REJECTED", "USD")].transaction_count == 1
    assert totals_by_status[("REJECTED", "USD")].total_volume_minor == 0

    assert report.s3_intake is not None
    assert report.s3_intake.total_objects == 4
    assert report.s3_intake.valid_objects == 3
    assert report.s3_intake.malformed_objects == 1
    assert report.s3_intake.db_terminal_transactions == 3
    assert report.s3_intake.intake_minus_db_delta == 1  # Matches the 1 DLQ message


def test_idempotency_conflict_routes_to_failures_without_corruption(
    db_conn: psycopg.Connection,
    s3_env: tuple[Any, str, S3PayloadArchiver],
) -> None:
    """Milestone 5.2 (conflict): reusing a key with different amount fails cleanly."""
    _, _, archiver = s3_env
    alice = _create_account(db_conn, "ACC-ALICE", "Alice")
    bob = _create_account(db_conn, "ACC-BOB", "Bob")

    original = {
        "idempotency_key": "tx-conflict-001",
        "source_account_id": str(alice),
        "destination_account_id": str(bob),
        "amount_minor": 3000,
        "currency": "USD",
    }
    conflicting = {
        **original,
        "amount_minor": 9999,  # Same key, altered amount
    }

    first_res = process_sqs_batch(
        event={"Records": [_sqs_record("msg-orig", original)]},
        conn=db_conn,
        archiver=archiver,
    )
    assert first_res == {"batchItemFailures": []}

    conflict_res = process_sqs_batch(
        event={"Records": [_sqs_record("msg-conflict", conflicting)]},
        conn=db_conn,
        archiver=archiver,
    )
    assert conflict_res == {"batchItemFailures": [{"itemIdentifier": "msg-conflict"}]}

    # Existing posted balance and transaction count must remain completely intact.
    assert get_account_balance(db_conn, alice) == -3000
    assert get_account_balance(db_conn, bob) == 3000
    tx_count = db_conn.execute("SELECT COUNT(*) FROM transactions").fetchone()[0]
    assert tx_count == 1


def test_transient_operational_error_routes_to_failures_without_corruption(
    db_conn: psycopg.Connection,
    s3_env: tuple[Any, str, S3PayloadArchiver],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Milestone 5.2 (outage): simulated psycopg.OperationalError triggers retry safely."""
    _, _, archiver = s3_env
    alice = _create_account(db_conn, "ACC-ALICE", "Alice")
    bob = _create_account(db_conn, "ACC-BOB", "Bob")

    payload = {
        "idempotency_key": "tx-outage-001",
        "source_account_id": str(alice),
        "destination_account_id": str(bob),
        "amount_minor": 4000,
        "currency": "USD",
    }

    def _simulate_db_blip(*args: Any, **kwargs: Any) -> Any:
        raise psycopg.OperationalError("simulated database connection reset")

    monkeypatch.setattr(worker_module, "process_transfer", _simulate_db_blip)

    res = process_sqs_batch(
        event={"Records": [_sqs_record("msg-outage", payload)]},
        conn=db_conn,
        archiver=archiver,
    )

    assert res == {"batchItemFailures": [{"itemIdentifier": "msg-outage"}]}
    assert get_account_balance(db_conn, alice) == 0
    assert get_account_balance(db_conn, bob) == 0
    assert db_conn.execute("SELECT COUNT(*) FROM transactions").fetchone()[0] == 0
    assert db_conn.execute("SELECT COUNT(*) FROM ledger_entries").fetchone()[0] == 0


def test_reconciliation_catches_injected_corrupt_rows(
    db_conn: psycopg.Connection,
) -> None:
    """Milestone 5.3 (dirty): auditor detects stuck, unbalanced, and illegal-entry rows."""
    alice = _create_account(db_conn, "ACC-ALICE", "Alice")
    bob = _create_account(db_conn, "ACC-BOB", "Bob")

    with db_conn.transaction():
        # Corrupt 1: Transaction stuck in RECEIVED
        stuck_id = db_conn.execute(
            """
            INSERT INTO transactions (idempotency_key, payload_hash, status, currency)
            VALUES ('corrupt-stuck', %s, 'RECEIVED', 'USD')
            RETURNING id
            """,
            ("a" * 64,),
        ).fetchone()[0]

        # Corrupt 2: POSTED transaction with 2 legs that do NOT sum to 0 (-500 + 400 = -100)
        unbalanced_id = db_conn.execute(
            """
            INSERT INTO transactions (idempotency_key, payload_hash, status, currency)
            VALUES ('corrupt-unbalanced', %s, 'POSTED', 'USD')
            RETURNING id
            """,
            ("b" * 64,),
        ).fetchone()[0]
        db_conn.execute(
            """
            INSERT INTO ledger_entries (transaction_id, account_id, currency, amount_minor, direction)
            VALUES
                (%s, %s, 'USD', -500, 'DEBIT'),
                (%s, %s, 'USD', 400, 'CREDIT')
            """,
            (unbalanced_id, alice, unbalanced_id, bob),
        )

        # Corrupt 3: POSTED transaction with only 1 leg (< 2 legs)
        one_leg_id = db_conn.execute(
            """
            INSERT INTO transactions (idempotency_key, payload_hash, status, currency)
            VALUES ('corrupt-one-leg', %s, 'POSTED', 'USD')
            RETURNING id
            """,
            ("c" * 64,),
        ).fetchone()[0]
        db_conn.execute(
            """
            INSERT INTO ledger_entries (transaction_id, account_id, currency, amount_minor, direction)
            VALUES (%s, %s, 'USD', -200, 'DEBIT')
            """,
            (one_leg_id, alice),
        )

        # Corrupt 4: REJECTED transaction illegally linked to a ledger entry
        rejected_with_entry_id = db_conn.execute(
            """
            INSERT INTO transactions (idempotency_key, payload_hash, status, currency, rejection_reason)
            VALUES ('corrupt-rejected-entry', %s, 'REJECTED', 'USD', 'Frozen account')
            RETURNING id
            """,
            ("d" * 64,),
        ).fetchone()[0]
        db_conn.execute(
            """
            INSERT INTO ledger_entries (transaction_id, account_id, currency, amount_minor, direction)
            VALUES (%s, %s, 'USD', 100, 'CREDIT')
            """,
            (rejected_with_entry_id, bob),
        )

    report = run_reconciliation(conn=db_conn)

    assert report.healthy is False
    assert report.stuck_received_ids == [stuck_id]
    assert set(report.unbalanced_or_incomplete_posted_ids) == {
        unbalanced_id,
        one_leg_id,
    }
    assert report.non_posted_with_entries_ids == [rejected_with_entry_id]