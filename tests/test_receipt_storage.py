"""Tests that receipt files are stored on disk regardless of the room backend."""

import pytest
from app.config import settings
from app.services.local_storage import receipt_storage


def test_receipt_file_is_written_for_postgres_backend(
    tmp_path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """STORAGE_BACKEND must not affect where receipt photos are saved."""
    monkeypatch.setattr(settings, "storage_backend", "postgres")
    monkeypatch.setattr(settings, "receipts_dir", str(tmp_path))

    key = "receipts/DEMO/receipt.jpg"
    receipt_storage.upload_bytes(key, b"fake-jpeg")

    assert (tmp_path / "receipts_DEMO_receipt.jpg").read_bytes() == b"fake-jpeg"
    assert receipt_storage.get_bytes(key) == b"fake-jpeg"


@pytest.mark.parametrize(
    "bad_key",
    [
        "",
        "..",
        "receipts\\..\\..\\evil.txt",
        "receipts/DEMO/../../outside.jpg",
        "receipts/DEMO/bad\x00.jpg",
    ],
)
def test_local_receipt_storage_rejects_path_traversal(
    bad_key: str, tmp_path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """LocalReceiptStorage отклоняет ключи с path traversal и запрещёнными символами."""
    monkeypatch.setattr(settings, "receipts_dir", str(tmp_path))

    with pytest.raises(ValueError, match="Invalid storage key"):
        receipt_storage.upload_bytes(bad_key, b"payload")

    with pytest.raises(ValueError, match="Invalid storage key"):
        receipt_storage.get_bytes(bad_key)
