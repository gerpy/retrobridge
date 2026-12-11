#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""
RetroBridge v0.9.0 — Thin HTTP Orchestrator & REST Router

Author / Credits : Tokumeino (vibe-coded with Gemini)
Date             : 12/2026
License          : GNU GPL v3.0 or later (see LICENSE)
Description      : Serves ui.html, static frontend assets (/static/*), icons,
                   and routes REST API calls to the modular core/* and scripts/*
                   packages with optional HTTP Basic Auth.
"""

import base64
import json
import os
import traceback
import urllib.parse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from core import catalog, config, fs, help_docs, i18n, jobs, logging_store, mappings, presets, romm_client
from scripts import collections_tools, curation_audits, deploy_sftp, health_audit, project_bios, project_roms

HOST = os.environ.get("WEB_HOST", "0.0.0.0")
PORT = int(os.environ.get("WEB_PORT", "7677"))
AUTH_USER = os.environ.get("DASHBOARD_USER", "")
AUTH_PASS = os.environ.get("DASHBOARD_PASS", "")
APP_DIR = config.APP_DIR
STATIC_DIR = APP_DIR / "static"
UI_FILE = APP_DIR / "ui.html"

STATIC_MIME = {
    ".css": "text/css; charset=utf-8",
    ".js": "application/javascript; charset=utf-8",
    ".svg": "image/svg+xml",
    ".png": "image/png",
    ".ico": "image/x-icon",
}


# Stateless threaded HTTP request handler routing /api/* endpoints and static UI assets
class Handler(BaseHTTPRequestHandler):
    """Thin HTTP request controller delegating business logic to scripts/* and core/* modules."""

    def log_message(self, fmt, *args):
        """Format access logs consistently so server.py can capture them."""
        print(f"[INFO] [web] {self.address_string()} - {fmt % args}", flush=True)

    def _check_auth(self) -> bool:
        """Enforce optional HTTP Basic Auth when DASHBOARD_USER and DASHBOARD_PASS are set."""
        if not AUTH_USER or not AUTH_PASS:
            return True
        auth = self.headers.get("Authorization", "")
        if auth.startswith("Basic "):
            try:
                decoded = base64.b64decode(auth[6:]).decode("utf-8")
                u, p = decoded.split(":", 1)
                if u == AUTH_USER and p == AUTH_PASS:
                    return True
            except Exception:
                pass
        self.send_response(401)
        self.send_header("WWW-Authenticate", 'Basic realm="RetroBridge"')
        self.send_header("Content-Type", "text/plain; charset=utf-8")
        self.end_headers()
        self.wfile.write(b"Authentication required.")
        return False

    def _send_bytes(self, code: int, body: bytes, content_type: str, cache: str = "no-store", extra_headers: dict | None = None) -> None:
        """Write raw HTTP response bytes safely, ignoring benign client disconnects."""
        try:
            self.send_response(code)
            self.send_header("Content-Type", content_type)
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", cache)
            for k, v in (extra_headers or {}).items():
                self.send_header(k, v)
            self.end_headers()
            self.wfile.write(body)
        except (BrokenPipeError, ConnectionResetError):
            pass

    def _send_json(self, code: int, payload) -> None:
        """Serialize a payload to UTF-8 JSON with no-store caching."""
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self._send_bytes(code, body, "application/json; charset=utf-8")

    def _read_json(self) -> dict:
        """Read and parse the JSON body of an incoming POST request."""
        length = int(self.headers.get("Content-Length", "0") or "0")
        raw = self.rfile.read(length) if length > 0 else b"{}"
        return json.loads(raw.decode("utf-8"))

    def _serve_static_file(self, base: Path, rel: str, cache: str = "public, max-age=3600") -> None:
        """Serve a static file safely confined inside `base`."""
        try:
            target = (base / rel).resolve()
            target.relative_to(base.resolve())
        except Exception:
            self._send_json(403, {"error": "Forbidden static path"})
            return
        if not target.is_file():
            self.send_response(404)
            self.end_headers()
            return
        ctype = STATIC_MIME.get(target.suffix.lower(), "application/octet-stream")
        self._send_bytes(200, target.read_bytes(), ctype, cache=cache)

    def _build_state_payload(self, lang: str) -> dict:
        """Assemble the global dashboard state across RomM, presets, mappings, and deploy targets."""
        romm_ok, romm_err = True, None
        platforms, collections, firmwares, warnings = [], [], [], []
        try:
            platforms = romm_client.fetch_platforms()
            collections, warnings = romm_client.fetch_collections(with_rom_ids=False)
            try:
                firmwares = romm_client.fetch_firmwares(platforms)
            except Exception as fw_exc:
                warnings.append(f"RomM Firmwares: {fw_exc}")
        except Exception as exc:
            romm_ok = False
            romm_err = str(exc)

        fw_by_plat: dict[str, list[dict]] = {}
        for fw in firmwares:
            ps = fw.get("platform_slug") or ""
            if ps:
                fw_by_plat.setdefault(ps, []).append({
                    "id": fw.get("id"),
                    "file_name": fw.get("file_name"),
                    "file_size_bytes": fw.get("file_size_bytes"),
                    "md5_hash": fw.get("md5_hash"),
                })

        enriched_presets = []
        for p in presets.list_presets():
            item = dict(p)
            if not p.get("error"):
                k = p.get("kind")
                if k == "rom":
                    item["inventory_exists"] = bool(p.get("target_subdir")) and project_roms.rom_inventory_tsv_path(
                        config.resolve_rom_target_dir(p["target_subdir"])
                    ).is_file()
                elif k == "bios":
                    item["inventory_exists"] = bool(p.get("target_subdir")) and project_bios.bios_inventory_tsv_path(
                        config.resolve_bios_target_dir(p["target_subdir"])
                    ).is_file()
                elif k == "deploy":
                    item["has_password"] = deploy_sftp.has_deploy_password(p["id"])
                    item["subfolders"] = deploy_sftp.list_deploy_subfolders(p)
                    item["effective_excludes"] = deploy_sftp.compute_effective_excludes(p)
                    try:
                        src_dir, _ = deploy_sftp.resolve_deploy_source(p)
                        item["resolved_source_dir"] = str(src_dir)
                    except Exception:
                        item["resolved_source_dir"] = ""
            enriched_presets.append(item)

        mappings_writable, mappings_write_msg = fs.is_dir_writable(config.MAPPINGS_DIR)
        return {
            "version": config.APP_VERSION,
            "romm_ok": romm_ok,
            "romm_error": romm_err,
            "warnings": warnings,
            "platforms": [
                {
                    "id": p.get("id"),
                    "slug": p.get("slug") or p.get("fs_slug"),
                    "name": p.get("name"),
                    "rom_count": p.get("rom_count", p.get("roms_count", 0)),
                    "firmware_count": len(fw_by_plat.get(p.get("slug") or p.get("fs_slug") or "", [])),
                    "is_arcade": (p.get("slug") or p.get("fs_slug")) in config.ARCADE_PLATFORMS_SET,
                }
                for p in platforms
            ],
            "collections": collections,
            "firmwares_by_platform": fw_by_plat,
            "firmware_total": len(firmwares),
            "arcade_platforms": list(config.ARCADE_PLATFORMS),
            "arcade_sources": catalog.discover_arcade_sources(),
            "paths": {
                "roms_master": str(config.MASTER_DIR),
                "roms_projections": str(config.PROJECTIONS_DIR),
                "bios_master": str(config.BIOS_MASTER_DIR),
                "bios_projections": str(config.BIOS_PROJECTIONS_DIR),
            },
            "mappings": mappings.list_mappings(),
            "mappings_writable": mappings_writable,
            "mappings_write_msg": mappings_write_msg,
            "protected_dirs": mappings.read_protected_dirs(),
            "presets": enriched_presets,
            "rclone": deploy_sftp.get_rclone_status(),
            "deploy_exclude_templates": deploy_sftp.load_exclude_templates(),
            "tools_config": collections_tools.load_tools_config(),
            "audit_meta": health_audit.get_audit_meta(lang),
            "active_job": jobs.get_running_job(),
        }

    def do_GET(self):
        """Route GET requests for icons, static assets, UI, state, jobs, downloads, and help."""
        parsed = urllib.parse.urlparse(self.path)
        path = parsed.path

        # Serve browser/mobile icons without Basic Auth
        if path == "/favicon.svg":
            self._serve_static_file(APP_DIR, "favicon.svg", cache="public, max-age=86400")
            return
        if path == "/favicon.ico":
            self._serve_static_file(APP_DIR, "favicon.ico", cache="public, max-age=86400")
            return
        if path in ("/apple-touch-icon.png", "/apple-touch-icon-precomposed.png"):
            self._serve_static_file(APP_DIR, "apple-touch-icon.png", cache="public, max-age=86400")
            return

        if not self._check_auth():
            return

        if path.startswith("/static/"):
            self._serve_static_file(STATIC_DIR, path[len("/static/"):], cache="no-cache")
            return

        qs = urllib.parse.parse_qs(parsed.query)
        lang = i18n.norm_lang(qs.get("lang", ["en"])[0])

        try:
            if path in ("/", "/index.html"):
                self._send_bytes(200, UI_FILE.read_bytes(), "text/html; charset=utf-8")
                return
            if path == "/api/i18n":
                self._send_json(200, i18n.get_ui_catalog())
                return
            if path == "/api/state":
                self._send_json(200, self._build_state_payload(lang))
                return
            if path == "/api/arcade/homonyms":
                raw_sources = qs.get("sources", [""])[0]
                src_list = [s for s in raw_sources.split(",") if s.strip()] if raw_sources else None
                self._send_json(200, {"homonyms": catalog.find_arcade_homonyms(src_list)})
                return
            if path == "/api/maintenance/audit":
                check_id = (qs.get("check", [""])[0] or "").strip() or None
                self._send_json(200, health_audit.run_health_audit(check_id=check_id, lang=lang))
                return
            if path == "/api/maintenance/logs":
                tail = int(qs.get("tail", ["250"])[0] or "250")
                self._send_json(200, logging_store.read_logs(tail=tail))
                return
            if path == "/api/maintenance/logs/download":
                fname, content = logging_store.build_log_download()
                self._send_bytes(200, content, "text/plain; charset=utf-8", extra_headers={"Content-Disposition": f'attachment; filename="{fname}"'})
                return
            if path.startswith("/api/presets/") and path.endswith("/inventory"):
                preset_id = urllib.parse.unquote(path.strip("/").split("/")[2])
                req_kind = (qs.get("kind", ["rom"])[0] or "rom").strip().lower()
                if req_kind not in ("rom", "bios"):
                    self._send_json(400, {"error": f"Invalid preset kind: {req_kind!r}"})
                    return
                preset = presets.load_preset(preset_id, kind=req_kind)
                tsv_path = (
                    project_bios.bios_inventory_tsv_path(config.resolve_bios_target_dir(preset["target_subdir"]))
                    if req_kind == "bios"
                    else project_roms.rom_inventory_tsv_path(config.resolve_rom_target_dir(preset["target_subdir"]))
                )
                if not tsv_path.is_file():
                    self._send_json(404, {"error": f"Inventory file not generated yet: {tsv_path.name}"})
                    return
                self._send_bytes(
                    200,
                    tsv_path.read_bytes(),
                    "text/tab-separated-values; charset=utf-8",
                    extra_headers={"Content-Disposition": f'attachment; filename="{tsv_path.name}"'},
                )
                return
            if path == "/api/jobs":
                self._send_json(200, jobs.list_jobs(include_result=False))
                return
            if path.startswith("/api/jobs/"):
                job_id = urllib.parse.unquote(path.split("/", 3)[3])
                snap = jobs.get_job(job_id)
                if snap is None:
                    self._send_json(404, {"error": f"Unknown job: {job_id}"})
                    return
                self._send_json(200, snap)
                return
            if path == "/api/maintenance/status":
                self._send_json(200, health_audit.get_status())
                return
            if path == "/api/help":
                self._send_json(200, help_docs.load_help_markdown(lang))
                return
            self._send_json(404, {"error": f"Unknown route: {path}"})
        except (BrokenPipeError, ConnectionResetError):
            pass
        except Exception as exc:
            traceback.print_exc()
            self._send_json(500, {"error": str(exc)})

    def do_POST(self):
        """Route POST requests for presets, async projections, SFTP deploy/test/cancel, and mappings."""
        if not self._check_auth():
            return
        parsed = urllib.parse.urlparse(self.path)
        path = parsed.path
        qs = urllib.parse.parse_qs(parsed.query)
        lang = i18n.norm_lang(qs.get("lang", ["en"])[0])

        try:
            if path == "/api/presets":
                body = self._read_json()
                kind_in = body.get("kind") if body.get("kind") in presets.VALID_KINDS else "rom"
                sk_in = "bios" if body.get("source_kind") == "bios" else "rom"
                raw_id = str(body.get("id") or "").strip()
                if raw_id:
                    try:
                        cand_id = presets.ensure_prefixed_id(raw_id, kind_in, sk_in)
                    except ValueError:
                        cand_id = raw_id
                    busy_lbl = jobs.is_preset_busy(cand_id)
                    if busy_lbl:
                        raise jobs.JobBusyError(f"Preset '{cand_id}' is currently locked by running job: {busy_lbl}.")
                saved = presets.save_preset(body)
                self._send_json(200, {"preset": saved})
                return

            if path.startswith("/api/presets/") and (path.endswith("/dry-run") or path.endswith("/apply")):
                parts = path.strip("/").split("/")
                preset_id = urllib.parse.unquote(parts[2])
                apply_mode = parts[3] == "apply"
                req_kind = (qs.get("kind", [""])[0] or "").strip().lower() or None
                preset = presets.load_preset(preset_id, kind=req_kind)
                if preset["kind"] == "rom":
                    fs.ensure_rom_hardlinks_ready()

                mode_tag = "APPLY" if apply_mode else "DRY-RUN"
                kind_tag = "BIOS" if preset["kind"] == "bios" else "ROMs"
                job_label = f"{mode_tag} {kind_tag} · {preset.get('name') or preset['id']}"

                def _run_proj(on_prog, _reg_proc, is_cancel):
                    rep = (
                        project_bios.project_bios_preset(preset, apply=apply_mode, progress_cb=on_prog, lang=lang, cancel_check=is_cancel)
                        if preset["kind"] == "bios"
                        else project_roms.project_rom_preset(preset, apply=apply_mode, progress_cb=on_prog, lang=lang, cancel_check=is_cancel)
                    )
                    rep["report_text"] = project_roms.format_report_text(rep, max_items=250, lang=lang)
                    return rep

                if qs.get("async", ["0"])[0] == "1":
                    self._send_json(
                        202,
                        jobs.start_job(
                            preset["kind"],
                            preset["id"],
                            _run_proj,
                            lang=lang,
                            mode=mode_tag,
                            label=job_label,
                        ),
                    )
                    return
                self._send_json(200, _run_proj(None, None, None))
                return

            if path.startswith("/api/deploy/") and path.endswith("/test"):
                preset_id = urllib.parse.unquote(path.strip("/").split("/")[2])
                body = self._read_json()
                res = deploy_sftp.test_sftp_connection(preset_id, endpoint_key=body.get("endpoint"))
                self._send_json(200, res)
                return

            if path.startswith("/api/deploy/") and (path.endswith("/dry-run") or path.endswith("/push")):
                parts = path.strip("/").split("/")
                preset_id = urllib.parse.unquote(parts[2])
                apply_mode = parts[3] == "push"
                body = self._read_json()
                sub = str(body.get("subfolder") or "").strip()
                ep_key = body.get("endpoint")
                # Validate preset exists upfront
                dp = presets.load_preset(preset_id, kind="deploy")
                mode_tag = "PUSH" if apply_mode else "DRY-RUN"
                sk_tag = "BIOS" if dp.get("source_kind") == "bios" else "ROMs"
                job_label = f"{mode_tag} SFTP ({sk_tag}) · {dp.get('name') or dp['id']}"

                def _run_deploy(on_prog, reg_proc, is_cancel):
                    return deploy_sftp.run_deploy_sync(
                        dp["id"],
                        apply=apply_mode,
                        subfolder=sub,
                        endpoint_key=ep_key,
                        progress_cb=on_prog,
                        proc_cb=reg_proc,
                        cancel_check=is_cancel,
                        lang=lang,
                    )

                self._send_json(
                    202,
                    jobs.start_job(
                        "deploy",
                        dp["id"],
                        _run_deploy,
                        lang=lang,
                        mode=mode_tag,
                        label=job_label,
                        source_kind=dp.get("source_kind", "rom"),
                        linked_preset_id=dp.get("source_preset_id") or None,
                    ),
                )
                return

            if path.startswith("/api/jobs/") and path.endswith("/cancel"):
                job_id = urllib.parse.unquote(path.strip("/").split("/")[2])
                self._send_json(200, jobs.cancel_job(job_id))
                return

            if path == "/api/mappings":
                body = self._read_json()
                saved = mappings.save_mapping_tsv(
                    body.get("name", ""),
                    body.get("rows", []),
                    body.get("comments", []),
                    kind=body.get("kind", "rom"),
                )
                self._send_json(200, {"mapping": saved})
                return

            if path == "/api/mappings/restore-defaults":
                _ = self._read_json()
                self._send_json(200, mappings.restore_missing_default_mappings())
                return

            if path.startswith("/api/mappings/") and path.endswith("/reset"):
                _ = self._read_json()
                mname = urllib.parse.unquote(path.strip("/").split("/")[2])
                self._send_json(200, {"mapping": mappings.reset_mapping_to_default(mname)})
                return

            if path == "/api/protected-dirs":
                body = self._read_json()
                self._send_json(200, {"protected_dirs": mappings.save_protected_dirs(body.get("content", ""))})
                return

            if path == "/api/protected-dirs/reset":
                _ = self._read_json()
                self._send_json(200, {"protected_dirs": mappings.reset_protected_dirs_to_defaults()})
                return

            if path == "/api/maintenance/cleanup":
                body = self._read_json()
                self._send_json(200, health_audit.run_cleanup(force=bool(body.get("force", False))))
                return

            if path == "/api/tools/config":
                body = self._read_json()
                self._send_json(200, {"tools_config": collections_tools.save_tools_config(body)})
                return

            if path == "/api/tools/collection-builder/preview":
                body = self._read_json()
                self._send_json(200, collections_tools.preview_collection_builder(body))
                return

            if path == "/api/tools/collection-builder/create":
                body = self._read_json()
                self._send_json(200, collections_tools.create_collection_from_builder(body))
                return

            if path == "/api/tools/collection-importer/preview":
                body = self._read_json()
                self._send_json(200, collections_tools.preview_collection_importer(body))
                return

            if path == "/api/tools/collection-importer/create":
                body = self._read_json()
                self._send_json(200, collections_tools.create_collection_from_importer(body))
                return

            if path == "/api/tools/curation/coverage":
                body = self._read_json()
                self._send_json(200, curation_audits.run_audit_coverage(body))
                return

            if path == "/api/tools/curation/arcade":
                body = self._read_json()
                self._send_json(200, curation_audits.run_audit_arcade(body))
                return

            if path == "/api/tools/curation/duplicates":
                body = self._read_json()
                self._send_json(200, curation_audits.run_audit_duplicates(body))
                return

            if path == "/api/tools/curation/hygiene":
                body = self._read_json()
                self._send_json(200, curation_audits.run_audit_hygiene(body))
                return

            if path == "/api/tools/curation/create-collection":
                body = self._read_json()
                self._send_json(200, curation_audits.create_audit_collection(body))
                return

            if path == "/api/tools/rom-lists/export":
                body = self._read_json()
                self._send_json(200, collections_tools.build_rom_list_exports(body))
                return

            if path == "/api/tools/rom-lists/export-zip":
                body = self._read_json()
                zname, zbytes = collections_tools.build_rom_lists_zip(body)
                self._send_bytes(
                    200,
                    zbytes,
                    "application/zip",
                    extra_headers={"Content-Disposition": f'attachment; filename="{zname}"'},
                )
                return

            self._send_json(404, {"error": f"Unknown POST route: {path}"})
        except fs.HardlinkUnavailableError as exc:
            self._send_json(
                422,
                {
                    "error": str(exc),
                    "code": "HARDLINK_UNAVAILABLE",
                    "diagnostic": exc.diagnostic,
                },
            )
        except (fs.TargetBusyError, jobs.JobBusyError) as exc:
            self._send_json(409, {"error": str(exc)})
        except (ValueError, FileNotFoundError, PermissionError) as exc:
            self._send_json(400, {"error": str(exc)})
        except Exception as exc:
            traceback.print_exc()
            self._send_json(500, {"error": str(exc)})

    def do_DELETE(self):
        """Route DELETE requests for presets, mappings, and log clearing."""
        if not self._check_auth():
            return
        parsed = urllib.parse.urlparse(self.path)
        path = parsed.path
        qs = urllib.parse.parse_qs(parsed.query)
        try:
            if path.startswith("/api/presets/"):
                pid = urllib.parse.unquote(path.split("/", 3)[3])
                req_kind = (qs.get("kind", [""])[0] or "").strip().lower() or None
                busy_lbl = jobs.is_preset_busy(pid)
                if busy_lbl:
                    self._send_json(409, {"error": f"Preset '{pid}' is currently locked by running job: {busy_lbl}."})
                    return
                presets.delete_preset(pid, kind=req_kind)
                if req_kind == "deploy" or pid.startswith((presets.PREFIX_DEPLOY_ROM, presets.PREFIX_DEPLOY_BIOS)):
                    deploy_sftp.delete_deploy_password(pid)
                self._send_json(200, {"deleted": pid, "kind": req_kind})
                return
            if path.startswith("/api/mappings/"):
                mname = urllib.parse.unquote(path.split("/", 3)[3])
                mappings.delete_mapping_tsv(mname)
                self._send_json(200, {"deleted": mname})
                return
            if path == "/api/maintenance/logs":
                logging_store.clear_logs()
                self._send_json(200, {"cleared": True})
                return
            self._send_json(404, {"error": f"Unknown DELETE route: {path}"})
        except (ValueError, FileNotFoundError, PermissionError) as exc:
            self._send_json(400, {"error": str(exc)})
        except Exception as exc:
            traceback.print_exc()
            self._send_json(500, {"error": str(exc)})


def main() -> None:
    """Validate config, ensure default mappings are seeded, and start the HTTP server."""
    config.validate_startup_config()
    mappings.ensure_mappings_seeded()
    server = ThreadingHTTPServer((HOST, PORT), Handler)
    logging_store.append_log("web", "INFO", f"RetroBridge v{config.APP_VERSION} HTTP server listening on http://{HOST}:{PORT}")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()


if __name__ == "__main__":
    main()
