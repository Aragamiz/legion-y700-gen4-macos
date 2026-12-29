<!-- SPDX-License-Identifier: BSD-2-Clause-Patent -->

# AI Agent 端到端刷机与排障执行手册（`TB322FC` / `elden`）

[返回中文首页](../README.md) · [English Home](../README.en.md) · [首次安装指南](FIRST_INSTALL.md) · [多系统教程](MULTI_OS_GUIDE.zh.md) · [第三方移植包/Root 参考](THIRD_PARTY_ANDROID_PORTS.md) · [排错与黑匣子](TROUBLESHOOTING.md) · [安全红线](../SECURITY.md) · [贡献指南](../CONTRIBUTING.md)

> **适用对象**：任意具备终端 / 脚本执行能力的 AI 编程助手（Claude Code / Cursor / Codex / Antigravity / Gemini CLI 等），用于全流程协助用户完成联想拯救者 Y700 四代（`TB322FC` / `SM8750P`）基于 **原厂 ZUXOS** 的 **只读体检 → 9008 安全备份 → （按需 LUN4 重签）→ 原生 macOS 27.3 单/双/三系统安装 → 工具箱与触控锁屏配置 → 常见故障闭环排障**。  
> **设计原则**：状态机推进 + 硬门禁拦截（Hard Gates）。**每进入下一阶段前，必须核对当前阶段的「退出门禁」全部 PASS，禁止凭猜测跳过步骤或盲目重刷。**  
> **范围说明**：本手册主流程仅覆盖**原厂 ZUXOS** 标准路径；若涉及澎湃 OS（HyperOS）/ ColorOS 等第三方 Android 移植包或 Android 免解锁 Root，请先查阅独立社区参考文档 [`THIRD_PARTY_ANDROID_PORTS.md`](THIRD_PARTY_ANDROID_PORTS.md)（非官方实验路线，不保证兼容）。

---

## 0. AI Agent 最高优先级行为红线（绝不可违背）

1. **先只读体检 + 双份备份（含个人数据），再谈任何写入**：在第一次写盘前，必须确认设备确实为四代 `TB322FC`（严禁跨代用于二代 `TB320FC` / 三代 `TB321FU` / 五代 `TB323FU` / 无极 `TB324ZC`）；**先确认用户已将 Android 个人数据（照片、文档、App 数据等）备份至外部存储或云端**（装机缩容 `userdata` 及后续 Recovery 重置均会清空个人数据），再完成原厂救命分区（`gpt_main0`/`gpt_backup0`/`gpt_main4` + 双槽 `boot`/`init_boot`/`vbmeta`/`dtbo`/`abl` + `persist`/`proinfo`）只读备份与 SHA-256 校验。
2. **绝不可触碰的分区与操作禁区**：
   - 严禁在任何 9008 工具中勾选 `Erase All` / `Format All`；
   - 严禁写入 LUN0 保护分区 `sda1..sda15`（`LBA 6..5,972,391`，含 `proinfo`、`persist`、`vbmeta_system_a` 等）；
   - 严禁在 LUN0 创建 GPT Type GUID `0700` 分区（会触发 `SPSSDxe` 仅允许全盘唯一 `0700` 句柄校验失败导致 Android `remoteproc-spss` CrashDump，见 [TROUBLESHOOTING.md §7.6](TROUBLESHOOTING.md#multiboot-spss-0700)）；
   - 严禁在未切分 `sda17..sda19` 的原厂 LUN0 上直接运行 `scripts/flash_esp.sh`；
   - 严禁对锁 BL 且修改过分区的设备执行 `fastboot flashing lock`；
   - 严禁使用无安全校验兜底的闭源一键刷机工具，严禁链接/混用一加 `erhai` 固件与禁装驱动（详见 [`SECURITY.md`](../SECURITY.md)）。
3. **多设备强隔离**：调用 `adb` 前必须先执行 `adb devices -l`；若宿主机同时连接多台 Android 设备，**每一条 `adb` 命令必须显式传入 `-s <target_serial>`**，严禁裸执行 `adb`。
4. **刷机产物完整性零容忍**：所有下载的安装器镜像、预编译包与 ROM 必须校验 SHA-256。一旦网络断连续传导致校验失败，**必须删除残片并整包重下**，严禁带病刷入。
5. **9008 单会话连续写入与空跑门禁**：任何写盘 XML 必须先过静态门禁与 `qdl -n` 空跑。多 XML 写入（如 GPT + Stage 2B）必须合并为单条 `qdl` 命令（或前序命令加 `-R`），防止中途自动复位导致设备停在半成品循环重启态。
6. **物理连接与电量门禁**：9008 刷写前平板电量必须 **≥ 50%**，数据线必须插平板**长边 USB-C 主口**并直连电脑**主板原生 USB 口**（禁用 USB Hub / 扩展坞）。
7. **合规与隐私脱敏**：严禁向仓库、Issue 或 PR 上传原厂固件、苹果二进制、Firehose 引导文件或用户个人隐私（SN、局域网 IP、硬件 MAC、真实用户名路径 `/Users/<user>`、账号密码）。采集日志优先使用 `scripts/collect_blackbox_logs.sh`。

---

## 1. 阶段 0：宿主机与目标机只读体检（路线决策树）

### 1.1 宿主机体检
按顺序检查并记录以下事实：
- **操作系统与 Python**：确认 Windows / macOS / Linux / WSL2，核对 Python ≥ 3.11 与仓库依赖（可运行 `python3 elden.py --check-env`）。
- **工具链**：确认 `adb`、`qdl`（推荐 `v2.9.1+`；或开源 `LTBox`）与对应机型的本地 Firehose 引导文件（如 `xbl_s_devprg_ns.melf` / `prog_firehose_ddr.elf`，用户自备，**绝不从不可信来源乱下**）。
- **Windows 9008 驱动避坑**：先检查系统是否已自带可用的高通驱动（接入 9008 后设备管理器显示 `Qualcomm HS-USB QDLoader 9008 (COMx)` 或通过仓库向导切好 WinUSB）。**若已正常识别，严禁重复叠装多套第三方 9008 驱动！**

### 1.2 目标平板只读体检（ADB 在线时执行）
```bash
adb devices -l
# 锁定目标设备序列号 <SERIAL> 后执行只读查询：
adb -s <SERIAL> shell '
echo "MODEL=$(getprop ro.product.model) DEVICE=$(getprop ro.product.device)"
echo "SLOT=$(getprop ro.boot.slot_suffix) LOCK=$(getprop ro.boot.flash.locked) VB=$(getprop ro.boot.verifiedbootstate)"
echo "VER=$(getprop ro.build.display.id) INC=$(getprop ro.build.version.incremental) SDK=$(getprop ro.build.version.sdk)"
echo "KERNEL=$(uname -r)"
dumpsys battery | grep -E "level:|temperature:"
'
```

> **极其容易遗漏的检查点**：务必看清 **`SLOT`** 是 `_a` 还是 `_b`！不少出厂或 OTA 后的平板当前运行在 **B 槽（`_b`）**，后续备份、重签与刷入安装器必须以真实活动槽为准。

### 1.3 原厂 ZUXOS 路线决策矩阵（AI 根据体检结果自动路由）

| 维度 | 实测情况 | AI 推荐执行路径 |
| --- | --- | --- |
| **装机方式** | Windows（无 WSL2）或任意平台新手（**默认首选**） | **路线 A：平板机内 3K 触控安装器（6 秒刷入）**，通过 `Elden一键向导` 或 `scripts/elden-installer-prep.py` 部署，免装 WSL2、免手动提固件 |
| **装机方式** | macOS 或 Linux / WSL2-KVM 进阶离线定制 | **路线 B：本地预编译组装**（`scripts/elden-assemble-macos.py` / `scripts/elden-assemble-linux.py`），完整步骤见 [`FIRST_INSTALL.md`](FIRST_INSTALL.md) |
| **原厂 AVB 路线** | ZUXOS `.096` / `.063` / `.073` / `.138`（`pubkey_sha1 = 2597c218...` AOSP `testkey`） | **直通绿锁**（`.063`/`.073` 继承 `rollback_index = 1738713600`），阶段 1 备份后直接进入阶段 3 |
| **原厂 AVB 路线** | ZUXOS `.259` / `.358`（`pubkey_sha1 = 8fcb864f...` 联想 OEM 密钥，锁 BL） | **先执行阶段 2 免降级 LUN4 三分区 testkey 重签**（`scripts/elden_resign_testkey_chain.py`，不动 `xbl`/`tz`/`super`/LUN0）。⚠️ **不要盲目全量降级旧 Android 15 9008 包**（锁 BL 易触发 Issue #4 A 槽不开机） |
| **原厂 AVB 路线** | 已解锁 Bootloader（`flash.locked=0`） | 传 `--allow-unlocked`（配合 9008 加 `--unlocked-9008`），跳过绿锁签名与回滚限制 |

> 若平板运行的是澎湃 OS（HyperOS）/ ColorOS 等第三方 Android 移植包，请先按 [`THIRD_PARTY_ANDROID_PORTS.md`](THIRD_PARTY_ANDROID_PORTS.md) 核查兼容风险与刷前审计后再决定是否继续。

**阶段 0 退出门禁**：已锁定目标机 `<SERIAL>`、容量（256G/512G/1TB）、真实活动槽（`_a`/`_b`）、BL/AVB 路线，且平板电量 ≥ 50%。

---

## 2. 阶段 1：进入 9008 与全量只读备份（零写入）

### 2.1 进入高通 9008（EDL）标准流程
- **ADB 法（系统正常时最省事）**：`adb -s <SERIAL> reboot edl`
- **硬件强进法（系统异常/救砖通用）**：
  1. 先拔掉平板**双口全部 USB 线**（否则插线时 VBUS 会把硬关机变成重启）；
  2. 长按 **「电源键 + 音量减」约 10–12 秒**彻底关机；
  3. 松开电源和音量减，**只按住「音量加」单键不放**，将直连主板原生 USB 口的数据线插入平板**长边 USB-C 口**保持 3–5 秒；
  4. 确认宿主机枚举出 9008 端口后松手（屏幕纯黑属正常现象）。

### 2.2 必备份清单（个人数据 + 分区双份留底 + `SHA256SUMS`）
**前置必做（防个人数据不可逆丢失）**：机内安装器缩容 `userdata` 时会清理分区头，且双系统首次切回 Android 需执行 `Factory data reset`。动手前**必须向用户核实 Android 照片、文件、聊天记录与 App 数据已完整导出备份**（参考 [`MULTI_OS_GUIDE.zh.md`](MULTI_OS_GUIDE.zh.md)）。

随后用只读方式回读并解析 LUN0 / LUN4 分区表，再按实机 LBA 回读：
1. **分区表**：`gpt_main0..5.bin` + `gpt_backup0..5.bin`（尤其 LUN0 `0/0+6` 与末尾备 GPT、以及 LUN4）
2. **唯一三码与出厂校准（丢了无法由他人替代）**：`proinfo`、`persist`、`lenovolock`、`misc`、`keystore`、`frp`、`devinfo`、`secdata`、`storsec`、`connsec`、`spunvm`、`uefivarstore`、LUN5 `modemst1`/`modemst2`/`fsg`/`fsc`
3. **A/B 双槽引导链（强烈建议双槽全备，启用 `--seed-inactive-boot` 前必备非活动槽 `boot`）**：`boot_a`/`boot_b`、`init_boot`、`vbmeta`、`vbmeta_system`、`dtbo`、`vendor_boot`、`recovery`、`abl`、`xbl`、`tz`
4. **（可选但极有价值）原厂 `super.img`**：便于日后 100% 还原原厂系统或提取原厂校准/固件文件。

备份完成后跑只读离线体检：
```bash
python3 scripts/elden-sign-boot.py inspect <备份的原厂boot镜像>
python3 scripts/elden_gpt_carve.py --gpt-main <备份的gpt_main0.bin> --inspect-only
```

> **9008 安全退出小技巧**：若不需要继续写盘、想让平板从黑屏 9008 正常重启回系统，而 `qdl` 拒绝识别仅含 `<power value="reset"/>` 的独立 XML 时，只需执行一条**不带 `-R`** 的单扇区只读指令（例如只读 `0/0+1`），`qdl` 会在零写入读完后自动发送标准复位重启设备。

**阶段 1 退出门禁**：用户已确认个人数据备份完成；本地已保存原厂主备分区表 + 关键引导（含非活动槽 `boot`）+ 唯一校准分区备份并完成 SHA-256 校验；`elden-sign-boot.py inspect` 与 `elden_gpt_carve.py --inspect-only` 确认无异常。

---

## 3. 阶段 2（仅锁 BL `.259`/`.358` 需要）：免降级 LUN4 三分区 testkey 重签

> 若平板为 `.096`/`.063`/`.073`/`.138`（`pubkey_sha1 = 2597c218...`）或已解锁 Bootloader，**直接跳过本阶段进入阶段 3**。

锁 BL 的 ZUXOS `.259` / `.358` 设备在完成阶段 1 原厂只读备份后、准备安装器之前，必须先按 [`FIRST_INSTALL.md §1.3`](FIRST_INSTALL.md) 完成免降级 LUN4 重签：
1. 使用 `scripts/elden_resign_testkey_chain.py`（传入活动槽 `_a`/`_b`、`--gpt4`、原厂 `vbmeta` / `boot` 及 testkey `abl`）生成：
   - 活动槽 AOSP testkey 签名链：`boot_<slot>_testkey.img`、`vbmeta_<slot>_testkey.img`、`abl_<slot>_testkey.elf`；
   - 刷写与回滚 XML：`flash_testkey_chain_lun4.xml` 与 `restore_stock_lun4.xml`。
2. 进 9008 先 `qdl -n` 空跑校验，通过后再刷入 `flash_testkey_chain_lun4.xml`（仅写 LUN4 三分区，不动 `xbl`/`tz`/`super`/LUN0）。
3. **重启做 Android 开机冒烟验证**：确认平板在锁 BL 绿锁下能正常冷开机进入原厂 Android 桌面，且妥善保留 `boot_<slot>_testkey.img`（供阶段 3 作为 `--stock-boot`）以及 `restore_stock_lun4.xml` + 阶段 1 原始 OEM 备份（供 §6.4 回滚）。

**阶段 2 退出门禁**：锁 BL `.259`/`.358` 设备已完成 LUN4 testkey 重签并通过原厂 Android 开机冒烟验证。

---

## 4. 阶段 3：安装原生 macOS 27.3（机内 3K 触控安装器路线）

> 如采用 Mac / Linux(KVM) 离线预编译组装路线，请直接按 [`FIRST_INSTALL.md`](FIRST_INSTALL.md) 与 [`MULTI_OS_GUIDE.zh.md`](MULTI_OS_GUIDE.zh.md) 执行，严守 `elden_gpt_carve.py` 输出的 `--disk-size-mib`（已扣除 store 头与位图块）与 `erhai-sensors.pack` 必备门禁。

### 4.1 准备并刷入 3K 触控安装器（~6 秒）
1. **核对双槽 `boot` 备份**：确认阶段 1 已完整备份当前活动槽与非活动槽 `boot` 并校验 SHA-256（**若准备使用 `--seed-inactive-boot`，必须已先只读备份非活动槽原 `boot`**，因该参数会直接覆写非活动槽 `boot`）。
2. **下载并校验最新 Release 镜像**：从 GitHub Releases 下载最新 `elden-installer-gki-v4.img` 并严格核对 SHA-256（确保包含多批次触控 PID 修复）。
3. **使用向导或 CLI 生成签名镜像与 XML**：
   - **锁 BL `.259`/`.358` 重签路线注意**：`scripts/elden-installer-prep.py` 会拒绝原厂联想 OEM 签名（`8fcb864f...`）的 `--stock-boot`。此处 `--stock-boot` **必须传入阶段 2 重签产出的 `boot_<slot>_testkey.img`**（原始 OEM `boot`/`vbmeta`/`abl` 备份保留用于回滚）。
   ```bash
   # 示例：当前 Android 运行在 A 槽，需保留原厂绿锁时（使用 --seed-inactive-boot 前确保已备份非活动槽 boot）：
   python3 scripts/elden-installer-prep.py \
     --installer <已校验的elden-installer-gki-v4.img> \
     --stock-boot <当前活动槽AOSP_testkey签名boot.img> \
     --slot a \
     --gpt4 <本机gpt_main4.bin> \
     --key keys/aosp_testkey_rsa4096.pem \
     --seed-inactive-boot \
     --out <工作目录>
   ```
   > **⚠️ 关键防坑点 `--seed-inactive-boot`**：该参数原用于非活动槽为空的设备；若平板曾发生过跨槽 OTA/刷机，在**已先备份原非活动槽 `boot` 并校验 SHA-256** 的前提下，传入 `--seed-inactive-boot` 可将当前活动 Android 的 `boot` 种入非活动槽，防止机内安装器后续合成双系统 Stage 0 引导时错抓残留的旧系统内核。
4. **先空跑再实刷**：执行 `qdl -n` 干测通过后实刷（通常约 2–6 秒），平板将自动重启进入 3K 触控安装器界面。

### 4.2 平板端 3K 触控安装器操作门禁
1. **核对右侧自检面板**：确认机型 `TB322FC`、内存与容量正确、**原厂固件 `14/14` 绿灯**、引导模式绿锁兼容（或已解锁）、电量 ≥ 50%。
2. **先连 Wi-Fi**：连接稳定高速 Wi-Fi（按需选择测速最快的加速源）。
3. **选择系统组合与空间分配**：
   - 可选单系统 / Android + macOS 双系统 / 三系统；
   - **空间规划提醒**：LUN0 上 Android `userdata` 在前、`macos` APFS 在后，**安装完成后无法原地无损滑动两者分界线**，请一步到位选定比例（如 512GB 常用对半分或 `128G Android + ~320G macOS`）。
4. **账号与密码硬要求**：
   - macOS 本地账号**必须设置非空密码**（空密码会导致 Apple ID / 钥匙串登录失败及 `sudo` 异常）；
   - 保持跳过苹果原生 Setup Assistant（`skip_setup = true`），避免 macOS 27.3 `26C62` 触发「检测到手动重新格式化的磁盘」阻断弹窗。
5. 等待下载与写盘完成（约 15–25 分钟，保持供电勿动线），自动重启即可进入原生 macOS 27.3 桌面。

**阶段 3 退出门禁**：平板顺利冷开机进入 macOS 27.3 桌面，`diskutil list` 与 `df -h /` 容量符合规划，`ioreg -rc Sm8750Sensors -d 1` 显示传感器包已加载。

---

## 5. 阶段 4：macOS 桌面初始化、工具箱部署与双系统收尾

### 5.1 开启 SSH（强烈推荐 AI 第一步引导用户开启）
在平板 macOS「系统设置 → 通用 → 共享」打开 **远程登录（SSH）**，确认局域网 IP `<tablet-lan-ip>`。开启 SSH 后，AI 可直接远程完成工具箱安装、日志抓取、参数修复与紧急系统切换，**极大降低触控操作或锁屏卡死的风险**。

### 5.2 安装完整配套工具箱、启用触控锁屏与配置权限
从对应 Release 下载最新预编译 `toolkit` 包，解压后执行统一管理脚本（**纯触控平板推荐直接装齐全部 7 件套，包含 `toolbox` 管理中心与 `unlock` 触控锁屏插件**）：
```bash
# 推荐：安装全部 7 件套（toolbox + status + keyboard + powerkey + ota + haptics + unlock）并启用安全自启
bash tools/install_elden_toolkit.sh --install all --autostart

# 若平板仅配合实体键盘使用或明确关闭了锁屏密码，也可只安装常用 5 件套：
# bash tools/install_elden_toolkit.sh --install toolbox,status,keyboard,powerkey,ota --autostart
```
> **关于 `EldenUnlock`（`unlock`）的安全机制**：安装 `unlock` 本身**默认不强制改写系统 AuthorizationDB**；在打开 `/Applications/EldenUnlock.app` 首次设置触控 PIN / 图案后才会安全启用自绘锁屏，并在应用内提供带密码校验的随时开关（也可随时通过 `/Library/Application Support/org.elden.EldenUnlock/restore_authdb.sh` 回退到原生锁屏）。最新版已自动在 LoginWindow 侧抑制原生无障碍键盘叠加（Pitfall #123）。

随后必须完成 **TCC 权限授权、触控锁屏启用与软键盘切换**：
1. **优先用 `EldenToolbox.app` 自检权限**：打开 `/Applications/EldenToolbox.app` 一键检查各组件权限与状态，或在「系统设置 → 隐私与安全性 → **辅助功能** / **输入监控** / **系统与 App 保护覆盖**」中点击 `+` 号加入 `/Applications/Elden*.app` 并开启开关（AI 可通过 SSH 运行 `open "x-apple.systempreferences:com.apple.preference.security?Privacy_Accessibility"` 直接把设置页弹到平板前台）。
2. **SSH 下重启 GUI App 的正确姿势**：SSH 会话中直接 `open -a` 容易报 `-600`，改用 `launchctl kickstart -k gui/$(id -u)/<LaunchAgentLabel>` 刷新生效。
3. **关闭原生黑色无障碍键盘的安全红线**：
   - `EldenKeyboard` 属于用户级进程，macOS 原生 LoginWindow 锁屏界面无法拉起它；而苹果自带的无障碍键盘（`Assistive Control`）仅用于装机兜底，在横屏下不便日常使用。
   - **严禁在「未启用 `EldenUnlock` 且开启锁屏密码」的情况下关闭原生无障碍键盘**，否则平板一旦锁屏将没有任何软键盘可输入密码！
   - 正确顺序：**先在桌面确认 `EldenKeyboard` 正常弹出打字，再打开 `EldenUnlock.app` 设好触控 PIN/图案并启用自绘锁屏**（开启后系统会自动抑制 LoginWindow 的无障碍键盘）；仅在已启用 `EldenUnlock`（或用户明确关闭锁屏密码 / 仅外接实体键盘）的前提下，才关闭桌面侧的原生无障碍键盘（`virtualKeyboardOnOff = 0` 并结束 `Assistive Control`）。

### 5.3 首次切回 Android 对齐缩容分区（仅含 Android 的双/三系统需要）
1. 在顶部 `EldenStatus` 菜单栏选择切回 Android 并重启，或在终端/SSH 执行（`boot-switch` 仅设置下次启动目标，**必须随后执行 `sudo reboot` 重启**）：
   ```bash
   sudo /usr/local/bin/boot-switch next android
   sudo reboot
   ```
   > `boot-switch` 支持目标：`macos` / `linux` / `android` / `menu` / `fastboot`（不支持直接跳 `recovery`）。
2. 重启进入 Android / Recovery 后，由于双系统安装缩容了 LUN0 `userdata`，首次切回 Android 时系统会提示数据损坏或自动进入 Recovery——按音量键选择 **`Factory data reset`** 格式化一次即可对齐（**只清 Android `userdata`，绝不影响 `macos_esp` 与 `macos` 分区**）。

**阶段 4 退出门禁**：macOS 桌面、工具箱与锁屏输入链路（`EldenUnlock` 或实体键盘/无密码策略）均验证正常；**若选择了含 Android 的双/三系统布局**，Android 缩容后顺利开机并可双向自由切换。

---

## 6. 阶段 5：AI Agent 故障签名与自动化排障速查表

遇到任何异常时，**先采集精确可观测信号，再按表对号入座，严禁在不明根因时盲目重刷**。

### 6.1 9008、刷写与重启循环类

| 故障现象 / 日志签名 | 根因 | AI 诊断与修复动作 |
| --- | --- | --- |
| **1–3 秒极速循环重启，长按电源键关不了机**（Pitfall #78） | 插着 USB 线时 VBUS 会把硬关机变成重启；或两条 `qdl` 命令未加 `-R` 中途复位；或电量欠压 | **立即拔掉双口全部 USB 线** → 长按「电源 + 音量减」10–12 秒 → **屏幕黑灭瞬间松手、只按住「音量加」**插长边口直连主板原生 USB 3–5 秒抢进 9008（或拔线按音量减卡 Fastboot 选 `Power off` 再进 9008）。详见 [`TROUBLESHOOTING.md §6.1`](TROUBLESHOOTING.md#recovery) |
| **`qdl` 报 `Sahara Fail` 或无法握手** | 进 9008 超过握手超时窗口、经由 USB Hub、插了短边口或驱动冲突 | 确认长边口 + 主板原生 USB + 未叠装多套驱动；彻底拔线重进 9008 后**立刻**执行 `qdl` |
| **首次开机停在 `NativeRamBlock: persistent store refused` 或 `rootvnode is not set`**（Pitfall #74 / #118） | `--disk-size-mib` 未扣除 store 头块与位图块；或 Windows QFIL/`fh_loader` 刷旧版含 `> 4 GiB` `DONT_CARE` 空洞的 `disk.sparse` 触发 32 位溢出 | 用最新版 `scripts/elden_gpt_carve.py` 与 `scripts/prepare_stage2b.py` 重新打包并通过 `verify_release.py`，优先改用 `qdl` 刷写 |
| **macOS 正常，切回 Android 触发 `188101c.remoteproc-spss` CrashDump**（Pitfall #115） | LUN0 存在 `0700` GUID 分区，破坏了 `SPSSDxe` 全盘唯一 `0700`（`modem_a`）的硬校验 | 移除 LUN0 `0700` 类型（共享盘改用 Linux 文件系统 GUID），仅重刷 44 KiB LUN0 GPT 即可恢复，不动系统盘 |
| **双系统首次切回 Android 无限重启** | 缩容后 `userdata` / `metadata` 未重新对齐（第三方移植包跨 ROM 另见 [`THIRD_PARTY_ANDROID_PORTS.md`](THIRD_PARTY_ANDROID_PORTS.md)） | 进 Recovery 执行 `Factory data reset`；若无法进 Recovery，在 9008 下仅清空/初始化 `metadata` 与 `userdata`（严禁碰 `macos` 分区） |

### 6.2 机内 3K 触控安装器类

| 故障现象 / 日志签名 | 根因 | AI 诊断与修复动作 |
| --- | --- | --- |
| **3K 安装器亮屏、固件 `14/14` 全绿，但触控完全无响应** | 常见于新批次 Novatek 触控固件 PID（如 `0x609f`）在旧版 `v1.0.2-elden` 安装器驱动中被硬编码 `0x6097` 拒载（返回 `-19`） | **不要盲目重刷！** 检查宿主机是否枚举出安装器 USB CDC ACM 诊断串口（`installer-server`），只读拉取 `dmesg` 与 `/run/erhai/setup.log` 核实驱动报错；升级到含多批次 PID 修复的最新安装器镜像（Issue #55 已修复），或临时外接 USB 鼠标完成安装 |
| **双系统安装后无法进入原活动槽 Android** | 刷安装器前未加 `--seed-inactive-boot`，机内安装器错抓了非活动槽残留的旧内核 | 进 9008 恢复当前 Android 的 `boot` 验证，或在备份非活动槽 `boot` 后重刷安装器并显式传入 `--seed-inactive-boot` |

### 6.3 macOS 运行、电源、显示与锁屏类

| 故障现象 / 日志签名 | 根因 | AI 诊断与修复动作 |
| --- | --- | --- |
| **插着快充头依然充不进电甚至净放电** | 常见于**长边连着电脑 USB 口**（仅 5V / 500–900 mA）同时短边插快充头，高通 ADSP 强制「长边优先」取电导致短边不供电；或开启了固件 80% 限充 | 运行 `ioreg -rc ErhaiPower` 核查功率与 `FirmwareChargeCtrlEnable`；拔掉连电脑的 USB 线，单口直插 PD 快充（调试传文件改用 Wi-Fi SSH + 单口 PD 快充）。详见 [`TROUBLESHOOTING.md §8`](TROUBLESHOOTING.md#dual-usbc-charging) |
| **锁屏后点密码框弹不出软键盘** | `EldenKeyboard` 是用户级进程，原生 LoginWindow 无法拉起它；常见于未安装/未启用 `EldenUnlock` 却提前关闭了原生无障碍键盘 | **不要直接强刷**：通过 SSH 连入平板安装并启用最新 `EldenUnlock`（`bash tools/install_elden_toolkit.sh --install unlock` 并在 `EldenUnlock.app` 设 PIN/图案），或临时关闭锁屏密码 / 外接 USB 键盘解锁；必要时可 `sudo /usr/local/bin/boot-switch next android && sudo reboot` 切回 Android |
| **息屏/休眠唤醒有背光黑屏或异常硬重启** | 休眠唤醒链路、显示拓扑切换或外设睡眠状态异常 | 重新开机进桌面后**第一时间**跑 `sudo bash scripts/collect_blackbox_logs.sh` 导出三大硬件黑匣子（`sm8750_last_reset` / `sm8750_last_panic` / `sm8750_last_console`）；无法进桌面时通过长边口连接 `ERHAIDBG1` / `ERHAIDBG3` 实时硬件串口取日志（见 [`USB_HOST_DEBUG_SPEC.md`](USB_HOST_DEBUG_SPEC.md)） |
| **自动旋转与自动亮度失效**（Pitfall #82） | `macos_esp` 缺少 `EFI/DARWIN/erhai-sensors.pack` | 用 `ioreg -rc Sm8750Sensors -d 1` 确认 `sm8750-sensors-pack`；按 [`TROUBLESHOOTING.md §7.5`](TROUBLESHOOTING.md#fresh-install-sensors-pack) 在 macOS 机内原地补写（免 9008、不动系统盘） |
| **系统设置改密码失败**（Pitfall #79） | 旧版 `board.toml` 缺 `no-effaceable-storage = 1` 遗留孤儿 `secureaccesstoken.plist` | 更新含修复的 `BOOT.BIN` 后按 [`TROUBLESHOOTING.md §7.4`](TROUBLESHOOTING.md#stage2b-store-and-uefi-fb) 无损清理孤儿 token 并重启 `opendirectoryd` |

### 6.4 终极安全兜底：1 分钟无损还原原厂 Android
只要保留了阶段 1 的原厂主备 GPT（`gpt_main0.bin` + `gpt_backup0.bin`）与原厂引导备份，无论处于何种软件故障态，进 9008 按对应版本路线即可还原原厂单系统 Android（务必同时传 `--restore-gpt` 与 `--gpt-backup` 保持主备 GPT 一致）：
```bash
# 1. AOSP testkey 原厂备份（.096 / .073 / .063）：
scripts/restore_android_boot.sh \
  --boot-img <原厂boot_a.img> \
  --restore-gpt <原厂gpt_main0.bin> \
  --gpt-backup <原厂gpt_backup0.bin>

# 2. 若原厂活动槽为 B 槽，追加 --slot b --gpt4：
scripts/restore_android_boot.sh \
  --slot b \
  --gpt4 <原厂gpt_main4.bin> \
  --boot-img <原厂boot_b.img> \
  --restore-gpt <原厂gpt_main0.bin> \
  --gpt-backup <原厂gpt_backup0.bin>

# 3. 未改过原厂 OEM abl/vbmeta（或已解锁 BL）的 .259 / .358 还原：
scripts/restore_android_boot.sh \
  --boot-img <原厂boot.img> \
  --allow-stock-oem \
  --restore-gpt <原厂gpt_main0.bin> \
  --gpt-backup <原厂gpt_backup0.bin>
```
> **⚠️ `.259` / `.358` 走过阶段 2「LUN4 三分区 testkey 重签路线」时的还原必读**：  
> 该路线同时替换了活动槽的 `boot`、`vbmeta` 与 `abl` 三个分区。**切勿只用 `restore_android_boot.sh` 单独写回 OEM `boot`**（否则会与留在 LUN4 的 testkey `vbmeta`/`abl` 信任链不匹配导致锁 BL 无法开机）！  
> 正确做法：先将阶段 1 校验通过的原厂 OEM 备份按 `restore_stock_lun4.xml` 预期文件名（`stock_abl_<slot>.elf`、`stock_vbmeta_<slot>.img`、`stock_boot_<slot>.img`）复制或链接到 `restore_stock_lun4.xml` 同目录（脚本不会自动拷贝原始备份文件），再在 9008 下通过 `qdl -n` 空跑校验并写回 `restore_stock_lun4.xml`（确保槽位 `_a`/`_b` 一致），同时写回原厂 `gpt_main0.bin` + `gpt_backup0.bin`。

恢复原厂主备 GPT 后，在 Android Recovery 执行一次 `Factory data reset` 即可恢复满容量原厂存储。

---

## 7. 向社区提交排障日志或新任务前的 AI 自检清单

1. **先跑脱敏日志采集**：`sudo bash scripts/collect_blackbox_logs.sh`（或 `--skip-system-log` 极速采集三大硬件黑匣子）。
2. **隐私二次扫描**：确认日志与正文不含真实设备 SN、私网 IP、硬件 MAC、Wi-Fi SSID、个人路径或账号密码。
3. **零专有二进制**：绝不附带 `.img` / `.bin` / `.mbn` / `.elf` / `BOOT.BIN` 或网盘原厂固件。
4. **防撞车协作**：提新功能/修复前先查看 [Spec 任务看板](https://github.com/users/chenyuhao0628/projects/1) 与 [`CONTRIBUTING.md`](../CONTRIBUTING.md)，按需认领（`/claim`）或自建任务。
