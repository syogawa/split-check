"""Deprecated compatibility alias for the local receipt storage.

Receipt files are always written to disk via ``RECEIPTS_DIR``; this module no
longer depends on ``STORAGE_BACKEND`` and does not talk to S3/MinIO.
"""

from app.services.local_storage import LocalReceiptStorage, receipt_storage

ObjectStorageService = LocalReceiptStorage

__all__ = ["ObjectStorageService", "receipt_storage"]
