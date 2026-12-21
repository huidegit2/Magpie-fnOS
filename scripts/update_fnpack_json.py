#!/usr/bin/env python3
"""Update root fnpack.json strictly following the EWEDLCM/FnDepot V2 specification."""
import argparse
import hashlib
import json
import pathlib
import re
from datetime import datetime, timezone

ROOT = pathlib.Path(__file__).resolve().parent.parent
APP_ID = "com.magpie.app"
REPO_URL = "https://github.com/huidegit2/Magpie-fnOS"
ALLOWED_CATEGORIES = {
    "AI赋能", "系统工具", "影音娱乐", "编程开发", "网络工具",
    "办公效率", "下载工具", "文件管理", "其他应用",
}


def sha256_and_size(path: pathlib.Path) -> tuple[str, int]:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest().lower(), path.stat().st_size


def base_document() -> dict:
    return {
        "schema_version": "2",
        "source_info": {
            "name": "Magpie 飞牛应用源",
            "author": "huidegit2",
            "homepage": REPO_URL,
            "description": "Magpie AI Agent 模型管理与网关 · 飞牛 fnOS 原生应用（FnDepot V2 外部应用源，自动同步上游官方版本）",
        },
        "apps": {
            APP_ID: {
                "display_name": "Magpie",
                "desc": (
                    "Magpie 是一款统一的 AI Agent 模型管理与多账号网关，支持将 Claude、ChatGPT、Copilot、GLM、Kimi 等订阅与中转池统一接入 Hermes Agent、Claude Code、Codex 等各类智能体。\n\n"
                    "【飞牛 fnOS 原生版特性】\n"
                    "- 内置上游官方纯净无头内核（Ed25519 + SHA-256 双重验签），完整支持应用内官方在线更新；\n"
                    "- 自动排除 fnOS 的 /usr/sbin/zed 系统守护进程误报，并自动探测飞牛版 Hermes Agent；\n"
                    "- Web 控制台默认端口 3430（登录密钥以 0600 私有权限保存，不暴露于桌面链接）；AI 网关默认端口 3425，默认开启局域网访问，远程调用需使用网关密钥。\n\n"
                    "【Hermes 等沙箱应用接入说明】\n"
                    "因飞牛各原生应用以独立非 root 包用户隔离运行，若在 Magpie 中一键接管 Hermes 路由提示 permission denied：\n"
                    "1. 推荐直接采用零权限方式：在 Hermes 工作台中将 Provider 地址指向 http://127.0.0.1:3425/v1 并填入 Magpie 网关密钥；\n"
                    "2. 如需由 Magpie 直接改写 Hermes 的 config.yaml，请按项目 README 指引在 NAS SSH 中配置双向 POSIX 默认 ACL 授权。"
                ),
                "platform": ["arm", "x86"],
                "categories": ["AI赋能"],
                "icon_url": "./ICON_256.PNG",
                "readme_url": "./README.md",
                "bug_report_url": f"{REPO_URL}/issues",
                "maintainer": "yetone",
                "maintainer_url": "https://github.com/yetone/magpie",
                "distributor": "huidegit2",
                "distributor_url": REPO_URL,
                "run_as": "package",
                "install_type": "",
                "is_docker": False,
                "service_port": "3430",
                "releases": {},
            }
        },
    }


def validate_v2(doc: dict) -> None:
    assert doc.get("schema_version") == "2", "schema_version must be '2'"
    si = doc.get("source_info", {})
    assert si.get("name") and si.get("author"), "source_info.name and author required"
    assert "id" not in si, "source_info.id must not be set in V2"
    apps = doc.get("apps", {})
    assert APP_ID in apps, f"{APP_ID} missing from apps"
    app = apps[APP_ID]
    assert set(app.get("platform", [])) <= {"all", "x86", "arm"}, "invalid platform values"
    assert set(app.get("categories", [])) <= ALLOWED_CATEGORIES, "invalid FnDepot categories"
    assert app.get("run_as") == "package", "run_as must be package"
    assert app.get("is_docker") is False, "is_docker must be boolean false"
    for ver, rel in app.get("releases", {}).items():
        assert re.fullmatch(r"\d+\.\d+\.\d+", ver), f"invalid release key: {ver}"
        assert rel.get("updated_at"), f"missing updated_at for {ver}"
        for arch, pkg in rel.get("packages", {}).items():
            assert arch in {"all", "x86", "arm"}, f"invalid arch: {arch}"
            assert pkg.get("download_url", "").startswith("https://"), f"invalid url for {ver}/{arch}"
            assert re.fullmatch(r"[0-9a-f]{64}", pkg.get("sha256", "")), f"invalid sha256 for {ver}/{arch}"
            assert isinstance(pkg.get("size"), int) and pkg["size"] > 0, f"invalid size for {ver}/{arch}"


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--fnpack", type=pathlib.Path, default=ROOT / "fnpack.json")
    ap.add_argument("--validate-only", action="store_true")
    ap.add_argument("--version", default="")
    ap.add_argument("--arm-fpk", type=pathlib.Path, default=None)
    ap.add_argument("--x86-fpk", type=pathlib.Path, default=None)
    ap.add_argument("--changelog-file", type=pathlib.Path, default=None)
    ap.add_argument("--changelog", default="")
    ap.add_argument("--os-min-version", default="1.2.1200")
    args = ap.parse_args()

    if args.validate_only:
        raw = args.fnpack.read_bytes()
        assert not raw.startswith(b"\xef\xbb\xbf"), "fnpack.json must not have UTF-8 BOM"
        validate_v2(json.loads(raw.decode("utf-8")))
        print("fnpack.json V2 validation passed!")
        return

    if args.fnpack.exists():
        doc = json.loads(args.fnpack.read_text(encoding="utf-8"))
        # Preserve existing releases while refreshing static metadata.
        existing_releases = doc.get("apps", {}).get(APP_ID, {}).get("releases", {})
        doc = base_document()
        doc["apps"][APP_ID]["releases"] = existing_releases
    else:
        doc = base_document()

    if args.version:
        ver = args.version.lstrip("v")
        changelog = args.changelog.strip()
        if args.changelog_file and args.changelog_file.exists():
            changelog = args.changelog_file.read_text(encoding="utf-8").strip()
        if not changelog:
            changelog = f"同步上游 Magpie v{ver}（ARM64 与 x86_64 双架构安装包）。"

        packages = {}
        if args.arm_fpk:
            arm_sha, arm_size = sha256_and_size(args.arm_fpk)
            packages["arm"] = {
                "download_url": f"{REPO_URL}/releases/download/v{ver}/{args.arm_fpk.name}",
                "sha256": arm_sha,
                "size": arm_size,
            }
        if args.x86_fpk:
            x86_sha, x86_size = sha256_and_size(args.x86_fpk)
            packages["x86"] = {
                "download_url": f"{REPO_URL}/releases/download/v{ver}/{args.x86_fpk.name}",
                "sha256": x86_sha,
                "size": x86_size,
            }
        if not packages:
            raise SystemExit("At least one of --arm-fpk or --x86-fpk is required when --version is given")

        doc["apps"][APP_ID]["releases"][ver] = {
            "changelog": changelog,
            "updated_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
            "os_min_version": args.os_min_version,
            "packages": packages,
        }

    validate_v2(doc)
    args.fnpack.write_text(json.dumps(doc, ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n")
    print(f"Updated and validated {args.fnpack}")


if __name__ == "__main__":
    main()
