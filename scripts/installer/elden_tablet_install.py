#!/usr/bin/env python3
# SPDX-License-Identifier: BSD-2-Clause-Patent
"""TB322FC (`elden`) on-device installation transaction planner & safety wrapper (Plan B).

Runs inside the `elden-installer.img` Linux RAM environment on the tablet to bridge upstream's
`tools/installer/setup_server.py` + `tools/build-support/tablet.py` with TB322FC's strict
hardware safety contracts:
  1. Preflight safety checks: battery >= 50% (or external charger online), LUN0 `/dev/sda`
     `sda1..sda15` byte-exact verification against `boards/elden/board.toml`, LUN4 `boot_a`
     96 MiB verification, and local read-only 10-file firmware extraction via `elden_fw_extract.py`.
  2. Protected LUN0 GPT carving via `scripts/elden_gpt_carve.py` (never touches `LBA 6..5,972,391`;
     supports both 512 GB `447.74 GiB` and 256 GB `209.40 GiB` SKUs).
  3. Resumable state + stock backup (`gpt_main0.bin`, `gpt_backup0.bin`, `boot_a_ref.img`, `state.json`)
     stored on `macos_esp:/EFI/elden-installer/`.
  4. Compliant prebuilt verification against embedded `/opt/erhai/prebuilt.sha256` (`PREBUILT-SHA256SUMS`),
     staging the tablet's own extracted 10 firmware files (incl. `EldenAudio/aw882xx_acf.bin` and
     `Sm8750Video-elden/vpu35_4v.mbn`) before invoking on-tablet APFS/KC/`BOOT.BIN` assembly.
  5. Atomic final `boot_a` AVB signing via `scripts/elden-sign-boot.py --match-reference-rollback`
     (inheriting live/backed-up `boot_a` `props` & `rollback_index` so locked-BL green boot stays intact)
     followed by `O_DIRECT`/`fsync` write + full SHA-256 readback verification.
"""
from __future__ import annotations

import argparse
from dataclasses import dataclass
import email.utils
import hashlib
import http.client
import importlib.util
import json
import os
from pathlib import Path
import shutil
import socket
import ssl
import struct
import subprocess
import sys
import time
import tomllib
import urllib.error
import urllib.request

REPO_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_BOARD = REPO_ROOT / "boards/elden/board.toml"
DEFAULT_CONFIG = REPO_ROOT / "config/elden_config.toml"
DEFAULT_PREBUILT_SUMS = Path("/opt/erhai/prebuilt.sha256")
ESP_STATE_REL = Path("EFI/elden-installer/state.json")

BOOT_PARTITION_BYTES = 100_663_296  # 96 MiB
SECTOR_BYTES = 4096
PRIMARY_GPT_BYTES = 24_576  # LBA 0..5 ONLY (LBA 6 starts protected sda1 proinfo)
BACKUP_GPT_BYTES = 20_480   # 5 sectors (16 KiB entries + 4 KiB backup header)
MIN_BATTERY_PCT = 50
MIN_VALID_CLOCK_EPOCH = 1_767_225_600.0  # 2026-01-01 00:00:00 UTC
_NTP_EPOCH_DELTA = 2_208_988_800
CLOCK_SNTP_SERVERS: tuple[str, ...] = (
    "ntp.aliyun.com",
    "ntp.tencent.com",
    "time.apple.com",
    "pool.ntp.org",
)
CLOCK_HTTP_ENDPOINTS: tuple[str, ...] = (
    "http://connect.rom.miui.com/generate_204",
    "http://connectivitycheck.platform.hicloud.com/generate_204",
    "http://www.baidu.com/",
    "http://captive.apple.com/hotspot-detect.html",
)
_CLOCK_SYNCED = False
GITHUB_MIRROR_PREFIXES: tuple[str, ...] = (
    "https://gh-proxy.org/",
    "https://wget.la/",
    "https://hk.gh-proxy.org/",
)
_PREFERRED_GITHUB_MIRROR: str | None = None


class _NoRedirectHandler(urllib.request.HTTPRedirectHandler):
    """Return 3xx HTTP responses directly so plain-HTTP clock probes never redirect to HTTPS."""

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def is_cert_time_error(exc: BaseException | None) -> bool:
    """Return True when an exception chain indicates TLS certificate not-yet-valid or expired."""
    seen: set[int] = set()
    cur: BaseException | None = exc
    while cur is not None and id(cur) not in seen:
        seen.add(id(cur))
        if isinstance(cur, ssl.SSLCertVerificationError):
            if getattr(cur, "verify_code", None) in (9, 10):
                return True
        msg = str(cur).lower()
        if "certificate is not yet valid" in msg or "certificate has expired" in msg:
            return True
        nxt = getattr(cur, "reason", None)
        if isinstance(nxt, BaseException) and id(nxt) not in seen:
            cur = nxt
            continue
        cur = cur.__cause__ or cur.__context__
    return False


def _query_sntp_epoch(host: str, timeout_s: float = 2.5, min_valid_epoch: float = MIN_VALID_CLOCK_EPOCH) -> float | None:
    """Query a single UDP/123 SNTP server (RFC 4330) using Python stdlib only."""
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sock:
            sock.settimeout(timeout_s)
            sock.sendto(b"\x1b" + b"\x00" * 47, (host, 123))
            data, _ = sock.recvfrom(1024)
        if len(data) < 48:
            return None
        secs, frac = struct.unpack("!II", data[40:48])
        if secs < _NTP_EPOCH_DELTA:
            return None
        epoch = float(secs - _NTP_EPOCH_DELTA) + (frac / 4_294_967_296.0)
        return epoch if epoch >= min_valid_epoch else None
    except OSError:
        return None


def _query_http_date_epoch(url: str, timeout_s: float = 6.0, min_valid_epoch: float = MIN_VALID_CLOCK_EPOCH) -> float | None:
    """Read real UTC epoch from a plain-HTTP Date header (+ Age if cached) without following redirects."""
    opener = urllib.request.build_opener(_NoRedirectHandler())
    req = urllib.request.Request(
        url,
        method="HEAD",
        headers={
            "User-Agent": "elden-installer/1.0",
            "Cache-Control": "no-cache",
            "Pragma": "no-cache",
        },
    )
    headers = None
    try:
        with opener.open(req, timeout=timeout_s) as resp:
            headers = resp.headers
    except urllib.error.HTTPError as err:
        headers = err.headers
    except (OSError, http.client.HTTPException, ValueError):
        return None
    if not headers:
        return None
    date_hdr = headers.get("Date")
    if not date_hdr:
        return None
    try:
        dt = email.utils.parsedate_to_datetime(date_hdr)
        age_raw = headers.get("Age", "0")
        age_s = 0
        if age_raw:
            try:
                age_s = max(0, int(str(age_raw).split(",", 1)[0].strip()))
            except ValueError:
                age_s = 0
        epoch = dt.timestamp() + age_s
        return epoch if epoch >= min_valid_epoch else None
    except (TypeError, ValueError, OverflowError):
        return None


def _apply_system_clock(epoch_s: float) -> bool:
    """Set CLOCK_REALTIME via clock_settime syscall, falling back to BusyBox `date -u -s`."""
    try:
        time.clock_settime(time.CLOCK_REALTIME, float(epoch_s))
        return True
    except (AttributeError, OSError):
        pass
    try:
        res = subprocess.run(
            ["date", "-u", "-s", f"@{int(epoch_s)}"],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            check=False,
        )
        return res.returncode == 0
    except OSError:
        return False


def sync_system_clock(
    *,
    force: bool = False,
    min_valid_epoch: float = MIN_VALID_CLOCK_EPOCH,
    sntp_servers: tuple[str, ...] = CLOCK_SNTP_SERVERS,
    http_endpoints: tuple[str, ...] = CLOCK_HTTP_ENDPOINTS,
    set_clock_fn=None,
) -> dict:
    """Synchronize Linux RAM installer CLOCK_REALTIME via multi-source SNTP + plain-HTTP Date headers.

    Qualcomm SM8750 PMIC RTC without Android's time_daemon offset boots far behind real time, causing
    OpenSSL to reject HTTPS certificates with `certificate is not yet valid`. When an HTTP proxy is
    active, plain-HTTP Date endpoints are probed first (carrying through the proxy); otherwise UDP
    SNTP is probed first (immune to CDN cache staleness) with multi-endpoint HTTP Date fallback.
    """
    global _CLOCK_SYNCED
    now_before = time.time()
    if not force and _CLOCK_SYNCED and now_before >= min_valid_epoch:
        return {
            "ok": True,
            "skipped": True,
            "source": "cached",
            "before": now_before,
            "after": now_before,
            "delta_s": 0.0,
            "applied": False,
        }

    has_http_proxy = bool(os.environ.get("http_proxy") or os.environ.get("HTTP_PROXY"))
    probe_groups: list[tuple[str, tuple[str, ...]]] = (
        [("http", http_endpoints), ("sntp", sntp_servers)]
        if has_http_proxy
        else [("sntp", sntp_servers), ("http", http_endpoints)]
    )

    apply_fn = set_clock_fn or _apply_system_clock
    for kind, targets in probe_groups:
        for target in targets:
            epoch = (
                _query_sntp_epoch(target, min_valid_epoch=min_valid_epoch)
                if kind == "sntp"
                else _query_http_date_epoch(target, min_valid_epoch=min_valid_epoch)
            )
            if epoch is None:
                continue
            before = time.time()
            delta = epoch - before
            applied = False
            if abs(delta) > 30.0 or before < min_valid_epoch:
                applied = bool(apply_fn(epoch))
            _CLOCK_SYNCED = True
            src = f"{kind}:{target}"
            print(
                f"[elden-clock] synced via {src} (delta={delta:+.1f}s, applied={applied}, "
                f"utc={time.strftime('%Y-%m-%d %H:%M:%S', time.gmtime(epoch))})",
                file=sys.stderr,
                flush=True,
            )
            return {
                "ok": True,
                "skipped": False,
                "source": src,
                "before": before,
                "after": epoch,
                "delta_s": delta,
                "applied": applied,
            }

    now_fail = time.time()
    print(
        f"[elden-clock] WARNING: all SNTP/HTTP clock probes failed "
        f"(current utc={time.strftime('%Y-%m-%d %H:%M:%S', time.gmtime(now_fail))})",
        file=sys.stderr,
        flush=True,
    )
    return {
        "ok": False,
        "skipped": False,
        "source": "",
        "before": now_fail,
        "after": now_fail,
        "delta_s": 0.0,
        "applied": False,
    }


def candidate_download_urls(url: str) -> list[str]:
    """Return ordered URLs for GitHub assets with automatic China-friendly mirror failover.

    Non-GitHub URLs (e.g. Apple CDN or already-proxied URLs) are returned as-is.
    Once a mirror succeeds, `_PREFERRED_GITHUB_MIRROR` is cached so subsequent files hit it immediately.
    """
    if not url.startswith(("https://github.com/", "https://raw.githubusercontent.com/")):
        return [url]
    candidates: list[str] = []
    if _PREFERRED_GITHUB_MIRROR is not None:
        candidates.append((_PREFERRED_GITHUB_MIRROR + url) if _PREFERRED_GITHUB_MIRROR else url)
    # If an explicit HTTP(S) proxy is configured, try direct via proxy first
    has_proxy = bool(os.environ.get("https_proxy") or os.environ.get("HTTPS_PROXY") or os.environ.get("http_proxy") or os.environ.get("HTTP_PROXY"))
    if has_proxy and url not in candidates:
        candidates.append(url)
    # Try direct first with a short connect timeout (or mirrors right after if direct times out)
    if url not in candidates:
        candidates.append(url)
    for prefix in GITHUB_MIRROR_PREFIXES:
        mirrored = prefix + url
        if mirrored not in candidates:
            candidates.append(mirrored)
    return candidates


def _remember_github_mirror(original_url: str, succeeded_url: str) -> None:
    global _PREFERRED_GITHUB_MIRROR
    if not original_url.startswith(("https://github.com/", "https://raw.githubusercontent.com/")):
        return
    if succeeded_url == original_url:
        _PREFERRED_GITHUB_MIRROR = ""
    elif succeeded_url.endswith(original_url):
        _PREFERRED_GITHUB_MIRROR = succeeded_url[: -len(original_url)]


def _load_module(name: str, path: Path):
    spec = importlib.util.spec_from_file_location(name, path)
    if not spec or not spec.loader:
        raise RuntimeError(f"Cannot load module {path}")
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod
    spec.loader.exec_module(mod)
    return mod


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


@dataclass(frozen=True)
class PowerStatus:
    battery_pct: int | None
    charger_online: bool

    @property
    def safe_to_flash(self) -> bool:
        if self.charger_online:
            return True
        return self.battery_pct is not None and self.battery_pct >= MIN_BATTERY_PCT


def read_linux_power_status(sysfs_root: Path = Path("/sys/class/power_supply")) -> PowerStatus:
    """Read battery percentage and external charger status from Linux sysfs."""
    batt_pct: int | None = None
    charger = False
    if not sysfs_root.is_dir():
        return PowerStatus(None, False)
    for supply in sorted(sysfs_root.iterdir()):
        type_f = supply / "type"
        if not type_f.is_file():
            continue
        try:
            stype = type_f.read_text(errors="ignore").strip().lower()
        except (OSError, TypeError):
            continue
        if stype == "battery":
            cap_f = supply / "capacity"
            if cap_f.is_file():
                try:
                    batt_pct = int(cap_f.read_text().strip())
                except (OSError, ValueError, TypeError):
                    pass
        elif stype in ("usb", "usb_pd", "usb_c", "mains", "wireless"):
            on_f = supply / "online"
            if on_f.is_file():
                try:
                    if on_f.read_text().strip() == "1":
                        charger = True
                except (OSError, TypeError):
                    pass
    return PowerStatus(batt_pct, charger)


def parse_prebuilt_sums(sums_path: Path) -> dict[str, str]:
    """Parse PREBUILT-SHA256SUMS into {filename: sha256}."""
    result: dict[str, str] = {}
    for line in sums_path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        parts = line.split()
        if len(parts) != 2 or len(parts[0]) != 64:
            raise ValueError(f"Malformed PREBUILT-SHA256SUMS line: {line!r}")
        result[parts[1]] = parts[0].lower()
    for req in (
        "elden-prebuilt-boot.tar.zst",
        "elden-prebuilt-kernel.tar.zst",
        "elden-prebuilt-userland.tar.zst",
        "prebuilt-manifest.json",
    ):
        if req not in result:
            raise ValueError(f"PREBUILT-SHA256SUMS missing required entry '{req}'")
    return result


def plan_lun0_carve_from_device(
    lun0_dev: Path,
    *,
    board_toml: Path = DEFAULT_BOARD,
    android_userdata_gib: float = 0.0,
) -> dict:
    """Read primary GPT (LBA 0..5) from LUN0 strictly read-only and compute safe sda17..sda19 carve."""
    carve_mod = _load_module("elden_gpt_carve", REPO_ROOT / "scripts/elden_gpt_carve.py")
    with lun0_dev.open("rb") as f:
        gpt_primary = f.read(PRIMARY_GPT_BYTES)
    if len(gpt_primary) != PRIMARY_GPT_BYTES:
        raise ValueError(f"Short LUN0 GPT read ({len(gpt_primary)} B != {PRIMARY_GPT_BYTES} B)")
    inspected = carve_mod.inspect_lun0_gpt(gpt_primary, board_toml=board_toml)
    part_names = {p["name"] for p in inspected.get("partitions", [])}
    already_carved = {"macos_esp", "macos_nvram", "macos"}.issubset(part_names)
    userdata_gib = max(1, int(round(android_userdata_gib))) if android_userdata_gib > 0 else 1
    carved = carve_mod.carve_lun0_gpt(
        gpt_primary,
        board_toml=board_toml,
        userdata_gib=userdata_gib,
    )
    layout = carved["layout"]
    return {
        "disk_sectors": inspected["total_sectors"],
        "disk_gib": inspected["approx_decimal_gb"],
        "already_carved": already_carved,
        "primary_gpt_bytes": carved["primary_blob"],
        "backup_gpt_bytes": carved["backup_blob"],
        "backup_start_lba": int(layout["backup_gpt_start_lba"]),
        "original_primary_gpt_bytes": gpt_primary,
        "layout": layout,
    }


def download_file_verified(
    source_url_or_path: str | Path,
    dest_path: Path,
    expected_sha256: str,
    progress_cb=None,
    timeout_s: float = 60.0,
) -> Path:
    """Stream-download (HTTP/HTTPS with proxy support) or copy a file and verify exact SHA-256."""
    expected = expected_sha256.lower()
    dest_path.parent.mkdir(parents=True, exist_ok=True)
    if dest_path.is_file() and sha256_file(dest_path) == expected:
        if progress_cb:
            progress_cb(dest_path.stat().st_size, dest_path.stat().st_size)
        return dest_path

    part = dest_path.with_name(dest_path.name + ".part")
    part.unlink(missing_ok=True)
    src_str = str(source_url_or_path)
    h = hashlib.sha256()
    done = 0
    total = 0

    try:
        if src_str.startswith(("http://", "https://")):
            if src_str.startswith("https://") and time.time() < MIN_VALID_CLOCK_EPOCH:
                sync_system_clock()
            urls = candidate_download_urls(src_str)
            last_err: Exception | None = None
            clock_retried = False
            for idx, cand_url in enumerate(urls):
                while True:
                    h = hashlib.sha256()
                    done = 0
                    total = 0
                    part.unlink(missing_ok=True)
                    # Use a fast 10s probe timeout on the initial direct GitHub attempt when mirrors are available
                    eff_timeout = min(timeout_s, 10.0) if (idx == 0 and len(urls) > 1 and cand_url == src_str and _PREFERRED_GITHUB_MIRROR is None) else timeout_s
                    try:
                        req = urllib.request.Request(cand_url, headers={"User-Agent": "elden-installer/1.0"})
                        with urllib.request.urlopen(req, timeout=eff_timeout) as resp, part.open("wb") as out:
                            cl = resp.headers.get("Content-Length")
                            total = int(cl) if cl and cl.isdigit() else 0
                            while True:
                                chunk = resp.read(1 << 20)
                                if not chunk:
                                    break
                                out.write(chunk)
                                h.update(chunk)
                                done += len(chunk)
                                if progress_cb:
                                    progress_cb(done, total)
                        got = h.hexdigest()
                        if got != expected:
                            raise ValueError(f"SHA-256 mismatch for {dest_path.name}: got {got}, expected {expected}")
                        _remember_github_mirror(src_str, cand_url)
                        os.replace(part, dest_path)
                        return dest_path
                    except Exception as exc:
                        last_err = exc
                        part.unlink(missing_ok=True)
                        if is_cert_time_error(exc) and not clock_retried:
                            clock_retried = True
                            if sync_system_clock(force=True).get("ok"):
                                continue
                        break
                if idx + 1 < len(urls):
                    continue
            assert last_err is not None
            if is_cert_time_error(last_err):
                utc_now = time.strftime("%Y-%m-%d %H:%M:%S UTC", time.gmtime())
                raise RuntimeError(
                    f"系统时钟落后导致 HTTPS 证书校验失败（当前平板时间 {utc_now}，自动网络校时失败，请检查 Wi-Fi/代理）: {last_err}"
                ) from last_err
            raise last_err
        else:
            src_p = Path(src_str)
            if not src_p.is_file():
                raise FileNotFoundError(f"Missing local artifact: {src_p}")
            total = src_p.stat().st_size
            with src_p.open("rb") as inp, part.open("wb") as out:
                while True:
                    chunk = inp.read(1 << 20)
                    if not chunk:
                        break
                    out.write(chunk)
                    h.update(chunk)
                    done += len(chunk)
                    if progress_cb:
                        progress_cb(done, total)
            got = h.hexdigest()
            if got != expected:
                raise ValueError(f"SHA-256 mismatch for {dest_path.name}: got {got}, expected {expected}")
            os.replace(part, dest_path)
            return dest_path
    except Exception:
        part.unlink(missing_ok=True)
        raise


def download_and_verify_prebuilt(
    source_base: str | Path,
    sums_path: Path,
    dest_dir: Path,
    cfg: dict,
    progress_cb=None,
    *,
    allow_remote_sums: bool = True,
) -> dict[str, Path]:
    """Download all 4 Plan A prebuilt artifacts, verify SHA-256s, and pass compliance audit.

    When `source_base` is an HTTP(S) Release URL and `allow_remote_sums=True`, fetches the Release's
    current `PREBUILT-SHA256SUMS` (falling back to embedded `sums_path` if unavailable) so hotfix
    Release refreshes (such as Issue #8/#9 boot/kernel updates) never brick existing installer images,
    while still enforcing `prebuilt-manifest.json` internal digest consistency and full zero-Apple /
    zero-vendor-FW compliance audit via `verify_prebuilt_dist()`.
    """
    dest_dir.mkdir(parents=True, exist_ok=True)
    src_str = str(source_base).rstrip("/")
    is_http = src_str.startswith(("http://", "https://"))

    active_sums_path = sums_path
    if is_http and src_str.startswith("https://") and time.time() < MIN_VALID_CLOCK_EPOCH:
        sync_system_clock()
    if allow_remote_sums:
        remote_sums_dst = dest_dir / "PREBUILT-SHA256SUMS.remote"
        try:
            if is_http:
                sums_raw_url = f"{src_str}/PREBUILT-SHA256SUMS"
                sums_clock_retried = False
                for cand_url in candidate_download_urls(sums_raw_url):
                    while True:
                        try:
                            req = urllib.request.Request(cand_url, headers={"User-Agent": "elden-installer/1.0"})
                            with urllib.request.urlopen(req, timeout=10.0) as resp:
                                raw_sums = resp.read()
                            if 0 < len(raw_sums) < 65536:
                                remote_sums_dst.write_bytes(raw_sums)
                                parse_prebuilt_sums(remote_sums_dst)
                                _remember_github_mirror(sums_raw_url, cand_url)
                                active_sums_path = remote_sums_dst
                                break
                        except Exception as exc:
                            remote_sums_dst.unlink(missing_ok=True)
                            if is_cert_time_error(exc) and not sums_clock_retried:
                                sums_clock_retried = True
                                if sync_system_clock(force=True).get("ok"):
                                    continue
                        break
                    if active_sums_path == remote_sums_dst:
                        break
            else:
                local_sums = Path(src_str) / "PREBUILT-SHA256SUMS"
                if local_sums.is_file():
                    parse_prebuilt_sums(local_sums)
                    active_sums_path = local_sums
        except Exception:
            remote_sums_dst.unlink(missing_ok=True)

    sums = parse_prebuilt_sums(active_sums_path)
    order = (
        "prebuilt-manifest.json",
        "elden-prebuilt-boot.tar.zst",
        "elden-prebuilt-kernel.tar.zst",
        "elden-prebuilt-userland.tar.zst",
    )
    out_files: dict[str, Path] = {}

    for idx, name in enumerate(order):
        src = f"{src_str}/{name}" if is_http else str(Path(src_str) / name)

        def _file_prog(done_b: int, total_b: int, i: int = idx, fname: str = name) -> None:
            if progress_cb:
                progress_cb(fname, i, len(order), done_b, total_b)

        out_files[name] = download_file_verified(src, dest_dir / name, sums[name], progress_cb=_file_prog)

    # Cross-check prebuilt-manifest.json archive digests against PREBUILT-SHA256SUMS
    manifest = json.loads((dest_dir / "prebuilt-manifest.json").read_text(encoding="utf-8"))
    for key, info in manifest.get("archives", {}).items():
        fn = info.get("filename")
        want_sha = (info.get("sha256") or "").lower()
        if fn in sums and want_sha and want_sha != sums[fn]:
            raise ValueError(
                f"Digest conflict between prebuilt-manifest.json ({want_sha[:12]}) and PREBUILT-SHA256SUMS ({sums[fn][:12]}) for {fn}"
            )

    # Write verified PREBUILT-SHA256SUMS beside downloaded artifacts and run fail-closed compliance audit
    final_sums = dest_dir / "PREBUILT-SHA256SUMS"
    if active_sums_path.resolve() != final_sums.resolve():
        shutil.copyfile(active_sums_path, final_sums)
    (dest_dir / "PREBUILT-SHA256SUMS.remote").unlink(missing_ok=True)
    pack_mod = _load_module("elden_pack_prebuilt", REPO_ROOT / "scripts/builder/elden-pack-prebuilt.py")
    violations = pack_mod.verify_prebuilt_dist(dest_dir, cfg)
    if violations:
        raise ValueError("Prebuilt archive compliance audit FAILED: " + "; ".join(violations[:5]))
    return out_files


def ensure_reference_boot_a(boot_a_dev: Path, backup_dir: Path, *, allow_non_aosp: bool = False) -> Path | None:
    """Persist a verified 96 MiB AVB reference copy of boot_{slot} so rollback_index & props survive resumes.

    On Route 2 (unlocked BL, `allow_non_aosp=True`), OEM-key stock boot partitions (e.g. ZUXOS .259/.358)
    do not block installation: returns None if the stock boot is not AOSP-testkey valid so the engine can
    write a padded 96 MiB GKI v4 boot image directly.
    """
    backup_dir.mkdir(parents=True, exist_ok=True)
    ref_path = backup_dir / "boot_a_ref.img"
    sign_mod = _load_module("elden_sign_boot", REPO_ROOT / "scripts/elden-sign-boot.py")
    if ref_path.is_file() and ref_path.stat().st_size == BOOT_PARTITION_BYTES:
        info = sign_mod.inspect_avb_boot(ref_path, expected_rollback_index=None)
        if info.get("passed"):
            return ref_path
    tmp = ref_path.with_suffix(".img.tmp")
    copied = 0
    with boot_a_dev.open("rb") as src, tmp.open("wb") as dst:
        while copied < BOOT_PARTITION_BYTES:
            chunk = src.read(min(1 << 20, BOOT_PARTITION_BYTES - copied))
            if not chunk:
                break
            dst.write(chunk)
            copied += len(chunk)
    if copied != BOOT_PARTITION_BYTES:
        tmp.unlink(missing_ok=True)
        raise IOError(f"Short read backing up boot partition ({copied} B != {BOOT_PARTITION_BYTES} B)")
    info = sign_mod.inspect_avb_boot(tmp, expected_rollback_index=None)
    if not info.get("passed"):
        if allow_non_aosp:
            # Keep raw backup of OEM boot_a for restore, but signal unlocked-BL raw GKI v4 path
            os.replace(tmp, backup_dir / "boot_oem_orig.img")
            return None
        tmp.unlink(missing_ok=True)
        raise ValueError(f"Current boot partition failed AVB inspection: {info.get('issues')}")
    os.replace(tmp, ref_path)
    return ref_path


def pad_raw_boot_to_partition(raw_boot_img: Path, out_img: Path) -> Path:
    """Pad a verified GKI v4 raw boot image to exact 96 MiB (for Route 2 unlocked BL without AOSP ref)."""
    sign_mod = _load_module("elden_sign_boot", REPO_ROOT / "scripts/elden-sign-boot.py")
    payload = raw_boot_img.read_bytes()
    payload, _ = sign_mod.repack_v2_to_gki_v4(payload)
    shim_issues = sign_mod.check_elden_boot_shim_payload(payload)
    if shim_issues:
        raise ValueError(shim_issues[0]["message"])
    if len(payload) > BOOT_PARTITION_BYTES:
        raise ValueError(f"Raw boot payload {len(payload)} B exceeds {BOOT_PARTITION_BYTES} B")
    out_img.write_bytes(payload + b"\x00" * (BOOT_PARTITION_BYTES - len(payload)))
    return out_img


def mark_boot_slot_a_successful(esp_dev: Path, upstream_root: Path) -> bool:
    """Invoke upstream boot_slot.py to set slot A successful (0x7F) so ABL never falls back after 7 boots."""
    tool = upstream_root / "tools/installer/boot_slot.py"
    if not tool.is_file():
        return False
    res = subprocess.run([sys.executable, str(tool), str(esp_dev)], capture_output=True, text=True)
    if res.returncode:
        raise RuntimeError(res.stderr.strip() or f"boot_slot.py exited with status {res.returncode}")
    # boot_slot.py also exits zero after a recoverable failure. Its request()
    # interface uses the WARNING prefix to distinguish this from a verified mark.
    report = res.stdout.strip()
    if not report or report.startswith("WARNING"):
        print(report or "boot_slot.py returned no status", file=sys.stderr)
        return False
    return True


def apply_carved_gpt(lun0_dev: Path, plan: dict, *, dry_run: bool = False) -> None:
    """Write ONLY LBA 0..5 (24,576 B) primary GPT and 5-sector backup GPT to LUN0 with readback check."""
    pri = plan["primary_gpt_bytes"]
    bak = plan["backup_gpt_bytes"]
    bak_lba = int(plan["backup_start_lba"])
    if len(pri) != PRIMARY_GPT_BYTES:
        raise ValueError(f"REFUSING primary GPT write of {len(pri)} B (must be exact {PRIMARY_GPT_BYTES} B = LBA 0..5)")
    if len(bak) != BACKUP_GPT_BYTES:
        raise ValueError(f"REFUSING backup GPT write of {len(bak)} B (must be exact {BACKUP_GPT_BYTES} B)")
    if bak_lba < 6_000_000:
        raise ValueError(f"REFUSING suspicious backup GPT LBA {bak_lba} (< 6,000,000)")
    if dry_run:
        return

    if lun0_dev.is_block_device():
        subprocess.run(["blockdev", "--setrw", str(lun0_dev)], check=False)
    fd = os.open(str(lun0_dev), os.O_RDWR)
    try:
        assert os.pwrite(fd, pri, 0) == PRIMARY_GPT_BYTES
        assert os.pwrite(fd, bak, bak_lba * SECTOR_BYTES) == BACKUP_GPT_BYTES
        os.fsync(fd)
        rb_pri = os.pread(fd, PRIMARY_GPT_BYTES, 0)
        rb_bak = os.pread(fd, BACKUP_GPT_BYTES, bak_lba * SECTOR_BYTES)
        if rb_pri != pri or rb_bak != bak:
            raise IOError("CRITICAL: LUN0 GPT readback mismatch after write!")
    finally:
        os.close(fd)
    if lun0_dev.is_block_device():
        subprocess.run(["blockdev", "--rereadpt", str(lun0_dev)], check=False)


def sign_and_verify_final_boot_a(
    raw_boot_img: Path,
    reference_boot_a: Path,
    out_signed_img: Path,
    *,
    key_path: Path,
) -> dict:
    """AVB-sign final macOS `boot-elden-esp-raw.img` inheriting live/backed-up `boot_a` props & rollback_index."""
    sign_mod = _load_module("elden_sign_boot", REPO_ROOT / "scripts/elden-sign-boot.py")
    ref_info = sign_mod.inspect_avb_boot(reference_boot_a, expected_rollback_index=None)
    if not ref_info.get("passed"):
        raise ValueError(f"Reference boot_a failed inspection: {ref_info.get('issues')}")
    sign_mod.sign_boot(
        raw_path=raw_boot_img,
        out_path=out_signed_img,
        key_path=key_path,
        ref_path=reference_boot_a,
        match_reference_rollback=True,
    )
    ver = sign_mod.inspect_avb_boot(out_signed_img, expected_rollback_index=int(ref_info["rollback_index"]))
    if not ver.get("passed") or out_signed_img.stat().st_size != BOOT_PARTITION_BYTES:
        raise ValueError(f"Final signed boot_a failed verification: {ver}")
    return ver


def flash_boot_a_with_readback(boot_a_dev: Path, signed_img: Path, *, dry_run: bool = False) -> str:
    """Write exact 96 MiB signed boot_a image and verify SHA-256 readback byte-for-byte."""
    size = signed_img.stat().st_size
    if size != BOOT_PARTITION_BYTES:
        raise ValueError(f"REFUSING boot_a write: {signed_img} is {size} B (expected {BOOT_PARTITION_BYTES} B)")
    want_sha = sha256_file(signed_img)
    if dry_run:
        return want_sha

    if boot_a_dev.is_block_device():
        subprocess.run(["blockdev", "--setrw", str(boot_a_dev)], check=False)
    fd = os.open(str(boot_a_dev), os.O_RDWR)
    try:
        off = 0
        with signed_img.open("rb") as src:
            while True:
                chunk = src.read(1 << 20)
                if not chunk:
                    break
                written = os.pwrite(fd, chunk, off)
                if written != len(chunk):
                    raise IOError(f"Short boot_a write at offset {off}: {written} != {len(chunk)}")
                off += written
        if off != BOOT_PARTITION_BYTES:
            raise IOError(f"Total boot_a bytes written {off} != {BOOT_PARTITION_BYTES}")
        os.fsync(fd)
        # Full SHA-256 readback verification
        h = hashlib.sha256()
        rb_off = 0
        while rb_off < BOOT_PARTITION_BYTES:
            buf = os.pread(fd, min(1 << 20, BOOT_PARTITION_BYTES - rb_off), rb_off)
            if not buf:
                raise IOError(f"Unexpected EOF during boot_a readback at {rb_off}")
            h.update(buf)
            rb_off += len(buf)
        got_sha = h.hexdigest()
        if got_sha != want_sha:
            raise IOError(f"CRITICAL: boot_a readback SHA-256 mismatch ({got_sha} != {want_sha})!")
        return got_sha
    finally:
        os.close(fd)


def save_resumable_state(esp_root: Path, state: dict) -> Path:
    """Atomically save resumable installer state to macos_esp:/EFI/elden-installer/state.json."""
    target = esp_root / ESP_STATE_REL
    target.parent.mkdir(parents=True, exist_ok=True)
    tmp = target.with_suffix(".json.tmp")
    tmp.write_text(json.dumps(state, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    os.replace(tmp, target)
    return target


def load_resumable_state(esp_root: Path) -> dict:
    target = esp_root / ESP_STATE_REL
    if not target.is_file():
        return {"completed": [], "board": "elden"}
    return json.loads(target.read_text(encoding="utf-8"))


def run_preflight(
    *,
    lun0_dev: Path,
    boot_a_dev: Path,
    sysfs_power: Path = Path("/sys/class/power_supply"),
    prebuilt_sums: Path = DEFAULT_PREBUILT_SUMS,
    board_toml: Path = DEFAULT_BOARD,
    android_userdata_gib: float = 0.0,
) -> dict:
    """Run strictly read-only on-device preflight checks before any partition or flash write."""
    pwr = read_linux_power_status(sysfs_power)
    carve = plan_lun0_carve_from_device(
        lun0_dev,
        board_toml=board_toml,
        android_userdata_gib=android_userdata_gib,
    )
    boot_size = boot_a_dev.stat().st_size
    if boot_size == 0 and boot_a_dev.is_block_device():
        boot_size = int(subprocess.check_output(["blockdev", "--getsize64", str(boot_a_dev)], text=True).strip())
    if boot_size != BOOT_PARTITION_BYTES:
        raise ValueError(f"Unexpected boot_a size {boot_size} B (expected {BOOT_PARTITION_BYTES} B)")
    sums = parse_prebuilt_sums(prebuilt_sums) if prebuilt_sums.is_file() else {}
    return {
        "board": "elden",
        "battery_pct": pwr.battery_pct,
        "charger_online": pwr.charger_online,
        "power_safe": pwr.safe_to_flash,
        "disk_gib": carve["disk_gib"],
        "already_carved": carve["already_carved"],
        "layout": carve["layout"],
        "boot_a_bytes": boot_size,
        "prebuilt_entries": len(sums),
    }


def main() -> int:
    ap = argparse.ArgumentParser(description="TB322FC Plan B on-device installer transaction helper")
    sub = ap.add_subparsers(dest="cmd", required=True)

    p_pre = sub.add_parser("preflight", help="Run read-only preflight checks (power, LUN0 GPT, boot_a, prebuilt sums)")
    p_pre.add_argument("--lun0", type=Path, default=Path("/dev/sda"))
    p_pre.add_argument("--boot-a", type=Path, default=Path("/dev/disk/by-partlabel/boot_a"))
    p_pre.add_argument("--prebuilt-sums", type=Path, default=DEFAULT_PREBUILT_SUMS)
    p_pre.add_argument("--android-userdata-gib", type=float, default=0.0)

    p_carve = sub.add_parser("carve-gpt", help="Carve sda17..sda19 on LUN0 while byte-locking sda1..sda15")
    p_carve.add_argument("--lun0", type=Path, default=Path("/dev/sda"))
    p_carve.add_argument("--android-userdata-gib", type=float, default=0.0)
    p_carve.add_argument("--apply", action="store_true", help="Actually write LBA 0..5 + backup GPT (default dry-run)")

    p_boot = sub.add_parser("flash-boot-a", help="AVB-sign final macOS boot-elden-esp-raw.img and flash boot_a with readback")
    p_boot.add_argument("--raw-boot", type=Path, required=True)
    p_boot.add_argument("--reference-boot", type=Path, required=True)
    p_boot.add_argument("--boot-a", type=Path, default=Path("/dev/disk/by-partlabel/boot_a"))
    p_boot.add_argument("--work-dir", type=Path, default=Path("/run/elden-boot-sign"))
    p_boot.add_argument("--key", type=Path, default=None)
    p_boot.add_argument("--apply", action="store_true", help="Actually write boot_a (default dry-run)")

    args = ap.parse_args()
    if args.cmd == "preflight":
        rep = run_preflight(
            lun0_dev=args.lun0,
            boot_a_dev=args.boot_a,
            prebuilt_sums=args.prebuilt_sums,
            android_userdata_gib=args.android_userdata_gib,
        )
        print(json.dumps(rep, indent=2))
        return 0 if rep["power_safe"] else 2
    if args.cmd == "carve-gpt":
        plan = plan_lun0_carve_from_device(args.lun0, android_userdata_gib=args.android_userdata_gib)
        apply_carved_gpt(args.lun0, plan, dry_run=not args.apply)
        print(json.dumps({"applied": args.apply, "layout": plan["layout"]}, indent=2))
        return 0
    if args.cmd == "flash-boot-a":
        args.work_dir.mkdir(parents=True, exist_ok=True)
        signed = args.work_dir / "boot-elden-esp-signed.img"
        ver = sign_and_verify_final_boot_a(args.raw_boot, args.reference_boot, signed, key_path=args.key)
        sha = flash_boot_a_with_readback(args.boot_a, signed, dry_run=not args.apply)
        print(json.dumps({"applied": args.apply, "sha256": sha, "rollback_index": ver["rollback_index"]}, indent=2))
        return 0
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
