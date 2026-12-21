# 更新日志 (CHANGELOG)

本文件由上游同步脚本自动维护，版本号与官方 [yetone/magpie](https://github.com/yetone/magpie) 保持一致。

## v0.1.7038 (2026-12-21)

> 本次自动同步自 `v0.1.7036` 跨越至 `v0.1.7038`（汇总最近 2 个上游版本，最早含 `v0.1.7037`；完整记录见 [上游 Releases](https://github.com/yetone/magpie-releases/releases)）。

### 上游 `v0.1.7038`

**错误修复**
*其他*
- 修复了 ChatGPT API 账户因返回引用调用者原话的 400 响应而被停用的问题。

### 上游 `v0.1.7037`

**新功能**
*路由*
- 您现在可以右键单击模型芯片，将模型添加到路由组。

## v0.1.7036 (2026-12-21)

**新功能**
*会话*
- 会话使用情况现在会统计 WorkBuddy、WorkBuddy AI 和 CodeBuddy Code 的提示、回复、工具和技能。

**改进**
*供应商*
- WorkBuddy 现在要求 mover 版本 0.2.80 或更高版本。

**错误修复**
*供应商*
- 当 relay 的 Codex 条目未列出任何推理级别时，Codex 推理级别会保留。
