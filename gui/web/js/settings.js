// SETTINGS, IN WORDS. What the page's Settings panel says about the rows of the table (api.js; `F.settingsSchema` for the colours): a name and, where the name
// does not say it all, one sentence; names for the choices; the groups of a page; what stands behind Advanced (the numbers, but for a few). The table keeps the
// command line's words. The Mac's window has its own (gui/mac/Sources/Settings/SettingsWords.swift): the same words for the same settings. No page in here.
(function (root) {
  "use strict";
  // key: [name, sentence, {value: name}]
  const WORDS = {
    fontSize: ["Size (px)"], tabWidth: ["Tab width", "In characters."], tabSpaces: ["Tab puts in spaces", "Otherwise a tab character, which YAML front matter does not allow. Esc and then Tab goes on to the next control."],
    wrapIndent: ["Indent of wrapped lines (%)", "A long line goes on as far in as it starts, by at most this share of the width."], textInset: ["Space beside the text (px)"], lineNumberSeparator: ["Line beside the line numbers"],
    fontSizeStep: ["Zoom step (px)", "What Zoom In and Zoom Out add or take."], editorKind: ["Editor", "The plain one has no colours; it is there for when the other one fails.", { codemirror: "CodeMirror", plain: "Plain text box" }],
    symbolInsert: ["Symbols are put in as", "", { ascii: "LaTeX ($\\alpha$)", unicode: "Characters (α)" }],
    markBrackets: ["Matching brackets", "With the cursor beside ( [ or {, both of the pair are marked."], markSameWords: ["The same word elsewhere", "With a word selected, its other places on the screen are marked."],
    pairMarkOpacity: ["Strength of these marks (%)"], bracketScanChars: ["Look for a bracket within (characters)", "0: in the whole text."],
    focusHint: ["Say how to leave focus mode"], focusLeaveButton: ["Leave button in focus mode", "In the corner at the bottom right. Esc leaves it as well."],
    autosaveDelayMs: ["Save after a pause of (ms)", "0: only when you save."], autosaveRetryMs: ["Try a failed save again after (ms)", "0: at the next change."], downloadLookMs: ["Look at a download every (ms)", ""], serverAnswerMs: ["Say that pdfmd does not answer after (ms)", "0: wait as long as it takes."],
    outsideMarks: ["Mark the changed lines", "A sign at the edge shows what stood there, with Put Back and Keep. Lines that both of you changed are always shown."],
    outsideWholeFilePercent: ["A file counts as rewritten above (%)", "Then no line is marked, and a notice offers the comparison."], outsideMarkOpacity: ["Ground of changed lines (%)", "0: only the sign at their edge."],
    outsideCardLines: ["Rows shown of the other version", "A longer one scrolls."], diskCheckMs: ["Look at the file every (ms)", "0: only when you come back to the window."],
    pictureFolder: ["Folder for pictures", "Beside the document. A picture that the project has already stays where it is."],
    pictureName: ["Name of a copied picture", "{document}, {number} and {name}, the picture\u2019s own."],
    tableFolder: ["Folder for tables", "Beside the document, for a table's file (CSV, TSV, Excel, .ods) from elsewhere."],
    tableName: ["Name of a copied table", "{name} is the file\u2019s own; {document} and {number} can stand here too."],
    tableGridColumns: ["Boxes side by side", "In Insert Table; the table can have more columns."],
    tableGridRows: ["Boxes below each other", "In Insert Table, with the head; the table can have more rows."],
    tableAskCells: ["Ask before a table with more cells than", "0 never asks."],
    fileIcons: ["Icons in the file list", "Their colours stand under Colours.", { colour: "Colour", plain: "Plain", page: "On a page", simple: "Simple" }],
    convertLayout: ["All formats as", "Cards show previews as you choose formats.", { names: "Names", cards: "Cards" }],
    convertMost: ["Formats used most", "How many of them follow the starred ones in Convert. 0: none."],
    tabNameMin: ["Shortest name on a tab (characters)", "Long names are cut when the tabs do not fit; the tab in front keeps its own. 0: never."],
    tellUpdates: ["Say when there is a newer version", "Asks GitHub once a day and shows a link. Nothing is installed."],
    reopenTabs: ["Open the tabs of the last time", "Otherwise a folder opens with its main document."],
    mainDocument: ["Main document of a folder", "What Build makes with Shift, when no file is pinned.", { keep: "The one it was opened with", newest: "The one saved last" }],
    encodings: ["Encodings to read", "Offered for a file that is not UTF-8. IANA names with commas between them."],
    findSeconds: ["Longest search (s)", "Then it is stopped. 0: never."], findListMost: ["Matches in the find bar's list", "All of them are counted and replaced."],
    statusSliceChars: ["Characters counted at once", "A longer text is counted in steps, so that typing never waits for it."], statusDelayMs: ["Pause before counting a long text (ms)"],
    inlineMarks: ["Markdown shown in Inline Editing", "", { whole: "Whole paragraph", cursor: "Only around the cursor" }],
    renderMode: ["Follows the text", "", { auto: "Chosen by the length", instant: "While you type", watch: "When the file is saved", manual: "Only on Reload" }],
    renderAutoMaxLines: ["A text is long above (lines)", "Chosen by the length: a longer one waits for the save."], renderDelayMs: ["Pause in the typing (ms)"],
    scrollTogether: ["Scroll with the text", "Whichever of the two is moved, the other one follows. Also in the View menu."],
    mirrorSource: ["Highlight the source", "A block under the pointer marks its lines in the text, and a selection marks its part of the live view. Also in the View menu."],
    mirrorRestMs: ["Pause after scrolling before that (ms)"],
    pdfCropPixels: ["Pixels for detecting margins"],
    wordAutoPage: ["Show Word pages automatically", "After a pause. In archives, always use Show the Page."],
    wordCacheMiB: ["Word preview cache (MiB)", "Private copies of document pages. Zero keeps none."],
    pdfFoldAfter: ["Fold PDF trays after this many pages", "Zero shows every page."],
    pdfHighlightColors: ["Highlighter's colours", "As #rrggbb, with commas between them."], pdfPenColors: ["Pen's colours", "Written the same way."], pdfPenWidth: ["Pen (pt)"], pdfHighlightWidth: ["Highlighter where there is no text (pt)"],
    pdfHighlightOpacity: ["Strength of the highlighter (%)"], pdfEraserSize: ["Eraser (pt)", "It takes every mark it touches."],
    theme: ["Light theme"], themeDark: ["Dark theme"], themeWindow: ["Window follows the theme", "Dark around a dark theme and light around a light one, whatever the system has."],
    themeCanvas: ["The theme colours the whole text", "Its ground, cursor and selection too, not only the syntax."],
  };
  const ROLES = { heading: "Headings", key: "Keys in YAML", list: "List markers", emphasis: "Bold", link: "Link text", url: "Link targets", math: "Maths", code: "Code", fence: "Code blocks", comment: "Comments", quote: "Quote markers",
    italic: "Italic", cite: "Citations and footnotes", attribute: "Attributes in braces", div: "Div fences", calc: "Calculator", tex: "TeX commands", tag: "HTML tags", entry: "BibTeX entries, TeX environments",
    string: "Quoted text in tables", number: "Numbers in tables", punct: "Separators in tables", lineNumbers: "Line numbers",
    fileText: "File list: texts", fileData: "File list: data and pictures", fileStyle: "File list: settings and styles", fileResult: "File list: results" };
  // the groups of a page by title; what none names stands first, or behind Advanced
  const GROUPS = {
    "Live view": [["Word previews", ["wordAutoPage", "wordCacheMiB"]]],
    PDF: [["PDF table", ["pdfFoldAfter", "pdfCropPixels"]], ["Highlighter", ["pdfHighlightColors"]], ["Pen and eraser", ["pdfPenColors", "pdfPenWidth", "pdfEraserSize"]]],
    Colours: [["Theme", ["theme", "themeDark", "themeWindow"]]],
    Editor: [["Text", ["fontSize", "tabWidth", "tabSpaces", "symbolInsert"]], ["Marks", ["markBrackets", "markSameWords"]], ["File list", ["fileIcons"]], ["Tabs", ["tabNameMin"]], ["Convert", ["convertLayout", "convertMost"]], ["Pictures and tables", ["pictureFolder", "pictureName", "tableFolder", "tableName", "tableGridColumns", "tableGridRows", "tableAskCells"]], ["When another program changes the file", ["outsideMarks"]], ["Opening a folder", ["reopenTabs", "mainDocument"]], ["Focus mode", ["focusHint", "focusLeaveButton"]]],
  };
  const EVERYDAY = new Set(["wordCacheMiB", "fontSize", "tabWidth", "pdfPenWidth", "pdfEraserSize"]), RARE = new Set(["encodings", "editorKind", "lineNumberSeparator", "themeCanvas"]);

  const role = key => (/^(color|category)\./.test(key) ? key.slice(key.indexOf(".") + 1) : "");
  const label = s => (role(s.key) ? ROLES[role(s.key)] || role(s.key) : WORDS[s.key]?.[0] || s.key);
  const sentence = s => (role(s.key) ? "" : WORDS[s.key] ? WORDS[s.key][1] || "" : s.help);
  const nameOf = (s, value) => WORDS[s.key]?.[2]?.[value] || (/^category\./.test(s.key) && value === "text" ? "plain text" : value);
  const rare = s => RARE.has(s.key) || /^category\./.test(s.key) || (s.kind === "number" && !EVERYDAY.has(s.key));
  // Whether every word of the search is in the row's name, sentence, key, choices or page.
  const found = (s, query) => { const has = [label(s), sentence(s), s.key, s.tab, ...(s.choices || []).map(c => nameOf(s, c)), role(s.key) && "colour color"].join(" ").toLowerCase(); return query.toLowerCase().split(/\s+/).every(w => has.includes(w)); };

  // The rows of one page: [{title, rows}], those of Advanced apart. A colour stands in a list of its own.
  function page(schema, tab) {
    const all = schema.filter(s => s.tab === tab), colours = all.filter(s => /^color\./.test(s.key)), common = all.filter(s => !rare(s) && !colours.includes(s)), groups = [];
    for (const [title, keys] of GROUPS[tab] || []) groups.push({ title, rows: keys.map(k => common.find(s => s.key === k)).filter(Boolean) });
    const left = common.filter(s => !groups.some(g => g.rows.includes(s)));
    return { groups: [{ title: "", rows: left }, ...groups].filter(g => g.rows.length), colours, rare: all.filter(rare) };
  }
  root.AppSettings = { label, sentence, nameOf, rare, found, page, words: WORDS, roles: ROLES };
})(typeof window === "undefined" ? globalThis : window);
