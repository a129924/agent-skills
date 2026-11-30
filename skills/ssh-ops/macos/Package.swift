// swift-tools-version: 5.9
import PackageDescription

let package = Package(
    name: "SSHSession",
    platforms: [.macOS(.v13)],
    products: [
        .executable(name: "BCMissionApp", targets: ["BCMissionApp"]),
        .executable(name: "BCMissionAskpass", targets: ["BCMissionAskpass"]),
    ],
    targets: [
        .target(name: "BCMissionIPC"),
        .executableTarget(name: "BCMissionApp", dependencies: ["BCMissionIPC"]),
        .executableTarget(name: "BCMissionAskpass", dependencies: ["BCMissionIPC"]),
        .testTarget(name: "BCMissionIPCTests", dependencies: ["BCMissionIPC"]),
    ]
)
