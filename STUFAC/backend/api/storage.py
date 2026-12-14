"""
Storage abstraction for resumes and certificates.

Uses Supabase Storage (REST API, private bucket with signed URLs) when
SUPABASE_URL and SUPABASE_SERVICE_ROLE_KEY are configured. Falls back to
local MEDIA_ROOT during offline/local development.

Stores canonical references ("supabase://<object_path>" or "/media/<rel_path>")
in the database so expiring signed URLs are freshly minted on read.
"""

import json
import os
import re
from urllib import error as urllib_error
from urllib import parse as urllib_parse
from urllib import request as urllib_request

from django.conf import settings

SUPABASE_SCHEME = "supabase://"
SIGNED_URL_TTL_SECONDS = 3600


def _supabase_config():
    url = (os.getenv("SUPABASE_URL") or "").strip().rstrip("/")
    key = (os.getenv("SUPABASE_SERVICE_ROLE_KEY") or "").strip()
    bucket = (os.getenv("SUPABASE_STORAGE_BUCKET") or "saiotaf-files").strip()
    if url and key:
        return url, key, bucket
    return None


def is_supabase_enabled() -> bool:
    return _supabase_config() is not None


def _sanitize_filename(filename: str) -> str:
    return re.sub(r"[^a-zA-Z0-9_.-]", "_", os.path.basename(filename or "file.bin"))


def _supabase_request(method: str, endpoint: str, key: str, data: bytes | None = None, content_type: str = "application/json", extra_headers: dict | None = None):
    headers = {
        "Authorization": f"Bearer {key}",
        "apikey": key,
        "Content-Type": content_type,
    }
    if extra_headers:
        headers.update(extra_headers)
    req = urllib_request.Request(endpoint, data=data, headers=headers, method=method)
    with urllib_request.urlopen(req, timeout=20) as resp:
        return resp.read()


def save_uploaded_file(file_obj, folder: str, prefix: str, content_type: str = "application/octet-stream") -> str:
    """
    Persist uploaded file bytes and return a canonical storage reference:
      - Supabase: "supabase://<folder>/<prefix>_<safe_name>"
      - Local:    "<MEDIA_URL><folder>/<prefix>_<safe_name>"
    """
    safe_name = f"{prefix}_{_sanitize_filename(getattr(file_obj, 'name', 'file.bin'))}"
    folder_clean = folder.strip("/ ")
    object_path = f"{folder_clean}/{safe_name}"

    if hasattr(file_obj, "seek"):
        file_obj.seek(0)
    raw_bytes = file_obj.read()

    cfg = _supabase_config()
    if cfg:
        base_url, key, bucket = cfg
        quoted_path = urllib_parse.quote(object_path, safe="/")
        endpoint = f"{base_url}/storage/v1/object/{urllib_parse.quote(bucket, safe='')}/{quoted_path}"
        _supabase_request(
            "POST",
            endpoint,
            key,
            data=raw_bytes,
            content_type=content_type or "application/octet-stream",
            extra_headers={"x-upsert": "true"},
        )
        return f"{SUPABASE_SCHEME}{object_path}"

    dest_dir = os.path.join(settings.MEDIA_ROOT, folder_clean)
    os.makedirs(dest_dir, exist_ok=True)
    disk_path = os.path.join(dest_dir, safe_name)
    with open(disk_path, "wb") as dest:
        dest.write(raw_bytes)
    return f"{settings.MEDIA_URL}{object_path}"


def resolve_file_url(stored_ref: str, request=None) -> str:
    """
    Convert a stored canonical reference into a browser-accessible URL.
    Signs private Supabase Storage objects with a short-lived TTL.
    """
    ref = (stored_ref or "").strip()
    if not ref:
        return ""
    if ref.startswith(SUPABASE_SCHEME):
        cfg = _supabase_config()
        if not cfg:
            return ""
        base_url, key, bucket = cfg
        object_path = ref[len(SUPABASE_SCHEME):]
        if os.getenv("SUPABASE_STORAGE_PUBLIC", "false").lower() == "true":
            quoted = urllib_parse.quote(object_path, safe="/")
            return f"{base_url}/storage/v1/object/public/{urllib_parse.quote(bucket, safe='')}/{quoted}"
        try:
            quoted = urllib_parse.quote(object_path, safe="/")
            endpoint = f"{base_url}/storage/v1/object/sign/{urllib_parse.quote(bucket, safe='')}/{quoted}"
            body = json.dumps({"expiresIn": SIGNED_URL_TTL_SECONDS}).encode("utf-8")
            payload = json.loads(_supabase_request("POST", endpoint, key, data=body).decode("utf-8"))
            signed = payload.get("signedURL") or payload.get("signedUrl") or ""
            if signed.startswith("http"):
                return signed
            if signed.startswith("/"):
                if not signed.startswith("/storage/v1"):
                    signed = f"/storage/v1{signed}"
                return f"{base_url}{signed}"
        except (urllib_error.URLError, ValueError, OSError):
            return ""
        return ""

    if ref.startswith(("http://", "https://", "data:")):
        return ref
    if ref.startswith(settings.MEDIA_URL) and request is not None:
        return request.build_absolute_uri(ref)
    return ref


def delete_stored_file(stored_ref: str) -> None:
    """Best-effort cleanup of a stored file in Supabase Storage or local MEDIA_ROOT."""
    ref = (stored_ref or "").strip()
    if not ref:
        return
    if ref.startswith(SUPABASE_SCHEME):
        cfg = _supabase_config()
        if not cfg:
            return
        base_url, key, bucket = cfg
        object_path = ref[len(SUPABASE_SCHEME):]
        endpoint = f"{base_url}/storage/v1/object/{urllib_parse.quote(bucket, safe='')}"
        body = json.dumps({"prefixes": [object_path]}).encode("utf-8")
        try:
            _supabase_request("DELETE", endpoint, key, data=body)
        except (urllib_error.URLError, OSError):
            pass
        return

    if ref.startswith(settings.MEDIA_URL):
        rel = ref[len(settings.MEDIA_URL):].lstrip("/")
        media_root = os.path.realpath(settings.MEDIA_ROOT)
        candidate = os.path.realpath(os.path.join(media_root, rel))
        if candidate.startswith(media_root + os.sep) and os.path.isfile(candidate):
            try:
                os.remove(candidate)
            except OSError:
                pass
