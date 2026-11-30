import BCMissionIPC
import Darwin
import XCTest

final class PeerIdentityTests: XCTestCase {
    func testKernelPeerMatchesCurrentProcessOnAnonymousPair() throws {
        var sockets: [Int32] = [-1, -1]
        XCTAssertEqual(socketpair(AF_UNIX, SOCK_STREAM, 0, &sockets), 0)
        defer { sockets.forEach { _ = close($0) } }
        let identity = try ProcessIdentity.read(getpid())
        XCTAssertEqual(try socketPeer(sockets[0]), identity)
        XCTAssertThrowsError(try verifyChild(sockets[0], parent: identity, executable: identity.path))
    }

    func testClosedDescriptorCannotAuthorizeAPeer() {
        XCTAssertThrowsError(try socketPeer(-1))
    }
}
