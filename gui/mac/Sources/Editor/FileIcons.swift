import AppKit

/// The icons of the file list: a mark for each type of file, from `gui/web/fileicons.json`, which the page reads too (`gui/web/js/fileicons.js` has the same rules).
/// The setting `fileIcons` chooses the look: "colour" (the mark in the colour of its group), "plain" (in the list's grey), "page" (small, on a sheet), "simple" (the system's own few).
struct FileIcons: Decodable {
    struct Pair: Decodable { let light: String, dark: String }
    struct Kind: Decodable { let endings: [String], colour: String?, sign: String, page: String }
    let looks: [String], colours: [String: Pair], svg: String, types: [String: Kind]

    /// Without the table (a damaged copy of the app) the list has the system's icons.
    static let table: FileIcons? = {
        do {
            guard let root = WebStudioController.webRoot() else { return nil }
            return try JSONDecoder().decode(FileIcons.self, from: Data(contentsOf: root.appendingPathComponent("fileicons.json")))
        } catch {
            FileHandle.standardError.write(Data("pdfmdedit: the icons of the file list cannot be read (\(error.localizedDescription))\n".utf8))
            return nil
        }
    }()
    private static let byEnding: [String: String] = Dictionary((table?.types ?? [:]).flatMap { name, kind in kind.endings.map { ($0, name) } }) { a, _ in a }
    private static var drawn: [String: NSImage] = [:]

    /// The type of a file by its last ending (`.kit` alone is one too); nil = none of the table's.
    static func type(of name: String) -> String? {
        let file = name.split(separator: "/").last ?? ""
        return file.lastIndex(of: ".").flatMap { byEnding[file[file.index(after: $0)...].lowercased()] }
    }

    /// The mark of a file and its colour (nil = the list's own grey); nil = the icon that the list has anyway.
    static func mark(for name: String, look: String = Settings.string("fileIcons")) -> (image: NSImage, colour: NSColor?)? {
        guard look != "simple", let table, let type = type(of: name), let kind = table.types[type] else { return nil }
        let key = (look == "page" ? "page/" : "sign/") + type
        guard let image = drawn[key] ?? draw(table.svg.replacingOccurrences(of: "%s", with: look == "page" ? kind.page : kind.sign)) else { return nil }
        drawn[key] = image
        return (image, look == "colour" ? kind.colour.map(Palette.fileColour) : nil)
    }

    private static func draw(_ svg: String) -> NSImage? {
        guard let image = NSImage(data: Data(svg.utf8)), image.isValid else { return nil }
        image.isTemplate = true
        return image
    }
}
