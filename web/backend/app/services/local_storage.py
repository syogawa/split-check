"""Local receipt file storage, independent of the room storage backend."""

from pathlib import Path

from app.config import settings


class LocalReceiptStorage:
    """Сохраняет фото чеков на диск при любом STORAGE_BACKEND."""

    def upload_bytes(self, key: str, data: bytes) -> str:
        """Сохраняет бинарный объект (чек) и возвращает путь к файлу."""
        target_dir = Path(settings.receipts_dir)
        target_dir.mkdir(parents=True, exist_ok=True)
        safe_name = key.replace("/", "_")
        file_path = target_dir / safe_name
        file_path.write_bytes(data)
        return str(file_path)

    def get_bytes(self, key: str) -> bytes | None:
        """Возвращает сохранённые байты чека или None, если файла нет."""
        safe_name = key.replace("/", "_")
        file_path = Path(settings.receipts_dir) / safe_name
        if file_path.exists():
            return file_path.read_bytes()
        return None


receipt_storage = LocalReceiptStorage()
