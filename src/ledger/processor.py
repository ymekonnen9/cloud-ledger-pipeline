from uuid import UUID
import psycopg

from ledger.exceptions import (
    AccountNotFoundError,
    CurrencyMismatchError,
    IdempotencyConflictError,
    InactiveAccountError,
)
from ledger.hashing import compute_payload_hash
from ledger.models import TransferRequest, TransferResult


def process_transfer(conn: psycopg.Connection, request: TransferRequest) -> TransferResult:
    """Atomically process a validated transfer request with idempotency and deadlock-free locking.

    Overdraft policy (Phase 1): Pure double-entry ledger with no negative-balance
    rejection at the processor level. Funding/system accounts may hold negative
    balances when issuing funds, and account-level constraints/triggers remain the
    database authority if enabled in SQL migrations.
    """
    payload_hash = compute_payload_hash(request)

    with conn.transaction():
        # 1. Claim idempotency key atomically without a SELECT-then-INSERT race.
        claimed = conn.execute(
            """
            INSERT INTO transactions (
                id,
                idempotency_key,
                payload_hash,
                currency,
                description,
                status
            )
            VALUES (uuidv7(), %s, %s, %s, %s, 'RECEIVED')
            ON CONFLICT (idempotency_key) DO NOTHING
            RETURNING id, status
            """,
            (
                request.idempotency_key,
                payload_hash,
                request.currency,
                request.description,
            ),
        ).fetchone()

        if claimed is None:
            existing = conn.execute(
                """
                SELECT id, payload_hash, status
                FROM transactions
                WHERE idempotency_key = %s
                """,
                (request.idempotency_key,),
            ).fetchone()

            if existing is None:
                raise RuntimeError(
                    f"Idempotency key '{request.idempotency_key}' vanished after conflict"
                )

            existing_tx_id, existing_hash, existing_status = existing
            if existing_hash != payload_hash:
                raise IdempotencyConflictError(
                    f"Idempotency key '{request.idempotency_key}' reused with different payload"
                )

            return TransferResult(
                transaction_id=existing_tx_id,
                idempotency_key=request.idempotency_key,
                status=existing_status,
                is_new=False,
            )

        tx_id = claimed[0]

        # 2. Lock both accounts in deterministic ascending UUID order to prevent deadlocks.
        account_ids = [request.source_account_id, request.destination_account_id]
        rows = conn.execute(
            """
            SELECT id, currency, status
            FROM accounts
            WHERE id = ANY(%s::uuid[])
            ORDER BY id ASC
            FOR UPDATE
            """,
            (account_ids,),
        ).fetchall()

        accounts_by_id = {row[0]: {"currency": row[1], "status": row[2]} for row in rows}

        if (
            request.source_account_id not in accounts_by_id
            or request.destination_account_id not in accounts_by_id
        ):
            raise AccountNotFoundError("Source or destination account does not exist")

        source_acc = accounts_by_id[request.source_account_id]
        dest_acc = accounts_by_id[request.destination_account_id]

        if source_acc["status"] != "ACTIVE" or dest_acc["status"] != "ACTIVE":
            raise InactiveAccountError("Source or destination account is not ACTIVE")

        if (
            source_acc["currency"] != request.currency
            or dest_acc["currency"] != request.currency
        ):
            raise CurrencyMismatchError("Transfer currency does not match account currency")

        # 3. Insert balanced ledger entries (sum == 0 with signed minor units).
        conn.execute(
            """
            INSERT INTO ledger_entries (
                id,
                transaction_id,
                account_id,
                currency,
                amount_minor,
                direction
            )
            VALUES
                (uuidv7(), %s, %s, %s, %s, 'DEBIT'),
                (uuidv7(), %s, %s, %s, %s, 'CREDIT')
            """,
            (
                tx_id,
                request.source_account_id,
                request.currency,
                -request.amount_minor,
                tx_id,
                request.destination_account_id,
                request.currency,
                request.amount_minor,
            ),
        )

        # 4. Mark transaction as POSTED and update timestamp.
        conn.execute(
            """
            UPDATE transactions
            SET status = 'POSTED', updated_at = NOW()
            WHERE id = %s
            """,
            (tx_id,),
        )

    return TransferResult(
        transaction_id=tx_id,
        idempotency_key=request.idempotency_key,
        status="POSTED",
        is_new=True,
    )


def get_account_balance(conn: psycopg.Connection, account_id: UUID) -> int:
    """Compute an account's current balance strictly from ledger_entries."""
    row = conn.execute(
        """
        SELECT COALESCE(SUM(amount_minor), 0)
        FROM ledger_entries
        WHERE account_id = %s
        """,
        (account_id,),
    ).fetchone()
    return int(row[0]) if row else 0