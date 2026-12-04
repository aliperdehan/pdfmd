import Foundation

/// A window's private preview files. Closing and publishing are serialised so a
/// Pandoc run that returns late cannot recreate a closed window's directory.
final class PreviewCache {
    let directory = FileManager.default.temporaryDirectory.appendingPathComponent("colophon-preview-\(UUID().uuidString)", isDirectory: true)
    private let lock = NSLock()
    private var closed = false

    func write(_ data: Data, named name: String) throws -> URL? {
        lock.lock(); defer { lock.unlock() }
        guard !closed else { return nil }
        try FileManager.default.createDirectory(at: directory, withIntermediateDirectories: true)
        let file = directory.appendingPathComponent(name)
        try data.write(to: file, options: .atomic)
        return file
    }

    func close() {
        lock.lock(); defer { lock.unlock() }
        guard !closed else { return }
        closed = true
        try? FileManager.default.removeItem(at: directory)
    }

    deinit { close() }
}
