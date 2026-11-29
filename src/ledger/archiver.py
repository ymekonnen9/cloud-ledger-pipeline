from datetime import datetime, timezone
import json
from typing import Any
import uuid

from aws_lambda_powertools import Logger
import boto3
from botocore.client import BaseClient
from botocore.exceptions import BotoCoreError, ClientError

logger = Logger(child=True)


class S3PayloadArchiver:
    """Archives incoming raw JSON payloads to S3 before ledger processing."""

    def __init__(
        self,
        bucket_name: str,
        s3_client: BaseClient | None = None,
        prefix: str = "",
    ) -> None:
        self.bucket_name = bucket_name
        self.s3 = s3_client or boto3.client("s3")
        self.prefix = prefix.strip("/")

    def _build_key(self, relative_path: str) -> str:
        if self.prefix:
            return f"{self.prefix}/{relative_path}"
        return relative_path

    def archive_raw_json(
        self,
        raw_payload: str,
        received_at: datetime | None = None,
        fallback_message_id: str | None = None,
    ) -> str:
        """Uploads a raw JSON string to a deterministic S3 key and returns the key."""
        if received_at is None:
            timestamp = datetime.now(timezone.utc)
        elif received_at.tzinfo is not None:
            timestamp = received_at.astimezone(timezone.utc)
        else:
            timestamp = received_at

        date_partition = timestamp.strftime("%Y-%m-%d")
        object_key = self._determine_object_key(
            raw_payload=raw_payload,
            date_partition=date_partition,
            fallback_message_id=fallback_message_id,
        )

        try:
            self.s3.put_object(
                Bucket=self.bucket_name,
                Key=object_key,
                Body=raw_payload.encode("utf-8"),
                ContentType="application/json",
            )
            logger.debug(
                "Archived raw payload",
                extra={"bucket": self.bucket_name, "object_key": object_key},
            )
            return object_key
        except (ClientError, BotoCoreError):
            logger.exception(
                "Failed to archive raw payload",
                extra={"bucket": self.bucket_name, "object_key": object_key},
            )
            raise

    def _extract_idempotency_key(self, raw_payload: str) -> str | None:
        try:
            parsed: Any = json.loads(raw_payload)
        except json.JSONDecodeError:
            return None

        if not isinstance(parsed, dict):
            return None

        raw_key = parsed.get("idempotency_key")
        if not isinstance(raw_key, str):
            return None

        stripped = raw_key.strip()
        return stripped or None

    def _determine_object_key(
        self,
        raw_payload: str,
        date_partition: str,
        fallback_message_id: str | None,
    ) -> str:
        """Chooses the valid or malformed partitioned S3 key."""
        idempotency_key = self._extract_idempotency_key(raw_payload)
        if idempotency_key is None:
            msg_id = (fallback_message_id or str(uuid.uuid4())).replace("/", "_")
            return self._build_key(f"raw/dt={date_partition}/malformed/{msg_id}.json")

        safe_key = idempotency_key.replace("/", "_")
        return self._build_key(f"raw/dt={date_partition}/{safe_key}.json")