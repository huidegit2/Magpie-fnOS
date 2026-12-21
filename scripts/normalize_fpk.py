#!/usr/bin/env python3
"""Repair TAR modes in an unsigned fnpack FPK and audit fnOS specification compliance."""
import argparse
import hashlib
import io
import json
import pathlib
import sys
import tarfile


def safe_name(name: str) -> bool:
    p = pathlib.PurePosixPath(name)
    return not p.is_absolute() and ".." not in p.parts


def tar_bytes(members, content, mode_for) -> bytes:
    out = io.BytesIO()
    with tarfile.open(fileobj=out, mode="w:gz", format=tarfile.GNU_FORMAT) as archive:
        for member in members:
            if not safe_name(member.name) or member.issym() or member.islnk():
                raise SystemExit("unsafe FPK path or link: " + member.name)
            body = content.get(member.name)
            if member.isdir():
                info = tarfile.TarInfo(member.name)
                info.type = tarfile.DIRTYPE
                info.mode = 0o755
                info.uid = info.gid = 0
                info.mtime = 0
                archive.addfile(info)
            elif member.isfile():
                info = tarfile.TarInfo(member.name)
                info.mode = mode_for(member.name)
                info.uid = info.gid = 0
                info.mtime = 0
                info.size = len(body)
                archive.addfile(info, io.BytesIO(body))
            else:
                raise SystemExit("unsupported FPK member: " + member.name)
    return out.getvalue()


def parse_manifest(text: str) -> dict[str, str]:
    fields: dict[str, str] = {}
    for line in text.splitlines():
        if "=" not in line:
            continue
        k, v = line.split("=", 1)
        fields[k.strip()] = v.strip()
    return fields


def audit_fpk(fpk_path: pathlib.Path, check_modes: bool = True):
    with tarfile.open(fpk_path, "r:gz") as outer:
        outer_members = outer.getmembers()
        outer_map = {m.name: m for m in outer_members}
        for m in outer_members:
            if not safe_name(m.name) or m.issym() or m.islnk():
                raise SystemExit("unsafe outer FPK path or link: " + m.name)
        outer_content = {m.name: outer.extractfile(m).read() for m in outer_members if m.isfile()}

    manifest_raw = outer_content.get("manifest", b"")
    if b"\r" in manifest_raw:
        raise SystemExit("manifest contains CRLF")
    manifest = manifest_raw.decode("utf-8")
    mfields = parse_manifest(manifest)

    if mfields.get("appname") != "com.magpie.app":
        raise SystemExit("wrong application ID: " + repr(mfields.get("appname")))
    ver = mfields.get("version", "")
    if not ver or any(ch.isspace() for ch in ver):
        raise SystemExit("missing or invalid package version")
    svc_port = mfields.get("service_port", "")
    if not svc_port.isdigit() or not (1024 <= int(svc_port) <= 65535):
        raise SystemExit("manifest service_port must be numeric 1024-65535, got: " + repr(svc_port))
    if mfields.get("checkport") != "false":
        raise SystemExit("manifest checkport must be false when port is wizard-configurable")
    if mfields.get("desktop_uidir") != "ui":
        raise SystemExit("manifest desktop_uidir must be ui")

    if any(name == "ui/config" or name.startswith("ui/") for name in outer_content):
        raise SystemExit("duplicate outer ui/ found in FPK; keep UI exclusively in app/ui/")

    required_outer = {
        "cmd/main", "cmd/common",
        "cmd/install_init", "cmd/install_callback",
        "cmd/upgrade_init", "cmd/upgrade_callback",
        "cmd/config_init", "cmd/config_callback",
        "cmd/uninstall_init", "cmd/uninstall_callback",
        "config/privilege", "config/resource",
        "wizard/install", "wizard/upgrade", "wizard/config", "wizard/uninstall",
        "manifest", "ICON.PNG", "ICON_256.PNG",
    }
    if not required_outer.issubset(outer_content):
        raise SystemExit("FPK lacks required outer files: " + ", ".join(sorted(required_outer - set(outer_content))))

    priv = json.loads(outer_content["config/privilege"].decode("utf-8"))
    if priv.get("defaults", {}).get("run-as") != "package":
        raise SystemExit("config/privilege must set defaults.run-as = package")

    res = json.loads(outer_content["config/resource"].decode("utf-8"))
    if "usr-local-linker" in res:
        raise SystemExit("config/resource must not link stale read-only app/bin/magpie via usr-local-linker")

    for wname in ("wizard/install", "wizard/upgrade", "wizard/config", "wizard/uninstall"):
        raw = outer_content[wname]
        if b"\r" in raw:
            raise SystemExit(wname + " contains CRLF")
        parsed = json.loads(raw.decode("utf-8"))
        if not isinstance(parsed, list):
            raise SystemExit(wname + " must be a JSON array")
        if wname in ("wizard/upgrade", "wizard/config"):
            for step in parsed:
                for item in step.get("items", []):
                    if item.get("field") in ("wizard_port", "wizard_web_key") and item.get("initValue", "") != "":
                        raise SystemExit(f"{wname} optional field {item['field']} must have empty initValue")

    for name, body in outer_content.items():
        if name.startswith("cmd/") and b"\r" in body:
            raise SystemExit(name + " contains CRLF")

    app_raw = outer_content.get("app.tgz")
    if app_raw is None:
        raise SystemExit("missing app.tgz")
    with tarfile.open(fileobj=io.BytesIO(app_raw), mode="r:gz") as app_archive:
        app_members = app_archive.getmembers()
        app_map = {m.name: m for m in app_members}
        for m in app_members:
            if not safe_name(m.name) or m.issym() or m.islnk():
                raise SystemExit("unsafe app.tgz path or link: " + m.name)
        app_content = {m.name: app_archive.extractfile(m).read() for m in app_members if m.isfile()}

    required_app = {"bin/magpie", "ui/config", "ui/images/icon_64.png", "ui/images/icon_256.png", "apply-config.sh"}
    if not required_app.issubset(app_content):
        raise SystemExit("FPK app.tgz lacks required files: " + ", ".join(sorted(required_app - set(app_content))))
    if b"\r" in app_content["apply-config.sh"]:
        raise SystemExit("apply-config.sh contains CRLF")

    ui_cfg = json.loads(app_content["ui/config"].decode("utf-8"))
    app_entry = ui_cfg.get(".url", {}).get("com.magpie.app.Application", {})
    if app_entry.get("url") != "/":
        raise SystemExit("app/ui/config url must be '/' (never embed Sign in key)")
    if "wizard_web_key" in app_content["ui/config"].decode("utf-8"):
        raise SystemExit("app/ui/config must not reference wizard_web_key")
    ui_port = str(app_entry.get("port", ""))
    if not ui_port.isdigit() or not (1024 <= int(ui_port) <= 65535):
        raise SystemExit("app/ui/config port must be numeric 1024-65535, got: " + repr(ui_port))

    binary = app_content["bin/magpie"]
    machine = int.from_bytes(binary[18:20], "little") if len(binary) >= 20 else -1
    platform = mfields.get("platform", "")
    expected_machine = {"arm": 183, "x86": 62}.get(platform)
    if binary[:4] != b"\x7fELF" or binary[4] != 2 or expected_machine is None or machine != expected_machine:
        raise SystemExit(f"Magpie ELF does not match declared platform {platform!r}")

    if check_modes:
        if hashlib.md5(app_raw).hexdigest() not in manifest:
            raise SystemExit("manifest app.tgz checksum mismatch")
        for name in ("cmd/main", "cmd/common", "cmd/install_callback", "cmd/upgrade_callback", "cmd/config_callback", "cmd/uninstall_callback"):
            if outer_map[name].mode & 0o111 == 0:
                raise SystemExit("lifecycle script is not executable: " + name)
        if app_map["bin/magpie"].mode & 0o111 == 0:
            raise SystemExit("Magpie binary is not executable")
        if app_map["apply-config.sh"].mode & 0o111 == 0:
            raise SystemExit("apply-config.sh is not executable")

    return outer_members, outer_content, app_members, app_content, manifest, platform


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--verify-only", action="store_true", help="Audit FPK without rewriting archive (preserves fnOS developer signature)")
    ap.add_argument("src", type=pathlib.Path)
    ap.add_argument("dst", nargs="?", type=pathlib.Path)
    args = ap.parse_args()

    if args.verify_only:
        _, _, _, _, _, platform = audit_fpk(args.src, check_modes=True)
        print(f"verified fnOS-compliant Linux/{platform} FPK (untouched):", args.src)
        return

    if args.dst is None:
        raise SystemExit("dst path is required unless --verify-only is specified")

    outer_members, outer_content, app_members, app_content, manifest, platform = audit_fpk(args.src, check_modes=False)
    app_fixed = tar_bytes(app_members, app_content, lambda n: 0o755 if n in {"bin/magpie", "apply-config.sh"} else 0o644)
    outer_content["app.tgz"] = app_fixed
    manifest = "\n".join(line for line in manifest.splitlines() if not line.lstrip().startswith("checksum")) + "\n"
    manifest += f"checksum              = {hashlib.md5(app_fixed).hexdigest()}\n"
    outer_content["manifest"] = manifest.encode("utf-8")
    outer_fixed = tar_bytes(outer_members, outer_content, lambda n: 0o755 if n.startswith("cmd/") else 0o644)
    args.dst.parent.mkdir(parents=True, exist_ok=True)
    args.dst.write_bytes(outer_fixed)

    audit_fpk(args.dst, check_modes=True)
    print(f"verified fnOS-compliant unsigned Linux/{platform} FPK:", args.dst)


if __name__ == "__main__":
    main()
