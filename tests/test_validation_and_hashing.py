import re
from uuid import uuid4
import pytest

from ledger.exceptions import InvalidTransferError
from ledger.hashing import compute_payload_hash
from ledger.models import TransferRequest


def _valid_payload(**overrides: object) -> dict[str, object]:
    payload: dict[str, object] = {
        "idempotency_key": "idem-key-001",
        "source_account_id": str(uuid4()),
        "destination_account_id": str(uuid4()),
        "amount_minor": 2500,
        "currency": "usd",
        "description": "Monthly settlement",
    }
    payload.update(overrides)
    return payload


def test_happy_path_normalization_and_immutability() -> None:
    req = TransferRequest(**_valid_payload(currency="usd", description="  Invoice #42  "))

    assert req.currency == "USD"
    assert req.description == "Invoice #42"
    assert req.amount_minor == 2500

    with pytest.raises(Exception):
        req.amount_minor = 9999  # type: ignore[misc]


@pytest.mark.parametrize("bad_amount", [0, -500, 12.50, "500", True, False])
def test_money_traps_rejected(bad_amount: object) -> None:
    with pytest.raises(InvalidTransferError):
        TransferRequest(**_valid_payload(amount_minor=bad_amount))


def test_self_transfer_rejected() -> None:
    shared_id = str(uuid4())
    with pytest.raises(InvalidTransferError):
        TransferRequest(
            **_valid_payload(
                source_account_id=shared_id,
                destination_account_id=shared_id,
            )
        )


def test_extra_fields_rejected() -> None:
    with pytest.raises(InvalidTransferError):
        TransferRequest(**_valid_payload(ammount_minor=2500))


def test_key_order_and_whitespace_invariance() -> None:
    src = str(uuid4())
    dst = str(uuid4())

    req_a = TransferRequest(
        idempotency_key="  tx-abc-123  ",
        source_account_id=src,
        destination_account_id=dst,
        amount_minor=15000,
        currency="eur",
        description="  Wire transfer  ",
    )

    # Reversed construction order + extra whitespace on string fields
    req_b = TransferRequest(
        description="Wire transfer   ",
        currency="  EUR ",
        amount_minor=15000,
        destination_account_id=dst,
        source_account_id=src,
        idempotency_key="tx-abc-123",
    )

    hash_a = compute_payload_hash(req_a)
    hash_b = compute_payload_hash(req_b)

    assert hash_a == hash_b
    assert re.fullmatch(r"[0-9a-f]{64}", hash_a) is not None


def test_collision_sensitivity() -> None:
    src = str(uuid4())
    dst_1 = str(uuid4())
    dst_2 = str(uuid4())

    base_req = TransferRequest(
        **_valid_payload(
            source_account_id=src,
            destination_account_id=dst_1,
            amount_minor=10000,
        )
    )
    one_cent_diff_req = TransferRequest(
        **_valid_payload(
            source_account_id=src,
            destination_account_id=dst_1,
            amount_minor=10001,
        )
    )
    different_dest_req = TransferRequest(
        **_valid_payload(
            source_account_id=src,
            destination_account_id=dst_2,
            amount_minor=10000,
        )
    )

    base_hash = compute_payload_hash(base_req)
    assert base_hash != compute_payload_hash(one_cent_diff_req)
    assert base_hash != compute_payload_hash(different_dest_req)


def test_hash_format_length_and_lowercase_hex() -> None:
    req = TransferRequest(**_valid_payload())
    digest = compute_payload_hash(req)

    assert len(digest) == 64
    assert digest == digest.lower()
    assert re.fullmatch(r"[0-9a-f]{64}", digest) is not None