from datetime import datetime, timezone
import json
import os
from typing import Any
from uuid import UUID

from aws_lambda_powertools import Logger
from botocore.exceptions import BotoCoreError, ClientError
import psycopg
from psycopg.pq import TransactionStatus

from ledger.archiver import S3PayloadArchiver
from ledger.config import get_conninfo
from ledger.exceptions import (
    AccountNotFoundError,
    CurrencyMismatchError,
    IdempotencyConflictError,
    InactiveAccountError,
    InvalidTransferError,
)
from ledger.hashing import compute_payload_hash
from ledger.models import TransferRequest
from ledger.processor import process_transfer

logger = Logger(service="ledger-worker")

PERMANENT_DOMAIN_ERRORS = (
    AccountNotFoundError,
    InactiveAccountError,
    CurrencyMismatchError,
)

# Warm-container singletons reused across Lambda invocations.
_db_conn: psycopg.Connection | None = None
_archiver: S3PayloadArchiver | None = None


def record_rejected_transaction(
    conn: psycopg.Connection,
    request: TransferRequest,
    rejection_reason: str,
) -> UUID:
    """Persist a permanent business-rule failure as a REJECTED transaction row.

    Kept outside process_transfer so Phase 1 rollback semantics stay untouched.
    """
    payload_hash = compute_payload_hash(request)

    with conn.transaction():
        claimed = conn.execute(
            """
            INSERT INTO transactions (
                id,
                idempotency_key,
                payload_hash,
                status,
                currency,
                description,
                rejection_reason
            )
            VALUES (uuidv7(), %s, %s, 'REJECTED', %s, %s, %s)
            ON CONFLICT (idempotency_key) DO NOTHING
            RETURNING id
            """,
            (
                request.idempotency_key,
                payload_hash,
                request.currency,
                request.description,
                rejection_reason,
            ),
        ).fetchone()

        if claimed is not None:
            return claimed[0]

        existing = conn.execute(
            """
            SELECT id, payload_hash
            FROM transactions
            WHERE idempotency_key = %s
            """,
            (request.idempotency_key,),
        ).fetchone()

        if existing is None:
            raise RuntimeError(
                f"Idempotency key '{request.idempotency_key}' vanished after conflict"
            )

        existing_tx_id, existing_hash = existing
        if existing_hash != payload_hash:
            raise IdempotencyConflictError(
                f"Idempotency key '{request.idempotency_key}' reused with different payload"
            )

        return existing_tx_id


def _find_existing_rejected_id(
    conn: psycopg.Connection,
    request: TransferRequest,
) -> UUID | None:
    """Handle exact replays of already-REJECTED transfers without modifying Phase 1 models."""
    existing = conn.execute(
        """
        SELECT id, payload_hash
        FROM transactions
        WHERE idempotency_key = %s
          AND status = 'REJECTED'
        """,
        (request.idempotency_key,),
    ).fetchone()

    if existing is None:
        return None

    existing_tx_id, existing_hash = existing
    if existing_hash != compute_payload_hash(request):
        raise IdempotencyConflictError(
            f"Idempotency key '{request.idempotency_key}' reused with different payload"
        )

    return existing_tx_id


def _extract_received_at(record: dict[str, Any]) -> datetime | None:
    """Use SQS SentTimestamp (ms) when present so retries map to the same UTC date partition."""
    raw_ts = record.get("attributes", {}).get("SentTimestamp")
    if raw_ts is None:
        return None
    try:
        return datetime.fromtimestamp(int(raw_ts) / 1000, tz=timezone.utc)
    except (TypeError, ValueError):
        return None


def _safe_rollback(conn: psycopg.Connection) -> None:
    """Clear any aborted transaction state without masking the original error."""
    if conn.closed:
        return
    try:
        if conn.info.transaction_status != TransactionStatus.IDLE:
            conn.rollback()
    except psycopg.Error:
        pass


def _process_single_record(
    record: dict[str, Any],
    conn: psycopg.Connection,
    archiver: S3PayloadArchiver,
) -> bool:
    """Process one SQS record using strict 4-way error routing.

    Returns True to acknowledge (omit from batchItemFailures) or False to fail/retry.
    """
    message_id: str = record["messageId"]
    raw_body: str = record["body"]
    received_at = _extract_received_at(record)
    idempotency_key: str | None = None

    try:
        # Step 1: Always archive the raw intake payload before touching PostgreSQL.
        archiver.archive_raw_json(
            raw_payload=raw_body,
            received_at=received_at,
            fallback_message_id=message_id,
        )

        # Step 2: Parse JSON and validate against TransferRequest.
        parsed: Any = json.loads(raw_body)
        if not isinstance(parsed, dict):
            raise InvalidTransferError("Transfer payload must be a JSON object")

        raw_key = parsed.get("idempotency_key")
        if isinstance(raw_key, str) and raw_key.strip():
            idempotency_key = raw_key.strip()

        request = TransferRequest(**parsed)
        idempotency_key = request.idempotency_key

        # Step 3: Short-circuit exact replays of previously REJECTED transfers.
        existing_rejected_id = _find_existing_rejected_id(conn, request)
        if existing_rejected_id is not None:
            logger.info(
                "Replayed previously rejected transfer",
                extra={
                    "message_id": message_id,
                    "idempotency_key": idempotency_key,
                    "transaction_id": str(existing_rejected_id),
                    "outcome": "rejected_replay",
                    "error_type": None,
                },
            )
            return True

        # Step 4: Attempt atomic transfer; route permanent domain errors to REJECTED.
        try:
            result = process_transfer(conn, request)
        except PERMANENT_DOMAIN_ERRORS as exc:
            rejected_tx_id = record_rejected_transaction(
                conn=conn,
                request=request,
                rejection_reason=f"{type(exc).__name__}: {exc}",
            )
            logger.warning(
                "Transfer permanently rejected",
                extra={
                    "message_id": message_id,
                    "idempotency_key": idempotency_key,
                    "transaction_id": str(rejected_tx_id),
                    "outcome": "rejected",
                    "error_type": type(exc).__name__,
                },
            )
            return True

        outcome = "posted" if result.is_new else "replayed"
        logger.info(
            "Transfer processed",
            extra={
                "message_id": message_id,
                "idempotency_key": idempotency_key,
                "transaction_id": str(result.transaction_id),
                "outcome": outcome,
                "error_type": None,
            },
        )
        return True

    # Path 3: Poison pill or idempotency conflict -> fail so SQS retries to DLQ.
    except (json.JSONDecodeError, InvalidTransferError) as exc:
        logger.error(
            "Poison pill message routed to retry/DLQ",
            extra={
                "message_id": message_id,
                "idempotency_key": idempotency_key,
                "transaction_id": None,
                "outcome": "poison_pill",
                "error_type": type(exc).__name__,
            },
        )
        return False

    except IdempotencyConflictError as exc:
        logger.error(
            "Idempotency conflict routed to retry/DLQ",
            extra={
                "message_id": message_id,
                "idempotency_key": idempotency_key,
                "transaction_id": None,
                "outcome": "conflict",
                "error_type": type(exc).__name__,
            },
        )
        return False

    # Path 4: Transient infrastructure outage or unexpected crash -> rollback & retry.
    except (psycopg.OperationalError, ClientError, BotoCoreError) as exc:
        _safe_rollback(conn)
        logger.exception(
            "Transient infrastructure failure; scheduling retry",
            extra={
                "message_id": message_id,
                "idempotency_key": idempotency_key,
                "transaction_id": None,
                "outcome": "transient_error",
                "error_type": type(exc).__name__,
            },
        )
        return False

    except Exception as exc:
        _safe_rollback(conn)
        logger.exception(
            "Unexpected worker error; scheduling retry",
            extra={
                "message_id": message_id,
                "idempotency_key": idempotency_key,
                "transaction_id": None,
                "outcome": "unexpected_error",
                "error_type": type(exc).__name__,
            },
        )
        return False


def process_sqs_batch(
    event: dict[str, Any],
    conn: psycopg.Connection,
    archiver: S3PayloadArchiver,
) -> dict[str, list[dict[str, str]]]:
    """Testable core batch processor implementing the AWS Partial Batch Failure contract."""
    batch_item_failures: list[dict[str, str]] = []

    for record in event.get("Records", []):
        succeeded = _process_single_record(
            record=record,
            conn=conn,
            archiver=archiver,
        )
        if not succeeded:
            batch_item_failures.append({"itemIdentifier": record["messageId"]})

    return {"batchItemFailures": batch_item_failures}


def _get_db_connection() -> psycopg.Connection:
    global _db_conn
    if _db_conn is None or _db_conn.closed:
        _db_conn = psycopg.connect(get_conninfo())
    return _db_conn


def _get_archiver() -> S3PayloadArchiver:
    global _archiver
    if _archiver is None:
        bucket = os.getenv("S3_ARCHIVE_BUCKET")
        if not bucket:
            raise RuntimeError("Missing required environment variable: S3_ARCHIVE_BUCKET")
        prefix = os.getenv("S3_ARCHIVE_PREFIX", "")
        _archiver = S3PayloadArchiver(bucket_name=bucket, prefix=prefix)
    return _archiver


@logger.inject_lambda_context
def lambda_handler(event: dict[str, Any], context: Any) -> dict[str, list[dict[str, str]]]:
    """AWS Lambda entry point reusing a warm PostgreSQL connection and S3 archiver."""
    global _db_conn
    conn = _get_db_connection()
    archiver = _get_archiver()

    try:
        return process_sqs_batch(event=event, conn=conn, archiver=archiver)
    finally:
        if _db_conn is not None and _db_conn.closed:
            _db_conn = None