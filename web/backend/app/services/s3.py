"""Object storage adapter with local stub default (STORAGE_BACKEND=local)."""

from pathlib import Path

from app.config import settings


class ObjectStorageService:
    """Абстракция над S3/MinIO с локальным fallback-режимом по умолчанию."""

    def __init__(self) -> None:
        self._memory_store: dict[str, bytes] = {}

    @property
    def backend(self) -> str:
        return settings.storage_backend.strip().lower()

    def upload_bytes(self, key: str, data: bytes) -> str:
        """Сохраняет бинарный объект (чек) и возвращает ключ/путь."""
        if self.backend == "local":
            target_dir = Path(settings.local_storage_dir)
            target_dir.mkdir(parents=True, exist_ok=True)
            safe_name = key.replace("/", "_")
            file_path = target_dir / safe_name
            file_path.write_bytes(data)
            self._memory_store[key] = data
            return str(file_path)

        raise NotImplementedError(
            f"External S3 backend '{self.backend}' is not configured yet"
        )

    def get_bytes(self, key: str) -> bytes | None:
        """Возвращает сохранённые байты объекта или None."""
        if key in self._memory_store:
            return self._memory_store[key]

        if self.backend == "local":
            safe_name = key.replace("/", "_")
            file_path = Path(settings.local_storage_dir) / safe_name
            if file_path.exists():
                return file_path.read_bytes()
            return None

        raise NotImplementedError(
            f"External S3 backend '{self.backend}' is not configured yet"
        )


s3_storage = ObjectStorageService()
