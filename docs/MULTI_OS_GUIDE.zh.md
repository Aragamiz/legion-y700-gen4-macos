<!-- SPDX-License-Identifier: BSD-2-Clause-Patent -->

# 联想拯救者 Y700 四代（`TB322FC` / `elden`）多系统共存安装中文教程

[返回中文首页](../README.md) · [首次单系统安装指南](FIRST_INSTALL.md) · [英文多系统架构规范](MULTI_OS_COEXISTENCE_SPEC.md) · [排错与黑匣子日志](TROUBLESHOOTING.md) · [安全红线](../SECURITY.md)

> **当前状态诚实说明**：
> - **多系统工具链与架构已就绪**：仓库内的 `scripts/elden_multiboot.py`、`scripts/multiboot/` 与离线单元测试（`tests/test_multiboot_toolkit.py`）已完整支持 **Android（ZUXOS）+ macOS 27.3 + Mainline Linux（`elden-linux`）** 任意组合、256GB / 512GB / 1TB、A/B 槽、免解 BL 绿锁（单 `boot_a` Stage 0 挂载）以及跨系统共享 exFAT 分区。
> - **实机验证边界**：单系统 macOS 已通过 33/33 实机长期验证（`9ad51f6b`），多系统工具链目前已完成全部离线单测、GPT/AVB/Stage 0 二进制校验与 `doctor` 红线门禁；**多系统完整真机刷写切换尚未作为官方默认主线做破坏性实机烤机**，动手前务必做好第 1 步的原厂三件套双份备份。

---

## 0. 先选好你的多系统组合与空间分配

原厂保护分区 `sda1..sda15`（`LBA 6..5,972,391`，约 22.8 GiB）**100% 保持原样绝不触碰**。剩余可用空间约为 **449.75 GiB（512GB 版）** 或 **211.41 GiB（256GB 版）**：

| 预设名（`--preset`） | 包含系统 | 锁 BL 绿锁 | 512GB 推荐分配 | 256GB 推荐分配 |
| --- | --- | :---: | --- | --- |
| `android-macos` | Android + macOS（最稳双系统） | ✅ | 128G 安卓 + 1G ESP + 8M NVRAM + ~320G macOS | 64G 安卓 + 1G ESP + 8M NVRAM + ~146G macOS |
| `android-linux-macos` | Android + Linux + macOS（全能三系统） | ✅ | 128G 安卓 + 96G Linux + ~224G macOS | 64G 安卓 + 56G Linux + ~90G macOS |
| `linux-macos` | Linux + macOS（留 1G 安卓占位） | ✅ | 1G 占位 + 96G Linux + ~351G macOS | 1G 占位 + 56G Linux + ~153G macOS |
| `android-linux` | Android + Linux | ✅ | 128G 安卓 + ~320G Linux | 64G 安卓 + ~146G Linux |

- 如需在 Android / macOS / Linux 之间互传文件，可追加 `--shared-gib 32` 切出一个独立的跨系统 `shared_data`（exFAT）分区。
- 实验性 iPadOS（`--allow-experimental`）与研究占位 Windows ARM64（`--allow-research`，目前因无 ACPI UEFI 和 SM8750 移动驱动尚不可日常使用）详见英文架构文档 [MULTI_OS_COEXISTENCE_SPEC.md](MULTI_OS_COEXISTENCE_SPEC.md)。

---

## 1. 必做第一步：9008 只读备份与版本体检

按 [FIRST_INSTALL.md §1](FIRST_INSTALL.md#1-9008-只读备份与本机版本矩阵判定必做第一步) 进 9008（关机后**只按住音量加**插长边 USB-C 口），只读备份并留存**两份**原厂文件：
- LUN0：`gpt_main0.bin`（`0/0+6`，24,576 B）、`gpt_backup0.bin`
- LUN4：`boot_a.img`（若当前在 B 槽则备份 `boot_b.img` 与 `gpt_main4.bin`）、`vbmeta_a.img`
- 固件提取源：`vendor_a.img`、`modem_a.img`（按 [FIRST_INSTALL.md §2](FIRST_INSTALL.md#2-提取本机专有固件并核对-sha-256-指纹) 提取 10 个本机固件到 `<本地固件目录>`）

先做只读体检：

```bash
python3 scripts/elden-sign-boot.py inspect <原厂boot_a.img>
python3 scripts/elden_multiboot.py plan --gpt-main <原厂gpt_main0.bin> --inspect-only
python3 scripts/check_firmware_pins.py --fw-root <本地固件目录> --require-video --require-audio
```

> **`.259` / `.358` 锁 BL 用户前置说明**：如果 `inspect` 显示 `pubkey_sha1` 是联想 OEM 密钥（`8fcb864f...`），请先按 [FIRST_INSTALL.md §1.3](FIRST_INSTALL.md#13-关于-259--358-用户的两条路线对比) 用 `scripts/elden_resign_testkey_chain.py` 完成 Stage A（LUN4 三分区 testkey 重签并验证原厂安卓绿锁开机），然后再继续下面步骤。

---

## 2. 规划多系统分区并获取准确的 macOS 容量参数

下面以最常用的 **Android + macOS 双系统**（512GB 留 128G 安卓）为例；若是三系统把 `--preset android-macos` 换成 `--preset android-linux-macos --linux-gib 96`，若在 B 槽额外加 `--slot b --gpt4 <原厂gpt_main4.bin>`：

```bash
python3 scripts/elden_multiboot.py plan \
  --preset android-macos \
  --gpt-main <原厂gpt_main0.bin> \
  --android-gib 128 \
  --shared-gib 32 \
  --out-dir /tmp/elden-mb-plan
```

命令会打印出完整的 LUN0 分区表，并生成 `/tmp/elden-mb-plan/layout_summary.json`。记下终端里 `macos` 那一行输出的两个关键数字（也可用下面一行直接读出）：

```bash
python3 -c '
import json
lay = json.load(open("/tmp/elden-mb-plan/layout_summary.json"))
m = lay["by_name"]["macos"]
print("MACOS_DISK_SIZE_MIB =", m["macos_disk_size_mib"])
print("MACOS_PART_SECTORS  =", m["num_sectors"])
'
```

> 切勿手动拍脑袋填 `--disk-size-mib`！必须使用上面打印的 `MACOS_DISK_SIZE_MIB`（已自动扣除 UniXNU `SHNGDATA` 持久化 store 的头块与位图扇区，避免 Pitfall #74 拒挂系统盘）。

---

## 3. 组装对应容量的 macOS `disk.img` 与 `BOOT.BIN`

拿着第 2 步算出的 `MACOS_DISK_SIZE_MIB`，用预编译组装脚本（Mac 走路线 A1，Linux / WSL2-KVM 走路线 A2）生成缩容后的 macOS 系统盘与 `BOOT.BIN`。推荐顺手传入 `--user` / `--password` 或 `--recipe` 自定义开机账号密码（不再沿用上游默认 `erhai`/`yzddmr6`）：

```bash
# Mac 用户（Linux/WSL2-KVM 用户把 elden-assemble-macos.py 换成 elden-assemble-linux.py 即可）：
sudo python3 scripts/elden-assemble-macos.py \
  --prebuilt <下载的elden-prebuilt目录> \
  --upstream <打完v0.17.0补丁的onepluspad-2pro-macos目录> \
  --fw-dir <本地10个TB322FC固件目录> \
  --work /tmp/elden-mb-macos \
  --disk-size-mib <第2步的MACOS_DISK_SIZE_MIB> \
  --user <你的用户名> \
  --password <你的开机密码>
```

完成后确认以下两个文件已生成：
- `/tmp/elden-mb-macos/volumes/disk.img`
- `/tmp/elden-mb-macos/release/BOOT.BIN`
- `/tmp/elden-mb-macos/out/UniXNU.efi`

---

## 4. 把 `disk.img` 封装为多系统尺寸的 `SHNGDATA` `disk.sparse` + `disk-header.sparse`

⚠️ **关键衔接点**：单独开一个临时目录 `/tmp/elden-mb-sparse` 运行 `scripts/prepare_stage2b.py`，**不要**直接输出到下一步的多系统 `stage` 目录（否则会覆盖多系统专属的 `esp.fat`）：

```bash
python3 scripts/prepare_stage2b.py \
  --work-dir /tmp/elden-mb-sparse \
  --profile gpu_touch_wifi_usb_v017_dpuflip \
  --boot-bin /tmp/elden-mb-macos/release/BOOT.BIN \
  --unixnu-efi /tmp/elden-mb-macos/out/UniXNU.efi \
  --disk-img /tmp/elden-mb-macos/volumes/disk.img \
  --partition-sectors <第2步的MACOS_PART_SECTORS>
```

这一步会生成经 `verify_release.py` 硬门禁校验的 `/tmp/elden-mb-sparse/disk.sparse`、`disk-header.sparse` 和本机独立硬件身份 `/tmp/elden-mb-sparse/IDENTITY.BIN`。

---

## 5. 一键打包多系统全家桶（GPT + Stage 0 `boot_a` + 多系统 `esp.fat` + `macos_nvram.img`）

现在用 `scripts/elden_multiboot.py stage` 把原厂 `boot_a.img`、预编译引导包 `elden-prebuilt-boot.tar.zst`（含 `stage0.bin` / `esp-shim.bin` / `erhai-esp.fd` / `UniXNU.efi` / `Ext4Dxe.efi`）、第 3 步的 `BOOT.BIN` 和第 4 步的 `IDENTITY.BIN` 组装成最终刷机包：

```bash
# 路线 1（锁 BL 绿锁）：提供 --avb-key <AOSP_testkey_rsa4096.pem>
# 路线 2（已解锁 BL）：把 --avb-key ... 替换为 --unsigned-avb
# 注意：--preset、--android-gib、--linux-gib、--shared-gib 必须与第 2 步完全一致！
python3 scripts/elden_multiboot.py stage \
  --preset android-macos \
  --gpt-main <原厂gpt_main0.bin> \
  --prebuilt-boot <下载的elden-prebuilt目录>/elden-prebuilt-boot.tar.zst \
  --android-boot <原厂boot_a.img> \
  --avb-key <AOSP_testkey_rsa4096.pem> \
  --android-gib 128 \
  --shared-gib 32 \
  --boot-bin /tmp/elden-mb-macos/release/BOOT.BIN \
  --identity-bin /tmp/elden-mb-sparse/IDENTITY.BIN \
  --lang zh \
  --build-esp-fat \
  --out-dir /tmp/elden-multiboot-bundle

# 把第 4 步封装好的 macOS 系统盘 sparse 文件放进同一个刷机目录：
cp /tmp/elden-mb-sparse/disk.sparse /tmp/elden-mb-sparse/disk-header.sparse /tmp/elden-multiboot-bundle/
```

---

## 6. 刷前体检、`qdl -n` 空跑与单会话一次性刷写

```bash
# 1. 多系统安全红线体检（必须 0 errors）：
python3 scripts/elden_multiboot.py doctor --bundle /tmp/elden-multiboot-bundle --require-user-payloads
python3 scripts/elden_multiboot.py inspect-boot /tmp/elden-multiboot-bundle/boot-elden-multiboot-signed.img

# 2. 确认电量 >= 50%、直连电脑主板原生 USB 口（禁用 Hub），先跑 qdl -n 空跑校验：
cd /tmp/elden-multiboot-bundle
qdl -n -s ufs <prog_firehose_ddr.elf> flash_gpt0_multiboot.xml flash_stage2b_multiboot.xml

# 3. 单条命令同一次 9008 会话连续刷完 GPT + 四件套（严禁拆成两条不带 -R 的 qdl，避免 Pitfall #78）：
qdl -s ufs <prog_firehose_ddr.elf> flash_gpt0_multiboot.xml flash_stage2b_multiboot.xml
```

> 写入 `disk.sparse`（约 22 GB）耗时约 20 分钟，请勿触碰数据线。

---

## 7. 各系统首次初始化（务必按此顺序）

### 7.1 Android 侧：缩容后格式化 `userdata` 一次
- 由于原厂加密的 `sda16`（`userdata`）尾部被缩容，**首次切回 Android 前必须进一次 Android Recovery 执行 `Format data / Wipe userdata`**，让文件级加密（FBE）尾元数据对齐新的 `sda16` 结束扇区。
- Recovery 的 `Format data` **只格式化 `sda16`（`userdata`）**，不会动到 `sda17`（`macos_esp`）、`sda18`（`macos_nvram`）、`macos`、`linux_rootfs` 或 LUN4 `boot_a`。
- 切回安卓后按正常首次开机走完 ZUXOS 向导即可，后续即可随时和 macOS / Linux 互切。

### 7.2 macOS 侧：首次开机与配套工具安装
- 刷完重启后，UniXNU 启动菜单会自动弹出（或按默认倒计时进入 macOS）。
- 进桌面后，按需运行统一安装脚本安装配套小工具：
  ```bash
  bash tools/install_elden_toolkit.sh
  ```

### 7.3 Mainline Linux 侧（仅三系统 / 含 Linux 组合需要）
1. **格式化与解包 rootfs**：在 Linux 主机、已启动的 macOS/Linux 或 Recovery 中，把 `linux_rootfs` 格式化为 ext4（`mkfs.ext4 -L linux_rootfs /dev/disk/by-partlabel/linux_rootfs`），解包 `elden-linux`（Debian/Ubuntu/Phosh arm64）根文件系统，并把本机提取的 `adsp`/`cdsp`/`peach`/`bt`/`vpu35`/`novatek` 固件放入 `/lib/firmware`。
2. **写入 UniXNU 要求的 4 个内核文件**（缺任意一个 UniXNU 都会自动隐藏 Linux 菜单项）：
   ```bash
   sudo bash /tmp/elden-multiboot-bundle/linux_kit/elden-linux-prepare-boot.sh \
     <带CONFIG_EFI_STUB的Image> <initrd.img> <sm8750-lenovo-elden.dtb>
   ```
   > 注意：在 UEFI 引导下 `efifb` 会先占 `/dev/dri/card0`，因此 `drm/msm` 是 **`/dev/dri/card1`**。
3. **安装 Boot Guard 健康打卡服务**（必做！否则连续启动 Linux 2 次后 `macos_nvram` 会暂停自动启动 Linux）：
   - 在 Linux 上把上游 `tools/boot-switch/boot-switch.c` 编译为 `aarch64` 并安装到 `/usr/local/bin/boot-switch`；
   - 运行 `sudo bash /tmp/elden-multiboot-bundle/linux_kit/install-linux-boot-guard.sh` 启用 `elden-linux-boot-healthy.service`。

---

## 8. 日常系统切换与 1 分钟无损还原原厂安卓

### 8.1 怎么切换系统？
- **开机菜单选择**：开机看到 UniXNU 菜单时用音量键上下选择、电源键确认；或在开机阶段按住音量键呼出菜单。
- **在系统内命令行一键指定下次启动目标**（macOS 镜像内置 `/usr/local/bin/boot-switch`，Linux 侧按 7.3 安装后同样可用）：
  ```bash
  sudo boot-switch next android   # 下次重启直接进原厂安卓
  sudo boot-switch next macos     # 下次重启进 macOS
  sudo boot-switch next linux     # 下次重启进 Linux
  sudo boot-switch next menu      # 下次重启强制停留启动菜单
  ```
- **修改默认启动项**：也可离线更新 `unixnu.toml`：`python3 scripts/elden_multiboot.py menu set-default <esp/EFI/UniXNU/unixnu.toml> macos`。

### 8.2 不想折腾了：1 分钟无损恢复原厂单系统安卓

```bash
# （可选）从 Stage 0 混合 boot_a 里逐字节还原出原始安卓内核核对：
python3 scripts/elden_multiboot.py unhook-boot \
  /tmp/elden-multiboot-bundle/boot-elden-multiboot-signed.img \
  -o /tmp/restored-android-Image

# 9008 一键写回原厂 boot_a + 原厂完整分区表：
scripts/restore_android_boot.sh \
  --boot-img <原厂boot_a.img> \
  --restore-gpt <原厂gpt_main0.bin> \
  --gpt-backup <原厂gpt_backup0.bin>
```
恢复后进安卓 Recovery 执行一次 `Format data`，即可恢复满容量单系统原厂安卓。
