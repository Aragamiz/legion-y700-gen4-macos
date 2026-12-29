// SPDX-License-Identifier: BSD-2-Clause-Patent
// Host unit tests for EldenToolbox permission evaluation, probe parsing, and Settings routing.
import Foundation

@main
struct TestEldenToolbox {
    static func main() {
        // 1. Parse probe JSON cleanly (including noisy leading stdout lines)
        let noisy = """
        debug warning line
        {"bundleId":"org.elden.EldenKeyboard","axTrusted":true,"postEvent":false,"listenEvent":true}
        """
        guard let parsed = PermissionEvaluator.parseProbeJSON(noisy) else {
            fatalError("Failed to parse valid probe JSON")
        }
        precondition(parsed.bundleId == "org.elden.EldenKeyboard")
        precondition(parsed.axTrusted == true)
        precondition(parsed.postEvent == false)
        precondition(parsed.listenEvent == true)
        precondition(PermissionEvaluator.parseProbeJSON("not json") == nil)

        // 2. Unauthorized items surface first with correct System Settings targets
        var input = PermissionEvaluationInput()
        input.keyboardInstalled = true
        input.keyboardProbe = AppPermissionProbe(bundleId: "org.elden.EldenKeyboard", axTrusted: false, postEvent: false, listenEvent: false, automation: nil)
        input.statusInstalled = true
        input.statusProbe = AppPermissionProbe(bundleId: "org.elden.EldenStatus", axTrusted: true, postEvent: true, listenEvent: false, automation: "denied")
        input.padInstalled = true
        input.padProbe = AppPermissionProbe(bundleId: "org.elden.EldenPad", axTrusted: false, postEvent: false, listenEvent: nil, automation: nil)
        input.unlockInstalled = true
        input.unlockPluginInstalled = true
        input.unlockDaemonRunning = true
        input.unlockStatus = UnlockDaemonSnapshot(
            ok: true, authdbEnabled: false, autoLoginEnabled: true,
            vaultPresent: true, vaultCorrupt: false, pinEnabled: true, patternEnabled: true,
            faceAvailable: true, faceEnrolled: false, faceReady: false, username: "demo"
        )
        input.faceComponentInstalled = true
        input.btmStalledLabels = ["elden-refreshd"]

        let items = PermissionEvaluator.evaluate(input)
        let snap = ToolboxSnapshot(
            scannedAt: Date(),
            tools: [],
            permissions: items,
            unlockStatus: input.unlockStatus,
            system: SystemHealthSnapshot(
                macOSVersion: "macOS", sipSummary: "disabled",
                powerkeyDeferMs: 5000, rotationDegrees: 90, rotationLocked: false,
                espLeaseReady: true, toolkitScriptPath: nil, blackboxScriptPath: nil, restoreAuthDbPath: nil
            )
        )

        let byId = Dictionary(uniqueKeysWithValues: items.map { ($0.id, $0) })
        precondition(byId["kb_accessibility"]?.status == .missing)
        precondition(byId["kb_accessibility"]?.target == .keyboardRequestAccessibility)
        precondition(byId["kb_accessibility"]?.tccResetService == "Accessibility")
        precondition(byId["kb_accessibility"]?.tccResetBundleId == "org.elden.EldenKeyboard")
        precondition(byId["kb_accessibility"]?.target.systemSettingsURLString?.contains("Privacy_Accessibility") == true)
        precondition(byId["pad_post_event"]?.status == .missing)
        precondition(byId["pad_post_event"]?.tccResetService == "Accessibility")
        precondition(byId["pad_post_event"]?.tccResetBundleId == "org.elden.EldenPad")
        precondition(byId["pad_post_event"]?.revealPath == "/Applications/EldenStatus.app/Contents/PlugIns/EldenPad.app")
        precondition(byId["status_automation"]?.status == .missing)
        precondition(byId["status_automation"]?.tccResetService == "AppleEvents")
        precondition(byId["status_automation"]?.target == .automation)
        precondition(byId["btm_login_items"]?.status == .missing)
        precondition(byId["btm_login_items"]?.target == .loginItems)
        precondition(byId["unlock_authdb"]?.status == .needsSetup)
        precondition(byId["unlock_authdb"]?.target == .unlockApp)
        precondition(byId["unlock_face"]?.status == .optional)

        // Missing required items must sort before needsSetup and optional
        precondition(snap.actionRequiredPermissions.count == 5)
        precondition(snap.actionRequiredPermissions.first?.status == .missing)
        precondition(snap.actionRequiredPermissions.last?.status == .needsSetup)

        // 3. All-granted state yields zero actionRequiredPermissions
        var clean = PermissionEvaluationInput()
        clean.keyboardInstalled = true
        clean.keyboardProbe = AppPermissionProbe(bundleId: "org.elden.EldenKeyboard", axTrusted: true, postEvent: true, listenEvent: true, automation: nil)
        clean.statusInstalled = true
        clean.statusProbe = AppPermissionProbe(bundleId: "org.elden.EldenStatus", axTrusted: true, postEvent: true, listenEvent: true, automation: "granted")
        clean.padInstalled = true
        clean.padProbe = AppPermissionProbe(bundleId: "org.elden.EldenPad", axTrusted: true, postEvent: true, listenEvent: nil, automation: nil)
        clean.unlockInstalled = true
        clean.unlockPluginInstalled = true
        clean.unlockDaemonRunning = true
        clean.unlockStatus = UnlockDaemonSnapshot(
            ok: true, authdbEnabled: true, autoLoginEnabled: false,
            vaultPresent: true, vaultCorrupt: false, pinEnabled: true, patternEnabled: true,
            faceAvailable: true, faceEnrolled: true, faceReady: true, username: "demo"
        )
        clean.faceComponentInstalled = true
        clean.sudoPamEnabled = true
        let cleanItems = PermissionEvaluator.evaluate(clean)
        precondition(cleanItems.allSatisfy { $0.status == .granted })

        print("PASS: EldenToolbox probe parsing, unauthorized filtering, sorting, and Settings targets")
    }
}
