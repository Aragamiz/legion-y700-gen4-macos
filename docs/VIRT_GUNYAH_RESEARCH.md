# macOS 宿主经 Gunyah 运行虚拟机：开源进展核对与起步方案（TB322FC / elden）

> 核对日期：2026-12-29。硬件：联想拯救者 Y700 四代（TB322FC，SM8750，`elden`）。
> 范围：EL2 被原厂 Gunyah 占用时，macOS（XNU at EL1）经 Gunyah 资源管理器（RM）创建/运行子虚拟机，并为后续
> Hypervisor.framework / Virtualization.framework 兼容做前置评估。
> 结构化基线：[`config/virt_research.toml`](../config/virt_research.toml)；
> 复查脚本：[`scripts/check_virt_upstream.py`](../scripts/check_virt_upstream.py)、
> [`scripts/check_virt_port.py`](../scripts/check_virt_port.py)。

## 1. 结论

1. **路线已从“调研”推进到“可审查实现”。** 上游 `yzddmr6/onepluspad-2pro-macos` 的 PR #858（设计 #859，维护者 2026-12-27 接受）
   已在 SM8750（erhai，一加平板 2 Pro）上从 XNU 经 Gunyah RM 启动 4 vCPU / 2 GiB arm64 Linux 来宾到 shell，具备
   virtio-mmio 控制台、磁盘和网络。截至 12-29 PR 仍为 open、mergeable，`dev` 分支尚未合入 `drivers/soc/virt`。
2. **对 TB322FC 来说，起步动作是移植和验证 PR #858，而不是重写 Gunyah 驱动或先做 Hypervisor.framework 兼容。**
   PR 的改动约 3300 行，绝大部分是通用代码（HVC/RM 传输、VM 生命周期、virtio 设备、VMM、FDT 生成）；板级差异只有
   模块清单、驱动分组、内核保留项和启动器 FDT 节点转交。
3. **唯一未定的硬门槛仍是联想固件 RM 是否接受同一建 VM 序列。** elden 主线 Linux 在 2026-10-24/25 曾把 RM 通道走到
   `/dev/gunyah` 与 `GUNYAH_CREATE_VM`，但 `VM_INIT` 恒返回 `0xA MEM_INVALID`，随后裁决停止该线。PR #858 使用的是
   更接近 AOSP 6.6 的顺序（`MEM_LEND + VM_CONFIG_IMAGE + VM_INIT + VM_START`，不单独发
   `SET_FIRMWARE_MEM/SET_DEMAND_PAGING/SET_ADDRESS_LAYOUT`，不做 SCM 内存归属），与旧 harness 的请求形态未必相同；
   这是最便宜、最值得先跑一次的对照实验。
4. **Hypervisor.framework / Virtualization.framework 兼容不在 #858 范围内，也不应是第一步。** 现成资产是
   `TongHuaQWQ/UniXNU-Gunyah` 的 `libGunyahHV` 与 `libGunyahVZ`（SM7675，仅覆盖子集且绑定其 kext）；
   `Droid-VM/gunyah-kvm-bridge`（KVM API over Gunyah）和 `AnyLaySys/qemu-gunyah`（QEMU `-accel gunyah`）是后续
   做“应用不改”或“改 QEMU”两条路线的参照。

## 2. 核对方法

- 只读检查 GitHub API 与仓库原文：仓库头信息、分支头 SHA、PR 文件与提交列表、issue 正文与评论、README。
- 只读本地仓库：`legion-y700-gen4-macos`（本仓，v1.0.0-elden 补丁系列）、同工作区参考克隆与
  `lenovo-legion-y700-gen4-tb322fc-elden-linux` 的 Gunyah 报告（`kernel/virtualization/archive/20261219-reports-old/`）。
- 本轮未做任何真机实验，因此不写 `config/experiments.jsonl`；`config/virt_research.toml` 只记录可复查的上游快照。

## 3. 开源项目最新状态（2026-12-29）

| 项目 | 最新状态 | 可复用什么 | 与 TB322FC 的关系 / 限制 |
|---|---|---|---|
| `yzddmr6/onepluspad-2pro-macos` PR #858 / 设计 #859 / 任务 #500 | PR open、mergeable；5 commits、48 files、+3316/-71；设计 12-27 接受；合入排在 0.17.1 之后；`dev` 尚无 `drivers/soc/virt` | XNU 宿主 Gunyah VM：`boot/darwin` 转交 40 字节 RM 节点、`drivers/soc/virt/Sm8750Gunyah`、`userland/virt/erhai-virt`、`IOUserEthernet` 保留、主机测试 | **首选蓝图**。只验证了 erhai（SM8750）；不含 HVF/VZ、GPU、vsock/9p、macOS/Windows 来宾、暂停迁移；elden 需要移植与 RM 门复测 |
| `TongHuaQWQ/UniXNU-Gunyah` | 12-22 最新：`Gunyah-VK` Vulkan-over-vsock、virtio-gpu 2D、`gunyah-vfkit`、`uke-docker` | `UkeGunyahProbe/Service` kext、`hv-compat/libGunyahHV`、`vz-compat/libGunyahVZ`、`uke-vmm`、`uke-docker`、guest Linux 6.12 配置 | 唯一现成的 HVF/VZ 风格兼容参考；SM7675 专用（SCM `MP_ASSIGN` + 2 GiB pseudo-CMA 的 XNU 补丁）；`hv_vcpu_set_reg` 启动后仅 MMIO 写回可用、无动态 `hv_vm_unmap`、无 `VZMacOSBootLoader`、无暂停/恢复 |
| `TongHuaQWQ/UniXNU-uke-macOS` | 12-28 最新；16 KiB 页原生 macOS；把 `UkeGunyahService` ABI v2（`gunyah-probe=1`，16 KiB 宿主→4 KiB Linux SMP）列为已硬件验证 | 16 KiB 设备仓库与内核集合如何集成 Gunyah VMM | 仅作集成参考；Gunyah 实现仍在 UniXNU-Gunyah |
| `Droid-VM/gunyah-kvm-bridge` | 12-23 初始提交；`gunyah_kvm.ko` 提供 `/dev/kvm` 兼容接口 | vGICv3/timer/PSCI/MSI-MBI/irqfd/ioeventfd/内存热插拔语义表；证明未改 QEMU `-accel kvm`、crosvm 可在 Gunyah 上跑 | 测试过 SM8750 + 6.6 内核；仅 Linux 内核模块，不能直接在 XNU 加载；是后续“类 HVF/KVM 接口”的语义清单与坑表来源 |
| `AnyLaySys/qemu-gunyah` | 12-16 最新；QEMU 10 分支 `-accel gunyah`；Android 用 `/dev/gunyah`，Windows 用 `\\.\Gh` 驱动 | QEMU Gunyah accelerator（MMIO/退出处理、virtio-blk/gpu/net/input/snd 设备模型） | 说明 hypercall 层可在任意 EL1 上下文使用；尚无 macOS 宿主后端。未来“给 QEMU/Android Emulator 写 Gunyah 后端”路线的参照 |
| `Droid-VM/crosvm` + `Droid-VM/edk2-gunyah` | 12-27 最新；`edk2-gunyah` README 把 Lenovo Y700 Gen4（`tb322fc`，SM8750）列为 tested platform | crosvm `--hypervisor gunyah` 与 Gunyah EDK2 固件 | 证明 tb322fc 的 Gunyah 在 Android 厂商栈下可跑来宾；依赖厂商内核/root，不是 macOS 组件 |
| `yzddmr6/GunyahVM` | 11-30 最新；支持设备表只有小米平板 8 Pro、一加平板 2 Pro | Linux 宿主上的 crosvm 调用、来宾内核与 macOS 来宾创建流程 | 对 tb322fc 的 macOS 宿主路线是参考，不是现成方案 |
| `quic/gunyah-resource-manager` / 上游 Linux | RM 公开头文件可查（`MEM_DONATE/LEND/SHARE/APPEND/RECLAIM`、`VM_SET_FIRMWARE_MEM/DEMAND_PAGING/ADDRESS_LAYOUT`）；`torvalds/linux` 仍无 `drivers/virt/gunyah`（12-29 复核） | RM 消息号与结构权威定义 | 上游合入无时间表；本机固件 RM 一代是否与公开参考一致需实测 |

### 3.1 PR #858 / 设计 #859 的要点

- **启动链**：`boot/darwin/ErhaiMemoryFdt.c` 从固件 FDT 的 `/hypervisor` 子节点取 `compatible = "gunyah-resource-manager"` 的
  `reg`（16 字节：tx/rx capability ID）与 `interrupts`（24 字节），共 40 字节；`DarwinLoader.c` 写入 ADT
  `/chosen/gunyah-resource-manager`。kext 从该属性读取。
- **驱动**（`drivers/soc/virt/Gunyah{Abi,Rm,Machine}.cpp`、`Sm8750Gunyah.cpp`、`Sm8750GunyahClient.h`）：
  - HVC：`0xc6008000`（IDENTIFY）、`0xc6008012`（BELL_SEND）、`0xc600801b/1c`（MSGQ_SEND/RECV）、`0xc6008065`（VCPU_RUN）。
  - RM 消息：`MEM_LEND 0x51000012`、`MEM_SHARE 0x51000013`、`MEM_RECLAIM 0x51000015`、`MEM_APPEND 0x51000018`；
    `VM_ALLOC_VMID 0x56000001`、`VM_DEALLOC_VMID 0x02`、`VM_START 0x04`、`VM_STOP 0x05`、`VM_RESET 0x06`、
    `VM_CONFIG_IMAGE 0x09`、`VM_INIT 0x0b`、`VM_GET_HYP_RESOURCES 0x20`、`VM_GET_VMID 0x24`。
  - 来宾内存：`cpm_allocate()` 取连续物理块（2 MiB 优先、最小 64 KiB），不映射进内核；按段 `MEM_LEND` 为一个 memparcel；
    全部 VM 合计不超过物理内存一半。
  - 共享区：单段 4 MiB（`SM8750_GUNYAH_SHARED_LABEL = 0x53484d31`，“SHM1”）`MEM_SHARE` 给来宾；PR 描述提到 RM 拒绝了
    约 1000 段的碎片共享区，因此驱动保留一整块。
  - 启动：`VM_CONFIG_IMAGE`（`auth = 0`，`imageBytes = 0`，带 DTB 偏移/长度）→ `VM_INIT` → `VM_GET_HYP_RESOURCES`
    → `VM_START`；不调用 SCM 改内存归属（erhai 的 Ubuntu 内核同样没开 `CONFIG_GUNYAH_QCOM_PLATFORM`）。
  - vCPU：每个 vCPU 是一个用户线程，在 `VCPU_RUN` 中运行；MMIO 读写/睡眠/下电作为退出事件交给 `erhai-virt`。
  - 中断：RM 队列中断（SPI）与 vCPU 中断都经 `armcpu_spi_attach/distribute` 挂接；vCPU 线程等待前把中断路由到当前 CPU。
  - 电源/空闲：睡眠时屏蔽来宾中断并停用空闲延迟限制；有 vCPU 运行及之后 10 ms 内宿主空闲只进 WFI（复用 `UfsCpuQos` 机制）。
  - 生命周期：仅 root 可打开 user client；进程退出/被杀走与 Linux `_gunyah_vm_put` 相同的 `STOP → RESET → MEM_RECLAIM → DEALLOC_VMID`；
    RM 未归还的内存保持锁定不还给系统。
- **VMM**（`userland/virt/erhai-virt.c` + `Devices.h`、`GuestTree.h`、`Virtio.h`）：virtio-mmio 控制台、磁盘、vmnet 网络；
  16 KiB 页进程适配（共享区按 2 MiB 对齐、经 `IOConnectMapMemory64` 映射）。
- **验证**：4 vCPU / 2 GiB 来宾进 shell；20/20 开关机；10/10 强杀 VMM 后内存可回收；10/10 空闲来宾睡眠唤醒、
  6/6 满载来宾睡眠唤醒；可启动 4 GiB / 6 GiB 来宾；sysbench CPU（5 s）中位数 14754 vs 同机 Ubuntu GunyahVM 15639（约 94%）；
  4 KiB 随机读 19.9k vs 18.3k IOPS；空闲来宾整机电池 1.48 W vs 无来宾 1.45 W；16 KiB 页进程做了简单验证。
- **明确不在范围**：Hypervisor.framework / Virtualization.framework 兼容、macOS/Windows 来宾、GPU、vsock 与目录共享、
  来宾挂起/迁移。PR #859 评论区已有 AndroMeld（`VZVirtualMachine.isSupported == false`）与 Android Emulator
  （`hv_vm_create` → `hv_trap` → `SIGSYS`；`kern.hv_support` 不存在）的实机日志，但维护者尚未开后续 issue。

## 4. TB322FC 的缺口与移植清单

### 4.1 本仓现状

- `boards/elden/modules.toml` 没有 `Sm8750Gunyah`；`patches/v1.0.0-elden/series` 只有 8 份板级补丁，不含
  `drivers/soc/virt` 或 `userland/virt`。
- 本仓基线是上游 `4c19514f`（v1.0.0）；PR #858 基于新的 `dev`（核对时 `c19de4b5`）。合并前需要把上游往前
  rebase，或在合入后把 8 份 elden 补丁重放到新上游。
- 现有 `refs` 里的 `onepluspad-2pro-macos` 克隆停在旧提交，只能读旧版本；不要作为最新依据。

### 4.2 必须核对的两个 elden 特有门槛

1. **固件 RM 序列**：先按 #858 的精确顺序重测。若仍 `VM_INIT = 0xA`，下一步才是复用 `UniXNU-Gunyah` 的
   `Sm7675Scm.h`/SCM `MP_ASSIGN` 代码（elden 厂商 `gh_rm_drv.ko` 也带 `gh_feature_use_scm_assign` 特性）。
   另外，`Droid-VM/edk2-gunyah` 在 tb322fc 的 Android 厂商栈上的 tested 记录说明固件本身允许子 VM，
   旧结论“固件拒绝”并非最终定论。
2. **启动器 FDT 是否已含 `/hypervisor` 节点**：stock Android 的 live FDT 里有；elden 主线 Linux 自己那份 DTB 没有，
   当年靠外置 `dtbo.ko` 调 SIP `0x02000609` 取 hyp boot info，再把 DTBO[0] 用 `of_overlay_fdt_apply` 合并进来。
   macOS 的 `DarwinLoader` 如果拿到的 FDT 已带该节点（ABL 合并过），40 字节提取可直接工作；否则需要在 UEFI/启动器里
   复用同一个 SIP → HBI → DTBO 流程，只需几十行。

### 4.3 移植落点（对应 PR #858）

| PR #858 改动 | elden 侧动作 |
|---|---|
| `boot/darwin/{ErhaiMemoryFdt.c,DarwinLoader.c}` 转交 RM 节点 | 在现有 elden 启动器里加等价提取/转交；确认 FDT 来源；必要时加 SIP 0x02000609 DTBO 兜底 |
| `drivers/soc/virt/*` | 原样复用；`boards/elden/modules.toml` 增加 `Sm8750Gunyah`；`boards/elden/` 名称与固件 pin 核对 |
| `userland/virt/erhai-virt.c` 等 | 原样复用/改名；`userland/` 构建接入 elden 的 `tools/build` |
| `tools/build`、`tools/build-support/drivers.py` 的 `virt` 组 | 在本仓 `patches/v1.0.0-elden` 的 build-tools 补丁中加同名 `virt` 组 |
| `kernel/config/desktop-kc-keep.txt` 的 `IOUserEthernet` | 本仓 `01-board-and-pins.patch` 已为 USB 网卡保留了该项，无需重复添加 |
| 主机测试 | 复用 #858 的 `drivers/soc/virt/tests/abi_host.cpp` 与 `userland/virt/tests/*`，或按其断言加本仓 `tests/` 包装 |

## 5. Hypervisor.framework / Virtualization.framework 兼容评估

- **为什么不在第一阶段**：`hv_vm_create`/`hv_vcpu_run` 是 XNU 自己控制 EL2/stage-2/vGIC 的 API；Gunyah Proxy-VM 启动后
  vCPU 上下文固定，仅支持 MMIO 写回；没有 `hv_gic_*` 那套内核内 GICv3。先让 Gunyah VM 底座稳定，才有东西可兼容。
- **现有资产边界**：
  - `libGunyahHV`：仅有 `hv_vm_create`、`hv_vm_map/unmap`、`hv_vcpu_create/run`、X0/X1/PC 寄存器读写和 MMIO 退出；
    不是完整 HVF，也未验证过 QEMU/UTM。
  - `libGunyahVZ`：进程内 ObjC 翻译层，覆盖 `VZVirtualMachine`、`VZVirtualMachineConfiguration`、`VZLinuxBootLoader`、
    virtio 块/网络/文件系统/控制台/socket/图形、delegate 等子集；不支持 `VZMacOSBootLoader`、暂停/恢复；不是系统
    `Virtualization.framework` 的替代品，闭源应用注入仍需额外工作。
  - `Droid-VM/gunyah-kvm-bridge`：完整的 KVM ioctl 语义清单与可运行实现（Linux），可当“HVF 需要哪些语义”的对照表。
  - `AnyLaySys/qemu-gunyah`：QEMU `-accel gunyah` 现成实现；与“内核 HVF API 映射”相比，这条路线只需改 QEMU/模拟器，
    不碰 Apple 接口，是后续更可控的备选。
- **两条候选路线**（PR #859 评论里由贡献者提出，均未调研）：① 在内核里提供 HVF 需要的接口并转到 Gunyah；
  ② 给 QEMU 或 Android Emulator 写 Gunyah 后端；VZ 还涉及 `VZVirtualMachine.isSupported` 和虚拟机 XPC 服务，需单独评估。

## 6. 建议的起步阶段与放行判据

1. **主机侧（零设备）**：等 #858 合入或跟踪其分支；先读 `drivers/soc/virt/*`、`userland/virt/*`、`boot/darwin` 三处；
   按第 4.3 节列出 elden 移植补丁清单；在 GitHub 上开 design issue，附本文件、#858/#859 链接与 AndroMeld/Android Emulator 日志。
2. **第一个设备窗（只读 + 最小 VM）**：启动器确认拿到 `gunyah-resource-manager` 节点 40 字节；运行
   `python3 scripts/check_virt_port.py --tree <elden-source-tree>` 看清单；然后按 #858 的序列创建 1 vCPU / 512 MiB 来宾到串口 shell。
   放行判据：`VM_START == 0`、guest 打印启动日志、VMM 退出后 `MEM_RECLAIM` 与 `DEALLOC_VMID` 成功、宿主锁定内存回到基线。
3. **第二个设备窗（对齐 #858 的验收）**：4 vCPU / 2 GiB，virtio 磁盘 + 网络，跑 20 次开关机 / 10 次强杀 / 睡眠唤醒，
   并与同机 Ubuntu GunyahVM 做 sysbench/fio 对照。完成后更新 `config/experiments.jsonl` 与 roadmap。
4. **之后**：Docker-in-guest（先复用 #858 的 vmnet 网络 + SSH/Unix socket，或参考 `uke-docker` 的 CLI/端口转发）；
   再评估 HVF/VZ 或 QEMU Gunyah 后端。GPU、vsock/9p、Windows 来宾不在近期范围。

## 7. 复跑与维护

```bash
# 离线校验基线文件
python3 scripts/check_virt_upstream.py --offline

# 联网核对上游最新状态（需要 gh 已登录或 GITHUB_TOKEN）
python3 scripts/check_virt_upstream.py

# 有变化时退出码 1，便于 CI 或人工巡检
python3 scripts/check_virt_upstream.py --strict

# 检查本仓（补丁模式）或完整源码树（--tree）还缺哪些移植落点
python3 scripts/check_virt_port.py
python3 scripts/check_virt_port.py --tree /path/to/elden-source-tree --strict

# 脚本自测
python3 -m unittest discover -s tests -p 'test_virt_research.py'
```

改动上游基线时只更新 `config/virt_research.toml` 中的 `watch` 项与本文件的日期；每次设备验证按仓库门禁追加
`config/experiments.jsonl`。复跑脚本只读 GitHub API，不会修改任何仓库。

## 8. 参考链接

- PR #858：<https://github.com/yzddmr6/onepluspad-2pro-macos/pull/858>
- 设计 #859：<https://github.com/yzddmr6/onepluspad-2pro-macos/issues/859>
- 任务 #500：<https://github.com/yzddmr6/onepluspad-2pro-macos/issues/500>
- UniXNU-Gunyah：<https://github.com/TongHuaQWQ/UniXNU-Gunyah>
- UniXNU-uke-macOS：<https://github.com/TongHuaQWQ/UniXNU-uke-macOS>
- gunyah-kvm-bridge：<https://github.com/Droid-VM/gunyah-kvm-bridge>
- qemu-gunyah：<https://github.com/AnyLaySys/qemu-gunyah>
- edk2-gunyah：<https://github.com/Droid-VM/edk2-gunyah>
- crosvm（DroidVM）：<https://github.com/Droid-VM/crosvm>
- GunyahVM：<https://github.com/yzddmr6/GunyahVM>
- Gunyah resource manager：<https://github.com/quic/gunyah-resource-manager>
- 本仓 elden-linux 对照：<https://github.com/xiaquwan1001/lenovo-legion-y700-gen4-tb322fc-elden-linux>
