import AppKit
import PDFKit

/// Prints a PDF through the system's own panel: from a PDF's window, the text's window (the PDF of its last build) and the studio's page, which cannot print one itself.
final class PDFPrint: NSObject {
    private static var running: [PDFPrint] = []
    private let document: PDFDocument
    private init(_ document: PDFDocument) { self.document = document }

    /// The document at its own size, made smaller where the paper is; nil when it may not be printed.
    static func operation(_ document: PDFDocument, title: String, info: NSPrintInfo = .shared) -> NSPrintOperation? {
        guard !document.isLocked, document.allowsPrinting, document.pageCount > 0, let own = info.copy() as? NSPrintInfo else { return nil }
        let made = document.printOperation(for: own, scalingMode: .pageScaleDownToFit, autoRotate: true)
        made?.jobTitle = title
        return made
    }

    static func start(_ document: PDFDocument?, title: String, in window: NSWindow) {
        guard let document, let operation = operation(document, title: title) else {
            let alert = NSAlert()
            alert.messageText = "“\(title)” cannot be printed"
            alert.informativeText = document == nil ? "The file cannot be read as a PDF." : document!.isLocked ? "It is locked with a password." : "Its author does not allow printing."
            alert.beginSheetModal(for: window)
            return
        }
        let job = PDFPrint(document)            // the document lives as long as its panel
        running.append(job)
        operation.runModal(for: window, delegate: job, didRun: #selector(ended(_:success:context:)), contextInfo: nil)
    }

    static func start(_ url: URL, in window: NSWindow) { start(PDFDocument(url: url), title: url.lastPathComponent, in: window) }

    @objc private func ended(_ operation: NSPrintOperation, success: Bool, context: UnsafeMutableRawPointer?) { Self.running.removeAll { $0 === self } }
}
