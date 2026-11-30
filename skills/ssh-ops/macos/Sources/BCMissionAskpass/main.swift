import BCMissionIPC
import Darwin
import Foundation

func credentialSocket(_ path: String) throws -> Int32 {
    var address = sockaddr_un()
    address.sun_family = sa_family_t(AF_UNIX)
    let bytes = Array(path.utf8CString)
    guard bytes.count <= MemoryLayout.size(ofValue: address.sun_path) else {
        throw IdentityError.socket
    }
    withUnsafeMutableBytes(of: &address.sun_path) { destination in
        bytes.withUnsafeBytes { destination.copyBytes(from: $0) }
    }
    let length = socklen_t(MemoryLayout.size(ofValue: address))
    address.sun_len = UInt8(length)
    let fd = socket(AF_UNIX, SOCK_STREAM, 0)
    guard fd >= 0 else { throw IdentityError.socket }
    do {
        try disableBrokenPipe(fd)
        let opened = withUnsafePointer(to: &address) {
            $0.withMemoryRebound(to: sockaddr.self, capacity: 1) { Darwin.connect(fd, $0, length) }
        }
        guard opened == 0 else { throw IdentityError.socket }
        return fd
    } catch {
        close(fd)
        throw error
    }
}

func sendPassword(path: String, supervisor: ProcessIdentity) throws {
    let fd = try credentialSocket(path)
    let channel = FileHandle(fileDescriptor: fd, closeOnDealloc: true)
    guard try socketPeer(fd) == supervisor else { throw IdentityError.peer }
    try channel.write(contentsOf: Data("{\"kind\":\"password\"}\n".utf8))
    // The input is present only in this private local exchange and SSH's pipe.
    var buffer = Data()
    while buffer.count < 32768 {
        guard let block = try channel.read(upToCount: 4096), !block.isEmpty else {
            throw IdentityError.message
        }
        buffer.append(block)
        if buffer.last == 10 { break }
    }
    guard buffer.last == 10, try ProcessIdentity.read(supervisor.pid) == supervisor,
          let message = try JSONSerialization.jsonObject(with: buffer) as? [String: String],
          message.count == 2, message["kind"] == "password", let password = message["value"],
          !password.isEmpty, password.utf8.count <= 4096,
          !password.unicodeScalars.contains(where: { [0, 10, 13].contains($0.value) }) else {
        throw IdentityError.message
    }
    try FileHandle.standardOutput.write(contentsOf: Data((password + "\n").utf8))
}

let args = CommandLine.arguments
do {
    if args.count == 3, args[1] == "--identity", let pid = Int32(args[2]) {
        try FileHandle.standardOutput.write(contentsOf: JSONEncoder().encode(ProcessIdentity.read(pid)))
    } else if args.count == 4, args[1] == "--check-child", let fd = Int32(args[2]) {
        let parent = try JSONDecoder().decode(ProcessIdentity.self, from: Data(args[3].utf8))
        let executable = URL(fileURLWithPath: args[0]).resolvingSymlinksInPath().path
        try verifyChild(fd, parent: parent, executable: executable)
    } else {
        let environment = ProcessInfo.processInfo.environment
        guard let path = environment["SSH_SESSION_PROMPT"],
              let value = environment["SSH_SESSION_PARENT"] else { exit(1) }
        do {
            let supervisor = try JSONDecoder().decode(ProcessIdentity.self, from: Data(value.utf8))
            try sendPassword(path: path, supervisor: supervisor)
        } catch {
            // Let the watchdog end SSH before askpass can supply a blank answer.
            while true { pause() }
        }
    }
} catch {
    exit(1)
}
