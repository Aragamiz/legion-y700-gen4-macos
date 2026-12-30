<!-- SPDX-License-Identifier: BSD-2-Clause-Patent -->

# 第三方 Android 移植包（澎湃 OS / ColorOS）与免解锁 Root 共存参考（`TB322FC` / `elden`）

[返回中文首页](../README.md) · [AI 执行手册](AI_AGENT_PLAYBOOK.md) · [首次安装指南](FIRST_INSTALL.md) · [多系统教程](MULTI_OS_GUIDE.zh.md) · [排错与黑匣子](TROUBLESHOOTING.md) · [安全红线](../SECURITY.md)

> **⚠️ 社区进阶 / 非官方实验参考**：
> - 本仓库主线仅面向 **联想原厂 ZUXOS**（如 `.096` / `.063` / `.073` / `.138` / `.259` / `.358`）进行验证与支持。
> - **澎湃 OS（HyperOS）、ColorOS 等第三方 Android 移植包**在分区表、`vendor_a`（多 extent 布局与不同批次触控固件）、AVB/Bootloader 状态、内核与 `userdata`/`metadata` 行为上存在大量不可控变量，**本仓库不保证各第三方移植包的兼容性**，也不提供第三方移植包下载或刷包兜底。
> - 动手前务必先完成 [`AI_AGENT_PLAYBOOK.md`](AI_AGENT_PLAYBOOK.md) 阶段 0–1 的**个人数据备份**与**原厂 9008 完整只读备份**（含 `gpt_main0`/`gpt_backup0`/`gpt_main4`、双槽 `boot`/`vbmeta`/`abl` 与三码校准分区）。

---

## 1. 与 macOS 双系统共存的推荐顺序

若计划在平板上同时使用**第三方 Android 移植包**（如澎湃 OS / ColorOS）与 **原生 macOS**：

1. **先刷入第三方 Android 移植包并验证稳定开机**（完成清数据、确认三码/Wi-Fi/触控及 BL 状态正常）；
2. **再 9008 只读备份当前运行的移植包引导分区**（当前槽及非活动槽 `boot`、`init_boot`、`vbmeta`、`gpt_main0`、`gpt_main4`）；
3. **然后按 [`AI_AGENT_PLAYBOOK.md`](AI_AGENT_PLAYBOOK.md) 安装 macOS 双系统**；
4. **最后再按需给 Android 侧添加免解锁 Root**（不要在装 macOS 之前或之后随意覆写活动槽 `boot`）。

---

## 2. 刷入第三方 Android 移植包前的 4 项安全审计

在通过 9008 刷写任何第三方移植包前，必须逐项核查：

1. **分区 LBA 一致性核对**：对比移植包 `rawprogram0..5.xml` 中全部写入项与本机实测 6 个 LUN GPT 坐标，确认 100% 匹配、无越界。
2. **底层 ARB 防回滚检查**：核对包内 `xbl` / `tz` / `hyp` 版本，避免未知跨代或高版本熔丝风险。
3. **敏感分区保护**：审计 XML 是否包含擦除或覆写 `persist` / `proinfo` / `modemst*` 的条目；若有，**先生成剔除敏感分区的安全版 XML**，并通过 `qdl -n` 空跑后再实刷。
4. **跨 ROM 首次开机清数据**：不同 Android ROM 切换时，旧加密 `userdata` 与 `metadata` 常导致开机在「优化应用」后无限重启。出现该现象时进 Recovery 执行一次 **`Factory data reset`**（或在 9008 下仅写入该包配套的空白 `metadata` + `userdata` 初始化镜像，**严禁触碰 `macos` 分区**），确认成功进入新 Android 桌面且三码完好后再装 macOS。

---

## 3. 澎湃 OS（HyperOS）等移植包已知兼容注意点

| 现象 / 差异点 | 原因说明 | 建议处理方式 |
| --- | --- | --- |
| **3K 安装器触控无响应** | 部分移植包（如含新批次/HyperOS Novatek 固件 PID `0x609f`）会被旧版安装器中的单一 PID 检查拒载（返回 `-19`） | 使用通过多批次 PID 构建检查的 GKI v4 安装器镜像；按 SHA-256 核对实际镜像，版本号相同不代表内容相同。排查时可通过 USB CDC ACM 诊断串口只读拉取 `dmesg` 与 `/run/erhai/setup.log`，或临时外接 USB 鼠标 |
| **`vendor_a` 多 extent 固件提取失败** | 部分 ColorOS / OTA / 移植包的 `vendor_a` 采用多 extent 布局，旧版提取逻辑可能报错 | 使用包含原生 Linux DM ioctl 与 RAM 回退挂载逻辑的安装器镜像，并按 SHA-256 核对实际镜像 |
| **双系统安装后无法进入新刷的移植包** | 跨槽刷过不同 ROM，刷安装器前未加 `--seed-inactive-boot`，机内安装器错抓了非活动槽残留的旧系统内核 | 先只读备份原非活动槽 `boot` 并校验 SHA-256，再在 `scripts/elden-installer-prep.py` 显式传入 `--seed-inactive-boot` |
| **AVB / 绿锁状态差异** | 部分移植包要求已解锁 BL，或改动了 `vbmeta` / `boot` 签名链 | 已解锁 BL 设备统一走 `--allow-unlocked` / `--unlocked-9008` 路线；锁 BL 绿锁路线请先用 `scripts/elden-sign-boot.py inspect` 核实签名公钥与 `rollback_index` |

---

## 4. 双系统下的 Android 免解锁 Root 安全守则（可选）

若在双系统就绪后希望给 Android 侧添加免解锁 Root（如 KernelSU / SukiSU）与 LSPosed，必须严守以下 4 条红线：

1. **绝不覆盖当前活动槽 `boot`（如 `boot_a`）**：双系统建立后，活动槽 `boot` 存放的是 **macOS Stage 0 引导**。Android 侧 Root **只能采用仅修改 `init_boot` + `vbmeta` 的 LKM 方案**。
2. **刷 `vbmeta` 前先解析 AVB 描述符**：确认新 `vbmeta` 对 `boot`、`recovery`、`vbmeta_system` 仍保持与原厂/testkey 一致的 `CHAIN` 描述符，仅更新 `init_boot` 哈希；若不慎改成 `HASH` 或破坏公钥链，会直接破坏绿锁或 macOS 引导。
3. **万一误覆盖 `boot` 导致 macOS 启动菜单消失**：无需重装！**macOS 系统盘与数据完好无损**，进 9008 仅重新写回 Stage 0 `boot` 即可恢复。
4. **KernelSU 3.x 模块顺序与 UAPI 核对**：
   - 先安装 Metamodule（如 `Magic Mount-rs`），**必须先重启一次使元模块生效**，否则 `ksud` 会阻止继续安装后续模块；
   - 安装 Zygisk 实现前，先核查当前 `ksud` / 内核的 **UAPI 版本**，选择匹配该 UAPI 版本的发行版（例如 UAPI 6 不可强刷要求 UAPI ≥ 7 的版本）。
