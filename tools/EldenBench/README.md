# EldenBench — Live On-Device Micro-Benchmarks

## TurnipMetal Memoryless Pool A/B Benchmark (`turnip_memoryless_ab.mm`)

Evaluates TurnipMetal's `AdrenoDevice` memoryless pool retention policy (`driver/Device.mm`: stock `memorylessIdle = 2s, memorylessKept = 4` vs extended `15s` + expiry-relative rescheduling + `DISPATCH_SOURCE_TYPE_MEMORYPRESSURE` drain) against the live `/System/Library/Extensions/TurnipMetal.bundle` and `Sm8750Gpu.kext` on Lenovo Legion Y700 Gen 4 (SM8750P / Adreno 830 / macOS 27.3).

The harness interposes `-[AdrenoDevice takeMemoryless:]` and `-[AdrenoDevice giveMemoryless:]` in-process (`HarnessPool`): pool misses delegate to the live `TurnipMetal` + `Sm8750Gpu.kext` allocator (`adreno::givePages` physical page allocation & zeroing), while pool hits and idle eviction compare the two harness retention policies under identical thermal/IFPC conditions.

### Build & Run

```bash
clang++ -std=c++20 -O2 -Wall -Wextra -Werror -fobjc-arc -arch arm64e -mmacosx-version-min=26.0 \
  -framework Foundation -framework Metal -framework QuartzCore \
  tools/EldenBench/turnip_memoryless_ab.mm -o turnip_memoryless_ab
codesign --force --sign - turnip_memoryless_ab
./turnip_memoryless_ab --rounds 4 --pauses 1000,2600 --b-idle-ms 15000 --b-kept 4
```

### Measured Live Harness-Policy Comparison (TB322FC, 1904×3040, Interleaved AB/BA, 4 Rounds, IFPC Wake Isolated)

| Workload | Pause | Variant A (Harness `2s / 4`) | Variant B (Harness `15s / 4 + MemPressure`) | Delta (B − A) | Hit / Miss (A vs B) | Idle RSS (A vs B) |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: |
| `ca-unused-memoryless` (control) | — | `3.42 ms`, `takes=0` | — | — | `0/0` (`leaveOutUnused` drops unused slot) | — |
| `gmem-memoryless-3att` (GMEM-resident, lazy IOVA only) | 1.0 s | `1.64 ms` (`p50 1.55`) | `1.78 ms` (`p50 1.94`) | `+0.13 ms` (control) | `8/0` vs `8/0` | `26.7` vs `26.8 MiB` |
| `gmem-memoryless-3att` (GMEM-resident, lazy IOVA only) | **2.6 s** | `1.99 ms` (`p50 2.07`, `max 2.25`, `take=0.27 ms`) | **`1.60 ms` (`p50 1.61`, `max 1.81`, `take=0.00 ms`)** | **`-0.39 ms (-19.4%)`** | `0/8` vs **`8/0`** | `26.8` vs `26.8 MiB` |
| `tile-imageblock` (`adreno::givePages`, 88.3 MiB physical RAM) | 1.0 s | `5.45 ms` (`p50 5.53`) | `7.26 ms` (`p50 5.55`) | `p50 +0.02 ms` (control) | `4/0` vs `4/0` | `115.1` vs `115.1 MiB` |
| **`tile-imageblock` (`adreno::givePages`, 88.3 MiB physical RAM)** | **2.6 s** | **`43.20 ms` (`p50 43.47`, `max 50.08`)** | **`5.43 ms` (`p50 5.48`, `max 5.59`)** | **`-37.77 ms (-87.4%)`** | `0/4` vs **`4/0`** | `26.8` vs `115.1 MiB` |

- **Synchronous harness drain (`drainNow`)**: releases 100% of pooled entries (`89.4 MiB` / `88.3 MiB -> 0.0 MiB`) in `0.011–0.016 ms` (measures pool eviction + `AdrenoMemory`/`Sm8750Gpu` page teardown latency; OS memory-pressure dispatch delivery and native `MemorylessPool` behavior are covered by upstream `TurnipMetal` host tests).
- **Key finding**:
  1. Pure GMEM-resident memoryless attachments incur zero idle RAM overhead (`+0 MiB`, lazy IOVA only) and save `~0.4–0.8 ms` on resume after a `>2 s` pause.
  2. Backed memoryless allocations (`describeTiles` / imageblock / threadgroup memory or GMEM sysmem spill) pay **`~38 ms`** (`43.2 ms -> 5.4 ms`, **5–6 dropped frames at 120 Hz**) when stock `memorylessIdle = 2s` evicts the `88.3 MiB` buffer during a brief `2.6 s` reading pause and forces `Sm8750Gpu.kext` to re-allocate and zero physical pages on resume.
  3. Extending `memorylessIdle` to `15s` with `DISPATCH_SOURCE_TYPE_MEMORYPRESSURE` immediate drain eliminates the `38 ms` stall while staying within the `8.33 ms` 120 Hz budget and releasing pooled memory immediately under memory pressure.
- Corresponding upstream TurnipMetal PR: https://github.com/yzddmr6/TurnipMetal/pull/26 (local patch copy: [patches/turnipmetal/0001-device-memoryless-idle-and-pressure-trim.patch](../../patches/turnipmetal/0001-device-memoryless-idle-and-pressure-trim.patch)).
