import hashlib
import json

from ledger.models import TransferRequest


def compute_payload_hash(request: TransferRequest) -> str:
    """Return a 64-char lowercase hex SHA-256 digest of semantic transfer fields."""
    canonical_payload = {
        "source_account_id": str(request.source_account_id),
        "destination_account_id": str(request.destination_account_id),
        "amount_minor": request.amount_minor,
        "currency": request.currency,
        "description": request.description,
    }
    serialized = json.dumps(
        canonical_payload,
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=False,
    )
    return hashlib.sha256(serialized.encode("utf-8")).hexdigest()