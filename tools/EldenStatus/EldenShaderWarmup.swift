// SPDX-License-Identifier: BSD-2-Clause-Patent
// elden-shader-warmup — Clean-room, low-priority, crash-quarantined Metal/CoreImage/WindowServer
// pipeline cache warmup for Legion Y700 Gen 4 (TB322FC / elden / TurnipMetal).
//
// Design adapted from tiann/iDroid docs/gpu/pipeline-precompile.md for Apple's native
// TurnipMetal + MTLCompilerService stack:
//   1. Narrow cache key: hashes only TurnipMetal.bundle/Contents/Resources/compiler.identity
//      + macOS build version (kernel-only BOOT.BIN OTA updates never trigger a re-warm).
//   2. Crash quarantine: writes `current` before each warmup stage and removes it after;
//      if interrupted or crashed inside a stage, the next run records it in `quarantine`
//      and skips it permanently until `--reset-quarantine` or a compiler identity change.
//   3. Throttled execution: runs at nice 10 + QOS_CLASS_BACKGROUND so foreground frames
//      and user compiles always take precedence.
//   4. Zero proprietary blobs: exercises only public Metal, CoreImage, and AppKit APIs.

import AppKit
import CoreImage
import CryptoKit
import Darwin
import Foundation
import Metal

// MARK: - Narrow Cache Key & Crash-Quarantine Ledger (Unit-Testable Core)

struct WarmupState: Codable, Equatable {
    var cacheKey: String
    var completedAt: Double
    var completedStages: [String]
    var skippedStages: [String]
}

struct WarmupProgress: Equatable {
    var state: String   // idle | running | done | stopped
    var done: Int
    var total: Int
    var skipped: Int

    var line: String { "\(state) \(done) \(total) \(skipped)\n" }
}

struct ShaderWarmupLedger {
    let dir: URL

    var stateURL: URL { dir.appendingPathComponent("state.json") }
    var attemptedKeyURL: URL { dir.appendingPathComponent("attempted_key") }
    var currentURL: URL { dir.appendingPathComponent("current") }
    var quarantineURL: URL { dir.appendingPathComponent("quarantine") }
    var progressURL: URL { dir.appendingPathComponent("progress") }
    var forceURL: URL { dir.appendingPathComponent("force") }
    var lockURL: URL { dir.appendingPathComponent("run.lock") }

    static func computeCacheKey(compilerIdentityData: Data?, osBuild: String) -> String {
        var hasher = SHA256()
        hasher.update(data: Data("elden-shader-warmup-v1\n".utf8))
        if let id = compilerIdentityData, !id.isEmpty {
            hasher.update(data: id)
        } else {
            hasher.update(data: Data("no-compiler-identity".utf8))
        }
        hasher.update(data: Data("\n".utf8))
        hasher.update(data: Data(osBuild.trimmingCharacters(in: .whitespacesAndNewlines).utf8))
        return hasher.finalize().map { String(format: "%02x", $0) }.joined()
    }

    func ensureDir() throws {
        try FileManager.default.createDirectory(at: dir, withIntermediateDirectories: true)
    }

    func loadState() -> WarmupState? {
        guard let data = try? Data(contentsOf: stateURL) else { return nil }
        return try? JSONDecoder().decode(WarmupState.self, from: data)
    }

    func saveState(_ state: WarmupState) throws {
        try ensureDir()
        let enc = JSONEncoder()
        enc.outputFormatting = [.prettyPrinted, .sortedKeys]
        let data = try enc.encode(state)
        let tmp = stateURL.appendingPathExtension("tmp")
        try data.write(to: tmp, options: .atomic)
        _ = try? FileManager.default.replaceItemAt(stateURL, withItemAt: tmp)
    }

    func loadQuarantine() -> Set<String> {
        guard let text = try? String(contentsOf: quarantineURL, encoding: .utf8) else { return [] }
        return Set(text.split(separator: "\n").map { $0.trimmingCharacters(in: .whitespacesAndNewlines) }.filter { !$0.isEmpty })
    }

    func appendQuarantine(_ stage: String) throws {
        try ensureDir()
        var set = loadQuarantine()
        set.insert(stage)
        let body = set.sorted().joined(separator: "\n") + "\n"
        let tmp = quarantineURL.appendingPathExtension("tmp")
        try body.write(to: tmp, atomically: true, encoding: .utf8)
        _ = try? FileManager.default.replaceItemAt(quarantineURL, withItemAt: tmp)
    }

    func loadAttemptedKey() -> String? {
        guard let raw = try? String(contentsOf: attemptedKeyURL, encoding: .utf8) else { return nil }
        let key = raw.trimmingCharacters(in: .whitespacesAndNewlines)
        return key.isEmpty ? nil : key
    }

    func saveAttemptedKey(_ key: String) throws {
        try ensureDir()
        try (key + "\n").write(to: attemptedKeyURL, atomically: true, encoding: .utf8)
    }

    func clearQuarantine() {
        try? FileManager.default.removeItem(at: quarantineURL)
        try? FileManager.default.removeItem(at: currentURL)
    }

    /// Acquire a non-blocking exclusive advisory lock on `run.lock` so a concurrent invocation
    /// never treats another active warmup process's `current` marker as a crash.
    func tryAcquireRunLock() throws -> Int32? {
        try ensureDir()
        let fd = open(lockURL.path, O_CREAT | O_RDWR, 0o600)
        guard fd >= 0 else {
            throw NSError(domain: NSPOSIXErrorDomain, code: Int(errno))
        }
        if flock(fd, LOCK_EX | LOCK_NB) != 0 {
            let err = errno
            close(fd)
            if err == EWOULDBLOCK || err == EAGAIN {
                return nil
            }
            throw NSError(domain: NSPOSIXErrorDomain, code: Int(err))
        }
        return fd
    }

    func releaseRunLock(_ fd: Int32) {
        _ = flock(fd, LOCK_UN)
        close(fd)
    }

    /// Explicit `--reset-quarantine`: clear quarantine/crash markers AND remove `state.json`
    /// so subsequent normal runs re-warm previously skipped stages without needing `--force`.
    @discardableResult
    func resetQuarantine() -> Bool {
        guard let lockFD = (try? tryAcquireRunLock()) ?? nil else { return false }
        defer { releaseRunLock(lockFD) }
        clearQuarantine()
        try? FileManager.default.removeItem(at: stateURL)
        return true
    }

    /// Crash recovery (iDroid pipeline-precompile.md): if a previous process ended while executing
    /// a stage, `current` remains on disk. Write it to `quarantine` BEFORE removing `current`.
    @discardableResult
    func recoverCrashMarker() throws -> String? {
        guard let raw = try? String(contentsOf: currentURL, encoding: .utf8) else { return nil }
        let stage = raw.trimmingCharacters(in: .whitespacesAndNewlines)
        if !stage.isEmpty {
            try appendQuarantine(stage)
        }
        try? FileManager.default.removeItem(at: currentURL)
        return stage.isEmpty ? nil : stage
    }

    func beginStage(_ stage: String) throws {
        try ensureDir()
        try (stage + "\n").write(to: currentURL, atomically: true, encoding: .utf8)
    }

    func endStage() {
        try? FileManager.default.removeItem(at: currentURL)
    }

    func writeProgress(_ progress: WarmupProgress) {
        try? ensureDir()
        try? progress.line.write(to: progressURL, atomically: true, encoding: .utf8)
    }

    func shouldRun(cacheKey: String, forceFlag: Bool) -> Bool {
        if forceFlag || FileManager.default.fileExists(atPath: forceURL.path) {
            return true
        }
        guard let prev = loadState() else { return true }
        return prev.cacheKey != cacheKey
    }

    func consumeForceFile() {
        try? FileManager.default.removeItem(at: forceURL)
    }

    func runAll(
        cacheKey: String,
        stages: [String],
        force: Bool,
        now: () -> Double = { Date().timeIntervalSince1970 },
        execute: (String) throws -> Bool
    ) throws -> (ran: Bool, completed: [String], skipped: [String], quarantined: String?) {
        guard let lockFD = try tryAcquireRunLock() else {
            let prev = loadState()
            return (false, prev?.completedStages ?? [], prev?.skippedStages ?? [], nil)
        }
        defer { releaseRunLock(lockFD) }

        let prev = loadState()
        let lastAttemptedKey = loadAttemptedKey() ?? prev?.cacheKey
        if let lastAttemptedKey, lastAttemptedKey != cacheKey {
            // Compiler identity changed since the last attempt: clear old quarantine once so
            // the updated compiler retries previously failing stages. Persist `attempted_key`
            // BEFORE recoverCrashMarker() and stage execution so a crash on the first run
            // after an upgrade is quarantined on the second run instead of retrying forever.
            clearQuarantine()
        }
        if lastAttemptedKey != cacheKey {
            try saveAttemptedKey(cacheKey)
        }
        let newlyQuarantined = try recoverCrashMarker()
        guard shouldRun(cacheKey: cacheKey, forceFlag: force) else {
            writeProgress(WarmupProgress(state: "idle", done: stages.count, total: stages.count, skipped: 0))
            return (false, prev?.completedStages ?? [], prev?.skippedStages ?? [], newlyQuarantined)
        }

        let quarantinedSet = loadQuarantine()
        var completed: [String] = []
        var skipped: [String] = []
        writeProgress(WarmupProgress(state: "running", done: 0, total: stages.count, skipped: 0))

        for stage in stages {
            if quarantinedSet.contains(stage) {
                skipped.append(stage)
                writeProgress(WarmupProgress(state: "running", done: completed.count, total: stages.count, skipped: skipped.count))
                continue
            }
            try beginStage(stage)
            var ok = false
            do {
                ok = try execute(stage)
            } catch {
                ok = false
            }
            endStage()
            if ok {
                completed.append(stage)
            } else {
                skipped.append(stage)
            }
            writeProgress(WarmupProgress(state: "running", done: completed.count, total: stages.count, skipped: skipped.count))
        }

        consumeForceFile()
        try saveState(WarmupState(
            cacheKey: cacheKey,
            completedAt: now(),
            completedStages: completed,
            skippedStages: skipped
        ))
        writeProgress(WarmupProgress(state: "done", done: completed.count, total: stages.count, skipped: skipped.count))
        return (true, completed, skipped, newlyQuarantined)
    }
}

// MARK: - Main Entrypoint

private let kCompilerIdentityPath = "/System/Library/Extensions/TurnipMetal.bundle/Contents/Resources/compiler.identity"

private func readOsBuildVersion() -> String {
    var sz = 0
    guard sysctlbyname("kern.osversion", nil, &sz, nil, 0) == 0, sz > 0 else { return "unknown" }
    var buf = [CChar](repeating: 0, count: sz)
    guard sysctlbyname("kern.osversion", &buf, &sz, nil, 0) == 0 else { return "unknown" }
    return String(cString: buf)
}

private func isOnConsoleAquaSession() -> Bool {
    guard let dict = CGSessionCopyCurrentDictionary() as? [String: Any] else { return false }
    let onConsole = dict[kCGSessionOnConsoleKey as String] as? Bool ?? false
    let loginDone = dict[kCGSessionLoginDoneKey as String] as? Bool ?? false
    return onConsole && loginDone
}

private func warmMetalRender(device: MTLDevice, includeFramebufferFetch: Bool) -> Bool {
    let source: String
    if includeFramebufferFetch {
        source = """
        #include <metal_stdlib>
        using namespace metal;
        struct VOut { float4 pos [[position]]; float2 uv; };
        vertex VOut vs_main(uint vid [[vertex_id]]) {
            float2 p[3] = { float2(-1,-1), float2(3,-1), float2(-1,3) };
            VOut o; o.pos = float4(p[vid], 0, 1); o.uv = p[vid] * 0.5 + 0.5; return o;
        }
        fragment half4 fs_fetch(VOut in [[stage_in]], half4 dst [[color(0)]]) {
            half4 src = half4(half(in.uv.x), half(in.uv.y), 0.5h, 0.5h);
            return src * 0.5h + dst * 0.5h;
        }
        """
    } else {
        source = """
        #include <metal_stdlib>
        using namespace metal;
        struct VOut { float4 pos [[position]]; float2 uv; };
        vertex VOut vs_main(uint vid [[vertex_id]]) {
            float2 p[3] = { float2(-1,-1), float2(3,-1), float2(-1,3) };
            VOut o; o.pos = float4(p[vid], 0, 1); o.uv = p[vid] * 0.5 + 0.5; return o;
        }
        fragment half4 fs_plain(VOut in [[stage_in]]) {
            return half4(half(in.uv.x), half(in.uv.y), 0.25h, 1.0h);
        }
        """
    }
    guard let lib = try? device.makeLibrary(source: source, options: nil),
          let vs = lib.makeFunction(name: "vs_main"),
          let fs = lib.makeFunction(name: includeFramebufferFetch ? "fs_fetch" : "fs_plain") else {
        return false
    }
    let desc = MTLRenderPipelineDescriptor()
    desc.vertexFunction = vs
    desc.fragmentFunction = fs
    desc.colorAttachments[0].pixelFormat = .bgra8Unorm
    desc.colorAttachments[0].isBlendingEnabled = !includeFramebufferFetch
    desc.colorAttachments[0].sourceRGBBlendFactor = .sourceAlpha
    desc.colorAttachments[0].destinationRGBBlendFactor = .oneMinusSourceAlpha
    guard let pso = try? device.makeRenderPipelineState(descriptor: desc),
          let queue = device.makeCommandQueue() else { return false }
    let tdesc = MTLTextureDescriptor.texture2DDescriptor(pixelFormat: .bgra8Unorm, width: 64, height: 64, mipmapped: false)
    tdesc.usage = [.renderTarget, .shaderRead]
    tdesc.storageMode = .private
    guard let tex = device.makeTexture(descriptor: tdesc),
          let cb = queue.makeCommandBuffer() else { return false }
    let rp = MTLRenderPassDescriptor()
    rp.colorAttachments[0].texture = tex
    rp.colorAttachments[0].loadAction = .clear
    rp.colorAttachments[0].storeAction = .store
    guard let enc = cb.makeRenderCommandEncoder(descriptor: rp) else { return false }
    enc.setRenderPipelineState(pso)
    enc.drawPrimitives(type: .triangle, vertexStart: 0, vertexCount: 3)
    enc.endEncoding()
    cb.commit()
    cb.waitUntilCompleted()
    return cb.status == .completed
}

private func warmMetalCompute(device: MTLDevice) -> Bool {
    let source = """
    #include <metal_stdlib>
    using namespace metal;
    kernel void cs_blur(texture2d<half, access::read> src [[texture(0)]],
                        texture2d<half, access::write> dst [[texture(1)]],
                        uint2 gid [[thread_position_in_grid]]) {
        if (gid.x >= dst.get_width() || gid.y >= dst.get_height()) return;
        half4 acc = src.read(gid) * 0.5h;
        acc += src.read(uint2(min(gid.x + 1, src.get_width() - 1), gid.y)) * 0.25h;
        acc += src.read(uint2(gid.x, min(gid.y + 1, src.get_height() - 1))) * 0.25h;
        dst.write(acc, gid);
    }
    """
    guard let lib = try? device.makeLibrary(source: source, options: nil),
          let fn = lib.makeFunction(name: "cs_blur"),
          let pso = try? device.makeComputePipelineState(function: fn),
          let queue = device.makeCommandQueue() else { return false }
    let tdesc = MTLTextureDescriptor.texture2DDescriptor(pixelFormat: .rgba16Float, width: 64, height: 64, mipmapped: false)
    tdesc.usage = [.shaderRead, .shaderWrite]
    tdesc.storageMode = .private
    guard let src = device.makeTexture(descriptor: tdesc),
          let dst = device.makeTexture(descriptor: tdesc),
          let cb = queue.makeCommandBuffer(),
          let enc = cb.makeComputeCommandEncoder() else { return false }
    enc.setComputePipelineState(pso)
    enc.setTexture(src, index: 0)
    enc.setTexture(dst, index: 1)
    enc.dispatchThreads(MTLSize(width: 64, height: 64, depth: 1), threadsPerThreadgroup: MTLSize(width: 8, height: 8, depth: 1))
    enc.endEncoding()
    cb.commit()
    cb.waitUntilCompleted()
    return cb.status == .completed
}

private func warmCoreImage(device: MTLDevice) -> Bool {
    let ctx = CIContext(mtlDevice: device, options: [.cacheIntermediates: false])
    let base = CIImage(color: CIColor(red: 0.2, green: 0.4, blue: 0.7, alpha: 0.9))
        .cropped(to: CGRect(x: 0, y: 0, width: 128, height: 128))
    let blurred = base.applyingGaussianBlur(sigma: 12.0)
        .applyingFilter("CIColorMatrix", parameters: ["inputAVector": CIVector(x: 0, y: 0, z: 0, w: 0.85)])
        .cropped(to: CGRect(x: 0, y: 0, width: 128, height: 128))
    let scaled = blurred.applyingFilter("CILanczosScaleTransform", parameters: [kCIInputScaleKey: 0.5])
    let composited = scaled.composited(over: base).cropped(to: CGRect(x: 0, y: 0, width: 64, height: 64))
    return ctx.createCGImage(composited, from: composited.extent) != nil
}

@MainActor
private func warmWindowServerMaterials() -> Bool {
    guard isOnConsoleAquaSession() else { return false }
    let app = NSApplication.shared
    app.setActivationPolicy(.accessory)
    let materials: [NSVisualEffectView.Material] = [
        .hudWindow, .popover, .sidebar, .menu, .sheet, .underWindowBackground, .headerView, .titlebar,
    ]
    let panel = NSPanel(
        contentRect: NSRect(x: 8, y: 8, width: 48, height: 48),
        styleMask: [.borderless, .nonactivatingPanel],
        backing: .buffered,
        defer: false
    )
    panel.isOpaque = false
    panel.backgroundColor = .clear
    panel.alphaValue = 0.01
    panel.ignoresMouseEvents = true
    panel.hasShadow = false
    panel.collectionBehavior = [.canJoinAllSpaces, .transient, .ignoresCycle]
    let view = NSVisualEffectView(frame: NSRect(x: 0, y: 0, width: 48, height: 48))
    view.blendingMode = .behindWindow
    view.state = .active
    panel.contentView = view
    panel.orderFrontRegardless()
    for mat in materials {
        view.material = mat
        view.needsDisplay = true
        panel.displayIfNeeded()
        RunLoop.main.run(until: Date(timeIntervalSinceNow: 0.03))
    }
    panel.orderOut(nil)
    panel.close()
    return true
}

private func defaultCacheDir() -> URL {
    let home = FileManager.default.homeDirectoryForCurrentUser
    return home.appendingPathComponent("Library/Caches/org.elden.shader-warmup", isDirectory: true)
}

private func printUsage() {
    print("""
    elden-shader-warmup — Low-priority, crash-quarantined Metal/CoreImage/WindowServer cache warmup

    Usage:
      elden-shader-warmup [--force] [--status] [--reset-quarantine] [--dry-run] [--cache-dir <dir>]
    """)
}

@main
struct EldenShaderWarmupMain {
    @MainActor
    static func main() {
        var force = false
        var statusOnly = false
        var resetQuarantine = false
        var dryRun = false
        var cacheDir = defaultCacheDir()

        let args = Array(CommandLine.arguments.dropFirst())
        var i = 0
        while i < args.count {
            switch args[i] {
            case "--force": force = true
            case "--status": statusOnly = true
            case "--reset-quarantine": resetQuarantine = true
            case "--dry-run": dryRun = true
            case "--cache-dir":
                guard i + 1 < args.count else { fputs("ERROR: --cache-dir requires a path\n", stderr); exit(2) }
                i += 1
                cacheDir = URL(fileURLWithPath: args[i], isDirectory: true)
            case "-h", "--help":
                printUsage()
                exit(0)
            default:
                fputs("ERROR: unknown argument: \(args[i])\n", stderr)
                exit(2)
            }
            i += 1
        }

        // Throttle priority like iDroid precompile thread (nice 10 + background QoS).
        _ = setpriority(PRIO_PROCESS, 0, 10)
        pthread_set_qos_class_self_np(QOS_CLASS_BACKGROUND, 0)

        let idData = try? Data(contentsOf: URL(fileURLWithPath: kCompilerIdentityPath))
        let osBuild = readOsBuildVersion()
        let cacheKey = ShaderWarmupLedger.computeCacheKey(compilerIdentityData: idData, osBuild: osBuild)
        let ledger = ShaderWarmupLedger(dir: cacheDir)

        if resetQuarantine {
            if ledger.resetQuarantine() {
                print("quarantine cleared in \(cacheDir.path)")
            } else {
                fputs("WARN: shader warmup already running; skipped --reset-quarantine\n", stderr)
            }
        }
        if statusOnly {
            let st = ledger.loadState()
            let q = ledger.loadQuarantine().sorted()
            let prog = (try? String(contentsOf: ledger.progressURL, encoding: .utf8))?.trimmingCharacters(in: .whitespacesAndNewlines) ?? "none"
            print("cache_key=\(cacheKey)")
            print("warm=\(st?.cacheKey == cacheKey ? "yes" : "no")")
            print("progress=\(prog)")
            print("quarantine=\(q.isEmpty ? "none" : q.joined(separator: ","))")
            exit(0)
        }

        let stages = [
            "metal.default-render",
            "metal.framebuffer-fetch",
            "metal.compute-blur",
            "coreimage.blur-chain",
            "windowserver.glass-materials",
        ]
        if dryRun {
            let needed = ledger.shouldRun(cacheKey: cacheKey, forceFlag: force)
            print("dry-run: cache_key=\(cacheKey.prefix(16)) needed=\(needed) stages=\(stages.joined(separator: ","))")
            exit(0)
        }

        guard let device = MTLCreateSystemDefaultDevice() else {
            fputs("WARN: no Metal device available\n", stderr)
            exit(0)
        }

        let t0 = Date().timeIntervalSince1970
        do {
            let res = try ledger.runAll(cacheKey: cacheKey, stages: stages, force: force) { stage in
                // Yield briefly between stages so interactive frames never queue behind warmup.
                usleep(25_000)
                switch stage {
                case "metal.default-render": return warmMetalRender(device: device, includeFramebufferFetch: false)
                case "metal.framebuffer-fetch": return warmMetalRender(device: device, includeFramebufferFetch: true)
                case "metal.compute-blur": return warmMetalCompute(device: device)
                case "coreimage.blur-chain": return warmCoreImage(device: device)
                case "windowserver.glass-materials": return warmWindowServerMaterials()
                default: return false
                }
            }
            let elapsed = Date().timeIntervalSince1970 - t0
            if let q = res.quarantined {
                print("quarantined prior crashed stage: \(q)")
            }
            if !res.ran {
                print(String(format: "shader-warmup: already warm (key %@), 0 compiled in %.3fs", String(cacheKey.prefix(12)), elapsed))
            } else {
                print(String(format: "shader-warmup: %d/%d warmed (%d skipped) in %.2fs (key %@)",
                             res.completed.count, stages.count, res.skipped.count, elapsed, String(cacheKey.prefix(12))))
            }
        } catch {
            fputs("ERROR: shader warmup failed: \(error)\n", stderr)
            exit(1)
        }
    }
}
