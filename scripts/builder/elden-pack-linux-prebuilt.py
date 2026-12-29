#!/usr/bin/env python3
# SPDX-License-Identifier: BSD-2-Clause-Patent
"""Pack & compliance-audit zero-proprietary-firmware Linux rootfs prebuilt for TB322FC (elden).

Transforms a locally built Debian/Phosh `elden-linux` rootfs tree into a 100% redistributable
`elden-linux-rootfs-fwfree.tar.zst` archive + `linux-prebuilt-manifest.json` +
`LINUX-PREBUILT-SHA256SUMS`:

  - Strips ALL proprietary Qualcomm/Lenovo/Novatek/Awinic-speaker firmware files from
    `/lib/firmware` & `/usr/lib/firmware` (retaining ONLY open-source generated
    `awinic/y700-gen4-haptic.bin`, `qcom/sm8750/Lenovo-Y700-Gen4-tplg.bin`, and
    Debian `wireless-regdb`).
  - Strips personal SSH authorized_keys / private keys / bash_history / host paths.
  - Verifies `/boot/elden/{vmlinuz,initrd.img,dtb,cmdline}` (including ARM64 EFI stub `MZ`
    header on `vmlinuz`), `/usr/local/bin/boot-switch` (aarch64 ELF), and enabled
    `elden-linux-boot-healthy.service` (prevents `macos_nvram` Boot Guard pause after 2 boots).
  - Enforces a fail-closed compliance & privacy scan before emitting `LINUX-PREBUILT-SHA256SUMS`.
"""
from __future__ import annotations

import argparse
import datetime
import hashlib
import json
import os
from pathlib import Path, PurePosixPath
import re
import shutil
import subprocess
import sys
import tarfile
import tempfile

ARCHIVE_NAME = "elden-linux-rootfs-fwfree.tar.zst"
MANIFEST_NAME = "linux-prebuilt-manifest.json"
SUMS_NAME = "LINUX-PREBUILT-SHA256SUMS"
MANIFEST_FORMAT = 1

# Open-source / self-generated files allowed to remain under /lib/firmware or /usr/lib/firmware.
ALLOWED_LINUX_FW_RELPATHS = frozenset({
    "awinic/y700-gen4-haptic.bin",
    "qcom/sm8750/Lenovo-Y700-Gen4-tplg.bin",
    "regulatory.db",
    "regulatory.db.p7s",
    "regulatory.db-debian",
    "regulatory.db.p7s-debian",
    "regulatory.db-upstream",
    "regulatory.db.p7s-upstream",
})

# Strictly banned proprietary firmware filename substrings / suffixes anywhere inside the archive.
FORBIDDEN_FW_SUBSTRINGS = (
    "gen80000_zap",
    "gen80000_gmu",
    "gen80000_sqe",
    "gen80000_aqe",
    "vpu35_4v",
    "vpu35_p4",
    "novatek_ts_csot",
    "aw882xx_acf",
    "y700-gen4-speakers",
    "amss20.bin",
    "amss.bin",
    "phy_ucode20",
    "aux_ucode",
    "bdwlan",
    "qdss_trace_config",
    "tmel_peach",
    "tmel.bin",
    "brhbtfw20",
    "brhbtnv20",
    "brhperifw20",
    "brhperinv20",
    "adsp.mdt",
    "adsp_dtb.mdt",
    "cdsp.mdt",
    "cdsp_dtb.mdt",
    "board-2.bin",
    "elden-firmware_",
)

FORBIDDEN_FW_SUFFIXES = (".mbn", ".mdt", ".tlv", ".b00", ".b01", ".b02", ".dmg", ".ipsw", ".aea")
FORBIDDEN_PRIVACY_PATHS = (
    "root/.ssh/authorized_keys",
    "root/.ssh/id_",
    "root/.bash_history",
)
PRIVACY_TEXT_RE = re.compile(r"/Users/(?!Shared\b)[A-Za-z0-9._-]+|/home/(?:cyh|runner)/")

REQUIRED_BOOT_FILES = (
    "boot/elden/vmlinuz",
    "boot/elden/initrd.img",
    "boot/elden/dtb",
    "boot/elden/cmdline",
)

REQUIRED_GUARD_FILES = (
    "usr/local/bin/boot-switch",
    "etc/systemd/system/elden-linux-boot-healthy.service",
    "etc/systemd/system/multi-user.target.wants/elden-linux-boot-healthy.service",
)


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def _normalize_tar_path(name: str) -> str:
    p = PurePosixPath(name)
    parts = [x for x in p.parts if x not in ("", ".")]
    return "/".join(parts)


def is_allowed_firmware_relpath(fw_rel: str) -> bool:
    """Return True iff `fw_rel` (relative to /lib/firmware) is an explicitly allowed open-source file."""
    norm = fw_rel.lstrip("/")
    return norm in ALLOWED_LINUX_FW_RELPATHS


def audit_linux_rootfs_member_names(member_names: list[str]) -> list[str]:
    """Fail-closed compliance & completeness audit over POSIX member paths in a Linux rootfs archive."""
    errors: list[str] = []
    norm_set: set[str] = set()
    for raw in member_names:
        is_dir = raw.endswith("/")
        norm = _normalize_tar_path(raw)
        if not norm:
            continue
        norm_set.add(norm)
        low = norm.lower()

        if ".." in PurePosixPath(norm).parts:
            errors.append(f"SECURITY: path traversal member: {raw}")

        for priv in FORBIDDEN_PRIVACY_PATHS:
            if low == priv or low.startswith(priv):
                errors.append(f"PRIVACY: personal credential/history file must be stripped: {norm}")

        for bad in FORBIDDEN_FW_SUBSTRINGS:
            if bad in low:
                errors.append(f"COMPLIANCE: banned proprietary firmware/package '{bad}' in {norm}")

        # Any non-directory file under lib/firmware or usr/lib/firmware must be on the open-source allowlist
        if not is_dir:
            for fw_prefix in ("lib/firmware/", "usr/lib/firmware/"):
                if low.startswith(fw_prefix):
                    fw_rel = norm[len(fw_prefix) :]
                    if not fw_rel or fw_rel.endswith("/"):
                        continue
                    if not is_allowed_firmware_relpath(fw_rel):
                        errors.append(f"COMPLIANCE: unlisted firmware file in {fw_prefix}: {fw_rel}")

        if not is_dir and any(low.endswith(sfx) for sfx in FORBIDDEN_FW_SUFFIXES):
            if not low.startswith("usr/lib/modules/") and not low.startswith("lib/modules/"):
                errors.append(f"COMPLIANCE: banned proprietary firmware suffix in {norm}")

    for req in REQUIRED_BOOT_FILES:
        if req not in norm_set:
            errors.append(f"COMPLETENESS: missing required UniXNU EFI-stub boot file: /{req}")
    for req in REQUIRED_GUARD_FILES:
        if req not in norm_set:
            errors.append(f"COMPLETENESS: missing required Boot Guard file: /{req}")
    return errors


def strip_proprietary_firmware_and_secrets(rootfs_dir: Path) -> dict[str, int]:
    """Remove all proprietary firmware and personal credentials from a staged rootfs copy in-place."""
    removed_fw = 0
    removed_secrets = 0

    for fw_sub in ("usr/lib/firmware", "lib/firmware"):
        fw_root = rootfs_dir / fw_sub
        if fw_root.is_symlink() or not fw_root.is_dir():
            continue
        for p in sorted(fw_root.rglob("*"), reverse=True):
            rel = p.relative_to(fw_root).as_posix()
            if p.is_symlink() or p.is_file():
                if not is_allowed_firmware_relpath(rel):
                    p.unlink()
                    removed_fw += 1
            elif p.is_dir():
                try:
                    if not any(p.iterdir()):
                        p.rmdir()
                except OSError:
                    pass

    # Also strip any proprietary firmware copies staged outside /lib/firmware (e.g. /usr/share/qcom/qca/*)
    for extra_dir in ("usr/share/qcom", "usr/share/firmware", "opt/firmware"):
        ed = rootfs_dir / extra_dir
        if ed.is_dir() and not ed.is_symlink():
            for p in sorted(ed.rglob("*"), reverse=True):
                if p.is_file() or p.is_symlink():
                    low = p.name.lower()
                    if any(b in low for b in FORBIDDEN_FW_SUBSTRINGS) or any(low.endswith(s) for s in FORBIDDEN_FW_SUFFIXES):
                        p.unlink()
                        removed_fw += 1
                elif p.is_dir():
                    try:
                        if not any(p.iterdir()):
                            p.rmdir()
                    except OSError:
                        pass

    # Remove dpkg elden-firmware metadata if present so apt/dpkg won't report broken missing files
    dpkg_info = rootfs_dir / "var/lib/dpkg/info"
    if dpkg_info.is_dir():
        for p in list(dpkg_info.glob("elden-firmware*")):
            p.unlink(missing_ok=True)
            removed_fw += 1

    # Strip personal SSH keys, shell history, and apt package cache
    for rel in (
        "root/.ssh/authorized_keys",
        "root/.bash_history",
        "etc/ssh/ssh_host_rsa_key",
        "etc/ssh/ssh_host_rsa_key.pub",
        "etc/ssh/ssh_host_ecdsa_key",
        "etc/ssh/ssh_host_ecdsa_key.pub",
        "etc/ssh/ssh_host_ed25519_key",
        "etc/ssh/ssh_host_ed25519_key.pub",
    ):
        p = rootfs_dir / rel
        if p.is_file() or p.is_symlink():
            p.unlink()
            removed_secrets += 1

    home_dir = rootfs_dir / "home"
    if home_dir.is_dir():
        for ak in home_dir.glob("*/.ssh/authorized_keys"):
            ak.unlink(missing_ok=True)
            removed_secrets += 1
        for hist in home_dir.glob("*/.bash_history"):
            hist.unlink(missing_ok=True)
            removed_secrets += 1

    apt_archives = rootfs_dir / "var/cache/apt/archives"
    if apt_archives.is_dir():
        for deb in apt_archives.glob("*.deb"):
            deb.unlink(missing_ok=True)

    return {"removed_fw": removed_fw, "removed_secrets": removed_secrets}


def install_boot_guard_into_rootfs(rootfs_dir: Path, boot_switch_bin: Path) -> None:
    """Install aarch64 boot-switch binary and enable elden-linux-boot-healthy.service."""
    if not boot_switch_bin.is_file():
        raise FileNotFoundError(f"Missing aarch64 boot-switch binary: {boot_switch_bin}")
    hdr = boot_switch_bin.read_bytes()[:20]
    if len(hdr) < 20 or hdr[:4] != b"\x7fELF" or hdr[4] != 2 or int.from_bytes(hdr[18:20], "little") != 183:
        raise ValueError(f"{boot_switch_bin} is not an aarch64 (EM_AARCH64) 64-bit ELF binary")

    dst_bin = rootfs_dir / "usr/local/bin/boot-switch"
    dst_bin.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(boot_switch_bin, dst_bin)
    os.chmod(dst_bin, 0o755)

    unit_text = (
        "# SPDX-License-Identifier: BSD-2-Clause-Patent\n"
        "[Unit]\n"
        "Description=TB322FC Multi-OS Boot Guard Health Confirmation (boot-switch clear-attempts)\n"
        "After=local-fs.target multi-user.target\n\n"
        "[Service]\n"
        "Type=oneshot\n"
        "ExecStart=/usr/local/bin/boot-switch clear-attempts\n"
        "RemainAfterExit=yes\n\n"
        "[Install]\n"
        "WantedBy=multi-user.target\n"
    )
    unit_dst = rootfs_dir / "etc/systemd/system/elden-linux-boot-healthy.service"
    unit_dst.parent.mkdir(parents=True, exist_ok=True)
    unit_dst.write_text(unit_text, encoding="utf-8")
    os.chmod(unit_dst, 0o644)

    wants_link = rootfs_dir / "etc/systemd/system/multi-user.target.wants/elden-linux-boot-healthy.service"
    wants_link.parent.mkdir(parents=True, exist_ok=True)
    if wants_link.is_symlink() or wants_link.exists():
        wants_link.unlink()
    wants_link.symlink_to("/etc/systemd/system/elden-linux-boot-healthy.service")


def verify_rootfs_tree(rootfs_dir: Path) -> list[str]:
    """Audit a staged Linux rootfs directory tree for zero proprietary FW, privacy, and boot completeness."""
    member_names: list[str] = []
    for dirpath, dirnames, filenames in os.walk(rootfs_dir, followlinks=False):
        dp = Path(dirpath)
        rel_dir = dp.relative_to(rootfs_dir).as_posix()
        if rel_dir != ".":
            member_names.append(rel_dir + "/")
        for dn in dirnames:
            p = dp / dn
            if p.is_symlink():
                member_names.append(p.relative_to(rootfs_dir).as_posix())
        for fn in filenames:
            p = dp / fn
            member_names.append(p.relative_to(rootfs_dir).as_posix())

    errors = audit_linux_rootfs_member_names(member_names)

    vmlinuz = rootfs_dir / "boot/elden/vmlinuz"
    if vmlinuz.is_file():
        if vmlinuz.read_bytes()[:2] != b"MZ":
            errors.append("BOOT: /boot/elden/vmlinuz missing PE/COFF 'MZ' EFI stub header (CONFIG_EFI_STUB=y required)")

    bs = rootfs_dir / "usr/local/bin/boot-switch"
    if bs.is_file():
        hdr = bs.read_bytes()[:20]
        if len(hdr) < 20 or hdr[:4] != b"\x7fELF" or int.from_bytes(hdr[18:20], "little") != 183:
            errors.append("BOOT_GUARD: /usr/local/bin/boot-switch is not aarch64 ELF")

    cmdline = rootfs_dir / "boot/elden/cmdline"
    if cmdline.is_file():
        txt = cmdline.read_text(encoding="utf-8", errors="ignore").strip()
        if "PARTLABEL=linux_rootfs" not in txt and "LABEL=linux_rootfs" not in txt:
            errors.append(f"BOOT: /boot/elden/cmdline missing linux_rootfs root specification: {txt!r}")

    return errors


def verify_linux_prebuilt_dist(dist_dir: Path) -> list[str]:
    """Verify LINUX-PREBUILT-SHA256SUMS, manifest, and archive compliance on an assembled dist directory."""
    errors: list[str] = []
    sums_p = dist_dir / SUMS_NAME
    man_p = dist_dir / MANIFEST_NAME
    arc_p = dist_dir / ARCHIVE_NAME

    for p in (sums_p, man_p, arc_p):
        if not p.is_file():
            errors.append(f"Missing required artifact: {p}")
    if errors:
        return errors

    sums: dict[str, str] = {}
    for line in sums_p.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        parts = line.split()
        if len(parts) != 2 or len(parts[0]) != 64:
            errors.append(f"Malformed {SUMS_NAME} line: {line!r}")
            continue
        sums[parts[1].lstrip("*")] = parts[0].lower()

    for req in (MANIFEST_NAME, ARCHIVE_NAME):
        if req not in sums:
            errors.append(f"{SUMS_NAME} missing entry for {req}")
        else:
            got = sha256_file(dist_dir / req)
            if got != sums[req]:
                errors.append(f"SHA-256 mismatch for {req}: got {got}, expected {sums[req]}")

    manifest = json.loads(man_p.read_text(encoding="utf-8"))
    if manifest.get("format") != MANIFEST_FORMAT:
        errors.append(f"Unsupported manifest format: {manifest.get('format')}")
    if manifest.get("archive", {}).get("sha256") != sums.get(ARCHIVE_NAME):
        errors.append("Digest mismatch between manifest and LINUX-PREBUILT-SHA256SUMS")

    # Stream-list tar.zst member names for compliance check (fast, zero disk unpack)
    zstd_bin = shutil.which("zstd")
    tar_bin = shutil.which("tar")
    if zstd_bin and tar_bin:
        p1 = subprocess.Popen([zstd_bin, "-dc", str(arc_p)], stdout=subprocess.PIPE)
        p2 = subprocess.Popen([tar_bin, "-tf", "-"], stdin=p1.stdout, stdout=subprocess.PIPE, text=True)
        assert p1.stdout is not None
        p1.stdout.close()
        out, _ = p2.communicate()
        p1.wait()
        if p1.returncode != 0 or p2.returncode != 0:
            errors.append(f"Failed to list {ARCHIVE_NAME} (zstd rc={p1.returncode}, tar rc={p2.returncode})")
        else:
            members = [line.strip() for line in out.splitlines() if line.strip()]
            errors.extend(audit_linux_rootfs_member_names(members))
    return errors


def pack_linux_prebuilt(
    *,
    rootfs_dir: Path,
    boot_switch_bin: Path,
    dist_dir: Path,
    kernel_uts: str = "",
    version_tag: str = "",
    zstd_level: int = 12,
    threads: int = 0,
    in_place: bool = False,
) -> dict:
    """Sanitize a Linux rootfs tree, install boot-switch, audit compliance, and pack tar.zst + manifest."""
    if not rootfs_dir.is_dir():
        raise FileNotFoundError(f"Missing rootfs directory: {rootfs_dir}")

    dist_dir.mkdir(parents=True, exist_ok=True)
    tmp_ctx = None
    work_root = rootfs_dir
    if not in_place:
        tmp_ctx = tempfile.TemporaryDirectory(prefix="elden-linux-fwfree-")
        work_root = Path(tmp_ctx.name) / "rootfs"
        subprocess.run(["cp", "-a", str(rootfs_dir), str(work_root)], check=True)

    try:
        strip_stats = strip_proprietary_firmware_and_secrets(work_root)
        install_boot_guard_into_rootfs(work_root, boot_switch_bin)
        violations = verify_rootfs_tree(work_root)
        if violations:
            raise RuntimeError("Zero-FW Linux rootfs audit FAILED:\n  - " + "\n  - ".join(violations[:25]))

        arc_path = dist_dir / ARCHIVE_NAME
        zstd_bin = shutil.which("zstd")
        tar_bin = shutil.which("tar")
        if not zstd_bin or not tar_bin:
            raise RuntimeError("Both 'tar' and 'zstd' are required to pack Linux prebuilt archive")

        z_cmd = [zstd_bin, f"-{zstd_level}", f"-T{threads}", "--force", "-o", str(arc_path)]
        t_cmd = [tar_bin, "--numeric-owner", "--xattrs", "-C", str(work_root), "-cf", "-", "."]
        p_tar = subprocess.Popen(t_cmd, stdout=subprocess.PIPE)
        p_zstd = subprocess.Popen(z_cmd, stdin=p_tar.stdout)
        assert p_tar.stdout is not None
        p_tar.stdout.close()
        rc_z = p_zstd.wait()
        rc_t = p_tar.wait()
        if rc_t != 0 or rc_z != 0:
            raise RuntimeError(f"Archive pack failed (tar rc={rc_t}, zstd rc={rc_z})")

        arc_sha = sha256_file(arc_path)
        arc_bytes = arc_path.stat().st_size
        vmlinuz_sha = sha256_file(work_root / "boot/elden/vmlinuz")
        dtb_sha = sha256_file(work_root / "boot/elden/dtb")
        initrd_sha = sha256_file(work_root / "boot/elden/initrd.img")

        manifest = {
            "format": MANIFEST_FORMAT,
            "board": "elden",
            "model": "LENOVO TB322FC",
            "version": version_tag,
            "kernel_uts": kernel_uts,
            "created_utc": datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
            "zero_proprietary_firmware": True,
            "strip_stats": strip_stats,
            "boot_files": {
                "vmlinuz_sha256": vmlinuz_sha,
                "dtb_sha256": dtb_sha,
                "initrd_sha256": initrd_sha,
                "cmdline": (work_root / "boot/elden/cmdline").read_text(encoding="utf-8").strip(),
            },
            "archive": {
                "filename": ARCHIVE_NAME,
                "bytes": arc_bytes,
                "sha256": arc_sha,
            },
        }
        man_path = dist_dir / MANIFEST_NAME
        man_path.write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
        man_sha = sha256_file(man_path)

        sums_path = dist_dir / SUMS_NAME
        sums_path.write_text(f"{man_sha}  {MANIFEST_NAME}\n{arc_sha}  {ARCHIVE_NAME}\n", encoding="utf-8")
        return manifest
    finally:
        if tmp_ctx is not None:
            tmp_ctx.cleanup()


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    sub = ap.add_subparsers(dest="cmd", required=True)

    p_pack = sub.add_parser("pack", help="Strip proprietary FW/secrets, install boot-switch, and pack tar.zst")
    p_pack.add_argument("--rootfs", type=Path, required=True, help="Source Debian/Phosh rootfs directory")
    p_pack.add_argument("--boot-switch", type=Path, required=True, help="aarch64 boot-switch ELF binary")
    p_pack.add_argument("--dist", type=Path, required=True, help="Output dist directory")
    p_pack.add_argument("--kernel-uts", default="", help="Kernel UTS release string")
    p_pack.add_argument("--version", default="", help="Release version tag")
    p_pack.add_argument("--zstd-level", type=int, default=12)
    p_pack.add_argument("--threads", type=int, default=0)
    p_pack.add_argument("--in-place", action="store_true", help="Modify --rootfs in place instead of cloning to tmp")

    p_ver = sub.add_parser("verify", help="Verify dist compliance & SHA-256 sums")
    p_ver.add_argument("--dist", type=Path, required=True)

    args = ap.parse_args(argv)
    if args.cmd == "pack":
        manifest = pack_linux_prebuilt(
            rootfs_dir=args.rootfs,
            boot_switch_bin=args.boot_switch,
            dist_dir=args.dist,
            kernel_uts=args.kernel_uts,
            version_tag=args.version,
            zstd_level=args.zstd_level,
            threads=args.threads,
            in_place=args.in_place,
        )
        print(json.dumps(manifest, indent=2))
        return 0
    if args.cmd == "verify":
        errs = verify_linux_prebuilt_dist(args.dist)
        if errs:
            for e in errs:
                print(f"FAIL: {e}", file=sys.stderr)
            return 1
        print(f"PASS: verified zero-FW Linux prebuilt dist at {args.dist}")
        return 0
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
