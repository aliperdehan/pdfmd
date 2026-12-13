-- pdfmd: universal markup (v3.29.13). Spellings that Markdown dialects, GitHub, Obsidian and Quarto share but Pandoc does not know,
-- carried into every writer as that writer's own. On in the pdfmd and obsidian flavours, a kind at a time (`pdfmd-options: markup: [callouts, ...]`,
-- `--markup`); pdfmd gives the kinds that take part as `-M pdfmd-markup=callouts,...` (run by hand without it, every kind does).
--
-- callouts   > [!NOTE]  > [!warning] A title  > [!tip]-   (GitHub, Obsidian: a block quote that starts with the marker);
--            ::: note  ::: {.warning title="Careful"}  ::: callout-tip  (a fenced div; Quarto's title is its first heading)
--            -> LaTeX a box (pdfmd's header file defines the pdfmdcallout environment: tcolorbox when installed, else a quote),
--            Typst a tinted block, HTML/EPUB a div.callout with its style, every other writer a block quote with a bold title.
-- toc        a paragraph that is [TOC], [[TOC]] or [[_TOC_]], <!-- toc -->, or a raw \tableofcontents (for the writers that are
--            not LaTeX): the table of contents where it stands. LaTeX \tableofcontents, Typst #outline(), Word a TOC field
--            (Word asks to update it when the file is opened), every other writer a list of links to the headings (to level 3).
-- center     <center>...</center>, <div align="center">, <div style="text-align: center">, ::: center, and a raw \begin{center}...
--            \end{center} (for the writers that are not LaTeX): LaTeX the center environment, Typst #align(center)[...], HTML and
--            EPUB a text-align div, Word and OpenDocument the paragraph style PdfmdCenter. PowerPoint keeps the text and says so once.
-- keep       ::: keep (also nobreak, keep-together), a div with style="break-inside: avoid", a raw \begin{samepage}...\end{samepage}:
--            the blocks stay on one page. LaTeX the samepage environment, Typst #block(breakable: false)[...], HTML a break-inside
--            div; Word keeps the paragraphs and links them to the next within the block. OpenDocument keeps the text with a note.
-- landscape  ::: landscape, a div with style="page: landscape", a raw \begin{landscape}...\end{landscape}: the blocks on landscape pages.
--            LaTeX the landscape environment (pdfmd's header file loads pdflscape unless one is defined already), Typst #page(flipped: true)[...], HTML a
--            named page, Word section breaks and OpenDocument master pages (the page setup of the document, turned).
-- space      vertical space on a line of its own: \vspace{1cm}, \vspace*{..}, \smallskip, \medskip, \bigskip, <br> (each one an em), a raw
--            #v(1cm): LaTeX \vspace{..}, Typst #v(..), HTML an empty div of that height, Word and OpenDocument empty paragraphs (a
--            line each, about), the Markdown family keeps what was written.
-- appendix   a raw \appendix, <!-- appendix -->, or a heading with the class .appendix (it starts the appendix): the sections after it
--            are lettered (A, B ... A.1). LaTeX \appendix, Typst a heading numbering of letters; only for a document that numbers
--            its sections (--number-sections). Other writers keep the headings and say once that the lettering is not made.
-- comments   an HTML comment (<!-- ... -->), shown instead of dropped (off unless `pdfmd-options: show-comments`): a box labelled Comment
--            in LaTeX, Typst, HTML and EPUB; a real Word comment in docx (anchored on the paragraph after it); a bracketed note for
--            an inline one; Markdown-family writers keep the comment as it is; OpenDocument and PowerPoint drop it, with a note once.
--            pdfmd's own markers (<!-- pdfmd: ... -->, <!-- pagebreak -->, <!-- toc -->, <!-- appendix -->) stay invisible.
-- highlight  ==marked text==, and <mark> where the reader keeps it: LaTeX \pdfmdhl{...} (soul's \hl; pdfmd's header file defines it),
--            Typst #highlight[...], HTML, EPUB and Markdown <mark>...</mark>, Word the character style PdfmdHighlight (yellow);
--            OpenDocument uses the same character style.
-- underline  <u>text</u> and <ins>text</ins> (raw HTML in every Markdown reader but Pandoc's own): Pandoc's Underline, so each writer draws
--            its own: LaTeX \ul (soul), Typst #underline, Word and OpenDocument underlined runs, HTML <u>. The Markdown family keeps the tags.
-- spans      Pandoc spans .caps, .wavy and .dotted: uppercase prose, wavy or dotted underline.
local enabled = nil
local function on(kind)
  return enabled == nil or enabled[kind] == true
end

local CALLOUT = {
  note = "note", tip = "tip", important = "important", warning = "warning", caution = "caution",
  info = "note", abstract = "note", summary = "note", tldr = "note", todo = "note", example = "note",
  success = "tip", check = "tip", done = "tip", hint = "tip",
  question = "important", help = "important", faq = "important",
  attention = "warning",
  failure = "caution", fail = "caution", missing = "caution", danger = "caution", error = "caution", bug = "caution",
}
local TITLE = {note = "Note", tip = "Tip", important = "Important", warning = "Warning", caution = "Caution", comment = "Comment"}
local EDGE = {note = "0969DA", tip = "1A7F37", important = "8250DF", warning = "9A6700", caution = "CF222E", comment = "6E7781"}
local TINT = {note = "EEF5FD", tip = "EDF7F0", important = "F4EFFC", warning = "FBF4E3", caution = "FDEEEF", comment = "F3F4F6"}

local CALLOUT_CSS = "<style>\n.callout { margin: 1em 0; padding: .5em 1em; border-left: 4px solid #888; break-inside: avoid; }\n"
  .. ".callout > p:first-child { margin-top: 0; } .callout > p:last-child { margin-bottom: 0; }\n"
  .. ".callout-title { font-weight: bold; }\n"
do
  for kind, edge in pairs(EDGE) do
    CALLOUT_CSS = CALLOUT_CSS .. ".callout-" .. kind .. " { border-left-color: #" .. edge .. "; background: #" .. TINT[kind] .. "; }\n"
  end
  CALLOUT_CSS = CALLOUT_CSS .. "</style>"
end

local function is_break(inline)
  return inline.t == "SoftBreak" or inline.t == "LineBreak"
end

-- (kind, title inlines or nil, body blocks) of a block quote that starts with [!KIND], else nil
local function callout_of_quote(quote)
  local first = quote.content[1]
  if not first or (first.t ~= "Para" and first.t ~= "Plain") then return nil end
  local head = first.content[1]
  if not head then return nil end
  local word, fold
  if head.t == "Str" then
    word = head.text:match("^%[!([%w_%-]+)%]%s*[%-%+]?$")
  elseif head.t == "Span" then
    fold = head.classes[1] and head.classes[1]:match("^pdfmd%-callout%-(%a+)$")
    if fold == "open" or fold == "closed" then word = head.attributes.type end
  end
  if not word then return nil end
  local kind = CALLOUT[word:lower()] or "note"
  local title, index = pandoc.Inlines({}), 2
  while first.content[index] and first.content[index].t == "Space" do index = index + 1 end
  while first.content[index] and not is_break(first.content[index]) do
    title[#title + 1] = first.content[index]
    index = index + 1
  end
  if #title == 0 and not CALLOUT[word:lower()] then title = pandoc.Inlines({pandoc.Str(word)}) end
  index = index + 1
  local body = pandoc.Blocks({})
  if first.content[index] then
    local rest = pandoc.Inlines({})
    for position = index, #first.content do rest[#rest + 1] = first.content[position] end
    body[#body + 1] = pandoc.Para(rest)
  end
  for position = 2, #quote.content do body[#body + 1] = quote.content[position] end
  return kind, (#title > 0 and title or nil), body, fold
end

-- (kind, title inlines or nil, body blocks) of a div that is a callout, else nil
local function callout_of_div(div)
  if div.classes:includes("pdfmd-mkdocs-callout") then
    if not PANDOC_WRITER_OPTIONS.variables["pdfmd-mkdocs-callouts"]
        and not (on("rst-callouts") and div.attributes.rst == "true") then return nil end
    local word = div.attributes.kind or "note"
    local title = (div.attributes.title or ""):gsub("%%(%x%x)", function(hex)
      return string.char(tonumber(hex, 16))
    end)
    local fold = div.attributes.fold
    return CALLOUT[word] or "note", pandoc.Inlines({pandoc.Str(title)}), div.content,
           (fold == "open" or fold == "closed") and fold or nil, title == ""
  end
  local kind
  for _, class in ipairs(div.classes) do
    local name = class:lower():gsub("^callout%-", "")
    if CALLOUT[name] and (class:lower() == name or class:lower():match("^callout%-")) then kind = CALLOUT[name]; break end
  end
  if not kind then return nil end
  local title = div.attributes["title"]
  local body = pandoc.Blocks({})
  local blocks = div.content
  local first_block = 1
  if (title == nil or title == "") and blocks[1] and blocks[1].t == "Header" then
    title = blocks[1].content
    first_block = 2
  end
  for position = first_block, #blocks do body[#body + 1] = blocks[position] end
  if type(title) == "string" then title = (title ~= "") and pandoc.Inlines({pandoc.Str(title)}) or nil end
  return kind, title, body
end

local function write_inlines(inlines, format)
  return pandoc.write(pandoc.Pandoc({pandoc.Plain(inlines)}), format):gsub("%s+$", "")
end

local function make_callout(kind, title, body, fold, untitled)
  local format = FORMAT or ""
  local heading = pandoc.Para({pandoc.Strong(title or pandoc.Inlines({pandoc.Str(TITLE[kind])}))})
  local out = pandoc.Blocks({})
  if format:match("^latex") then
    out[#out + 1] = pandoc.RawBlock("latex", "\\begin{pdfmdcallout}{pdfmd-" .. kind .. "}")
    if not untitled then out[#out + 1] = heading end
    out:extend(body)
    out[#out + 1] = pandoc.RawBlock("latex", "\\end{pdfmdcallout}")
  elseif format:match("^typst") then
    out[#out + 1] = pandoc.RawBlock("typst", '#block(width: 100%, inset: 8pt, radius: 2pt, fill: rgb("#' .. EDGE[kind]
      .. '").lighten(92%), stroke: (left: 2pt + rgb("#' .. EDGE[kind] .. '")))[')
    if not untitled then out[#out + 1] = heading end
    out:extend(body)
    out[#out + 1] = pandoc.RawBlock("typst", "]")
  elseif format:match("^html") and fold then
    local open = fold == "open" and " open" or ""
    local summary = pandoc.Inlines({
      pandoc.RawInline("html", '<details class="callout callout-' .. kind .. '"' .. open .. '>\n<summary>'),
    })
    if not untitled then summary:insert(heading.content[1]) end
    summary:insert(pandoc.RawInline("html", "</summary>"))
    out[#out + 1] = pandoc.Plain(summary)
    out:extend(body)
    out[#out + 1] = pandoc.RawBlock("html", "</details>")
  elseif format:match("^html") or format:match("^epub") then
    local inner = pandoc.Blocks({})
    if not untitled then inner:insert(pandoc.Div({heading}, pandoc.Attr("", {"callout-title"}))) end
    inner:extend(body)
    out[#out + 1] = pandoc.Div(inner, pandoc.Attr("", {"callout", "callout-" .. kind}))
  else
    local inner = pandoc.Blocks({})
    if not untitled then inner:insert(heading) end
    inner:extend(body)
    out[#out + 1] = pandoc.BlockQuote(inner)
  end
  return out
end

local function task_status(span)
  local code = tonumber(span.attributes.status)
  if not code or code % 1 ~= 0 or code < 33 or code > 0x10FFFF then return nil end
  local symbol = utf8.char(code)
  local format = FORMAT or ""
  local inlines = {pandoc.Str(symbol)}
  if format:match("^html") or format:match("^epub") then
    return pandoc.Span(inlines, pandoc.Attr("", {"task-status"}, {style = "border: 1px solid; padding-inline: .2em"}))
  elseif format:match("^latex") or format == "beamer" then
    return pandoc.RawInline("latex", "\\fbox{\\strut\\texttt{" .. write_inlines(inlines, "latex") .. "}}")
  elseif format:match("^typst") then
    return pandoc.RawInline("typst", '#box(stroke: black)[#raw(' .. string.format("%q", symbol) .. ')]')
  end
  return {pandoc.Str("☐"), pandoc.Space(), pandoc.Str(symbol)}
end


local HTML_SLIDES = {revealjs = true, s5 = true, slidy = true, slideous = true, dzslides = true, chunkedhtml = true}
local SPAN_STYLES = {wavy = "PdfmdWavy", dotted = "PdfmdDotted"}

local function decorated_span(span, tex_styles)
  local caps, decoration
  for _, class in ipairs(span.classes) do
    if class == "caps" then caps = true end
    if SPAN_STYLES[class] and not decoration then decoration = class end
  end
  if not caps and not decoration then return nil end
  if caps then
    span = span:walk({Str = function(word) return pandoc.Str(pandoc.text.upper(word.text)) end})
  end
  if not decoration then return span end
  local format = FORMAT or ""
  if format:match("^html") or format:match("^epub") or HTML_SLIDES[format] then
    local existing = (span.attributes.style or ""):gsub("[;%s]+$", "")
    span.attributes.style = (existing == "" and "" or existing .. "; ")
      .. "text-decoration: underline; text-decoration-style: " .. decoration
  elseif format == "docx" then
    span.content = {pandoc.Span(span.content, pandoc.Attr("", {}, {["custom-style"] = SPAN_STYLES[decoration]}))}
  elseif format == "odt" then
    -- Pandoc 3.1.3 ignores custom-style on ODT spans. The finisher supplies the named style.
    local open = '<text:span text:style-name="' .. SPAN_STYLES[decoration] .. '">'
    local content = pandoc.Inlines({pandoc.RawInline("opendocument", open)})
    content:extend(span.content)
    content:insert(pandoc.RawInline("opendocument", "</text:span>"))
    span.content = content
  elseif (tex_styles and (format == "latex" or format == "beamer")) or (format == "typst" and decoration == "dotted") then
    local tex = format ~= "typst"
    local open = tex and ("\\pdfmd" .. decoration .. "{") or '#underline(stroke: (dash: "dotted"))['
    local close = tex and "}" or "]"
    local raw = tex and "latex" or "typst"
    local content = pandoc.Inlines({pandoc.RawInline(raw, open)})
    content:extend(span.content)
    content:insert(pandoc.RawInline(raw, close))
    span.content = content
  elseif format ~= "markdown" and format ~= "commonmark_x" then
    span.content = {pandoc.Underline(span.content)}
  end
  return span
end


-- ---- toc -------------------------------------------------------------------------------------------------------------
local TOC_DEPTH = 3

local function is_toc_marker(block)
  if block.t == "Para" or block.t == "Plain" then
    local text = pandoc.utils.stringify(block):gsub("%s+", ""):lower()
    return text == "[toc]" or text == "[[toc]]" or text == "[[_toc_]]" or text == "[_toc_]" or text == "{:toc}"
  elseif block.t == "RawBlock" then
    local format = block.format:lower()
    local text = block.text:gsub("^%s+", ""):gsub("%s+$", "")
    if format == "html" or format == "html5" then
      local word = text:lower():match("^<!%-%-%s*(%a+)%s*%-%->$")
      return word == "toc"
    elseif format == "tex" or format == "latex" then
      return text == "\\tableofcontents"
    end
  end
  return false
end

-- a nested bullet list of links to the headings of `headers` ({level, id, inlines})
local function toc_list(headers)
  local function build(index, level)
    local items = {}
    while index <= #headers and headers[index].level >= level do
      local header = headers[index]
      local item = pandoc.Blocks({pandoc.Plain({pandoc.Link(header.inlines, "#" .. header.id)})})
      index = index + 1
      if index <= #headers and headers[index].level > header.level then
        local nested
        nested, index = build(index, headers[index].level)
        item[#item + 1] = nested
      end
      items[#items + 1] = item
    end
    return pandoc.BulletList(items), index
  end
  local base = headers[1].level
  for _, header in ipairs(headers) do if header.level < base then base = header.level end end
  local list = build(1, base)
  return list
end

local function make_toc(headers)
  local format = FORMAT or ""
  if format:match("^latex") then
    return pandoc.Blocks({pandoc.RawBlock("latex", "\\tableofcontents")})
  elseif format:match("^typst") then
    return pandoc.Blocks({pandoc.RawBlock("typst", "#outline()")})
  elseif format:match("^docx") then
    return pandoc.Blocks({pandoc.RawBlock("openxml",
      '<w:p><w:r><w:fldChar w:fldCharType="begin" w:dirty="true"/></w:r><w:r><w:instrText xml:space="preserve"> TOC \\o "1-'
      .. TOC_DEPTH .. '" \\h \\z \\u </w:instrText></w:r><w:r><w:fldChar w:fldCharType="separate"/></w:r><w:r><w:t>'
      .. 'Update this field to build the table of contents.</w:t></w:r><w:r><w:fldChar w:fldCharType="end"/></w:r></w:p>')})
  end
  if #headers == 0 then return pandoc.Blocks({}) end
  return pandoc.Blocks({pandoc.Para({pandoc.Strong({pandoc.Str("Contents")})}), toc_list(headers)})
end


-- ---- center ----------------------------------------------------------------------------------------------------------
local center_told = false

local function make_center(blocks)
  local format = FORMAT or ""
  local out = pandoc.Blocks({})
  if format:match("^latex") then
    out[#out + 1] = pandoc.RawBlock("latex", "\\begin{center}")
    out:extend(blocks)
    out[#out + 1] = pandoc.RawBlock("latex", "\\end{center}")
  elseif format:match("^typst") then
    out[#out + 1] = pandoc.RawBlock("typst", "#align(center)[")
    out:extend(blocks)
    out[#out + 1] = pandoc.RawBlock("typst", "]")
  elseif format:match("^html") or format:match("^epub") then
    out[#out + 1] = pandoc.Div(blocks, pandoc.Attr("", {}, {{"style", "text-align: center"}}))
  elseif format == "docx" or format == "odt" then
    -- pdfmd_office gives the paragraph style its alignment when it finishes the file
    out[#out + 1] = pandoc.Div(blocks, pandoc.Attr("", {}, {{"custom-style", "PdfmdCenter"}}))
  else
    if not center_told and format == "pptx" then
      center_told = true
      io.stderr:write(os.getenv("PDFMD_LUA_IDS") and "[pdfmd-lua:markup.lua:centre-unsupported] " or "", "NOTE  markup: centring is not applied to " .. format .. "; the text is kept as it is\n")
    end
    out:extend(blocks)
  end
  return out
end

local function is_center_div(div)
  for _, class in ipairs(div.classes) do
    if class == "centre" or class == "centred" or class == "centring"
        or class == "center" or class == "centered" or class == "centering" then return true end
  end
  if (div.attributes["align"] or ""):lower() == "center" then return true end
  return (div.attributes["style"] or ""):lower():match("text%-align%s*:%s*center") ~= nil
end

-- A div that already carries `text-align: center` in its style, for an HTML writer: make_center would write the same style back
-- and lose the other declarations (calc.lua's `padding-top: 0.75em; padding-bottom: 0.75em; text-align: center;` is such a div).
local function html_centred(div)
  local format = FORMAT or ""
  if not (format:match("^html") or format:match("^epub")) then return false end
  return (div.attributes["style"] or ""):lower():match("text%-align%s*:%s*center") ~= nil
end

local function raw_is(block, format_pattern, text_pattern)
  if block.t ~= "RawBlock" then return false end
  local format = block.format:lower()
  if not format:match(format_pattern) then return false end
  return block.text:lower():gsub("^%s+", ""):gsub("%s+$", ""):match(text_pattern) ~= nil
end

-- LaTeX and Beamer can render these raw TeX environments directly.
local writer = FORMAT or ""
local preserve_tex_environments = writer:match("^latex") ~= nil or writer == "beamer"

-- the pairs <center> ... </center> (and raw TeX centre pairs in other writers) of one list of blocks
local function center_pairs(blocks)
  local out, changed, index = pandoc.Blocks({}), false, 1
  while index <= #blocks do
    local block = blocks[index]
    local close_pattern
    if raw_is(block, "^html", "^<center>$") then close_pattern = {"^html", "^</center>$"}
    elseif not preserve_tex_environments and raw_is(block, "^te?x?$", "^\\begin{center}$") then close_pattern = {"^te?x?$", "^\\end{center}$"}
    elseif not preserve_tex_environments and raw_is(block, "^latex$", "^\\begin{center}$") then close_pattern = {"^latex$", "^\\end{center}$"} end
    local last
    if close_pattern then
      for position = index + 1, #blocks do
        if raw_is(blocks[position], close_pattern[1], close_pattern[2]) then last = position; break end
      end
    end
    if last then
      local inner = pandoc.Blocks({})
      for position = index + 1, last - 1 do inner[#inner + 1] = blocks[position] end
      out:extend(make_center(inner))
      index, changed = last + 1, true
    else
      out[#out + 1] = block
      index = index + 1
    end
  end
  if changed then return out end
  return nil
end


-- ---- underline -------------------------------------------------------------------------------------------------------
-- <u>...</u> / <ins>...</ins> within one list of inlines (the tags are RawInline html, the text between them ordinary inlines)
local function underline_runs(inlines)
  local out, changed, index = pandoc.Inlines({}), false, 1
  while index <= #inlines do
    local item = inlines[index]
    local done = false
    if item.t == "RawInline" and item.format == "html" then
      local tag = item.text:lower():match("^<(%a+)%s*>$")
      if tag == "u" or tag == "ins" then
        for position = index + 1, #inlines do
          local other = inlines[position]
          if other.t == "RawInline" and other.format == "html" and other.text:lower():match("^</" .. tag .. "%s*>$") then
            local inner = pandoc.Inlines({})
            for at = index + 1, position - 1 do inner[#inner + 1] = inlines[at] end
            out[#out + 1] = pandoc.Underline(inner)
            index, changed, done = position + 1, true, true
            break
          end
        end
      end
    end
    if not done then
      out[#out + 1] = item
      index = index + 1
    end
  end
  if changed then return out end
  return nil
end


-- ---- highlight -------------------------------------------------------------------------------------------------------
local highlight_told = false

local function marked(inlines)
  local format = FORMAT or ""
  local out = pandoc.Inlines({})
  if format:match("^latex") then
    out[#out + 1] = pandoc.RawInline("latex", "\\pdfmdhl{")
    out:extend(inlines)
    out[#out + 1] = pandoc.RawInline("latex", "}")
  elseif format:match("^typst") then
    out[#out + 1] = pandoc.RawInline("typst", "#highlight[")
    out:extend(inlines)
    out[#out + 1] = pandoc.RawInline("typst", "]")
  elseif format:match("^html") or format:match("^epub") or format:match("markdown") or format:match("^gfm")
      or format:match("^commonmark") then
    out[#out + 1] = pandoc.RawInline("html", "<mark>")
    out:extend(inlines)
    out[#out + 1] = pandoc.RawInline("html", "</mark>")
  elseif format == "docx" or format == "odt" then
    out[#out + 1] = pandoc.Span(inlines, pandoc.Attr("", {}, {{"custom-style", "PdfmdHighlight"}}))
  else
    if not highlight_told and format == "pptx" then
      highlight_told = true
      io.stderr:write(os.getenv("PDFMD_LUA_IDS") and "[pdfmd-lua:markup.lua:highlight-unsupported] " or "", "NOTE  markup: highlighting is not applied to " .. format .. "; the text is kept as it is\n")
    end
    out:extend(inlines)
  end
  return out
end

-- ==text== across the Str and Space elements of one list of inlines (Pandoc splits "==a b==" into "==a", Space, "b==")
local function highlight_runs(inlines)
  local out, changed, index = pandoc.Inlines({}), false, 1
  while index <= #inlines do
    local item = inlines[index]
    local done = false
    if item.t == "Str" and item.text:match("^==[^=]") then
      local last
      for position = index, #inlines do
        local other = inlines[position]
        if other.t == "Str" and other.text:match("[^=]==%p*$") and (position > index or item.text:match("^==.-[^=]==%p*$")) then
          last = position
          break
        end
        if other.t ~= "Str" and other.t ~= "Space" and other.t ~= "Emph" and other.t ~= "Strong" and other.t ~= "Code"
            and other.t ~= "Link" and other.t ~= "SoftBreak" and other.t ~= "Quoted" and other.t ~= "Span" then
          break
        end
      end
      if last then
        local inner = pandoc.Inlines({})
        for position = index, last do inner[#inner + 1] = inlines[position] end
        local tail = ""
        inner[1] = pandoc.Str(inner[1].text:gsub("^==", ""))
        local final = inner[#inner]
        local body, punct = final.text:match("^(.-)==(%p*)$")
        inner[#inner] = pandoc.Str(body)
        tail = punct or ""
        local cleaned = pandoc.Inlines({})
        for _, part in ipairs(inner) do
          if not (part.t == "Str" and part.text == "") then cleaned[#cleaned + 1] = part end
        end
        out:extend(marked(cleaned))
        if tail ~= "" then out[#out + 1] = pandoc.Str(tail) end
        index, changed, done = last + 1, true, true
      end
    end
    if not done then
      out[#out + 1] = item
      index = index + 1
    end
  end
  if changed then return out end
  return nil
end


-- ---- keep ------------------------------------------------------------------------------------------------------------
local keep_told = false

local function is_keep_div(div)
  for _, class in ipairs(div.classes) do
    if class == "keep" or class == "nobreak" or class == "keep-together" then return true end
  end
  return (div.attributes["style"] or ""):lower():match("break%-inside%s*:%s*avoid") ~= nil
end

local function make_keep(blocks)
  local format = FORMAT or ""
  local out = pandoc.Blocks({})
  if format:match("^latex") then
    out[#out + 1] = pandoc.RawBlock("latex", "\\begin{samepage}")
    out:extend(blocks)
    out[#out + 1] = pandoc.RawBlock("latex", "\\end{samepage}")
  elseif format:match("^typst") then
    out[#out + 1] = pandoc.RawBlock("typst", "#block(breakable: false)[")
    out:extend(blocks)
    out[#out + 1] = pandoc.RawBlock("typst", "]")
  elseif format:match("^html") or format:match("^epub") then
    out[#out + 1] = pandoc.Div(blocks, pandoc.Attr("", {}, {{"style", "break-inside: avoid"}}))
  elseif format == "docx" then
    -- Mark the run without replacing the writer's paragraph styles, list numbering or table structure.
    out[#out + 1] = pandoc.RawBlock("openxml", '<w:p w:rsidR="00D0F003"/>')
    out:extend(blocks)
    out[#out + 1] = pandoc.RawBlock("openxml", '<w:p w:rsidR="00D0F004"/>')
  else
    if not keep_told and (format == "odt" or format == "pptx") then
      keep_told = true
      io.stderr:write(os.getenv("PDFMD_LUA_IDS") and "[pdfmd-lua:markup.lua:keep-unsupported] " or "", "NOTE  markup: keeping blocks together is not applied to " .. format .. "; the text is kept as it is\n")
    end
    out:extend(blocks)
  end
  return out
end


-- ---- landscape -------------------------------------------------------------------------------------------------------
local landscape_told = false
-- WeasyPrint (and a browser) go back to the first page type only when it has a name too: the rest of the page is `pdfmd-normal`
local LANDSCAPE_CSS = "<style>\n@page landscape { size: landscape; }\n@page pdfmd-normal { }\nbody { page: pdfmd-normal; }\n"
  .. ".pdfmd-landscape { page: landscape; }\n</style>"
local landscape_used = false
local measure_layout = false
local no_named_pages = false          -- set by pdfmd for an engine whose pages cannot be named (Calibre)

local function is_landscape_div(div)
  for _, class in ipairs(div.classes) do
    if class == "landscape" then return true end
  end
  return (div.attributes["style"] or ""):lower():match("page%s*:%s*landscape") ~= nil
end

local function make_landscape(blocks)
  local format = FORMAT or ""
  local out = pandoc.Blocks({})
  if measure_layout and (format == "latex" or format == "typst") then
    return pandoc.Blocks({pandoc.Div(blocks, pandoc.Attr("", {"pdfmd-measure-landscape"}))})
  elseif format:match("^latex") then
    out[#out + 1] = pandoc.RawBlock("latex", "\\begin{landscape}")
    out:extend(blocks)
    out[#out + 1] = pandoc.RawBlock("latex", "\\end{landscape}")
  elseif format:match("^typst") then
    out[#out + 1] = pandoc.RawBlock("typst", "#page(flipped: true)[")
    out:extend(blocks)
    out[#out + 1] = pandoc.RawBlock("typst", "]")
  elseif (format:match("^html") or format:match("^epub")) and not no_named_pages then
    landscape_used = true
    out[#out + 1] = pandoc.Div(blocks, pandoc.Attr("", {"pdfmd-landscape"}, {}))
  elseif format:match("^docx") then
    -- two section breaks, written with the document's real page setup when pdfmd_office finishes the file: one ends the
    -- portrait pages before the block, one ends the landscape pages of the block
    out[#out + 1] = pandoc.RawBlock("openxml", '<w:p><w:pPr><w:sectPr w:rsidR="00D0F001"/></w:pPr></w:p>')
    out:extend(blocks)
    out[#out + 1] = pandoc.RawBlock("openxml", '<w:p><w:pPr><w:sectPr w:rsidR="00D0F002"/></w:pPr></w:p>')
  elseif format == "odt" then
    out[#out + 1] = pandoc.RawBlock("opendocument", "<!--pdfmd-landscape-->")
    out:extend(blocks)
    out[#out + 1] = pandoc.RawBlock("opendocument", "<!--/pdfmd-landscape-->")
  elseif no_named_pages or format == "pptx" then
    if not landscape_told then
      landscape_told = true
      io.stderr:write(os.getenv("PDFMD_LUA_IDS") and "[pdfmd-lua:markup.lua:landscape-unsupported] " or "", "NOTE  markup: landscape pages are not made in " .. (no_named_pages and "this PDF engine" or format)
        .. "; the text is kept as it is\n")
    end
    out:extend(blocks)
  else
    out:extend(blocks)
  end
  return out
end

-- a raw TeX environment the reader kept as one block (\begin{center} ... \end{center}) for a writer that is not LaTeX: its text is
-- read as Markdown and made the writer's own, for the kinds that are on
local ENVIRONMENTS = {center = {"center", make_center}, samepage = {"keep", make_keep}, landscape = {"landscape", make_landscape}}

local function tex_environments(blocks)
  if preserve_tex_environments then return nil end
  local out, changed = pandoc.Blocks({}), false
  for _, block in ipairs(blocks) do
    local done = false
    if block.t == "RawBlock" and (block.format:lower() == "tex" or block.format:lower() == "latex") then
      local name, inner = block.text:match("^%s*\\begin{(%a+)}(.-)\\end{%1}%s*$")
      local entry = name and ENVIRONMENTS[name]
      if entry and on(entry[1]) then
        out:extend(entry[2](pandoc.read(inner, "markdown").blocks))
        changed, done = true, true
      end
    end
    if not done then out[#out + 1] = block end
  end
  if changed then return out end
  return nil
end



-- ---- appendix --------------------------------------------------------------------------------------------------------
local appendix_told = false

local function appendix_marker(block)
  if block.t == "RawBlock" then
    local format = block.format:lower()
    local text = block.text:gsub("^%s+", ""):gsub("%s+$", "")
    if (format == "tex" or format == "latex") and text == "\\appendix" then return true end
    if format == "html" or format == "html5" then
      return text:lower():match("^<!%-%-%s*(%a+)%s*%-%->$") == "appendix"
    end
  end
  return false
end

local function numbered()
  local options = PANDOC_WRITER_OPTIONS
  return options ~= nil and options.number_sections == true
end

local function appendix_blocks()
  local format = FORMAT or ""
  if format:match("^latex") then
    return pandoc.Blocks({pandoc.RawBlock("latex", "\\appendix")})
  elseif format:match("^typst") then
    if not numbered() then return pandoc.Blocks({}) end
    return pandoc.Blocks({pandoc.RawBlock("typst", '#set heading(numbering: "A.1")\n#counter(heading).update(0)')})
  end
  if not appendix_told and numbered() then
    appendix_told = true
    io.stderr:write(os.getenv("PDFMD_LUA_IDS") and "[pdfmd-lua:markup.lua:appendix-unsupported] " or "", "NOTE  markup: the appendix is lettered in LaTeX and Typst only; " .. format .. " keeps its numbering\n")
  end
  return pandoc.Blocks({})
end

-- the blocks of one document with the appendix start made the writer's own (a heading with .appendix starts it too)
local function appendix_pass(blocks)
  local out, changed, started = pandoc.Blocks({}), false, false
  for _, block in ipairs(blocks) do
    if appendix_marker(block) then
      if not started then out:extend(appendix_blocks()) end
      started, changed = true, true
    elseif block.t == "Header" and block.classes:includes("appendix") and not started then
      out:extend(appendix_blocks())
      started, changed = true, true
      out[#out + 1] = block
    else
      out[#out + 1] = block
    end
  end
  if changed then return out end
  return nil
end


-- ---- comments --------------------------------------------------------------------------------------------------------
local comment_told = false
local comment_id = 0
local QUIET = {pagebreak = true, ["page-break"] = true, newpage = true, ["new-page"] = true, toc = true, appendix = true}

-- the text of an HTML comment that is meant to be shown, else nil (an empty one, pdfmd's own and the markers of the other kinds are not)
local function comment_text(raw)
  if raw.format:lower() ~= "html" and raw.format:lower() ~= "html5" then return nil end
  local text = raw.text:gsub("^%s+", ""):gsub("%s+$", "")
  local inner = text:match("^<!%-%-(.-)%-%->$")
  if not inner then return nil end
  inner = inner:gsub("^%s+", ""):gsub("%s+$", "")
  local lower = inner:lower()
  if inner == "" or lower:match("^pdfmd") or QUIET[lower] then return nil end
  return inner
end

local function comment_inlines(text)
  local inlines = pandoc.Inlines({})
  local first = true
  for line in (text .. "\n"):gmatch("(.-)\n") do
    if not first then inlines[#inlines + 1] = pandoc.SoftBreak() end
    first = false
    for word in line:gmatch("%S+") do
      if #inlines > 0 and inlines[#inlines].t ~= "SoftBreak" then inlines[#inlines + 1] = pandoc.Space() end
      inlines[#inlines + 1] = pandoc.Str(word)
    end
  end
  return inlines
end

local function word_comment(text)
  comment_id = comment_id + 1
  local id = tostring(comment_id)
  local start = pandoc.Span(comment_inlines(text), pandoc.Attr("", {"comment-start"}, {{"id", id}, {"author", "Markdown comment"}}))
  local finish = pandoc.Span({}, pandoc.Attr("", {"comment-end"}, {{"id", id}}))
  return start, finish
end

local function show_comments(blocks)
  local format = FORMAT or ""
  if format:match("markdown") or format:match("^gfm") or format:match("^commonmark") then return nil end
  local out, changed, index = pandoc.Blocks({}), false, 1
  while index <= #blocks do
    local block = blocks[index]
    local text = block.t == "RawBlock" and comment_text(block) or nil
    if text then
      changed = true
      if format:match("^docx") then
        local start, finish = word_comment(text)
        local following = blocks[index + 1]
        if following and (following.t == "Para" or following.t == "Plain") then
          local inlines = pandoc.Inlines({start})
          inlines:extend(following.content)
          inlines[#inlines + 1] = finish
          out[#out + 1] = pandoc.Para(inlines)
          index = index + 1
        else
          out[#out + 1] = pandoc.Para({start, finish})
        end
      elseif format:match("^latex") or format:match("^typst") or format:match("^html") or format:match("^epub") then
        out:extend(make_callout("comment", pandoc.Inlines({pandoc.Str("Comment")}), pandoc.Blocks({pandoc.Para(comment_inlines(text))})))
      else
        if not comment_told then
          comment_told = true
          io.stderr:write(os.getenv("PDFMD_LUA_IDS") and "[pdfmd-lua:markup.lua:comments-unsupported] " or "", "NOTE  markup: comments are not shown in " .. format .. "\n")
        end
      end
    else
      out[#out + 1] = block
    end
    index = index + 1
  end
  if changed then return out end
  return nil
end

local function show_inline_comments(inlines)
  local format = FORMAT or ""
  if format:match("markdown") or format:match("^gfm") or format:match("^commonmark") then return nil end
  local out, changed = pandoc.Inlines({}), false
  for _, item in ipairs(inlines) do
    local text = item.t == "RawInline" and comment_text(item) or nil
    if text then
      changed = true
      if format:match("^docx") then
        local start, finish = word_comment(text)
        out[#out + 1] = start
        out[#out + 1] = finish
      elseif format:match("^latex") or format:match("^typst") or format:match("^html") or format:match("^epub") then
        out[#out + 1] = pandoc.Emph({pandoc.Str("[comment: " .. text:gsub("%s+", " ") .. "]")})
      end
    else
      out[#out + 1] = item
    end
  end
  if changed then return out end
  return nil
end


-- ---- space -----------------------------------------------------------------------------------------------------------
local SKIPS = {smallskip = "3pt", medskip = "6pt", bigskip = "12pt"}

-- the length of a block that is only vertical space, else nil
local function space_length(block)
  if block.t == "Para" or block.t == "Plain" then
    -- <br><br> alone on a line is a paragraph of raw inlines
    local count = 0
    for _, item in ipairs(block.content) do
      if item.t == "RawInline" and item.format:lower():match("^html") and item.text:lower():match("^<br%s*/?>$") then
        count = count + 1
      elseif item.t ~= "Space" and item.t ~= "SoftBreak" then
        return nil
      end
    end
    return count > 0 and (count .. "em") or nil
  end
  if block.t ~= "RawBlock" then return nil end
  local format = block.format:lower()
  local text = block.text:gsub("^%s+", ""):gsub("%s+$", "")
  if format == "tex" or format == "latex" then
    local name = text:match("^\\(%a+)$")
    if name and SKIPS[name] then return SKIPS[name] end
    local length = text:match("^\\vspace%*?{%s*(%-?[%d%.]+%s*%a%a)%s*}$")
    if length then return (length:gsub("%s+", "")) end
  elseif format == "html" or format == "html5" then
    local count, rest = 0, text:lower()
    while true do
      local after = rest:match("^<br%s*/?>%s*(.*)$")
      if not after then break end
      count, rest = count + 1, after
    end
    if count > 0 and rest == "" then return count .. "em" end
  elseif format == "typst" then
    local length = text:match("^#v%(%s*(%-?[%d%.]+%s*%a+)%s*%)$")
    if length then return (length:gsub("%s+", "")) end
  end
  return nil
end

local function points_of(length)
  local number, unit = length:match("^(%-?[%d%.]+)(%a+)$")
  local value = tonumber(number)
  if not value then return 12 end
  local factor = ({pt = 1, bp = 1, mm = 2.845, cm = 28.45, ["in"] = 72.27, pc = 12, em = 12, ex = 6, px = 0.75})[unit] or 1
  return value * factor
end

local function make_space(length)
  local format = FORMAT or ""
  if format:match("^latex") then
    return pandoc.Blocks({pandoc.RawBlock("latex", "\\vspace{" .. length .. "}")})
  elseif format:match("^typst") then
    return pandoc.Blocks({pandoc.RawBlock("typst", "#v(" .. length .. ")")})
  elseif format:match("^html") or format:match("^epub") then
    return pandoc.Blocks({pandoc.Div({}, pandoc.Attr("", {}, {{"style", "height: " .. length}}))})
  elseif format == "docx" or format == "odt" or format == "pptx" then
    local lines = math.max(1, math.floor(points_of(length) / 12 + 0.5))
    local out = pandoc.Blocks({})
    for _ = 1, lines do out[#out + 1] = pandoc.Para({pandoc.Str("\u{a0}")}) end
    return out
  end
  return nil
end

local function space_pass(blocks)
  local out, changed = pandoc.Blocks({}), false
  for _, block in ipairs(blocks) do
    local length = space_length(block)
    local made = length and make_space(length)
    if made then
      out:extend(made)
      changed = true
    else
      out[#out + 1] = block
    end
  end
  if changed then return out end
  return nil
end

function Pandoc(doc)
  measure_layout = tostring(PANDOC_WRITER_OPTIONS.variables["pdfmd-measure-role"] or "") == "dump"
  no_named_pages = doc.meta["pdfmd-no-named-pages"] ~= nil
  local enabled_list = doc.meta["pdfmd-markup"]
  if enabled_list ~= nil then
    enabled = {}
    for word in pandoc.utils.stringify(enabled_list):gmatch("[%w_%-]+") do
      enabled[word == "centre" and "center" or word] = true
    end
  end
  local used = {callouts = false}
  local tex_styles = doc.meta["pdfmd-span-tex"] == true
  doc.meta["pdfmd-span-tex"] = nil
  local walked = doc:walk({
    BlockQuote = function(quote)
      if not on("callouts") then return nil end
      local kind, title, body, fold = callout_of_quote(quote)
      if not kind then return nil end
      used.callouts = true
      return make_callout(kind, title, body, fold)
    end,
    Inlines = function(inlines)
      local after
      if on("comments") and enabled ~= nil and enabled["comments"] then after = show_inline_comments(inlines) end
      if on("highlight") and not (FORMAT or ""):match("^markdown") then
        after = highlight_runs(after or inlines) or after
      end
      if on("underline") and not ((FORMAT or ""):match("markdown") or (FORMAT or ""):match("^gfm") or (FORMAT or ""):match("^commonmark")) then
        after = underline_runs(after or inlines) or after
      end
      return after
    end,
    Span = function(span)
      if span.classes[1] == "pdfmd-task" then return task_status(span) end
      -- Pandoc 3.12 with +mark (or a Span written by hand) keeps the class: <mark> in HTML-like writers, the writer's own elsewhere
      if on("highlight") and #span.classes == 1 and span.classes[1] == "mark" and #span.attributes == 0 and span.identifier == "" then
        return marked(span.content)
      end
      if on("spans") then return decorated_span(span, tex_styles) end
    end,
    Blocks = function(blocks)
      local after = tex_environments(blocks)
      if on("center") then
        after = center_pairs(after or blocks) or after
      end
      if on("comments") and enabled ~= nil and enabled["comments"] then
        after = show_comments(after or blocks) or after
      end
      if on("space") then
        after = space_pass(after or blocks) or after
      end
      return after
    end,
    Div = function(div)
      if on("center") and is_center_div(div) then
        if html_centred(div) then return nil end        -- already what make_center writes; rebuilding it dropped the rest of the style
        return make_center(div.content)
      end
      if on("keep") and is_keep_div(div) then
        return make_keep(div.content)
      end
      if on("landscape") and is_landscape_div(div) then
        return make_landscape(div.content)
      end
      if not on("callouts") and not (on("rst-callouts") and div.attributes.rst == "true"
          and div.classes:includes("pdfmd-mkdocs-callout")) then return nil end
      local kind, title, body, fold, untitled = callout_of_div(div)
      if not kind then return nil end
      used.callouts = true
      return make_callout(kind, title, body, fold, untitled)
    end,
  })
  if on("appendix") then
    walked.blocks = appendix_pass(walked.blocks) or walked.blocks
  end
  if on("toc") then
    local headers = {}
    walked:walk({
      traverse = "topdown",
      Div = function(div)
        if div.classes:includes("pdfmd-hidden-content") then return div, false end
      end,
      Header = function(header)
        if header.level <= TOC_DEPTH and header.identifier ~= "" then
          headers[#headers + 1] = {level = header.level, id = header.identifier, inlines = header.content}
        end
      end,
    })
    local blocks = pandoc.Blocks({})
    for _, block in ipairs(walked.blocks) do
      if is_toc_marker(block) and not (block.t == "RawBlock" and (FORMAT or ""):match("^latex") and block.format:match("tex")) then
        blocks:extend(make_toc(headers))
      else
        blocks[#blocks + 1] = block
      end
    end
    walked.blocks = blocks
  end
  local format = FORMAT or ""
  if (used.callouts or landscape_used) and (format:match("^html") or format:match("^epub")) then
    local before = walked.meta["include-before"]
    local style = pandoc.MetaBlocks({pandoc.RawBlock("html", (used.callouts and CALLOUT_CSS or "") .. (landscape_used and LANDSCAPE_CSS or ""))})
    if before == nil then
      walked.meta["include-before"] = pandoc.MetaList({style})
    elseif before.t == "MetaList" then
      before[#before + 1] = style
      walked.meta["include-before"] = before
    else
      walked.meta["include-before"] = pandoc.MetaList({before, style})
    end
  end
  return walked
end
