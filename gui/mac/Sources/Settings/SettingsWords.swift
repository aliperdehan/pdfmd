import Foundation

/// How the Settings window says what the tables hold. `Settings.items` and `Settings.texts` keep the words of the command line ("1 = …; 0 = …"); a window
/// has switches and menus, so a row there gets a sentence for a person, a menu gets names in place of numbers, and what one sets once in a year stands behind
/// Advanced. A row that nobody wrote a sentence for takes the table's, turned round by `plain`; `--smoke-prefs` fails on one that still speaks in numbers.
enum SettingsWords {
    struct Page { let id: String; let title: String; let symbol: String }
    /// The pages in their order; `id` is the `tab` of the table.
    static let pages = [
        Page(id: "General", title: "General", symbol: "gearshape"),
        Page(id: "Editor", title: "Editor", symbol: "text.alignleft"),
        Page(id: "Colours", title: "Colours", symbol: "paintpalette"),
        Page(id: "Shortcuts", title: "Shortcuts", symbol: "keyboard"),
        Page(id: "Status bar", title: "Status Bar", symbol: "rectangle.bottomthird.inset.filled"),
        Page(id: "Build", title: "Build", symbol: "hammer"),
        Page(id: "Studio", title: "Result", symbol: "rectangle.split.2x1"),
        Page(id: "PDF", title: "PDF", symbol: "doc.richtext"),
        Page(id: "HTML", title: "HTML", symbol: "globe"),
        Page(id: "Preview", title: "Space Bar", symbol: "eye"),
        Page(id: "Popup", title: "Equations", symbol: "function"),
    ]

    /// Groups of a page, by title; what no group names comes first, under none.
    static let groups: [String: [(title: String, keys: [String])]] = [
        "Editor": [
            ("Text", ["fontName", "fontSize", "lineHeight", "wrapLines"]),
            ("Typing", ["tabWidth", "tabSpaces", "spellCheck"]),
            ("On the Screen", ["lineNumbers", "markBrackets", "markSameWords", "sidebarShown", "fileIcons"]),
            ("When Another Program Changes the File", ["reloadOnDiskChange", "outsideMarks"]),
            ("Pictures and Tables", ["pictureFolder", "pictureName", "tableFolder", "tableName", "tableGridColumns", "tableGridRows", "tableAskCells"]),
            ("New Documents", ["newFileName", "newFileExtension"]),
        ],
        "Studio": [("", ["startupWindow", "studioPaneMode", "studioFollow"])],
        "Preview": [("In Finder's Preview", ["previewFirst", "previewMetadata", "previewBreaks"]), ("Look", ["previewFont", "previewSize", "previewLineHeight", "previewWidth", "previewWindowWidth", "previewWindowHeight", "previewBackground"]), ("Source", ["previewSourceSize"])],
        "PDF": [("Pages", ["pdfDisplayMode", "pdfOpenFit"]), ("Sidebar", ["pdfThumbnails", "pdfSidebarMode"]), ("File", ["pdfAutoReload"])],
        "Popup": [
            ("Snippets", ["popEngine", "popMode", "popPdfmdEngine"]),
            ("Window", ["popLive", "popHideAfterCopy", "popPreviewAbove", "popLineNumbers", "popPreambleShown"]),
            ("Menu Bar", ["popMenuBar", "popHotkey", "popLaunchAtLogin", "popNoStartWindow"]),
        ],
    ]

    /// Numbers are for Advanced, but for these; and these, though no numbers, are.
    static let everyday: Set = ["fontSize", "lineHeight", "tabWidth", "previewSize", "previewLineHeight", "previewWidth", "previewWindowWidth", "previewWindowHeight", "previewSourceSize"]
    static let rare: Set = ["lineNumberSeparator", "textKit", "encodings", "themeCanvas", "pandocCommand", "htmlPreviewArguments", "htmlPreviewCSS", "buildWhenWatched", "pdfInterpolation", "pdfFindColor"]

    static func advanced(_ item: Settings.Item) -> Bool { if case .number = item.kind { return !everyday.contains(item.key) }; return rare.contains(item.key) }
    static func advanced(_ text: Settings.Text) -> Bool { rare.contains(text.key) }

    /// The entries of a menu, in the order of the setting's values.
    static let names: [String: [String]] = [
        "textKit": ["Newer (the system's)", "Older"],
        "htmlOpenAs": ["Web page", "Text"],
        "startupWindow": ["Text only", "Text and result"],
        "studioPaneMode": ["Live view", "PDF of the last build"],
        "pdfSidebarMode": ["Thumbnails", "Table of contents"],
        "pdfOpenFit": ["Fit width", "Fit page", "Actual size"],
        "pdfDisplayMode": ["One below the other", "One beside the other", "One at a time", "Two side by side, scrolling", "Two side by side"],
        "pdfInterpolation": ["Low", "None (fastest)", "High (slowest)"],
    ]

    /// The words of an `.options` setting that a person would not guess.
    static let options: [String: [String: String]] = [
        "previewFirst": ["preview": "Text as it will look", "source": "Source"],
        "popMode": ["display": "Display math", "inline": "Inline math", "text": "LaTeX text"],
        "fileIcons": ["colour": "Colour", "plain": "Plain", "page": "On a page", "simple": "Simple"],
        "popEngine": ["pdfmd": "pdfmd (Markdown)"],
        "popPdfmdEngine": ["auto": "Chosen by pdfmd"],
    ]

    /// Labels that a page's title or a group makes shorter.
    static let labels: [String: String] = [
        "fontSize": "Size (pt)", "wrapLines": "Wrap long lines", "lineNumbers": "Line numbers", "sidebarShown": "Sidebar in new windows", "tabSpaces": "Tab puts in spaces",
        "reloadOnDiskChange": "Take its changes at once", "outsideMarks": "Mark the changed lines", "newFileName": "Name", "newFileExtension": "Extension",
        "statusBar": "Show the status bar", "theme": "Light theme", "themeDark": "Dark theme", "buildArguments": "Extra words for pdfmd",
        "buildOpensPDF": "Open the PDF afterwards", "exportReveal": "Show an exported file in Finder", "startupWindow": "A new window shows", "studioPaneMode": "Beside the text",
        "pdfOpenFit": "Zoom on opening", "pdfThumbnails": "Show the sidebar", "pdfSidebarMode": "It shows", "keySwitchMode": "Switch between Plain Text and Studio",
        "popMode": "A LaTeX snippet is", "popHotkey": "Shortcut from any app", "popLineNumbers": "Line numbers", "popPreambleShown": "Show the preamble", "popMenuBar": "Stay in the menu bar",
        "pdfmdCommand": "Command that runs pdfmd", "tabWidth": "Tab width", "pairMarkOpacity": "Marks at the cursor: strength (%)", "statusSliceChars": "Characters counted at once",
        "studioServerTimeout": "Wait for pdfmd (s)", "studioRestartLimit": "Start pdfmd again", "studioRestartWindowSeconds": "Count its restarts for (s)", "buildStopGrace": "Time to end by itself (s)",
    ]

    /// The sentence under a label; "" = the label says it all.
    static let said: [String: String] = [
        "pdfmdCommand": "As you would type it in the Terminal. Leave it empty for the newest pdfmd on this Mac; About Colophon shows which one that is.",
        "quitAfterLastWindow": "Otherwise Colophon stays open, and a click on its Dock icon opens a new window.",
        "fontName": "", "fontSize": "", "wrapLines": "Otherwise the text scrolls sideways.", "lineNumbers": "", "spellCheck": "",
        "lineHeight": "As a multiple of the font's own height; 0 makes each line only as high as its letters need.",
        "tabWidth": "In characters.",
        "tabSpaces": "Otherwise a tab character, which YAML front matter does not allow. Option-Tab always puts one in.",
        "markBrackets": "When the cursor stands beside ( [ or {, both brackets of the pair are marked.",
        "markSameWords": "When a word is selected, the other places on the screen where it stands are marked.",
        "sidebarShown": "The files of the folder and the outline.", "fileIcons": "Their colours stand under Colours.",
        "reloadOnDiskChange": "What you typed stays. Otherwise the window keeps its text until you save or reload.",
        "outsideMarks": "A sign at the edge shows what stood there, with Put Back and Keep. Lines that both of you changed are always shown.",
        "pictureFolder": "Beside the document. A picture that the project has already stays where it is.", "pictureName": "{document}, {number} and {name}, the picture's own.",
        "tableFolder": "Beside the document, for a table's file (CSV, TSV, Excel, .ods) from elsewhere.", "tableName": "{name} is the file's own; {document} and {number} can stand here too.",
        "tableGridColumns": "In Insert > Table; the table can have more columns.", "tableGridRows": "In Insert > Table, with the head; the table can have more rows.", "tableAskCells": "0 never asks.",
        "newFileName": "", "newFileExtension": "For example md, txt or tex; none for no extension.",
        "encodings": "Offered by a click on the encoding in the status bar when a file is not UTF-8. IANA names with commas between them.",
        "lineNumberSeparator": "", "textKit": "The newer one is fast with very long texts. Only windows opened from now on use it.",
        "statusBar": "", "statusLines": "With some text selected, its own count stands in brackets; the same for characters and words.", "statusCharacters": "As one sees them: an emoji or a letter with its accent is one.",
        "statusWords": "", "statusLocation": "How many characters stand before the cursor.", "statusLine": "", "statusColumn": "", "statusSize": "", "statusEncoding": "", "statusLineEnding": "LF, CRLF or CR.",
        "theme": "", "themeDark": "Themes of CotEditor work here too.",
        "themeCanvas": "Text, background, cursor and selection. Otherwise only the colours of the syntax.",
        "themeWindow": "The window is dark around a dark theme and light around a light one, whatever the system has.",
        "htmlOpenAs": "", "htmlAutoReload": "It stays at the same place on the page. Otherwise it waits for Reload.",
        "startupWindow": "The result takes a moment longer to open.", "studioPaneMode": "The live view follows your typing; the PDF is what Build made.",
        "studioFollow": "Whichever of the two is moved, the other one follows. Also in the View menu.",
        "buildArguments": "As typed in the Terminal, for example --engine typst. Exports use them as well.",
        "buildOpensPDF": "In a window of its own; the keyboard stays with the text.",
        "buildWhenWatched": "When pdfmd --watch is rebuilding this file on every save already, Build only saves it. This builds it as well.",
        "exportReveal": "",
        "pdfAutoReload": "It keeps the page and the zoom. Otherwise it waits for Reload.", "pdfThumbnails": "", "pdfSidebarMode": "", "pdfOpenFit": "", "pdfDisplayMode": "",
        "pdfInterpolation": "How pictures are drawn when a page is zoomed.", "pdfFindColor": "Written as #RRGGBB.",
        "pandocCommand": "Only where pdfmd cannot make the live view. Leave it empty for the pandoc on this Mac.",
        "htmlPreviewArguments": "For that pandoc, for example --citeproc --number-sections.", "htmlPreviewCSS": "The path of a .css file that is added to that page.",
        "popEngine": "The LaTeX engines set formulas; pdfmd also sets Markdown, with tables.", "popMode": "", "popPdfmdEngine": "Typst takes about a second, pdflatex four, lualatex ten.",
        "popLive": "Otherwise with Command-R or Command-Return. Markdown snippets always wait for that.", "popHideAfterCopy": "Command-Return copies, closes the window and goes back to the app you came from.",
        "popPreviewAbove": "Otherwise below it.", "popLineNumbers": "", "popPreambleShown": "And the metadata, for a Markdown snippet.",
        "popMenuBar": "An icon there and the shortcut open the equation window from any app, also when no window is open.",
        "popHotkey": "For example ⌥⇧T or option+shift+t; none for no shortcut.", "popLaunchAtLogin": "", "popNoStartWindow": "Colophon starts with its icon in the menu bar only.",
        "keySwitchMode": "",
        "previewFirst": "Select a Markdown file in Finder and press the space bar; the switch at its right edge goes to the other.",
        "previewMetadata": "The YAML at the top of the file.", "previewBreaks": "As Obsidian does. Otherwise a paragraph runs on, as in the PDF.",
        "previewFont": "sans, serif or the name of a font on this Mac.", "previewSize": "", "previewLineHeight": "As a multiple of the size.", "previewWidth": "0 means as wide as the window.", "previewWindowWidth": "Finder may keep a size that you dragged the window to.", "previewWindowHeight": "",
        "previewBackground": "system, theme or a colour such as #FFFFFF; two with a comma are for light and dark.", "previewSourceSize": "Its font and colours are the editor's; YAML files are shown like this too.",
        "previewMaxKB": "A longer file is shown up to here.",
        // numbers whose help speaks to somebody who knows the program
        "statusSliceChars": "A longer text is counted in steps of this size, so that typing never waits for it.",
        "toolCacheSeconds": "How long Colophon remembers which pdfmd and pandoc this Mac has before it looks again.",
        "toolDiscoveryTimeout": "When Colophon looks for pdfmd and pandoc, it waits this long for an answer.",
        "buildTimeout": "A build that takes longer is stopped, with everything it started; 0 means never.",
        "buildStopGrace": "A build that is stopped has this long to end by itself.",
        "studioServerTimeout": "The result beside the text comes from pdfmd; when it has not answered after this time, the window says why.",
        "studioRestartLimit": "When pdfmd's server ends by itself, it is started again this many times; 0 means never.",
        "studioRestartWindowSeconds": "A start again counts for this long.",
        "pdfContentsOpenLevels": "When a file is opened: 1 shows the top entries only, 2 their children too.",
        "pdfReloadCoverMs": "While the new ones are being drawn; 0 changes them at once, with a blink.",
        "htmlCoverMs": "While the new one is being drawn; 0 changes it at once, with a blink.",
        "pdfSidebarWidth": "Dragging its edge sets it; 0 is the width that suits the thumbnails.",
        "pdfPageSideGutterPt": "At the left and right of the pages, when they fill the width.",
    ]

    /// The colours of the text, by role.
    static let roles: [String: String] = [
        "heading": "Headings", "key": "Keys in YAML", "list": "List markers", "emphasis": "Bold", "link": "Link text", "url": "Link targets", "math": "Maths", "code": "Code",
        "fence": "Code blocks", "comment": "Comments", "quote": "Quote markers", "italic": "Italic", "cite": "Citations and footnotes", "attribute": "Attributes in braces",
        "div": "Div fences", "calc": "Calculator", "tex": "TeX commands", "tag": "HTML tags", "entry": "Entries of BibTeX, environments of TeX", "string": "Quoted text in tables",
        "number": "Numbers in tables", "punct": "Separators in tables",
    ]

    static func label(_ key: String, _ table: String) -> String { labels[key] ?? table }
    static func sentence(_ key: String, _ help: String) -> String { said[key] ?? plain(help) }

    /// "0 = never" as a person writes it: "0: never", and a capital and a full stop.
    static func plain(_ help: String) -> String {
        var s = help.replacingOccurrences(of: "([;,(]) (empty|none|[0-9]+) = ", with: "$1 $2 means ", options: .regularExpression)
        s = s.replacingOccurrences(of: "\\(([0-9]+) = ", with: "($1 means ", options: .regularExpression).replacingOccurrences(of: "\\. ([0-9]+) = ", with: ". $1 means ", options: .regularExpression)
        s = s.replacingOccurrences(of: "command return", with: "Build").replacingOccurrences(of: "caret", with: "cursor").replacingOccurrences(of: "popup", with: "equation window")
        guard let first = s.first else { return s }
        s = first.uppercased() + s.dropFirst()
        return s.hasSuffix(".") || s.hasSuffix(")") && s.contains(". ") ? s : s + "."
    }
}
