"""Private immutable originals keyed by Project and Material revision."""

from dataclasses import dataclass
from functools import lru_cache
from os import open as os_open
from pathlib import Path
from typing import BinaryIO, Protocol, TypedDict, cast
from uuid import UUID

import boto3  # type: ignore[import-untyped]
from botocore.config import Config  # type: ignore[import-untyped]
from botocore.exceptions import (  # type: ignore[import-untyped]
    BotoCoreError,
    ClientError,
)

from app.core.config import settings

MAX_UPLOAD = 10 * 1024 * 1024


class S3ObjectResponse(TypedDict):
    Body: BinaryIO


class S3Client(Protocol):
    def put_object(
        self, *, Bucket: str, Key: str, Body: bytes, ContentType: str
    ) -> object: ...
    def get_object(self, *, Bucket: str, Key: str) -> S3ObjectResponse: ...


class MaterialStorageError(Exception):
    pass


@dataclass(frozen=True)
class MaterialObject:
    project_id: UUID
    revision_id: UUID

    @property
    def key(self) -> str:
        return f"materials/{self.project_id}/{self.revision_id}"

    def put(self, contents: bytes) -> None:
        try:
            if directory := local_directory():
                path = directory / self.key
                path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
                with open(path, "xb", opener=private_open) as target:
                    target.write(contents)
            else:
                bucket, client = s3_storage()
                client.put_object(
                    Bucket=bucket,
                    Key=self.key,
                    Body=contents,
                    ContentType="application/octet-stream",
                )
        except OSError, BotoCoreError, ClientError:
            raise MaterialStorageError from None

    def read(self) -> bytes:
        try:
            if directory := local_directory():
                with (directory / self.key).open("rb") as source:
                    return source.read(MAX_UPLOAD + 1)
            bucket, client = s3_storage()
            stream = client.get_object(Bucket=bucket, Key=self.key)["Body"]
            try:
                return stream.read(MAX_UPLOAD + 1)
            finally:
                stream.close()
        except OSError, BotoCoreError, ClientError:
            raise MaterialStorageError from None


def private_open(path: str, flags: int) -> int:
    return os_open(path, flags, 0o600)


def local_directory() -> Path | None:
    if settings.FASTAPI_ENV == "development":
        return settings.RESEARCH_MATERIAL_LOCAL_DIR
    return None


def s3_storage() -> tuple[str, S3Client]:
    endpoint = settings.RESEARCH_MATERIAL_S3_ENDPOINT
    bucket = settings.RESEARCH_MATERIAL_S3_BUCKET
    region = settings.RESEARCH_MATERIAL_S3_REGION
    access_key = settings.RESEARCH_MATERIAL_S3_ACCESS_KEY
    secret_key = settings.RESEARCH_MATERIAL_S3_SECRET_KEY
    if (
        not endpoint
        or endpoint.scheme != "https"
        or not bucket
        or not region
        or not access_key
        or not secret_key
    ):
        raise MaterialStorageError
    return bucket, s3_client(str(endpoint), region, access_key, secret_key)


@lru_cache(maxsize=1)
def s3_client(endpoint: str, region: str, access_key: str, secret_key: str) -> S3Client:
    return cast(
        S3Client,
        boto3.client(
            "s3",
            endpoint_url=endpoint,
            region_name=region,
            aws_access_key_id=access_key,
            aws_secret_access_key=secret_key,
            config=Config(
                signature_version="s3v4",
                s3={"addressing_style": "path"},
                connect_timeout=3,
                read_timeout=10,
                retries={"total_max_attempts": 1},
                request_checksum_calculation="when_required",
                response_checksum_validation="when_required",
            ),
        ),
    )
