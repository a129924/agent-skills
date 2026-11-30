import AppKit

final class ApplicationDelegate: NSObject, NSApplicationDelegate {
    private var session: SessionWindowController?

    func applicationDidFinishLaunching(_ notification: Notification) {
        session = SessionWindowController()
        session?.showWindow(nil)
        NSApp.activate(ignoringOtherApps: true)
    }

    func applicationShouldTerminateAfterLastWindowClosed(_ sender: NSApplication) -> Bool { true }
}

let app = NSApplication.shared
let delegate = ApplicationDelegate()
app.delegate = delegate
app.setActivationPolicy(.regular)
app.run()
