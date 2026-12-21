# Magpie for 飞牛 fnOS

<p align="center">
  <img src="ICON_256.PNG" width="112" height="112" alt="Magpie">
</p>

<p align="center">
  <strong>把统一 AI Agent 模型网关，原生装进你的飞牛 NAS</strong><br>
  官方纯净内核 · 原生 `.fpk` · 无需 Docker · 每 6 小时自动同步上游 · 完整支持 FnDepot V2
</p>

<p align="center">
  <a href="https://github.com/yetone/magpie-releases/releases"><img src="https://img.shields.io/badge/上游-yetone%2Fmagpie-171717?logo=github" alt="上游 Magpie"></a>
  <a href="https://github.com/huidegit2/Magpie-fnOS/releases"><img src="https://img.shields.io/github/v/release/huidegit2/Magpie-fnOS.svg?label=fnOS%20Release&amp;display_name=tag&amp;cacheSeconds=300" alt="fnOS Release"></a>
  <a href="fnpack.json"><img src="https://img.shields.io/badge/FnDepot-V2%20外部源-0ea5e9" alt="FnDepot V2 外部源"></a>
  <img src="https://img.shields.io/badge/fnOS-原生应用-1677ff" alt="fnOS 原生应用">
  <a href="LICENSE"><img src="https://img.shields.io/badge/License-MIT-2ea44f.svg" alt="MIT 许可"></a>
</p>

<p align="center">
  <a href="#核心特点">核心特点</a> ·
  <a href="#快速安装">快速安装</a> ·
  <a href="#双轨更新机制">双轨更新机制</a> ·
  <a href="#智能体联动与局域网说明">智能体联动与局域网</a> ·
  <a href="#数据目录与安全">数据目录与安全</a> ·
  <a href="#开发者签名与自行构建">自行构建与签名</a>
</p>

---

## 这是什么？

这是 [yetone/magpie](https://github.com/yetone/magpie) 的飞牛 fnOS **原生应用封装**：将你订阅的 Claude、ChatGPT、Copilot、GLM Coding Plan、Kimi Code 等多家模型账号统一汇总到 NAS 上的本地 AI 网关，再通过 Web 控制台一键接入 Hermes Agent、Claude Code、Codex 等各类智能体。

- **纯净上游无头内核**：直接打包经 **Ed25519 签名 + SHA-256 双重验签**的官方 `magpie-cli` 静态二进制，不做任何 Go 源码魔改。
- **版本号严格同步上游**：GitHub Actions 每隔 **6 小时**自动检测 `yetone/magpie-releases` 新版本，自动提取官方中文更新说明并打包发布 ARM64 / x86_64 双架构 `.fpk` 与 `fnpack.json`。
- **在线更新功能不丢失**：Hermes 探测、Zed 误报排除、局域网默认可用等 fnOS 适配全部沉淀在外层启动脚本与环境变量中，无论应用内在线更新多少次都自动保留。

> [!IMPORTANT]
> 首次安装时需设置 **Web 控制台登录密钥（Sign in key，16–128 位）**。密钥仅以 `0600` 权限保存在本机私有目录，绝不写入桌面快捷入口 URL；首次从飞牛桌面打开 Magpie 时请输入该密钥登录。

---

## 核心特点

| 特性 | 说明 |
|---|---|
| 原生 `.fpk` | 无需 Docker，非 root 包用户运行（`run-as: package`），完整遵循飞牛应用规范 |
| 双架构支持 | 自动构建 **ARM64** 与 **x86_64** 两个安装包，并附带无 BOM `SHA256SUMS.txt` |
| 官方在线更新 + FPK 升级双轨并行 | 运行时副本位于可写目录 `$TRIM_PKGVAR/bin/magpie`，在线更新后重启或误装旧 `.fpk` 均不会降级 |
| Hermes Agent 自动识别 | 启动时自动探测 `/vol*/@appdata` 中的飞牛版 Hermes Agent 配置与 CLI，无需手动指定路径 |
| 自动排除 Zed 误报 | 自动屏蔽 fnOS 系统自带的 `/usr/sbin/zed`（ZFS 守护进程），告别 Agents 页面误报 |
| 局域网开箱可用 | 首次安装默认开启局域网共享（AI 网关默认端口 `3425`），远程访问强制校验网关密钥 |
| 适配 FnDepot V2 商店源 | 根目录维护标准 `fnpack.json`，发布新版本自动回写校验和与中文更新日志 |

---

## 快速安装

### 方式一：通过 FnDepot 第三方商店订阅（推荐）

本仓库完整适配 [EWEDLCM/FnDepot](https://github.com/EWEDLCM/FnDepot) V2 外部源规范。在 FnDepot 客户端中添加以下任意地址即可一键安装与接收更新：

- **GitHub 仓库源**：
  ```text
  https://github.com/huidegit2/Magpie-fnOS
  ```
- **JSON 直链源**：
  ```text
  https://raw.githubusercontent.com/huidegit2/Magpie-fnOS/main/fnpack.json
  ```

### 方式二：在飞牛应用中心手动安装

1. 前往 [GitHub Releases](https://github.com/huidegit2/Magpie-fnOS/releases) 下载对应 NAS 架构的安装包：

   | 架构 | 安装包文件名 | 适用设备 |
   |---|---|---|
   | ARM64 | `com.magpie.app-arm64.fpk` | ARM64 飞牛 NAS（如 RK3588 / 飞牛 ARM 机型） |
   | x86_64 | `com.magpie.app-x86_64.fpk` | Intel / AMD x86_64 飞牛 NAS |

2. 打开飞牛「**应用中心 → 设置 → 手动安装应用**」，上传对应 `.fpk`。
3. 在全中文安装向导中填写：
   - **Web 控制台端口**：默认 `3430`（范围 `1024–65535`，与 AI 网关默认端口 `3425` 独立）；
   - **登录密钥（Sign in key）**：`16–128` 位字母、数字或 `. _ ~ -` 字符。
4. 安装完成并启动后，点击飞牛桌面上的 **Magpie** 图标，输入刚设置的登录密钥即可进入控制台。
5. 后续如需修改端口或更换登录密钥，可在「**应用中心 → Magpie → 配置**」中修改（留空项保持原值），保存后**重启 Magpie** 生效。

---

## 双轨更新机制

本封装同时支持两种升级方式，且互不冲突：

1. **应用内官方在线更新**：
   - Magpie 运行的是 `$TRIM_PKGVAR/bin/magpie` 可写副本，可直接在 Web 控制台点击检查/安装官方更新（内置上游 Ed25519 + GitHub SLSA 构建溯源校验）。
   - 更新后自动通过 `syscall.Exec` 原地重启，PID、环境变量、`HERMES_HOME`、Zed 排除与端口密钥全部无缝继承。
   - 应用中心重启时自动比对版本号，**只要运行时版本 ≥ 包内版本就保持最新，绝不回退**。
2. **覆盖安装新版 `.fpk`（含 FnDepot 自动推送）**：
   - 仓库每 6 小时自动同步上游新版本并发布 `.fpk`；覆盖升级时，所有数据、登录密钥、自定义端口与已关闭/开启的局域网设置均完整保留。

---

## 智能体联动与局域网说明

### Hermes Agent 识别与跨应用权限说明

- 启动脚本会自动扫描 `/vol*/@appdata` 下的 `com.hermes.agent`（或名称含 `hermes` 且存在 `config.yaml` / `state.db` 等标记的目录），自动注入 `HERMES_HOME` 并关联其 CLI 路径。
- 由于飞牛原生应用各自以独立非 root 包用户隔离运行（Hermes 的 `home` 目录默认 `0700`），如果直接在 Magpie 的 **Agents** 页面设置 Hermes 路由时遇到：
  ```text
  open /vol1/@appdata/com.hermes.agent/home/config.yaml: permission denied
  ```
  说明 Magpie 包用户尚未获得 Hermes 配置目录的读写权限，可按需选择以下任一方式接入：

  1. **方式一：零跨应用权限接入（推荐）**
     - 保持两个应用完全沙箱隔离，不修改任何目录权限；
     - 在 Magpie 控制台创建一个网关密钥，再到 Hermes Web 工作台中将模型 Provider 的 Base URL 填写为 `http://127.0.0.1:3425/v1`（或 NAS 局域网地址）并填入该网关密钥即可。

  2. **方式二：授予最小范围双向 POSIX ACL（支持在 Magpie 中一键切换 Hermes 模型）**
     - Magpie 修改配置时会采用「在同目录创建临时文件 + 原子 `rename` 覆盖」的方式，因此除了访问 ACL，**必须同时设置默认 ACL（`-d`）**，确保改写后 Hermes 自身依然拥有读写权。
     - 在飞牛 NAS 的 SSH 终端中执行（自动识别两个应用的实际包用户名，按需将 `/vol1` 替换为你的实际存储卷）：
       ```bash
       HERMES_DIR=/vol1/@appdata/com.hermes.agent
       MAGPIE_DIR=/vol1/@appdata/com.magpie.app
       HERMES_USER=$(stat -c '%U' "$HERMES_DIR/home")
       MAGPIE_USER=$(stat -c '%U' "$MAGPIE_DIR")

       # 允许 Magpie 遍历上层目录，并对 home 及 config.yaml 授予双向读写与默认继承 ACL
       sudo setfacl -m "u:${MAGPIE_USER}:x" "$HERMES_DIR"
       sudo setfacl -m "u:${MAGPIE_USER}:rwx,u:${HERMES_USER}:rwx" "$HERMES_DIR/home"
       sudo setfacl -d -m "u:${MAGPIE_USER}:rwX,u:${HERMES_USER}:rwX" "$HERMES_DIR/home"
       sudo setfacl -m "u:${MAGPIE_USER}:rw,u:${HERMES_USER}:rw" "$HERMES_DIR/home/config.yaml"
       # 若使用 Hermes 多 Profile，可一并授权 profiles 目录
       [ -d "$HERMES_DIR/home/profiles" ] && sudo setfacl -R -m "u:${MAGPIE_USER}:rwX,u:${HERMES_USER}:rwX" -d -m "u:${MAGPIE_USER}:rwX,u:${HERMES_USER}:rwX" "$HERMES_DIR/home/profiles"
       ```
     - 如日后想撤销授权，可执行 `sudo setfacl -b "$HERMES_DIR/home" "$HERMES_DIR/home/config.yaml"` 恢复完全隔离。

### 局域网访问

- 首次安装默认开启局域网共享（`lan: true`），且不锁定 `MAGPIE_ADDR`，Magpie 会自动识别 NAS 的局域网 IPv4 地址；局域网内其他设备调用 AI 网关（默认 `:3425`）时需在 Magpie 控制台生成并使用网关密钥。
- 如果你在 Magpie 设置中手动关闭了局域网共享，后续升级会尊重你的选择，不会强制重新打开。

---

## 数据目录与安全

| 路径 | 权限 | 用途 | 升级行为 |
|---|---:|---|---|
| `$TRIM_PKGVAR/bin/magpie` | `0755` | 可写运行时程序（支持官方在线更新） | 仅当新包版本更高时更新 |
| `$TRIM_PKGVAR/magpie.env` | `0600` | Web 端口与 Sign in 登录密钥 | 保留 |
| `$TRIM_PKGVAR/data/` | `0700` | `settings.json`、网关密钥与持久化数据 | 保留 |
| `$TRIM_PKGVAR/config/` | `0700` | 应用运行配置 | 保留 |
| `$TRIM_PKGVAR/magpie.log` | `0600` | 运行日志（自动脱敏 `k=` 密钥并按 5 MB 轮转） | 保留 |

---

## 开发者签名与自行构建

本仓库支持在 Linux / WSL 环境一键构建（自动下载并双重验签上游官方二进制）：

```bash
# 构建无签名本地调试包（输出至 dist/）
bash ./scripts/build.sh arm
bash ./scripts/build.sh x86

# 使用飞牛开发者证书构建已签名正式包
FNPACK_KEY=/path/to/developer.key FNPACK_CERT=/path/to/developer.crt bash ./scripts/build.sh arm
FNPACK_KEY=/path/to/developer.key FNPACK_CERT=/path/to/developer.crt bash ./scripts/build.sh x86
```

> [!TIP]
> 在 GitHub 仓库的 **Settings → Secrets and variables → Actions** 中配置 `FNPACK_KEY` 与 `FNPACK_CERT` 后，定时自动发布的 Release 将自动升级为**已签名正式包**；未配置时自动以 `--nosign` 打包并在发布说明中如实标注。

---

## 致谢与许可

- 上游项目：[yetone/magpie](https://github.com/yetone/magpie) · [官网 usemagpie.ai](https://usemagpie.ai)（[UPSTREAM_LICENSE](UPSTREAM_LICENSE)）
- 商店源规范：[EWEDLCM/FnDepot](https://github.com/EWEDLCM/FnDepot)
- 本封装脚本与工作流采用 [MIT License](LICENSE) 开源。
