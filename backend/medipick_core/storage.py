"""
MediPick Core — Shared Storage Rules, Key Parsers, and Signature Verification.
"""
from __future__ import annotations

import hashlib
import hmac
import re
import time
import uuid

# purpose/<user uuid>/<random hex> — strict so a key can never escape UPLOAD_DIR.
_FILE_KEY_RE = re.compile(r"^[a-z_]+/[0-9a-f-]{36}/[0-9a-f]{32}$")

# ── Infrastructure Cost Protection & DoS Guardrails ───────────────────────────
MAX_UPLOAD_BYTES: int = 10 * 1024 * 1024      # 10 MB hard payload ceiling (prevents RAM saturation)
MAX_IMAGE_PIXELS: int = 25_000_000             # 25 Megapixels (prevents Decompression Bomb DoS)
MAX_PRESCRIPTION_PAGES: int = 5                # Max prescription pages per order (prevents page flooding)
PRESIGNED_URL_TTL_SECONDS: int = 900           # 15-minute temporary presigned URL expiration
CLARITY_THRESHOLD_SCORE: int = 50              # Fail-fast clarity threshold (skips expensive YOLO inference)

ALLOWED_CONTENT_TYPES: set[str] = {
    "image/jpeg",
    "image/png",
    "image/webp",
    "image/heic",
    "image/heif",
    "application/pdf",
}


def make_file_key(purpose: str, owner_user_id: uuid.UUID) -> str:
    """Generate a structured, non-guessable storage file key."""
    return f"{purpose}/{owner_user_id}/{uuid.uuid4().hex}"


def is_valid_file_key(file_key: str) -> bool:
    """Validate format: purpose/<user-uuid>/<32-hex-chars>."""
    return bool(_FILE_KEY_RE.match(file_key))


_FILE_KEY_SEARCH_RE = re.compile(r"([a-z_]+/[0-9a-f-]{36}/[0-9a-f]{32})")


def extract_file_key(value: str | None) -> str | None:
    """Find a valid file key inside a raw key or a (signed) URL; None if absent."""
    if not value:
        return None
    match = _FILE_KEY_SEARCH_RE.search(value)
    return match.group(1) if match else None


def owner_id_from_key(file_key: str) -> str:
    """Extract owner UUID string from a valid file key."""
    return file_key.split("/")[1]


def is_owned_file_key(
    file_key: str,
    owner_user_id: uuid.UUID,
    allowed_prefixes: tuple[str, ...] | None = None,
) -> bool:
    """Validate file key format, prefix (purpose), and ownership."""
    if not is_valid_file_key(file_key):
        return False
    prefix = file_key.split("/")[0]
    if allowed_prefixes is not None and prefix not in allowed_prefixes:
        return False
    return owner_id_from_key(file_key) == str(owner_user_id)


def detect_content_type(data: bytes) -> str | None:
    """Sniff the real file type from magic bytes — never trust client Content-Type."""
    if data.startswith(b"\xff\xd8\xff"):
        return "image/jpeg"
    if data.startswith(b"\x89PNG\r\n\x1a\n"):
        return "image/png"
    if data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return "image/webp"
    if data.startswith(b"%PDF"):
        return "application/pdf"
    if len(data) >= 12 and data[4:8] == b"ftyp":
        brand = data[8:12]
        if brand in (b"heic", b"heix", b"heim", b"heis", b"mif1", b"msf1"):
            return "image/heic"
    return None


def compute_signed_expiry(ttl_seconds: int, *, bucket_seconds: int = 0) -> int:
    """Compute a signature expiry epoch, optionally quantized to stable buckets.

    Quantizing download expirations to coarse buckets (e.g., 300s inside a 900s TTL)
    keeps pre-signed URLs byte-identical across high-frequency UI polling while staying
    safely within the TTL window, eliminating spurious image reloads and UI flicker.
    """
    now = int(time.time())
    if bucket_seconds > 0:
        return (now // bucket_seconds) * bucket_seconds + ttl_seconds
    return now + ttl_seconds


def make_storage_signature(action: str, file_key: str, expires: int, secret_key: str) -> str:
    """Generate HMAC SHA-256 signature for signed URL authorization."""
    message = f"{action}:{file_key}:{expires}".encode()
    return hmac.new(secret_key.encode(), message, hashlib.sha256).hexdigest()


def verify_storage_signature(
    action: str, file_key: str, expires: int, signature: str, secret_key: str
) -> bool:
    """Verify HMAC signature and check that it has not expired."""
    now = int(time.time())
    if expires < now or expires > now + 7200:
        return False
    expected = make_storage_signature(action, file_key, expires, secret_key)
    return hmac.compare_digest(expected, signature)


# ═════════════════════════════════════════════════════════════════════════════
# File I/O — local disk (dev) or Google Cloud Storage (cloud), shared by both
# backends. Each backend sets its local root once (`set_local_root`) so relative
# UPLOAD_DIR values resolve exactly as before (<backend repo>/uploads).
#
# These functions are blocking. From async code use the `a*` wrappers, which
# run them in a worker thread so the event loop is never blocked.
# ═════════════════════════════════════════════════════════════════════════════
import asyncio  # noqa: E402
import logging  # noqa: E402
from datetime import datetime, timezone  # noqa: E402
from pathlib import Path  # noqa: E402
from urllib.parse import urlencode  # noqa: E402

from medipick_core.config import get_core_settings  # noqa: E402

_logger = logging.getLogger("medipick.storage")
_local_root: Path = Path.cwd()
_gcs_client = None


def set_local_root(path: Path) -> None:
    """Directory that a relative UPLOAD_DIR is resolved against (the backend repo root)."""
    global _local_root
    _local_root = Path(path)


def _use_gcs() -> bool:
    cfg = get_core_settings()
    return cfg.STORAGE_BACKEND == "gcs" and bool(cfg.GCS_BUCKET_NAME)


def _bucket():
    global _gcs_client
    if _gcs_client is None:
        from google.cloud import storage as gcs_storage
        _gcs_client = gcs_storage.Client()
    return _gcs_client.bucket(get_core_settings().GCS_BUCKET_NAME)


def _gcs_failed(operation: str, exc: Exception) -> None:
    # Never log keys, URLs or signatures — only the operation and error type.
    _logger.warning("GCS %s failed (%s); falling back to local disk", operation, type(exc).__name__)


def _upload_root() -> Path:
    root = Path(get_core_settings().UPLOAD_DIR)
    return root if root.is_absolute() else _local_root / root


def _path_for(file_key: str) -> Path:
    return _upload_root() / file_key


def _signed_url(action: str, file_key: str, ttl_seconds: int, *, bucket_seconds: int = 0) -> str:
    cfg = get_core_settings()
    expires = compute_signed_expiry(ttl_seconds, bucket_seconds=bucket_seconds)
    signature = make_storage_signature(action, file_key, expires, cfg.STORAGE_SIGNING_KEY)
    query = urlencode({"expires": expires, "signature": signature})
    return f"{cfg.PUBLIC_BASE_URL.rstrip('/')}/api/v1/uploads/{file_key}?{query}"


def create_upload_url(file_key: str) -> str:
    """Signed PUT URL: GCS V4 pre-signed in cloud, HMAC local URL in dev."""
    cfg = get_core_settings()
    if _use_gcs():
        try:
            return _bucket().blob(file_key).generate_signed_url(
                version="v4", expiration=cfg.UPLOAD_URL_EXPIRE_SECONDS, method="PUT"
            )
        except Exception as exc:
            _gcs_failed("upload-url", exc)
    return _signed_url("upload", file_key, cfg.UPLOAD_URL_EXPIRE_SECONDS)


def create_download_url(file_key: str) -> str:
    """Stable, time-bucketed signed GET URL (GCS V4 or HMAC local)."""
    ttl = get_core_settings().DOWNLOAD_URL_EXPIRE_SECONDS
    bucket_secs = min(300, max(1, ttl // 3))
    if _use_gcs():
        try:
            exp_ts = compute_signed_expiry(ttl, bucket_seconds=bucket_secs)
            return _bucket().blob(file_key).generate_signed_url(
                version="v4", expiration=datetime.fromtimestamp(exp_ts, tz=timezone.utc), method="GET"
            )
        except Exception as exc:
            _gcs_failed("download-url", exc)
    return _signed_url("download", file_key, ttl, bucket_seconds=bucket_secs)


def verify_signature(action: str, file_key: str, expires: int, signature: str) -> bool:
    return verify_storage_signature(action, file_key, expires, signature, get_core_settings().STORAGE_SIGNING_KEY)


def save_file(file_key: str, data: bytes) -> None:
    if _use_gcs():
        try:
            content_type = detect_content_type(data) or "application/octet-stream"
            _bucket().blob(file_key).upload_from_string(data, content_type=content_type)
            return
        except Exception as exc:
            _gcs_failed("save", exc)
    path = _path_for(file_key)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data)


def file_exists(file_key: str) -> bool:
    if not is_valid_file_key(file_key):
        return False
    if _use_gcs():
        try:
            return _bucket().blob(file_key).exists()
        except Exception as exc:
            _gcs_failed("exists", exc)
    return _path_for(file_key).is_file()


def read_file(file_key: str) -> bytes:
    if _use_gcs():
        try:
            return _bucket().blob(file_key).download_as_bytes()
        except Exception as exc:
            _gcs_failed("read", exc)
    return _path_for(file_key).read_bytes()


def file_size(file_key: str) -> int:
    if _use_gcs():
        try:
            blob = _bucket().get_blob(file_key)
            if blob is not None and blob.size is not None:
                return int(blob.size)
        except Exception as exc:
            _gcs_failed("size", exc)
    return _path_for(file_key).stat().st_size


def delete_file(file_key: str) -> None:
    if not is_valid_file_key(file_key):
        return
    if _use_gcs():
        try:
            blob = _bucket().blob(file_key)
            if blob.exists():
                blob.delete()
        except Exception as exc:
            _gcs_failed("delete", exc)
    path = _path_for(file_key)
    if path.is_file():
        path.unlink(missing_ok=True)


# ── Async wrappers (use these inside `async def`) ────────────────────────────
async def asave_file(file_key: str, data: bytes) -> None:
    await asyncio.to_thread(save_file, file_key, data)


async def afile_exists(file_key: str) -> bool:
    return await asyncio.to_thread(file_exists, file_key)


async def aread_file(file_key: str) -> bytes:
    return await asyncio.to_thread(read_file, file_key)


async def adelete_file(file_key: str) -> None:
    await asyncio.to_thread(delete_file, file_key)


async def afile_size(file_key: str) -> int:
    return await asyncio.to_thread(file_size, file_key)
