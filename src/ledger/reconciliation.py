from datetime import datetime, timezone
import os
from typing import Any
from uuid import UUID

from aws_lambda_powertools import Logger
import boto3
from botocore.client import BaseClient
import psycopg
from pydantic import BaseModel, ConfigDict

from ledger.config import get_conninfo

logger = Logger(service="ledger-reconciliation")

# Warm-container singletons reused across scheduled Lambda invocations.
_db_conn: psycopg.Connection | None = None
_s3_client: BaseClient | None = None


class StatusCurrencySummary(BaseModel):
    model_config = ConfigDict(frozen=True)

    status: str
    currency: str
    transaction_count: int
    total_volume_minor: int


class S3IntakeSummary(BaseModel):
    model_config = ConfigDict(frozen=True)

    bucket: str
    prefix: str
    total_objects: int
    valid_objects: int
    malformed_objects: int
    db_terminal_transactions: int
    intake_minus_db_delta: int


class ReconciliationReport(BaseModel):
    model_config = ConfigDict(frozen=True)

    checked_at: datetime
    healthy: bool
    unbalanced_or_incomplete_posted_ids: list[UUID]
    non_posted_with_entries_ids: list[UUID]
    stuck_received_ids: list[UUID]
    status_totals: list[StatusCurrencySummary]
    s3_intake: S3IntakeSummary | None = None


def _find_unbalanced_or_incomplete_posted(conn: psycopg.Connection) -> list[UUID]:
    """Double-entry balance invariant: POSTED transfers must have >= 2 legs summing to 0."""
    rows = conn.execute(
        """
        SELECT t.id
        FROM transactions t
        LEFT JOIN ledger_entries le
            ON le.transaction_id = t.id
        WHERE t.status = 'POSTED'
        GROUP BY t.id
        HAVING COUNT(le.id) < 2
            OR COALESCE(SUM(le.amount_minor), 0) <> 0
        ORDER BY t.id ASC
        """
    ).fetchall()
    return [row[0] for row in rows]


def _find_non_posted_with_entries(conn: psycopg.Connection) -> list[UUID]:
    """State integrity invariant: non-POSTED transactions must never have ledger_entries."""
    rows = conn.execute(
        """
        SELECT DISTINCT t.id
        FROM transactions t
        INNER JOIN ledger_entries le
            ON le.transaction_id = t.id
        WHERE t.status <> 'POSTED'
        ORDER BY t.id ASC
        """
    ).fetchall()
    return [row[0] for row in rows]


def _find_stuck_received(conn: psycopg.Connection) -> list[UUID]:
    """State integrity invariant: no committed transaction should remain stuck in RECEIVED."""
    rows = conn.execute(
        """
        SELECT id
        FROM transactions
        WHERE status = 'RECEIVED'
        ORDER BY id ASC
        """
    ).fetchall()
    return [row[0] for row in rows]


def _get_status_currency_rollup(
    conn: psycopg.Connection,
) -> list[StatusCurrencySummary]:
    """Summarize transaction counts and minor-unit volume grouped by (status, currency)."""
    rows = conn.execute(
        """
        SELECT
            t.status,
            t.currency,
            COUNT(DISTINCT t.id) AS transaction_count,
            COALESCE(
                SUM(CASE WHEN le.direction = 'CREDIT' THEN le.amount_minor ELSE 0 END),
                0
            ) AS total_volume_minor
        FROM transactions t
        LEFT JOIN ledger_entries le
            ON le.transaction_id = t.id
        WHERE t.status IN ('POSTED', 'REJECTED', 'REVERSED')
        GROUP BY t.status, t.currency
        ORDER BY t.status ASC, t.currency ASC
        """
    ).fetchall()

    return [
        StatusCurrencySummary(
            status=row[0],
            currency=row[1],
            transaction_count=int(row[2]),
            total_volume_minor=int(row[3]),
        )
        for row in rows
    ]


def _build_s3_scan_prefix(prefix: str = "", date_partition: str | None = None) -> str:
    clean_prefix = prefix.strip("/")
    base = f"{clean_prefix}/raw" if clean_prefix else "raw"
    if date_partition:
        return f"{base}/dt={date_partition}/"
    return f"{base}/"


def _count_s3_intake(
    s3_client: BaseClient,
    bucket: str,
    prefix: str,
    db_terminal_transactions: int,
    date_partition: str | None = None,
) -> S3IntakeSummary:
    """Count raw S3 archive objects to cross-check S3 intake == POSTED + REJECTED + DLQ."""
    scan_prefix = _build_s3_scan_prefix(prefix=prefix, date_partition=date_partition)
    paginator = s3_client.get_paginator("list_objects_v2")

    total_objects = 0
    malformed_objects = 0

    for page in paginator.paginate(Bucket=bucket, Prefix=scan_prefix):
        for obj in page.get("Contents", []):
            key: str = obj["Key"]
            total_objects += 1
            if "/malformed/" in key:
                malformed_objects += 1

    valid_objects = total_objects - malformed_objects
    return S3IntakeSummary(
        bucket=bucket,
        prefix=scan_prefix,
        total_objects=total_objects,
        valid_objects=valid_objects,
        malformed_objects=malformed_objects,
        db_terminal_transactions=db_terminal_transactions,
        intake_minus_db_delta=total_objects - db_terminal_transactions,
    )


def run_reconciliation(
    conn: psycopg.Connection,
    s3_client: BaseClient | None = None,
    s3_bucket: str | None = None,
    s3_prefix: str = "",
    date_partition: str | None = None,
) -> ReconciliationReport:
    """Execute read-only SQL invariants and optional S3 intake comparison."""
    with conn.transaction():
        unbalanced_ids = _find_unbalanced_or_incomplete_posted(conn)
        non_posted_entry_ids = _find_non_posted_with_entries(conn)
        stuck_received_ids = _find_stuck_received(conn)
        status_totals = _get_status_currency_rollup(conn)

    db_terminal_count = sum(row.transaction_count for row in status_totals)

    s3_intake: S3IntakeSummary | None = None
    if s3_bucket:
        client = s3_client or boto3.client("s3")
        s3_intake = _count_s3_intake(
            s3_client=client,
            bucket=s3_bucket,
            prefix=s3_prefix,
            db_terminal_transactions=db_terminal_count,
            date_partition=date_partition,
        )

    healthy = (
        len(unbalanced_ids) == 0
        and len(non_posted_entry_ids) == 0
        and len(stuck_received_ids) == 0
    )

    report = ReconciliationReport(
        checked_at=datetime.now(timezone.utc),
        healthy=healthy,
        unbalanced_or_incomplete_posted_ids=unbalanced_ids,
        non_posted_with_entries_ids=non_posted_entry_ids,
        stuck_received_ids=stuck_received_ids,
        status_totals=status_totals,
        s3_intake=s3_intake,
    )

    log_fields = {
        "outcome": "healthy" if healthy else "unhealthy",
        "unbalanced_count": len(unbalanced_ids),
        "non_posted_with_entries_count": len(non_posted_entry_ids),
        "stuck_received_count": len(stuck_received_ids),
        "db_terminal_transactions": db_terminal_count,
        "s3_total_objects": s3_intake.total_objects if s3_intake else None,
        "s3_minus_db_delta": s3_intake.intake_minus_db_delta if s3_intake else None,
    }
    if healthy:
        logger.info("Reconciliation audit passed", extra=log_fields)
    else:
        logger.error(
            "Reconciliation audit detected ledger invariant violations",
            extra={
                **log_fields,
                "unbalanced_ids": [str(tx_id) for tx_id in unbalanced_ids],
                "non_posted_with_entries_ids": [
                    str(tx_id) for tx_id in non_posted_entry_ids
                ],
                "stuck_received_ids": [str(tx_id) for tx_id in stuck_received_ids],
            },
        )

    return report


def _get_db_connection() -> psycopg.Connection:
    global _db_conn
    if _db_conn is None or _db_conn.closed:
        _db_conn = psycopg.connect(get_conninfo())
        _db_conn.read_only = True
    return _db_conn


def _get_s3_client() -> BaseClient:
    global _s3_client
    if _s3_client is None:
        _s3_client = boto3.client("s3")
    return _s3_client


@logger.inject_lambda_context
def reconciliation_handler(event: dict[str, Any], context: Any) -> dict[str, Any]:
    """Scheduled EventBridge Lambda entry point returning a JSON-serializable audit report."""
    global _db_conn
    conn = _get_db_connection()
    s3_bucket = os.getenv("S3_ARCHIVE_BUCKET")
    s3_prefix = os.getenv("S3_ARCHIVE_PREFIX", "")
    date_partition = event.get("date_partition") if isinstance(event, dict) else None

    try:
        report = run_reconciliation(
            conn=conn,
            s3_client=_get_s3_client() if s3_bucket else None,
            s3_bucket=s3_bucket,
            s3_prefix=s3_prefix,
            date_partition=date_partition,
        )
        return report.model_dump(mode="json")
    finally:
        if _db_conn is not None and _db_conn.closed:
            _db_conn = None