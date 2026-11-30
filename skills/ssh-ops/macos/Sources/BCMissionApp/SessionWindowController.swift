import AppKit

final class SessionWindowController: NSWindowController, NSWindowDelegate, NSTextFieldDelegate {
    private let channel = SupervisorClient()
    private let heading = NSTextField(labelWithString: "SSH 工作階段")
    private let status = NSTextField(wrappingLabelWithString: "正在啟動本機連線管理。")
    private let operation = NSTextView(frame: .zero)
    private let detail = NSScrollView()
    private let password = NSSecureTextField(frame: .zero)
    private let code = NSTextField(labelWithString: "")
    private let primary = NSButton(title: "確認", target: nil, action: nil)
    private let stop = NSButton(title: "中斷連線", target: nil, action: nil)
    private var state = "starting"

    init() {
        let window = NSWindow(contentRect: NSRect(x: 0, y: 0, width: 540, height: 380),
                              styleMask: [.titled, .closable, .miniaturizable],
                              backing: .buffered, defer: false)
        super.init(window: window)
        window.title = "SSH Session"
        window.delegate = self
        buildView(in: window)
        channel.onEvent = { [weak self] message in self?.update(message) }
        channel.onClose = { [weak self] in
            guard let self, !["closed", "closure-unconfirmed"].contains(self.state) else { return }
            if self.state == "starting" {
                self.update(["state": "unavailable"])
            } else {
                self.update(["state": "closure-unconfirmed"])
            }
        }
        do { try channel.start() } catch { update(["state": "unavailable"]) }
        window.center()
    }

    required init?(coder: NSCoder) { return nil }

    private func buildView(in window: NSWindow) {
        let surface = NSView()
        window.contentView = surface
        heading.font = .systemFont(ofSize: 24, weight: .semibold)
        status.font = .systemFont(ofSize: 13)
        status.textColor = .secondaryLabelColor
        operation.isEditable = false
        operation.isSelectable = true
        operation.font = .monospacedSystemFont(ofSize: 12, weight: .regular)
        operation.textContainerInset = NSSize(width: 10, height: 8)
        operation.backgroundColor = .textBackgroundColor
        operation.isVerticallyResizable = true
        operation.autoresizingMask = [.width]
        operation.textContainer?.widthTracksTextView = true
        detail.documentView = operation
        detail.hasVerticalScroller = true
        detail.borderType = .bezelBorder
        password.placeholderString = "SSH 密碼"
        password.font = .systemFont(ofSize: 14)
        password.delegate = self
        password.isHidden = true
        code.font = .monospacedSystemFont(ofSize: 20, weight: .medium)
        code.isSelectable = true
        code.isHidden = true
        primary.target = self
        primary.action = #selector(advance)
        primary.bezelStyle = .rounded
        primary.keyEquivalent = "\r"
        primary.isHidden = true
        stop.target = self
        stop.action = #selector(disconnect)
        stop.bezelStyle = .rounded
        stop.isEnabled = false
        let buttons = NSStackView(views: [stop, primary])
        buttons.orientation = .horizontal
        buttons.spacing = 8

        let layout = NSStackView(views: [heading, status, detail, password, code, buttons])
        layout.translatesAutoresizingMaskIntoConstraints = false
        layout.orientation = .vertical
        layout.alignment = .leading
        layout.spacing = 14
        surface.addSubview(layout)
        NSLayoutConstraint.activate([
            layout.leadingAnchor.constraint(equalTo: surface.leadingAnchor, constant: 28),
            layout.trailingAnchor.constraint(equalTo: surface.trailingAnchor, constant: -28),
            layout.topAnchor.constraint(equalTo: surface.topAnchor, constant: 28),
            layout.bottomAnchor.constraint(lessThanOrEqualTo: surface.bottomAnchor, constant: -22),
            status.widthAnchor.constraint(equalTo: layout.widthAnchor),
            detail.widthAnchor.constraint(equalTo: layout.widthAnchor),
            detail.heightAnchor.constraint(equalToConstant: 120),
            password.widthAnchor.constraint(equalToConstant: 320),
        ])
    }

    private func update(_ event: [String: Any]) {
        guard let next = event["state"] as? String else { return }
        state = next
        password.isHidden = next != "password"
        if next != "password" { password.stringValue = "" }
        code.isHidden = next != "ready"
        if next != "ready" { code.stringValue = "" }
        primary.isHidden = !["approval", "password", "ready"].contains(next)
        primary.isEnabled = !primary.isHidden
        stop.isEnabled = ["approval", "verifying-host", "password", "authenticating", "ready", "attached"].contains(next)
        switch next {
        case "waiting":
            operation.string = ""
            status.stringValue = "等待原 Codex 對話送出已授權的 SSH 操作。"
        case "approval":
            let request = event["request"] as? [String: Any] ?? [:]
            let user = request["user"] as? String ?? ""
            let host = request["host"] as? String ?? ""
            let port = request["port"] as? Int ?? 0
            let operationName = request["operation"] as? String ?? ""
            var details = ["帳號　" + user, "主機　" + host, "連接埠　" + String(port), "操作　" + operationName]
            for (key, label) in [("config", "設定"), ("fingerprint", "首次信任指紋"), ("pin_key", "主機公鑰"),
                                 ("command", "指令"), ("remote", "來源"), ("parent", "目的目錄"), ("name", "檔名")] {
                if let value = request[key] as? String { details.append(label + "　" + value) }
            }
            operation.string = details.joined(separator: "\n")
            status.stringValue = "核對目標與已授權操作，再開始驗證主機。"
            primary.title = "確認並驗證主機"
        case "verifying-host":
            status.stringValue = "正在驗證主機金鑰。"
        case "password":
            status.stringValue = "主機已驗證。請在此輸入 SSH 密碼。"
            primary.title = "登入"
            window?.makeFirstResponder(password)
        case "authenticating":
            status.stringValue = "正在登入。"
        case "ready":
            status.stringValue = "已登入。把交接碼貼回原 Codex 對話。"
            code.stringValue = event["code"] as? String ?? ""
            primary.title = "複製交接碼"
        case "attached":
            status.stringValue = "Codex 已接手。你仍可中斷連線。"
        case "closing":
            status.stringValue = "正在關閉連線並確認回收。"
        case "closed":
            if event["outcome"] as? String == "unknown" {
                status.stringValue = "連線已關閉。操作結果未確認。"
            } else if event["outcome"] as? String == "stopped" {
                let stage = event["phase"] as? String ?? "local"
                let labels = ["approval": "確認", "handoff": "交接", "trust": "主機驗證", "password": "登入",
                              "config": "設定", "worker": "操作啟動", "destination": "目的目錄"]
                status.stringValue = "連線已關閉。停止階段　" + (labels[stage] ?? "本機工作階段")
            } else {
                status.stringValue = "連線已關閉。操作結果請見原 Codex 對話。"
            }
        case "unavailable":
            status.stringValue = "本機連線管理無法啟動。請檢查 App 建置與已核對的 Codex 啟動器。"
        default:
            status.stringValue = "關閉未確認。請從原 Codex 對話查看當次工作狀態。"
        }
    }

    @objc private func advance() {
        switch state {
        case "approval":
            transmit(["kind": "approve"])
            primary.isEnabled = false
        case "password":
            let answer = password.stringValue
            guard !answer.isEmpty else { return }
            password.stringValue = ""
            primary.isEnabled = false
            transmit(["kind": "password", "value": answer])
        case "ready":
            NSPasteboard.general.clearContents()
            NSPasteboard.general.setString(code.stringValue, forType: .string)
        default: break
        }
    }

    private func transmit(_ message: [String: String]) {
        do { try channel.send(message) } catch { update(["state": "closure-unconfirmed"]) }
    }

    @objc private func disconnect() {
        transmit(["kind": "stop"])
        update(["state": "closing"])
    }

    func windowWillClose(_ notification: Notification) {
        try? channel.send(["kind": "quit"])
        channel.close()
    }
}
