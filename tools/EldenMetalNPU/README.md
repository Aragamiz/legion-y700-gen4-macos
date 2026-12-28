<!-- SPDX-License-Identifier: BSD-2-Clause-Patent -->
# Y700 Gen 4 的 TurnipMetal 统一计算实验

本目录适配 `migration/v1.0.0-elden` 的独立 TurnipMetal 源码。Elden 上游 `4c19514fc7847b5dd0d81e6828c0347e28923fb3` 在 `pins/turnipmetal.lock.toml` 固定 [TurnipMetal](https://github.com/yzddmr6/TurnipMetal/tree/ccfdb6065efaf92800ea349ca9f4d16937202f92) 的 `ccfdb6065efaf92800ea349ca9f4d16937202f92`，Mesa 为 `410402205e4a54f6b596f30afbfa48903b2a574b`。实验驱动只在单个进程中加载。系统驱动、启动镜像、默认补丁序列和应用二进制均保持原样。

## 适配范围

* [驱动补丁](runtime/v1.patch) 按 v1 的 `StageArguments::Rest` 写入参数表，处理 imageblock 的共享内存边界。遇到动态步长、tile、间接区域、非串行编码器或在提交时遇到回调、等待、信号、显示表面，会保留原始矩阵网格。普通包和参考包只使用 [SDK 声明适配](runtime/sdk.patch)。
* 单个默认逻辑设备。以可验证的缓冲区布局、步长、绑定权限和网格范围筛选候选。支持 FP16 或分块 Q8 的矩阵乘、FP16 权重批量乘与广播、向量点积与归约、能写作矩阵乘的展开卷积。任意着色器的计算语义不能由参数布局证明。首次比对全部候选输出，随后比对重叠区域和检查有限值，失败时恢复完整 GPU 计算。重叠校验不能发现所有非重叠区域的语义变化。
* [队列](runtime/Queue.inc) 以四个 4 MiB 槽提交有效的 32×32 数据块，分别测量 GPU、DSP、转换、排队与等待。相邻网格须同编码器、输入相同、无写入冲突且持有连续的队列使用权才复用转换结果。后续写回依赖 GPU 队列顺序。批量乘按独立输出平面分工，每波最多四个平面。DMA 共享区免去 CPU 中转，仍有格式转换、片上存储搬运、缓存维护和同步成本。
* [向量路径](runtime/Vector.inc) 用原网格校验同一 GPU 上的替代归约。仅在 `ELDEN_VECTOR_AUDIT=1` 时额外测 HMX，保留 GPU 原结果。该开关只能用于诊断。没有按应用名、模型名、函数名或固定矩阵清单选择路径。

## 信号处理器与内核

本目录还包含内核、DSP 模块和用户态服务的源码。它们是可选的诊断构建，默认的八个板级补丁和启动配置保持原样。上游 CDSP 代码依赖、许可与版本见 [NOTICE](../../NOTICE)。[硬件档案](HARDWARE.md) 汇总 v0.17 下的实验及负结果。**当前 v1 已通过离线构建和主机测试，尚未验证整机启动、睡眠唤醒或推理性能。**

| 组件 | 职责 |
| --- | --- |
| [内存布局检查](../../scripts/check_cdsp_layout.py)、[传感器窗口](native/SensorWindow.h) | 按固件段的内存跨度检查重叠，分别管理传感器 IOVA 和 CDSP 物理保留区 |
| [内核入口](native/SensorClient.inc)、[硬件调用](native/CdspProbe.cpp) | 受限客户端、传感器延迟启用、固定方法、退出及错误处理 |
| [进程与模块](native/UserPd.h)、[传输](native/UserTransport.inc) | 核对本机工厂 shell 摘要，限定文件服务、映射权限与 FastRPC 请求 |
| [共享页](native/DmaBuffer.inc)、[生产者](native/ResidentQueue.inc)、[消费者](native/QueueDSP.inc) | 管理四槽共享区、序号、有效块、缓存一致性与结束排空 |
| [HVX 运算](native/mix.c)、[矩阵内核](native/matrix.c)、[HMX 指令](native/hmx.S) | 向量混合、滤波和半精度矩阵分块 |
| [矩阵服务](runtime/broker.cpp)、[Metal 传输](runtime/Hybrid.inc)、[Core ML 自定义层](runtime/CustomLayer.inc) | 固定协议的本地服务、普通应用测试、同步 DMA 对照和验证 |

### 从干净的 v1 源码生成队列实验

从本目录执行。上游目录应是未打板级补丁的原始 Git 检出，提交必须为 `4c19514fc7847b5dd0d81e6828c0347e28923fb3`。默认使用本仓库的 [协议与 SCM 补丁](native/cdsp-support.patch) 和 [硬件辅助代码](native/CdspHardware.inc)，不需要下载单独的 PR。两者来自 [snwct 的 #510](https://github.com/yzddmr6/onepluspad-2pro-macos/pull/510) 固定版本，保留了本机所需部分，增加映射检查和错误清理。使用 Python 3.11 以上、支持 V79 的 LLVM 与 ld.lld，可分别通过 `LLVM_BIN` 和 `HEXAGON_LD` 指定。

```sh
python3 -B native/stage.py "$UPSTREAM" "$OUT/queue" --queue
bash native/check.sh "$OUT/queue"
bash native/check-arm64e.sh "$OUT/queue"
bash build.sh "$OUT/queue"
bash runtime/check.sh
bash runtime/build.sh
```

如需核对来源，可将原始差异文件作为额外的位置参数插入源目录与新输出目录之间。脚本只接受提交 `53c686a6b673e1479d9b1296edbf9a1bf57986ce` 对应的差异文件，SHA-256 为 `8f2c1ea8f94b10b6b0ba2e23e86227a986da725690dba858022eaef9a8864ef8`。这个路径会重新提取硬件代码，并校验其与内置版本的摘要一致。

[生成脚本](native/stage.py) 从指定提交导出临时目录，顺序应用 [板级补丁](../../patches/v1.0.0-elden/series)，复制本仓库板级文件，检查 TurnipMetal 固定版本，再加入隔离和计算代码。未传选项时只生成传感器隔离测试。单独使用 `--caps`、`--mix`、`--hmx`、`--shared-dma` 或 `--queue` 可逐级生成能力查询、HVX、矩阵服务、单槽共享或常驻队列，分别指定新的输出目录。

如有从自有设备取得的拆分固件目录，可将其作为第二个参数传给 `native/check.sh`。主机检查加载段、元数据和地址冲突，不能确认设备端认证。工厂 shell 的 SHA-256 由 [配置](../../config/elden_config.toml) 固定，同时由 [发布检查](../../scripts/verify_release.py) 核对。仓库不含固件、预编译内核、模型或私有密钥。

[离线重链接](native/relink.py) 只接受与设备和源树匹配的本地组装目录、头文件及基准摘要，要求先复现原始内核集合，再替换传感器和 ADSP 对象。工具依赖本机 SDK 和构建目录布局，不会刷写设备。本轮仅校验 v1 的对象和传感器 ABI，未在完整 v1 组装目录执行此步骤。旧版镜像不可代替 v1 基准。

### 运行时与回归

* 无 DSP 时先用 `probe metal` 和 `probe loopback` 检查本机 Metal 和协议。诊断内核不自动启用传感器映射。必须先恢复并核对已知可启动的下一次启动项，再在专用机使用 `probe arm-sensors`，确认隔离、传感器服务和故障状态后才能执行能力或运算测试。
* `--hmx` 构建可通过受限时长的 `elden-matrixd 300` 和本地套接字做对照。显式选择实验驱动和计算模式、未启用共享 DMA 时使用矩阵服务。`ELDEN_SHARED_DMA=1` 对应单槽诊断内核，再加 `ELDEN_RESIDENT=1` 对应四槽诊断内核。三种路径互斥，不要同时运行代理服务和直接 DMA。跨进程服务只传固定计算请求，不向普通客户端开放 DMA 描述符。
* `runtime/models.py build` 和 `runtime/program.py` 使用本地 coremltools 生成测试模型。借助 `bash runtime/verify.sh` 及其 `--standard`、`--mps` 选项检查显式计算、错误隔离和普通客户端没有被旧逻辑接管。系统服务的安装、升级、移除脚本只供单独审核，不在构建、测试或打包时执行。
* 可选 [Adreno 调度补丁](runtime/adreno.patch) 用 `python3 -B runtime/adreno.py "$MESA" "$MESON" "$ADRENO" "$OUT/rebuilt" --ar "$LLVM_AR"` 单独构建。要求匹配的 Darwin Mesa 源码、可信的驱动构建目录和同一次构建的归档。只替换命令编码对象，再用生成的 libadreno.a 构建实验驱动。

## Metal 驱动构建和验证

从本目录执行。环境变量分别指向上述 TurnipMetal 原始源码根、全新的输出父目录、匹配的 Mesa include 目录和同版 arm64e 后端归档 libadreno.a。使用 macOS 27 SDK。脚本核对驱动、后端源码、ABI 头和构建器的 SHA-256，复制到输出目录再应用补丁。外部归档及已安装编译器的版本由构建环境保证。

```sh
bash runtime/check.sh
bash runtime/build.sh
python3 -B runtime/driver.py "$TURNIP" "$OUT/experiment" "$MESA_INCLUDE" "$ADRENO" --simdgroup-trial
python3 -B runtime/driver.py "$TURNIP" "$OUT/reference" "$MESA_INCLUDE" "$ADRENO" --reference
python3 -B runtime/driver.py "$TURNIP" "$OUT/normal" "$MESA_INCLUDE" "$ADRENO" --candidate
```

三个 arm64e 驱动已离线编译链接，主机侧 ASan、UBSan 和测试探针编译通过。**v1 尚未实机验证。** v1 GPU 接口版本为 2，旧版为 1。请勿把两版驱动、编译器或内核混用。需要使用上文的诊断构建提供 `ELDEN_QTILES`。硬件档案 #154 的成绩来自旧 GPU ABI。

## 匹配诊断系统上的复测

专用实验机需要相同版本的 GPU 驱动栈、带四槽队列和 `ELDEN_QTILES` 的受限诊断内核及 DSP 模块，并独占队列。只在受信任、由 root 持有且其他用户不可写的临时目录运行。将已签名的 experiment/trialdriver、build 下的选择器及探针、runtime/bench.sh、原版 stock 目录及校验清单 hashes 和自备模型放入该目录。不要对桌面进程、MPS 或全局环境打开实验能力。先执行独立 DMA 往返检查。两组必须使用同一个 trialdriver，按 GPU、并行、并行、GPU 交错，分别记录进程耗时、各轮速度和队列事件。

```sh
ELDEN_RESIDENT=1 ./dmaprobe
(
  export ELDEN_RESIDENT=1 ELDEN_SHARED_DMA=1
  for mode in gpu parallel parallel gpu; do
    bash bench.sh "$mode" m.gguf 512 3
    bash bench.sh "$mode" m.gguf 0 3 32
    for exe in './gridprobe --bench' ./convprobe ./planeprobe ./vectorprobe; do
      env DYLD_INSERT_LIBRARIES="$PWD/select.dylib" ELDEN_COMPUTE_PROFILE="$mode" $exe
    done
  done
)
ELDEN_RESIDENT=1 ./dmaprobe stop
```

用 [检查器](runtime/check_queue.py) 对单次运行的标准错误和对应内核抽样执行 `python3 -B runtime/check_queue.py parallel run.log --kernel kernel.log`。常规 GPU 或没有 NPU 投递的生成测试用 `gpu`。独立故障探针 `./gridprobe` 和 `./planeprobe` 故意改变运算，预期日志含一次拒绝，必须另验所有输出。对照 `ELDEN_REPACK=1` 禁用输入复用，`ELDEN_NO_BATCH=1` 关闭批量分工，均不改变应用。
