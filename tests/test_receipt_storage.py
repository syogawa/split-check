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
