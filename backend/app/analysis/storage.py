"""원본 파일 저장소. ANALYSIS_S3_BUCKET 이 있으면 S3, 없으면 로컬 폴더."""
import asyncio
from pathlib import Path
from typing import Protocol

from . import settings
from .errors import StorageUnavailable


class ObjectStorage(Protocol):
    async def put(self, key: str, data: bytes, content_type: str) -> None: ...

    async def get(self, key: str) -> bytes: ...

    async def delete(self, key: str) -> None: ...


def _safe_parts(key: str) -> list[str]:
    parts = [p for p in key.split("/") if p]
    if not parts or any(p in (".", "..") or "\\" in p or ":" in p for p in parts):
        raise ValueError("invalid object key")
    return parts


class LocalObjectStorage:
    """개발용 로컬 저장소."""

    def __init__(self, root: Path) -> None:
        self.root = Path(root)

    def _path(self, key: str) -> Path:
        return self.root.joinpath(*_safe_parts(key))

    async def put(self, key: str, data: bytes, content_type: str) -> None:
        path = self._path(key)

        def _write() -> None:
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(data)

        try:
            await asyncio.to_thread(_write)
        except OSError as exc:
            raise StorageUnavailable("local write failed") from exc

    async def get(self, key: str) -> bytes:
        try:
            return await asyncio.to_thread(self._path(key).read_bytes)
        except OSError as exc:
            raise StorageUnavailable("local read failed") from exc

    async def delete(self, key: str) -> None:
        try:
            await asyncio.to_thread(self._path(key).unlink, True)
        except OSError as exc:
            raise StorageUnavailable("local delete failed") from exc


class S3ObjectStorage:
    """비공개 S3 버킷."""

    def __init__(self, bucket: str, prefix: str = "", client=None) -> None:
        self.bucket = bucket
        self.prefix = prefix
        self._client = client

    @property
    def client(self):
        if self._client is None:
            import boto3

            self._client = boto3.client("s3")
        return self._client

    def _key(self, key: str) -> str:
        return self.prefix + "/".join(_safe_parts(key))

    async def put(self, key: str, data: bytes, content_type: str) -> None:
        try:
            await asyncio.to_thread(
                self.client.put_object,
                Bucket=self.bucket,
                Key=self._key(key),
                Body=data,
                ContentType=content_type,
                ServerSideEncryption="AES256",
            )
        except Exception as exc:
            raise StorageUnavailable("s3 put failed") from exc

    async def get(self, key: str) -> bytes:
        try:
            obj = await asyncio.to_thread(
                self.client.get_object, Bucket=self.bucket, Key=self._key(key)
            )
            return await asyncio.to_thread(obj["Body"].read)
        except Exception as exc:
            raise StorageUnavailable("s3 get failed") from exc

    async def delete(self, key: str) -> None:
        # 없는 객체 삭제도 S3 는 성공으로 돌려준다
        try:
            await asyncio.to_thread(
                self.client.delete_object, Bucket=self.bucket, Key=self._key(key)
            )
        except Exception as exc:
            raise StorageUnavailable("s3 delete failed") from exc


def default_storage() -> ObjectStorage:
    """설정에 맞는 저장소."""
    if settings.S3_BUCKET:
        return S3ObjectStorage(settings.S3_BUCKET, settings.S3_PREFIX)
    return LocalObjectStorage(settings.STORAGE_DIR)
