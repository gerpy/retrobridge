# SPDX-License-Identifier: GPL-3.0-or-later
"""
RetroBridge Core — RomM REST API Client

Author / Credits : Tokumeino (vibe-coded with Gemini)
Date             : 12/2026
License          : GNU GPL v3.0 or later (see LICENSE)
"""

import json
import urllib.error
import urllib.parse
import urllib.request
import uuid
from typing import Any, Callable

from core import config


def romm_request(endpoint: str, timeout: int = 25) -> bytes:
    """Issue an authenticated HTTP GET request to the RomM API and return raw response bytes."""
    url = f"{config.ROMM_URL}{endpoint}"
    req = urllib.request.Request(
        url,
        headers={
            "Authorization": f"Bearer {config.ROMM_TOKEN}",
            "Accept": "application/json",
            "User-Agent": config.USER_AGENT,
        },
    )
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return resp.read()


def romm_get(endpoint: str, timeout: int = 25) -> Any:
    """Issue an authenticated HTTP GET request to RomM and decode the UTF-8 JSON payload."""
    return json.loads(romm_request(endpoint, timeout=timeout).decode("utf-8"))


def download_firmware_bytes(fw: dict) -> bytes:
    """Download a firmware binary file from RomM via /api/firmware/{id}/content/{filename}."""
    fid = fw.get("id")
    fname = fw.get("file_name") or ""
    if not fid or not fname:
        raise ValueError(f"Invalid firmware entry: {fw!r}")
    encoded = urllib.parse.quote(fname)
    # Try filename-qualified endpoint first, falling back to the bare /content route
    for ep in (f"/api/firmware/{fid}/content/{encoded}", f"/api/firmware/{fid}/content"):
        try:
            return romm_request(ep, timeout=60)
        except urllib.error.HTTPError as exc:
            if exc.code == 404:
                continue
            raise
    raise FileNotFoundError(f"RomM firmware download endpoint returned 404 for id={fid} ({fname}).")


def fetch_platforms() -> list[dict]:
    """Fetch all platforms indexed in RomM, sorted alphabetically by slug."""
    data = romm_get("/api/platforms")
    if isinstance(data, dict) and "items" in data:
        data = data["items"]
    return sorted(data, key=lambda p: (p.get("slug") or p.get("fs_slug") or "").lower())


# RomM 5.5+ caps paginated routes at 1000 items (#5846) and supports
# with_provider_metadata=false (#5228) to omit heavy third-party metadata blobs.
def fetch_all_roms(
    extra_params: dict[str, Any] | None = None,
    progress_cb: Callable[[int, int | None], None] | None = None,
) -> list[dict]:
    """Paginate through GET /api/roms and return the complete list of matching ROM entries."""
    roms: list[dict] = []
    limit = 500
    offset = 0
    while True:
        params = {"limit": limit, "offset": offset, "with_provider_metadata": "false"}
        if extra_params:
            params.update(extra_params)
        qs = urllib.parse.urlencode(params)
        page = romm_get(f"/api/roms?{qs}", timeout=30)
        if isinstance(page, list):
            roms.extend(page)
            if progress_cb:
                try:
                    progress_cb(len(roms), len(roms))
                except Exception:
                    pass
            break
        items = page.get("items", [])
        roms.extend(items)
        total = page.get("total")
        total_int = int(total) if total is not None else None
        offset += len(items)
        if progress_cb:
            try:
                progress_cb(len(roms), total_int)
            except Exception:
                pass
        if not items or len(items) < limit:
            break
        if total_int is not None and offset >= total_int:
            break
    return roms


def fetch_firmwares(platforms: list[dict] | None = None) -> list[dict]:
    """Fetch all indexed firmwares from GET /api/firmware and attach resolved platform slugs."""
    plats = platforms if platforms is not None else fetch_platforms()
    id_to_slug = {
        int(p["id"]): (p.get("slug") or p.get("fs_slug") or "").strip()
        for p in plats
        if "id" in p
    }
    raw = romm_get("/api/firmware", timeout=25)
    items = raw.get("items", []) if isinstance(raw, dict) else (raw if isinstance(raw, list) else [])
    out: list[dict] = []
    for fw in items:
        pid = fw.get("platform_id")
        pslug = (fw.get("platform_slug") or (id_to_slug.get(int(pid)) if pid is not None else "") or "").strip()
        if not pslug:
            fp = (fw.get("file_path") or "").strip("/")
            if fp:
                pslug = fp.split("/")[-1]
        out.append({**fw, "platform_slug": pslug})
    out.sort(key=lambda x: (x["platform_slug"].lower(), (x.get("file_name") or "").lower()))
    return out


def _resolve_collection_rom_ids(col: dict, kind: str, warnings: list[str]) -> set[int]:
    """Resolve the set of ROM IDs belonging to a manual or smart RomM collection."""
    raw_ids = col.get("rom_ids")
    expected = int(col.get("rom_count", 0) or 0)
    # Fast path: use inline rom_ids when RomM already hydrated the collection payload
    if isinstance(raw_ids, list) and (len(raw_ids) > 0 or expected == 0):
        return {int(x) for x in raw_ids}

    cid = col.get("id")
    param_candidates = (
        [{"collection_id": cid}]
        if kind == "manual"
        else [{"smart_collection_id": cid}, {"collection_id": cid}]
    )
    for params in param_candidates:
        try:
            items = fetch_all_roms(params)
            if items or expected == 0:
                return {int(r["id"]) for r in items if "id" in r}
        except urllib.error.HTTPError:
            continue
        except Exception as exc:
            warnings.append(f"Collection {kind}:{cid} ({col.get('name')}): {exc}")
            return set()

    if expected > 0:
        warnings.append(
            f"Collection {kind}:{cid} ({col.get('name')}): unable to fetch {expected} ROMs from API."
        )
    return set()


def fetch_collections(
    with_rom_ids: bool = False,
    progress_cb: Callable[[int, int, str], None] | None = None,
) -> tuple[list[dict], list[str]]:
    """Fetch manual and smart RomM collections, optionally hydrating their member ROM ID sets."""
    collections: list[dict] = []
    warnings: list[str] = []
    raw_entries: list[tuple[str, dict]] = []
    for kind, ep in (("manual", "/api/collections"), ("smart", "/api/collections/smart")):
        try:
            raw = romm_get(ep)
            if isinstance(raw, dict):
                raw = raw.get("items", [])
            elif not isinstance(raw, list):
                raw = []
        except urllib.error.HTTPError as exc:
            warnings.append(f"{ep}: HTTP {exc.code} ({exc.reason})")
            continue
        except Exception as exc:
            warnings.append(f"{ep}: {exc}")
            continue
        for c in raw:
            raw_entries.append((kind, c))

    total_cols = len(raw_entries)
    for idx, (kind, c) in enumerate(raw_entries, start=1):
        cid = c.get("id")
        ref = f"{kind}:{cid}"
        cname = c.get("name", ref)
        if progress_cb:
            try:
                progress_cb(idx, total_cols, cname)
            except Exception:
                pass
        entry = {
            "ref": ref,
            "id": cid,
            "kind": kind,
            "name": cname,
            "rom_count": int(c.get("rom_count", len(c.get("rom_ids", []))) or 0),
        }
        if with_rom_ids:
            entry["rom_ids"] = _resolve_collection_rom_ids(c, kind, warnings)
        collections.append(entry)

    collections.sort(key=lambda x: (0 if x["kind"] == "manual" else 1, x["name"].lower()))
    return collections, warnings


def fetch_rom_detail(rom_id: int) -> dict:
    """Fetch a single ROM's full detail payload (used lazily to read alternative_names for CJK titles)."""
    return romm_get(f"/api/roms/{int(rom_id)}", timeout=20)


# ---------- Strictly Additive Collection Creation (RomM >= 5.5.2, collections.write) ----------

def _encode_multipart_form(fields: dict[str, str]) -> tuple[bytes, str]:
    """Encode simple text fields as a standard RFC 7578 multipart/form-data payload."""
    boundary = f"----RetroBridgeBoundary{uuid.uuid4().hex}"
    chunks: list[bytes] = []
    for key, val in fields.items():
        chunks.append(f"--{boundary}\r\n".encode("utf-8"))
        chunks.append(f'Content-Disposition: form-data; name="{key}"\r\n\r\n'.encode("utf-8"))
        chunks.append(f"{val}\r\n".encode("utf-8"))
    chunks.append(f"--{boundary}--\r\n".encode("utf-8"))
    return b"".join(chunks), f"multipart/form-data; boundary={boundary}"


def _read_http_error_detail(exc: urllib.error.HTTPError) -> str:
    """Extract a concise diagnostic message from a RomM HTTP error response."""
    try:
        raw = exc.read().decode("utf-8", errors="replace").strip()
    except Exception:
        raw = ""
    if raw:
        try:
            parsed = json.loads(raw)
            if isinstance(parsed, dict) and parsed.get("detail"):
                return f"HTTP {exc.code}: {parsed['detail']}"
        except Exception:
            pass
        return f"HTTP {exc.code}: {raw[:240]}"
    return f"HTTP {exc.code} ({exc.reason})"


def create_collection(
    name: str,
    description: str,
    is_public: bool = False,
) -> dict:
    """Create a brand-new manual collection in RomM via POST /api/collections using ROMM_API_TOKEN."""
    clean_name = (name or "").strip()
    if not clean_name:
        raise ValueError("Collection name cannot be empty.")
    clean_tok = (config.ROMM_TOKEN or "").strip()
    if not clean_tok:
        raise ValueError("ROMM_API_TOKEN is not configured.")

    qs = urllib.parse.urlencode({
        "is_public": "true" if is_public else "false",
        "is_favorite": "false",
    })
    body, content_type = _encode_multipart_form({
        "name": clean_name,
        "description": (description or "").strip(),
    })
    req = urllib.request.Request(
        f"{config.ROMM_URL}/api/collections?{qs}",
        data=body,
        headers={
            "Authorization": f"Bearer {clean_tok}",
            "Accept": "application/json",
            "Content-Type": content_type,
            "User-Agent": config.USER_AGENT,
        },
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=30) as resp:
            created = json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        hint = " (verify that ROMM_API_TOKEN includes the 'collections.write' scope)" if exc.code == 403 else ""
        raise RuntimeError(f"RomM POST /api/collections failed — {_read_http_error_detail(exc)}{hint}") from exc

    if not isinstance(created, dict) or not created.get("id"):
        raise RuntimeError(f"RomM POST /api/collections returned unexpected payload: {created!r}")
    return created


def add_roms_to_collection(
    collection_id: int,
    rom_ids: list[int],
    batch_size: int = 500,
) -> int:
    """Add ROM IDs to a newly created RomM collection via POST /api/collections/{id}/roms using ROMM_API_TOKEN."""
    clean_tok = (config.ROMM_TOKEN or "").strip()
    if not clean_tok:
        raise ValueError("ROMM_API_TOKEN is not configured.")

    ordered_ids = sorted({int(x) for x in rom_ids})
    if not ordered_ids:
        return 0

    cid = int(collection_id)
    added = 0
    step = max(1, int(batch_size))
    for idx in range(0, len(ordered_ids), step):
        chunk = ordered_ids[idx : idx + step]
        payload = json.dumps({"rom_ids": chunk}).encode("utf-8")
        req = urllib.request.Request(
            f"{config.ROMM_URL}/api/collections/{cid}/roms",
            data=payload,
            headers={
                "Authorization": f"Bearer {clean_tok}",
                "Accept": "application/json",
                "Content-Type": "application/json",
                "User-Agent": config.USER_AGENT,
            },
            method="POST",
        )
        try:
            with urllib.request.urlopen(req, timeout=45) as resp:
                resp.read()
        except urllib.error.HTTPError as exc:
            hint = " (verify that ROMM_API_TOKEN includes the 'collections.write' scope)" if exc.code == 403 else ""
            raise RuntimeError(
                f"RomM POST /api/collections/{cid}/roms failed after {added}/{len(ordered_ids)} ROMs — "
                f"{_read_http_error_detail(exc)}{hint}"
            ) from exc
        added += len(chunk)
    return added
