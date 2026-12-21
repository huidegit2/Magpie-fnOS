#!/usr/bin/env python3
"""Build formatted Chinese GitHub Release notes from CHANGELOG.md and FPK checksums."""
import argparse
import hashlib
import pathlib
import re

ROOT = pathlib.Path(__file__).resolve().parent.parent


def extract_changelog_section(changelog_path: pathlib.Path, version: str) -> str:
    if not changelog_path.exists():
        return ""
    text = changelog_path.read_text(encoding="utf-8")
    pattern = re.compile(rf"## v{re.escape(version)} \([^\n]*\)\n(.*?)(?=\n## v|\Z)", re.S)
    m = pattern.search(text)
    return m.group(1).strip() if m else ""


def file_info(path: pathlib.Path) -> tuple[str, float]:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest().lower(), path.stat().st_size / (1024 * 1024)


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--version", required=True)
    ap.add_argument("--arm-fpk", required=True, type=pathlib.Path)
    ap.add_argument("--x86-fpk", required=True, type=pathlib.Path)
    ap.add_argument("--signed", default="false")
    ap.add_argument("--changelog-out", type=pathlib.Path, default=None, help="Plain changelog text for fnpack.json")
    ap.add_argument("--out", required=True, type=pathlib.Path, help="GitHub Release markdown output")
    args = ap.parse_args()

    ver = args.version.lstrip("v")
    section = extract_changelog_section(ROOT / "CHANGELOG.md", ver)
    if not section:
        section = f"- 同步上游官方版本 [`yetone/magpie-releases@v{ver}`](https://github.com/yetone/magpie-releases/releases/tag/v{ver})。"

    arm_sha, arm_mb = file_info(args.arm_fpk)
    x86_sha, x86_mb = file_info(args.x86_fpk)
    is_signed = str(args.signed).lower() == "true"
    sign_badge = (
        "**已签名正式包**（使用飞牛开发者证书签名）"
        if is_signed
        else "**无签名调试包**（构建使用 `fnpack --nosign`，适合飞牛应用中心手动安装测试与 FnDepot 源安装；提交飞牛官方商店前需配置开发者证书签名）"
    )

    body = f"""## Magpie for 飞牛 fnOS `v{ver}`

> 与上游官方版本 [`yetone/magpie-releases@v{ver}`](https://github.com/yetone/magpie-releases/releases/tag/v{ver}) 严格同步，内置经 **Ed25519 + SHA-256 双重验签**的官方纯净无头内核（`magpie-cli`），支持应用内官方在线更新并自动保留飞牛外层适配。

### 上游更新内容

{section}

### 飞牛原生封装特性

- **双轨无损更新**：运行时程序存放于可写数据目录 `$TRIM_PKGVAR/bin/magpie`，支持应用内官方在线更新；重启或覆盖安装旧版 `.fpk` 不会降级已更新版本。
- **Hermes Agent 自动联动**：启动时自动探测 `/vol*/@appdata` 下的 Hermes Agent 目录与 CLI，更新后依然生效。
- **Zed 误报排除 & 局域网默认可用**：自动屏蔽 fnOS `/usr/sbin/zed` 守护进程误报；保持 `MAGPIE_ADDR` 未锁定，首次安装默认开启局域网共享。
- **安全合规**：以非 root 应用包用户运行，Sign in 登录密钥以 `0600` 权限私有保存且不暴露于桌面入口 URL。

### 安装包与校验和

| 架构 | 文件 | 大小 | SHA-256 |
|---|---|---:|---|
| ARM64 | `{args.arm_fpk.name}` | {arm_mb:.1f} MB | `{arm_sha}` |
| x86_64 | `{args.x86_fpk.name}` | {x86_mb:.1f} MB | `{x86_sha}` |

- **签名状态**：{sign_badge}
- **FnDepot V2 订阅**：在 FnDepot 中添加本仓库 `https://github.com/huidegit2/Magpie-fnOS` 即可自动获取后续更新。
"""

    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(body.strip() + "\n", encoding="utf-8", newline="\n")
    if args.changelog_out:
        args.changelog_out.parent.mkdir(parents=True, exist_ok=True)
        args.changelog_out.write_text(section.strip() + "\n", encoding="utf-8", newline="\n")
    print(f"Wrote release notes to {args.out}")


if __name__ == "__main__":
    main()
