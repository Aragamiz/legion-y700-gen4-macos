# SPDX-License-Identifier: BSD-2-Clause-Patent
"""Synchronize the installer clock before HTTPS downloads."""
from __future__ import annotations

import email.utils
import http.client
import os
import socket
import ssl
import struct
import subprocess
import sys
import time
import urllib.error
import urllib.request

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

    _CLOCK_SYNCED = False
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
                if not applied:
                    print("[elden-clock] failed to set CLOCK_REALTIME", file=sys.stderr, flush=True)
                    return {
                        "ok": False, "skipped": False, "source": f"{kind}:{target}",
                        "before": before, "after": time.time(), "delta_s": delta, "applied": False,
                    }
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
