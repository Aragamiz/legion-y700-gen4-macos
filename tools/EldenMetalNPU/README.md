<!-- SPDX-License-Identifier: BSD-2-Clause-Patent -->
# Y700 Gen 4 的 TurnipMetal 统一计算实验

本目录适配 `migration/v1.0.0-elden` 的独立 TurnipMetal 源码。Elden 上游 `4c19514fc7847b5dd0d81e6828c0347e28923fb3` 在 `pins/turnipmetal.lock.toml` 固定 [TurnipMetal](https://github.com/yzddmr6/TurnipMetal/tree/ccfdb6065efaf92800ea349ca9f4d16937202f92) 的 `ccfdb6065efaf92800ea349ca9f4d16937202f92`，Mesa 为 `410402205e4a54f6b596f30afbfa48903b2a574b`。实验驱动只在单个进程中加载。系统驱动、启动镜像、默认补丁序列和应用二进制均保持原样。

## 适配范围

* [驱动补丁](runtime/v1.patch) 按 v1 的 `StageArguments::Rest` 写入参数表，处理 imageblock 的共享内存边界。遇到动态步长、tile、间接区域、非串行编码器或在提交时遇到回调、等待、信号、显示表面，会保留原始矩阵网格。普通包和参考包只使用 [SDK 声明适配](runtime/sdk.patch)。
* 单个默认逻辑设备。以可验证的缓冲区布局、步长、绑定权限和网格范围筛选候选。支持 FP16 或分块 Q8 的矩阵乘、FP16 权重批量乘与广播、向量点积与归约、能写作矩阵乘的展开卷积。任意着色器的计算语义不能由参数布局证明。首次比对全部候选输出，随后比对重叠区域和检查有限值，失败时恢复完整 GPU 计算。重叠校验不能发现所有非重叠区域的语义变化。
* [队列](runtime/Queue.inc) 以四个 4 MiB 槽提交有效的 32×32 数据块，分别测量 GPU、DSP、转换、排队与等待。相邻网格须同编码器、输入相同、无写入冲突且持有连续的队列使用权才复用转换结果。后续写回依赖 GPU 队列顺序。批量乘按独立输出平面分工，每波最多四个平面。DMA 共享区免去 CPU 中转，仍有格式转换、片上存储搬运、缓存维护和同步成本。
* [向量路径](runtime/Vector.inc) 用原网格校验同一 GPU 上的替代归约。仅在 `ELDEN_VECTOR_AUDIT=1` 时额外测 HMX，保留 GPU 原结果。该开关只能用于诊断。没有按应用名、模型名、函数名或固定矩阵清单选择路径。

## 构建和验证

从本目录执行。环境变量分别指向上述 TurnipMetal 原始源码根、全新的输出父目录、匹配的 Mesa include 目录和同版 arm64e 后端归档 libadreno.a。使用 macOS 27 SDK。脚本核对驱动、后端源码、ABI 头和构建器的 SHA-256，复制到输出目录再应用补丁。外部归档及已安装编译器的版本由构建环境保证。

```sh
bash runtime/check.sh
bash runtime/build.sh
python3 -B runtime/driver.py "$TURNIP" "$OUT/experiment" "$MESA_INCLUDE" "$ADRENO" --simdgroup-trial
python3 -B runtime/driver.py "$TURNIP" "$OUT/reference" "$MESA_INCLUDE" "$ADRENO" --reference
python3 -B runtime/driver.py "$TURNIP" "$OUT/normal" "$MESA_INCLUDE" "$ADRENO" --candidate
```

三个 arm64e 驱动已离线编译链接，主机侧 ASan、UBSan 和测试探针编译通过。**v1 尚未实机验证。** v1 GPU 接口版本为 2，旧版为 1。请勿把两版驱动、编译器或内核混用。这里仅移植 Metal 用户态及共享头，不包含匹配的 Sm8750Sensors 诊断内核和 V79 模块。标准系统无法提供 `ELDEN_QTILES`。旧版 #151 的硬件成绩只能用于比较实现思路。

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
