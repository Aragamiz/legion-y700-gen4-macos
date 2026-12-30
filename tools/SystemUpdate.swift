// SPDX-License-Identifier: BSD-2-Clause-Patent
import AppKit
import Foundation

struct SystemRelease: Decodable, Sendable {
    let releaseTag: String
    let sumsSha256: String
    let installedSumsSha256: String?
    let pendingRestart: Bool
    let updateAvailable: Bool
    let updateBlocker: String?
    let otaRevision: String?
    let menuRepairAvailable: Bool?

    func blocker(expectedUpdater: String?) -> String? {
        if pendingRestart { return nil }
        if let updateBlocker { return updateBlocker }
        if let expectedUpdater, expectedUpdater != otaRevision {
            return "系统与机内更新工具的版本尚未同步，请稍后重新检查组件更新。"
        }
        return nil
    }

    static func decode(_ data: Data) throws -> Self {
        let decoder = JSONDecoder()
        decoder.keyDecodingStrategy = .convertFromSnakeCase
        guard let release = try? decoder.decode(Self.self, from: data),
              release.sumsSha256.wholeMatch(of: #/[0-9a-f]{64}/#) != nil else {
            throw UpdateError("更新工具返回的版本信息不完整，请先在工具箱更新「机内 OTA 更新工具」。")
        }
        return release
    }
}

struct UpdateError: LocalizedError {
    let errorDescription: String?
    init(_ message: String) { errorDescription = message }
}

@MainActor
enum SystemUpdate {
    private static let executable = "/usr/local/bin/elden-self-update"
    private(set) static var checking = false

    private nonisolated static func run(_ path: String, _ arguments: [String]) throws -> Data {
        let task = Process()
        task.executableURL = URL(fileURLWithPath: path)
        task.arguments = arguments
        let output = Pipe()
        task.standardOutput = output
        task.standardError = output
        try task.run()
        let data = output.fileHandleForReading.readDataToEndOfFile()
        task.waitUntilExit()
        guard task.terminationStatus == 0 else {
            throw UpdateError(String(decoding: data.suffix(600), as: UTF8.self))
        }
        return data
    }

    private static func launch(_ release: SystemRelease, option: String) async throws {
        let path = executable
        let command = "\(path) --expected-sums-sha256 \(release.sumsSha256)\(option)"
        let script = "tell application \"Terminal\"\nactivate\ndo script \"\(command)\"\nend tell"
        _ = try await Task.detached { try run("/usr/bin/osascript", ["-e", script]) }.value
    }

    static func check(expectedUpdater: String? = nil, finished: @escaping (SystemRelease?) -> Void = { _ in }) {
        guard !checking else { finished(nil); return }
        checking = true
        let path = executable
        Task {
            var checked: SystemRelease?
            defer { checking = false; finished(checked) }
            do {
                guard FileManager.default.isExecutableFile(atPath: path),
                      FileManager.default.isExecutableFile(atPath: "/usr/local/bin/elden-ota") else {
                    throw UpdateError("请先在工具箱的「组件与自启」中安装或修复「机内 OTA 更新工具」。")
                }
                let release = try await Task.detached {
                    try SystemRelease.decode(run(path, ["--check-only"]))
                }.value
                let alert = NSAlert()
                NSApp.activate(ignoringOtherApps: true)
                if let reason = release.blocker(expectedUpdater: expectedUpdater) {
                    throw UpdateError(reason)
                }
                checked = release
                if release.pendingRestart {
                    alert.messageText = "系统已写入，请重启后再检查"
                } else if !release.updateAvailable {
                    alert.messageText = "当前系统已是最新版本"
                    if release.menuRepairAvailable == true {
                        alert.informativeText = "如果启动菜单点选 Android 后没有反应，可以单独重装菜单程序。若已进入安卓开机画面后反复重启，请用电脑向导检查分区表和槽位。"
                        alert.addButton(withTitle: "完成")
                        alert.addButton(withTitle: "修复启动菜单")
                        guard alert.runModal() == .alertSecondButtonReturn else { return }
                        try await launch(release, option: " --repair-menu")
                        return
                    }
                } else {
                    let tag = release.releaseTag == "latest" ? "最新发布包" : release.releaseTag
                    alert.messageText = release.installedSumsSha256 == nil ? "当前系统缺少版本记录" : "有系统更新可用"
                    alert.informativeText = "可安装 \(tag)（\(release.sumsSha256.prefix(10))）。终端将显示安装进度，完成后请手动重启。"
                    let uefi = NSButton(checkboxWithTitle: "同时更新触控启动菜单", target: nil, action: nil)
                    alert.accessoryView = uefi
                    alert.addButton(withTitle: "安装系统更新")
                    alert.addButton(withTitle: "取消")
                    guard alert.runModal() == .alertFirstButtonReturn else { return }
                    let option = uefi.state == .on ? " --update-uefi" : ""
                    try await launch(release, option: option)
                    return
                }
                alert.runModal()
            } catch {
                let alert = NSAlert()
                alert.alertStyle = .warning
                alert.messageText = "无法启动或检查系统更新"
                alert.informativeText = error.localizedDescription
                alert.runModal()
            }
        }
    }
}
