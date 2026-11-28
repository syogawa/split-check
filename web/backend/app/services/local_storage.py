"""Local receipt file storage, independent of the room storage backend."""

from pathlib import Path

from app.config import settings


class LocalReceiptStorage:
    """Сохраняет фото чеков на диск при любом STORAGE_BACKEND."""

    @staticmethod
    def _resolve_safe_path(key: str) -> tuple[Path, Path]:
        """Возвращает (target_dir, file_path) с защитой от path traversal."""
        if (
            not key
            or "\\" in key
            or "\x00" in key
            or ".." in key.split("/")
        ):
            raise ValueError("Invalid storage key")
        target_dir = Path(settings.receipts_dir).resolve()
        safe_name = key.replace("/", "_")
        if safe_name in {"", ".", ".."} or ".." in Path(safe_name).parts:
            raise ValueError("Invalid storage key: path traversal detected")
        file_path = (target_dir / safe_name).resolve()
        if (
            not file_path.is_relative_to(target_dir)
            or file_path == target_dir
            or file_path.parent != target_dir
        ):
            raise ValueError("Invalid storage key: path traversal detected")
        return target_dir, file_path

    def upload_bytes(self, key: str, data: bytes) -> str:
        """Сохраняет бинарный объект (чек) и возвращает путь к файлу."""
        target_dir, file_path = self._resolve_safe_path(key)
        target_dir.mkdir(parents=True, exist_ok=True)
        file_path.write_bytes(data)
        return str(file_path)

    def get_bytes(self, key: str) -> bytes | None:
        """Возвращает сохранённые байты чека или None, если файла нет."""
        _, file_path = self._resolve_safe_path(key)
        if file_path.exists():
            return file_path.read_bytes()
        return None


receipt_storage = LocalReceiptStorage()
