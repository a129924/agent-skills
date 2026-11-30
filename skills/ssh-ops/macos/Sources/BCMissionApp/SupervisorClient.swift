import BCMissionIPC
import Darwin
import Foundation

final class SupervisorClient {
    private struct Runtime: Codable {
        let python: String
        let launcher: String
        let version: String
    }

    private let process = Process()
    private var channel: FileHandle?
    private var pending = Data()
    private let messageLimit = 1024 * 1024
    var onEvent: (([String: Any]) -> Void)?
    var onClose: (() -> Void)?

    func start() throws {
        guard let assets = Bundle.main.resourceURL, let bin = Bundle.main.executableURL?.deletingLastPathComponent() else {
            throw IdentityError.process
        }
        let runtime = try JSONDecoder().decode(Runtime.self, from: Data(contentsOf: assets.appendingPathComponent("runtime.json")))
        var sockets: [Int32] = [-1, -1]
        guard socketpair(AF_UNIX, SOCK_STREAM, 0, &sockets) == 0 else { throw IdentityError.socket }
        let parent = FileHandle(fileDescriptor: sockets[0], closeOnDealloc: true)
        let child = FileHandle(fileDescriptor: sockets[1], closeOnDealloc: true)
        for fd in sockets {
            guard fcntl(fd, F_SETFD, FD_CLOEXEC) == 0 else { throw IdentityError.socket }
            try disableBrokenPipe(fd)
        }
        process.executableURL = URL(fileURLWithPath: runtime.python)
        process.arguments = [assets.appendingPathComponent("scripts/ssh_session_supervisor.py").path,
                             "--launcher", runtime.launcher, "--version", runtime.version,
                             "--askpass", bin.appendingPathComponent("BCMissionAskpass").path]
        process.environment = ProcessInfo.processInfo.environment.merging(["PYTHONDONTWRITEBYTECODE": "1"]) { _, new in new }
        process.standardInput = child
        process.standardOutput = child
        process.standardError = FileHandle.nullDevice
        try process.run()
        try child.close()
        channel = parent
        parent.readabilityHandler = { [weak self] handle in
            let block = handle.availableData
            if block.isEmpty { handle.readabilityHandler = nil }
            DispatchQueue.main.async { self?.receive(block) }
        }
    }

    private func receive(_ block: Data) {
        if block.isEmpty {
            channel = nil
            onClose?()
            return
        }
        pending.append(block)
        while let newline = pending.firstIndex(of: 10) {
            guard pending.distance(from: pending.startIndex, to: newline) < messageLimit else {
                close()
                onClose?()
                return
            }
            let frame = Data(pending[..<newline])
            pending.removeSubrange(...newline)
            guard let message = (try? JSONSerialization.jsonObject(with: frame)) as? [String: Any] else {
                close()
                onClose?()
                return
            }
            onEvent?(message)
        }
        if pending.count > messageLimit {
            close()
            onClose?()
        }
    }

    func send(_ message: [String: String]) throws {
        guard let channel else { throw IdentityError.socket }
        let frame = try JSONSerialization.data(withJSONObject: message)
        guard frame.count < messageLimit else { throw IdentityError.message }
        try channel.write(contentsOf: frame + Data([10]))
    }

    func close() {
        channel?.readabilityHandler = nil
        try? channel?.close()
        channel = nil
    }
}
