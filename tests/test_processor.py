from concurrent.futures import ThreadPoolExecutor
import threading
from uuid import UUID, uuid4
import psycopg
import pytest

from ledger.config import MIGRATIONS_DIR, get_conninfo
from ledger.exceptions import (
    AccountNotFoundError,
    CurrencyMismatchError,
    IdempotencyConflictError,
    InactiveAccountError,
)
from ledger.migrate import apply_migrations
from ledger.models import TransferRequest
from ledger.processor import get_account_balance, process_transfer


@pytest.fixture(scope="session", autouse=True)
def ensure_schema_migrated() -> None:
    apply_migrations(get_conninfo(), MIGRATIONS_DIR)


@pytest.fixture
def db_conn():
    """Provide a live autocommit PostgreSQL connection and truncate tables per test."""
    conn = psycopg.connect(get_conninfo(), autocommit=True)
    try:
        conn.execute(
            "TRUNCATE TABLE ledger_entries, transactions, accounts RESTART IDENTITY CASCADE;"
        )
        yield conn
    finally:
        if not conn.closed:
            try:
                conn.execute(
                    "TRUNCATE TABLE ledger_entries, transactions, accounts RESTART IDENTITY CASCADE;"
                )
            finally:
                conn.close()


def _create_account(
    conn: psycopg.Connection,
    *,
    currency: str = "USD",
    status: str = "ACTIVE",
    account_type: str = "ASSET",
    owner_name: str | None = None,
) -> UUID:
    acc_id = uuid4()
    account_code = f"ACC-{acc_id.hex[:12].upper()}"
    resolved_owner = owner_name or f"Owner-{acc_id.hex[:8]}"
    conn.execute(
        """
        INSERT INTO accounts (id, account_code, owner_name, account_type, currency, status)
        VALUES (%s, %s, %s, %s, %s, %s)
        """,
        (acc_id, account_code, resolved_owner, account_type, currency, status),
    )
    return acc_id


def _make_request(
    src: UUID,
    dst: UUID,
    *,
    key: str | None = None,
    amount_minor: int = 5000,
    currency: str = "USD",
    description: str | None = "Test transfer",
) -> TransferRequest:
    return TransferRequest(
        idempotency_key=key or f"idem-{uuid4()}",
        source_account_id=src,
        destination_account_id=dst,
        amount_minor=amount_minor,
        currency=currency,
        description=description,
    )


class _FailingConnProxy:
    """Delegates to a real psycopg connection until a target SQL statement triggers a crash."""

    def __init__(self, conn: psycopg.Connection, fail_on_substring: str) -> None:
        self._conn = conn
        self._fail_on_substring = fail_on_substring

    def transaction(self):
        return self._conn.transaction()

    def execute(self, query, params=None):
        if self._fail_on_substring in str(query):
            raise RuntimeError("Simulated crash mid-transaction")
        return self._conn.execute(query, params)


def test_happy_path_and_balances(db_conn: psycopg.Connection) -> None:
    src = _create_account(db_conn, currency="USD", status="ACTIVE", account_type="LIABILITY")
    dst = _create_account(db_conn, currency="USD", status="ACTIVE", account_type="ASSET")

    assert get_account_balance(db_conn, src) == 0
    assert get_account_balance(db_conn, dst) == 0

    req = _make_request(src, dst, key="tx-happy-1", amount_minor=2500, currency="usd")
    result = process_transfer(db_conn, req)

    assert result.idempotency_key == "tx-happy-1"
    assert result.status == "POSTED"
    assert result.is_new is True
    assert isinstance(result.transaction_id, UUID)

    assert get_account_balance(db_conn, src) == -2500
    assert get_account_balance(db_conn, dst) == 2500

    entry_count = db_conn.execute(
        "SELECT COUNT(*) FROM ledger_entries WHERE transaction_id = %s",
        (result.transaction_id,),
    ).fetchone()[0]
    assert entry_count == 2

    global_sum = db_conn.execute(
        "SELECT COALESCE(SUM(amount_minor), 0) FROM ledger_entries"
    ).fetchone()[0]
    assert global_sum == 0


def test_idempotent_replay_returns_same_transaction_without_double_posting(
    db_conn: psycopg.Connection,
) -> None:
    src = _create_account(db_conn, currency="USD", status="ACTIVE")
    dst = _create_account(db_conn, currency="USD", status="ACTIVE")
    key = "tx-replay-1"

    first = process_transfer(db_conn, _make_request(src, dst, key=key, amount_minor=1200))
    replay = process_transfer(db_conn, _make_request(src, dst, key=key, amount_minor=1200))

    assert first.is_new is True
    assert replay.is_new is False
    assert replay.transaction_id == first.transaction_id
    assert replay.status == "POSTED"

    assert get_account_balance(db_conn, src) == -1200
    assert get_account_balance(db_conn, dst) == 1200


def test_idempotent_replay_succeeds_after_account_frozen(
    db_conn: psycopg.Connection,
) -> None:
    src = _create_account(db_conn, currency="USD", status="ACTIVE")
    dst = _create_account(db_conn, currency="USD", status="ACTIVE")
    req = _make_request(src, dst, key="tx-replay-frozen", amount_minor=1800)

    first = process_transfer(db_conn, req)
    db_conn.execute("UPDATE accounts SET status = 'FROZEN' WHERE id = %s", (src,))

    replay = process_transfer(db_conn, req)
    assert replay.is_new is False
    assert replay.transaction_id == first.transaction_id
    assert replay.status == "POSTED"


def test_idempotency_conflict_on_different_payload(db_conn: psycopg.Connection) -> None:
    src = _create_account(db_conn, currency="USD", status="ACTIVE")
    dst = _create_account(db_conn, currency="USD", status="ACTIVE")
    key = "tx-conflict-1"

    process_transfer(db_conn, _make_request(src, dst, key=key, amount_minor=1000))

    conflicting_req = _make_request(src, dst, key=key, amount_minor=1001)
    with pytest.raises(IdempotencyConflictError):
        process_transfer(db_conn, conflicting_req)

    assert get_account_balance(db_conn, src) == -1000
    assert get_account_balance(db_conn, dst) == 1000


def test_missing_account_raises_and_rolls_back(db_conn: psycopg.Connection) -> None:
    existing_acc = _create_account(db_conn, currency="USD", status="ACTIVE")
    missing_acc = uuid4()
    key = "tx-missing-acc"

    with pytest.raises(AccountNotFoundError):
        process_transfer(db_conn, _make_request(existing_acc, missing_acc, key=key))

    tx_exists = db_conn.execute(
        "SELECT COUNT(*) FROM transactions WHERE idempotency_key = %s",
        (key,),
    ).fetchone()[0]
    assert tx_exists == 0
    assert get_account_balance(db_conn, existing_acc) == 0


@pytest.mark.parametrize("bad_status", ["FROZEN", "CLOSED"])
def test_inactive_account_raises_and_rolls_back(
    db_conn: psycopg.Connection,
    bad_status: str,
) -> None:
    active_acc = _create_account(db_conn, currency="USD", status="ACTIVE")
    inactive_acc = _create_account(db_conn, currency="USD", status=bad_status)
    key = f"tx-inactive-{bad_status.lower()}"

    with pytest.raises(InactiveAccountError):
        process_transfer(db_conn, _make_request(active_acc, inactive_acc, key=key))

    tx_exists = db_conn.execute(
        "SELECT COUNT(*) FROM transactions WHERE idempotency_key = %s",
        (key,),
    ).fetchone()[0]
    assert tx_exists == 0
    assert get_account_balance(db_conn, active_acc) == 0
    assert get_account_balance(db_conn, inactive_acc) == 0


def test_currency_mismatch_raises_and_rolls_back(db_conn: psycopg.Connection) -> None:
    usd_acc = _create_account(db_conn, currency="USD", status="ACTIVE")
    eur_acc = _create_account(db_conn, currency="EUR", status="ACTIVE")
    key = "tx-currency-mismatch"

    with pytest.raises(CurrencyMismatchError):
        process_transfer(
            db_conn,
            _make_request(usd_acc, eur_acc, key=key, amount_minor=3000, currency="USD"),
        )

    tx_exists = db_conn.execute(
        "SELECT COUNT(*) FROM transactions WHERE idempotency_key = %s",
        (key,),
    ).fetchone()[0]
    assert tx_exists == 0
    assert get_account_balance(db_conn, usd_acc) == 0
    assert get_account_balance(db_conn, eur_acc) == 0


def test_mid_flight_crash_rolls_back_all_writes(db_conn: psycopg.Connection) -> None:
    src = _create_account(db_conn, currency="USD", status="ACTIVE")
    dst = _create_account(db_conn, currency="USD", status="ACTIVE")
    req = _make_request(src, dst, key="tx-mid-flight-crash", amount_minor=4000)

    proxy = _FailingConnProxy(db_conn, fail_on_substring="UPDATE transactions")
    with pytest.raises(RuntimeError, match="Simulated crash"):
        process_transfer(proxy, req)  # type: ignore[arg-type]

    tx_count = db_conn.execute("SELECT COUNT(*) FROM transactions").fetchone()[0]
    entry_count = db_conn.execute("SELECT COUNT(*) FROM ledger_entries").fetchone()[0]
    assert tx_count == 0
    assert entry_count == 0
    assert get_account_balance(db_conn, src) == 0
    assert get_account_balance(db_conn, dst) == 0


def test_concurrent_same_idempotency_key_posts_once(db_conn: psycopg.Connection) -> None:
    src = _create_account(db_conn, currency="USD", status="ACTIVE")
    dst = _create_account(db_conn, currency="USD", status="ACTIVE")
    req = _make_request(src, dst, key="tx-concurrent-idem", amount_minor=5000)
    barrier = threading.Barrier(2)

    def worker():
        with psycopg.connect(get_conninfo(), autocommit=True) as worker_conn:
            barrier.wait(timeout=5)
            return process_transfer(worker_conn, req)

    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(lambda _: worker(), range(2)))

    assert {r.is_new for r in results} == {True, False}
    assert results[0].transaction_id == results[1].transaction_id
    assert db_conn.execute("SELECT COUNT(*) FROM transactions").fetchone()[0] == 1
    assert db_conn.execute("SELECT COUNT(*) FROM ledger_entries").fetchone()[0] == 2
    assert get_account_balance(db_conn, src) == -5000
    assert get_account_balance(db_conn, dst) == 5000


def test_concurrent_opposing_transfers_do_not_deadlock(db_conn: psycopg.Connection) -> None:
    acc_a = _create_account(db_conn, currency="USD", status="ACTIVE")
    acc_b = _create_account(db_conn, currency="USD", status="ACTIVE")
    rounds = 10

    def run_direction(source: UUID, dest: UUID, amount: int, prefix: str, barriers: list[threading.Barrier]):
        with psycopg.connect(get_conninfo(), autocommit=True) as worker_conn:
            for i in range(rounds):
                barriers[i].wait(timeout=5)
                process_transfer(
                    worker_conn,
                    _make_request(source, dest, key=f"{prefix}-{i}", amount_minor=amount),
                )

    barriers = [threading.Barrier(2) for _ in range(rounds)]
    with ThreadPoolExecutor(max_workers=2) as pool:
        f1 = pool.submit(run_direction, acc_a, acc_b, 1000, "a-to-b", barriers)
        f2 = pool.submit(run_direction, acc_b, acc_a, 400, "b-to-a", barriers)
        f1.result()
        f2.result()

    assert db_conn.execute("SELECT COUNT(*) FROM transactions").fetchone()[0] == 2 * rounds
    assert get_account_balance(db_conn, acc_a) == -(1000 - 400) * rounds
    assert get_account_balance(db_conn, acc_b) == (1000 - 400) * rounds
    assert db_conn.execute("SELECT SUM(amount_minor) FROM ledger_entries").fetchone()[0] == 0