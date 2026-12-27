# Magpie for 飞牛 fnOS

<p align="center">
  <img src="ICON_256.PNG" width="112" height="112" alt="Magpie">
</p>

<p align="center">
  <strong>在飞牛 NAS 上统一管理 AI 模型与多账号网关</strong><br>
  官方纯净内核 · 原生 FPK · 无需 Docker · 支持应用内更新与 FnDepot V2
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
  <a href="#网关与局域网访问">网关与局域网访问</a> ·
  <a href="#数据目录与安全">数据目录与安全</a> ·
  <a href="#开发者签名与自行构建">自行构建与签名</a>
</p>

---

## 这是什么？

Magpie 将多个模型服务、订阅账号和自定义 API 汇集到 NAS 上的本地网关。你可以在 Web 控制台管理账号、配置模型路由、查看用量和服务状态，并为不同设备分配访问密钥。

这是 [yetone/magpie](https://github.com/yetone/magpie) 的社区封装。原生支持飞牛 fnOS 的 ARM64 和 x86_64 设备，无需 Docker。提供中文安装向导、自定义端口和应用内在线更新。 打包时会验证上游校验清单的 Ed25519 签名，再核对二进制的 SHA-256。飞牛安装包是否已签名，请以对应 Release 的标注为准。

> [!IMPORTANT]
> 首次安装时需设置 **Web 控制台登录密钥（Sign in key，16–128 位）**。密钥仅以 `0600` 权限保存在本机私有目录，绝不写入桌面快捷入口 URL；首次从飞牛桌面打开 Magpie 时请输入该密钥登录。

---

## 核心特点

| 特性 | 说明 |
|---|---|
| 原生 `.fpk` | 无需 Docker，非 root 包用户运行（`run-as: package`） |
| 双架构支持 | 自动构建 **ARM64** 与 **x86_64** 两个安装包，并附带无 BOM `SHA256SUMS.txt` |
| 双轨更新 | 可直接更新内核，也可通过新版 FPK 升级飞牛适配脚本 |
| 统一 API | 通过网关地址和密钥接入，不需要修改其他应用的数据目录权限 |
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
   - **Web 控制台端口**：默认 `3430`（范围 `1024–65535`，保留端口 `3425` 不可选，且不能与当前网关端口相同）；
   - **登录密钥（Sign in key）**：`16–128` 位字母、数字或 `. _ ~ -` 字符。
4. 安装完成并启动后，点击飞牛桌面上的 **Magpie** 图标，输入刚设置的登录密钥即可进入控制台。
5. 后续如需修改端口或更换登录密钥，可在「**应用中心 → Magpie → 配置**」中修改（留空项保持原值），保存后**重启 Magpie** 生效。

---

## 双轨更新机制

- **应用内更新**：Web 控制台可直接更新可写的运行副本，飞牛启动脚本、端口和登录密钥独立保存。启动或升级时仅在内置版本明确更高时替换现有程序。无法读取版本时保留原副本并提示检查，不自动降级。
- **应用中心升级**：安装新 FPK 可更新飞牛适配脚本。升级向导留空会沿用已保存的配置；旧版本若未保存登录密钥，需在向导中设置新密钥。
- **版本同步**：GitHub Actions 计划在每小时的第 17 分钟检查上游稳定版，实际运行时间可能因平台调度推迟。Release 展示摘要，完整区间见 [更新日志](CHANGELOG.md)。缺少的安装包或索引会在下次检查时尝试补齐，已发布包不会被同名覆盖。校验冲突需要人工核查。

---

## 网关与局域网访问

1. 在控制台创建网关密钥。它与安装时设置的 Web 登录密钥用途不同。
2. 在客户端填写 API 地址：本机使用 `http://127.0.0.1:3425/v1`，局域网设备使用 `http://<NAS 局域网地址>:3425/v1`。修改过网关端口时请替换 `3425`。
3. 填入网关密钥并选择模型。请仅在可信网络中使用，勿将端口直接映射到公网。

首次安装默认开启局域网共享。若不需要，可在控制台关闭；升级保留已保存的选择。

---

## 数据目录与安全

| 路径 | 权限 | 用途 | 升级行为 |
|---|---:|---|---|
| `$TRIM_PKGVAR/bin/magpie` | `0755` | 可写运行时程序（支持官方在线更新） | 仅当新包版本更高时更新 |
| `$TRIM_PKGVAR/magpie.env` | `0600` | Web 端口与 Sign in 登录密钥 | 保留 |
| `$TRIM_PKGVAR/data/` | `0700` | `settings.json`、网关密钥与持久化数据 | 保留 |
| `$TRIM_PKGVAR/config/` | `0700` | 应用运行配置 | 保留 |
| `$TRIM_PKGVAR/magpie.log` | `0600` | 运行日志（对 URL 中的 `k=` 脱敏，按 5 MiB 轮转，保留一份历史日志） | 保留 |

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
> 在 GitHub 仓库的 **Settings → Secrets and variables → Actions** 中配置 `FNPACK_KEY` 与 `FNPACK_CERT` 后，定时自动发布的 Release 将自动升级为**已签名正式包**；两项均未配置时以 `--nosign` 打包并在发布说明中标注。仅配置其中一项会中止构建。

---

## 致谢与许可

- 上游项目：[yetone/magpie](https://github.com/yetone/magpie) · [官网 usemagpie.ai](https://usemagpie.ai)（[UPSTREAM_LICENSE](UPSTREAM_LICENSE)）
- 商店源规范：[EWEDLCM/FnDepot](https://github.com/EWEDLCM/FnDepot)
- 本封装脚本与工作流采用 [MIT License](LICENSE) 开源。
