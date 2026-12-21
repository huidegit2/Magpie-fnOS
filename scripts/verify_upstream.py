#!/usr/bin/env python3
"""Verify upstream Magpie release SHA256SUMS Ed25519 signature and binary hashes."""
import argparse
import base64
import hashlib
import pathlib
import subprocess
import sys
import tempfile

# Official release signing public key embedded in github.com/yetone/magpie
# (internal/update/signed.go: signingKey).
UPSTREAM_ED25519_PUB_B64 = "3XuYQEohIRDF+zxGQry1iXGZ1cfKYFX3vsST6GSSbYQ="
# ASN.1 SubjectPublicKeyInfo prefix for raw 32-byte Ed25519 public key.
ED25519_SPKI_PREFIX = bytes.fromhex("302a300506032b6570032100")


def verify_ed25519(pub_raw: bytes, sig_raw: bytes, msg: bytes) -> None:
    try:
        from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey
        Ed25519PublicKey.from_public_bytes(pub_raw).verify(sig_raw, msg)
        return
    except ImportError:
        pass

    # Pure-CLI OpenSSL fallback (OpenSSL 1.1.1+ / 3.x on Linux).
    der = ED25519_SPKI_PREFIX + pub_raw
    pem = (
        "-----BEGIN PUBLIC KEY-----\n"
        + base64.b64encode(der).decode("ascii")
        + "\n-----END PUBLIC KEY-----\n"
    ).encode("ascii")
    with tempfile.TemporaryDirectory() as td:
        td_path = pathlib.Path(td)
        pub_file = td_path / "pub.pem"
        sig_file = td_path / "msg.sig"
        msg_file = td_path / "msg.bin"
        pub_file.write_bytes(pem)
        sig_file.write_bytes(sig_raw)
        msg_file.write_bytes(msg)
        proc = subprocess.run(
            [
                "openssl", "pkeyutl", "-verify", "-rawin",
                "-pubin", "-inkey", str(pub_file),
                "-sigfile", str(sig_file),
                "-in", str(msg_file),
            ],
            capture_output=True,
            text=True,
        )
        if proc.returncode != 0:
            raise SystemExit(f"Ed25519 signature verification failed: {proc.stderr.strip()}")


def parse_sums(sums_text: str) -> dict[str, str]:
    out: dict[str, str] = {}
    for line in sums_text.splitlines():
        parts = line.split()
        if len(parts) != 2:
            continue
        digest, name = parts[0].lower(), parts[1].lstrip("*")
        if len(digest) == 64:
            out[name] = digest
    return out


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--version", required=True, help="Release version without leading v (e.g. 0.1.7036)")
    ap.add_argument("--sums", required=True, type=pathlib.Path)
    ap.add_argument("--sig", required=True, type=pathlib.Path)
    ap.add_argument("--asset-name", default="", help="Asset filename in SHA256SUMS")
    ap.add_argument("--asset-path", type=pathlib.Path, default=None, help="Downloaded local file path")
    ap.add_argument("--sums-only", action="store_true", help="Only verify Ed25519 signature over SHA256SUMS")
    args = ap.parse_args()

    version = args.version.lstrip("v")
    sums_text = args.sums.read_text(encoding="utf-8")
    sig_b64 = args.sig.read_text(encoding="utf-8").strip()

    pub_raw = base64.b64decode(UPSTREAM_ED25519_PUB_B64)
    sig_raw = base64.b64decode(sig_b64)
    msg = f"magpie release {version}\n{sums_text}".encode("utf-8")
    verify_ed25519(pub_raw, sig_raw, msg)

    sums = parse_sums(sums_text)
    if args.sums_only:
        print(f"Verified Ed25519 signature over SHA256SUMS for v{version} ({len(sums)} assets)")
        return
    if not args.asset_name or args.asset_path is None:
        raise SystemExit("--asset-name and --asset-path are required unless --sums-only is set")
    expected = sums.get(args.asset_name)
    if not expected:
        raise SystemExit(f"Asset {args.asset_name!r} not found in signed SHA256SUMS")

    h = hashlib.sha256()
    with args.asset_path.open("rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            h.update(chunk)
    actual = h.hexdigest().lower()
    if actual != expected:
        raise SystemExit(f"SHA256 mismatch for {args.asset_name}: expected {expected}, got {actual}")

    print(f"Verified Ed25519 signature + SHA256 ({actual[:12]}...) for {args.asset_name} v{version}")


if __name__ == "__main__":
    main()
