from typing import Literal
from uuid import UUID
from pydantic import BaseModel, ConfigDict, Field, StrictInt, field_validator, model_validator

from ledger.exceptions import InvalidTransferError


class TransferRequest(BaseModel):
    model_config = ConfigDict(
        frozen=True,
        extra="forbid",
        str_strip_whitespace=True,
    )

    idempotency_key: str = Field(min_length=1, max_length=255)
    source_account_id: UUID
    destination_account_id: UUID
    amount_minor: StrictInt = Field(gt=0)
    currency: str = Field(min_length=3, max_length=3)
    description: str | None = Field(default=None, max_length=500)

    @field_validator("idempotency_key")
    @classmethod
    def validate_idempotency_key(cls, value: str) -> str:
        if not value:
            raise ValueError("idempotency_key must not be empty or whitespace")
        return value

    @field_validator("currency")
    @classmethod
    def validate_and_normalize_currency(cls, value: str) -> str:
        normalized = value.upper()
        if len(normalized) != 3 or not normalized.isalpha():
            raise ValueError("currency must be a 3-letter alphabetic code")
        return normalized

    @field_validator("description")
    @classmethod
    def normalize_description(cls, value: str | None) -> str | None:
        if value is None:
            return None
        return value or None

    @model_validator(mode="after")
    def validate_distinct_accounts(self) -> "TransferRequest":
        if self.source_account_id == self.destination_account_id:
            raise ValueError("source_account_id and destination_account_id must differ")
        return self

    def __init__(self, **data: object) -> None:
        try:
            super().__init__(**data)
        except Exception as exc:
            raise InvalidTransferError(str(exc)) from exc


class TransferResult(BaseModel):
    model_config = ConfigDict(frozen=True)

    transaction_id: UUID
    idempotency_key: str
    status: Literal["POSTED"]
    is_new: bool