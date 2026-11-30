import Darwin
import Foundation

public struct ProcessIdentity: Codable, Equatable {
    public let pid: Int32
    public let parent: UInt32
    public let uid: UInt32
    public let seconds: UInt64
    public let micros: UInt64
    public let path: String

    public static func read(_ pid: Int32) throws -> Self {
        guard pid > 0 else { throw IdentityError.process }
        var info = proc_bsdinfo()
        let size = Int32(MemoryLayout.size(ofValue: info))
        guard proc_pidinfo(pid, PROC_PIDTBSDINFO, 0, &info, size) == size else {
            throw IdentityError.process
        }
        var path = [CChar](repeating: 0, count: 4 * Int(MAXPATHLEN))
        let count = path.withUnsafeMutableBytes { buffer in
            proc_pidpath(pid, buffer.baseAddress, UInt32(buffer.count))
        }
        guard count > 0, UInt32(pid) == info.pbi_pid,
              let executable = String(validatingUTF8: path) else {
            throw IdentityError.process
        }
        return Self(pid: pid, parent: info.pbi_ppid, uid: info.pbi_uid,
                    seconds: info.pbi_start_tvsec, micros: info.pbi_start_tvusec,
                    path: URL(fileURLWithPath: executable).resolvingSymlinksInPath().path)
    }
}

public enum IdentityError: Error {
    case process
    case peer
    case socket
    case message
}

public func socketPeer(_ fd: Int32) throws -> ProcessIdentity {
    var uid: uid_t = 0
    var gid: gid_t = 0
    var pid: pid_t = 0
    var size = socklen_t(MemoryLayout<pid_t>.size)
    guard getpeereid(fd, &uid, &gid) == 0,
          getsockopt(fd, SOL_LOCAL, LOCAL_PEERPID, &pid, &size) == 0,
          size == MemoryLayout<pid_t>.size else { throw IdentityError.peer }
    let observed = try ProcessIdentity.read(pid)
    guard observed.uid == uid, uid == getuid() else { throw IdentityError.peer }
    return observed
}

public func verifyChild(_ fd: Int32, parent: ProcessIdentity, executable: String) throws {
    let observed = try socketPeer(fd)
    guard observed.parent == UInt32(parent.pid), observed.path == executable,
          try ProcessIdentity.read(parent.pid) == parent else { throw IdentityError.peer }
}

public func disableBrokenPipe(_ fd: Int32) throws {
    var value: Int32 = 1
    guard setsockopt(fd, SOL_SOCKET, SO_NOSIGPIPE, &value, socklen_t(MemoryLayout<Int32>.size)) == 0 else {
        throw IdentityError.socket
    }
}
