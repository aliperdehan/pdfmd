-- pdfmd: cell tags of pipe tables: one cell's alignment, merged cells, vertical alignment, and a table's widths and heights
-- (v3.31.52 for `<l>` `<c>` `<r>`, entry 3el; spans, vertical alignment and sizes, entry 3fa).
--
-- pdfmd's pre-pass (lib/pdfmd_tables/celltags.py) reads every spelling of a cell tag (`<c>`, `&mc&`, `<merge-up, top>`, a bare `<<`
-- ...) and of a table's attribute line, and writes short raw tags:
--
--   <pc c2 r2 hc vm>    in front of a cell: the owner of a merged region (2 columns, 2 rows), or a cell with its own alignment
--   <pc xl>, <pc xu>    a cell that the owner covers (the owner is to its left, or above it): dropped here
--   <pt c2w=3cm r3ht=1.5cm v=m>    in the first header cell: the table's settings (`w` width, `ht` least height, `h` and `v` alignment;
--                                  `c2` / `r3` for column 2 / row 3, nothing for the table)
--
-- Pandoc's pipe tables have no spans, so this filter makes them: the owner gets `col_span` / `row_span`, covered cells are removed
-- from their rows (the AST wants a row to list only the cells that are not covered), and a span that reaches from the header into the
-- body moves those body rows into the header. The old tags `<l>`, `<c>`, `<r>` at the start of a cell are still read, for a
-- document that did not go through the pre-pass.
--
-- Alignment of a cell, most specific first: its own tag, its row, its column, the column's `:--:` in the separator row, the table's
-- `align=`, the default of pdfmd-options (`-M pdfmd-table-align`, `pdfmd-table-valign`). HTML, Typst, Word and the rest use the alignment a
-- cell carries; LaTeX's writer ignores it for a one-column cell, so for LaTeX and Beamer the content is wrapped in raw TeX:
-- `\multicolumn{1}{c}{...}` in a column of its natural width, `{\centering ...\par}` (`\raggedleft`, `\raggedright`) in a column with a
-- width. A cell that spans columns gets its alignment from the writer's own `\multicolumn`.
--
-- A table that needs more than that in LaTeX (a vertical alignment, a width, a height) is rebuilt as a `longtblr` (tabularray; pdfmd
-- adds the package): LaTeX has one baseline per row, and Pandoc's table model has no lengths. HTML uses CSS, Typst uses a scoped
-- table rule, and the Office finishers read the dimensions from a private XML comment. The filter must run after pdfmd's
-- table-width filter, which sets the widths of a table without any, and measures the table as written. The Markdown writers keep the
-- text: the canonical cell tag is turned back into a `&...&` tag.

local ALIGN = {l = "AlignLeft", c = "AlignCenter", r = "AlignRight"}
local TEX_COMMAND = {j = "\\leftskip=0pt\\rightskip=0pt\\parfillskip=0pt plus 1fil\\relax ", l = "\\raggedright ", c = "\\centering ", r = "\\raggedleft "}

local BASE = FORMAT:match("^[^+-]+") or FORMAT
local KEEP = {
  gfm = true, markdown = true, markdown_strict = true, markdown_mmd = true, markdown_phpextra = true, markdown_github = true,
  commonmark = true, commonmark_x = true,
}
local TEX = {latex = true, beamer = true}
local HTMLISH = {html = true, html4 = true, html5 = true, epub = true, epub2 = true, epub3 = true, slidy = true, revealjs = true,
  s5 = true, slideous = true, dzslides = true}
local CSS_V = {t = "top", m = "middle", b = "bottom"}
local TYPST_V = {t = "top", m = "horizon", b = "bottom"}
local TYPST_H = {AlignLeft = "left", AlignCenter = "center", AlignRight = "right"}
local USE_TBLR = true      -- `-M pdfmd-tblr=off` (pdfmd sets it when LaTeX has no tabularray): vertical letters and sizes are then ignored in LaTeX
local GRID = false         -- `tablestyle: grid` in the metadata (nulabreport's key): a rebuilt table has every rule drawn, like the style's own tables
local DEFAULTS = {}        -- `-M pdfmd-table-align=` / `pdfmd-table-valign=`: the lowest tier
local BOX_ONLY = PANDOC_WRITER_OPTIONS.variables["pdfmd-box-spans-only"] ~= nil
local BOX_TOKEN = PANDOC_WRITER_OPTIONS.variables["pdfmd-box-span-token"]
BOX_TOKEN = BOX_TOKEN and tostring(BOX_TOKEN)
local OFFICE = {docx = "openxml", odt = "opendocument"}
local PIN_TEX = PANDOC_WRITER_OPTIONS.variables["pdfmd-table-pin-tex"] ~= nil
local SHRINK_TEX = PANDOC_WRITER_OPTIONS.variables["pdfmd-table-shrink-tex"] ~= nil
local html_table_number = 0
local box_carrier_noted = false
local pin_unavailable_noted = false
local shrink_unavailable_noted = false
local html_text_elements = {script = true, style = true, textarea = true, title = true}

local function box_carrier(body)
  return body and (body:match("%sbox=([^%s]+)%s*$") or body:match("%s(box)%s*$"))
end

local function authored_box_carrier(tag)
  local marker = box_carrier(tag:match("^<pc(%s[^>]*)>$"))
  if not marker or marker == BOX_TOKEN then return false end
  if not box_carrier_noted then
    box_carrier_noted = true
    io.stderr:write("[pdfmd-lua:cellalign.lua] NOTE  box-carrier-ignored: ignored an internal box span in the source; use public cell tags with cell-align on.\n")
  end
  return true
end

local function authored_box_inline(inline)
  if inline.format:match("^html") and authored_box_carrier(inline.text) then
    return pandoc.Str(inline.text)
  end
end

local function authored_box_block(block)
  if not block.format:match("^html") or not block.text:find("<pc", 1, true) then return nil end
  local function end_of_tag(html, cursor)
    while cursor <= #html do
      local position, delimiter = html:match([[()([>"'])]], cursor)
      if not position or delimiter == ">" then return position end
      position = html:find(delimiter, position + 1, true)
      if not position then return nil end
      cursor = position + 1
    end
  end
  local html, chunks, cursor = block.text, {}, 1
  local lower_html
  while cursor <= #html do
    local opening = html:find("<", cursor, true)
    if not opening then
      chunks[#chunks + 1] = html:sub(cursor)
      break
    end
    chunks[#chunks + 1] = html:sub(cursor, opening - 1)
    local closing, tag
    if html:sub(opening, opening + 3) == "<!--" then
      local _, comment_end = html:find("-->", opening + 4, true)
      closing = comment_end or #html
    elseif html:find("^</?[%a]", opening) then
      closing = end_of_tag(html, opening + 1) or #html
      tag = html:sub(opening, closing)
      if authored_box_carrier(tag) then
        tag = tag:gsub("&", "&amp;"):gsub("<", "&lt;"):gsub(">", "&gt;")
      else
        local name = tag:match("^<([%a][%w:_-]*)[%s/>]")
        name = name and name:lower()
        if html_text_elements[name] then
          -- Comment-like text belongs to the element through its closing tag.
          -- In pre, ordinary HTML markup and comments still apply.
          lower_html = lower_html or html:lower()
          local ending = lower_html:find("</" .. name .. "[%s/>]", closing + 1)
          closing = ending and end_of_tag(html, ending + 2) or #html
          tag = nil
        end
      end
    else
      closing = opening
    end
    chunks[#chunks + 1] = tag or html:sub(opening, closing)
    cursor = closing + 1
  end
  block.text = table.concat(chunks)
  return block
end

-- the words of a `<pc ...>` raw tag, or an old `<l>`, `<c>`, `<r>`: {colspan, rowspan, halign, valign, covered}
local function read_tag(inline)
  if not inline or inline.t ~= "RawInline" or not inline.format:match("^html") then return nil end
  local body = inline.text:match("^<pc([^>]*)>$")
  local marker = box_carrier(body)
  if marker and marker ~= BOX_TOKEN or BOX_ONLY and not marker then return nil end
  if body then
    local tag = {colspan = 1, rowspan = 1}
    for word in body:gmatch("%S+") do
      local kind, value = word:sub(1, 1), word:sub(2)
      if kind == "x" then tag.covered = true; tag.arrow = value
      elseif kind == "c" and tonumber(value) then tag.colspan = tonumber(value)
      elseif kind == "r" and tonumber(value) then tag.rowspan = tonumber(value)
      elseif kind == "h" and #value == 1 then tag.halign = value
      elseif kind == "v" and #value == 1 then tag.valign = value
      elseif word == "s1" then tag.shrink = "on"
      elseif word == "s0" then tag.shrink = "off"
      elseif word == "nw" and marker then tag.natural = true end
    end
    return tag
  end
  local letter = inline.text:match("^<([lcrLCR])>$")
  if letter then return {halign = letter:lower(), colspan = 1, rowspan = 1} end
  return nil
end

-- the inlines after the first one (and the space after it)
local function after_first(inlines)
  local rest = pandoc.Inlines{}
  local skipping = true
  for index = 2, #inlines do
    local item = inlines[index]
    if skipping and (item.t == "Space" or item.t == "SoftBreak") then
      -- the space after the tag
    else
      skipping = false
      rest:insert(item)
    end
  end
  return rest
end

-- a cell's tag and the cell's inlines without it
local function take_tag(inlines)
  local tag = read_tag(inlines[1])
  if not tag then return nil end
  return tag, after_first(inlines)
end

-- TeX's dimension range is in points. Use the document text size to check
-- relative dimensions here, then the actual font metrics at the TeX use site.
local MAX_POINTS = 16383
local POINTS = {cm = 72.27 / 2.54, mm = 72.27 / 25.4, ["in"] = 72.27, pt = 1}
local font_points

local function valid_length(word, key)
  if key == "w" and (word == "auto" or word == "*") then return true end
  local number, unit = word:match("^(%d+)([a-z%%]+)$")
  if not number then number, unit = word:match("^(%d+%.%d+)([a-z%%]+)$") end
  local amount = tonumber(number)
  if not amount then return false end
  if unit == "%" then return key == "w" and amount <= 100 end
  local points = POINTS[unit] or (unit == "em" and font_points) or (unit == "ex" and font_points / 2)
  return points and amount * points <= MAX_POINTS
end

local function carrier_setting(key, value)
  if key == "w" or key == "ht" then return valid_length(value, key) end
  if key == "h" then return value:match("^[lcrj]$") end
  if key == "v" then return value:match("^[tmb]$") end
  if key == "hm" then return value == "grow" or value == "pin" end
  if key == "hs" then return value == "on" or value == "off" end
  if key == "hf" then return value:match("^%d%d?%d?$") and tonumber(value) >= 1 and tonumber(value) <= 100 end
  return false
end

-- the table's settings from the `<pt ...>` carrier in its first header cell (which is cut out), or nil
local function take_settings(tbl)
  local row = tbl.head.rows[1]
  local cell = row and row.cells[1]
  local block = cell and #cell.contents >= 1 and cell.contents[1] or nil
  if not block or (block.t ~= "Plain" and block.t ~= "Para") then return nil end
  local first = block.content[1]
  if not first or first.t ~= "RawInline" or not first.format:match("^html") then return nil end
  local body = first.text:match("^<pt ([^>]*)>$")
  if not body then return nil end
  local spec = {table = {}, cols = {}, rows = {}, needs = false, words = {}, natural = false}
  local rows = #tbl.head.rows + #tbl.foot.rows
  for _, section in ipairs(tbl.bodies) do rows = rows + #section.head + #section.body end
  for word in body:gmatch("%S+") do
    if word == "nw" then spec.natural = true end
    local scope, key, value = word:match("^([cr]?%d*)(%a+)=(.+)$")
    if key then
      local valid = carrier_setting(key, value)
      local targets, number, limit
      if scope ~= "" then
        number = tonumber(scope:sub(2))
        if scope:sub(1, 1) == "c" then
          targets, limit = spec.cols, #tbl.colspecs
          valid = valid and key ~= "ht" and key ~= "hm" and key ~= "hs" and key ~= "hf"
        elseif scope:sub(1, 1) == "r" then targets, limit = spec.rows, rows end
        valid = valid and number and limit and number >= 1 and number <= limit
      end
      if valid then
        local target = spec.table
        if targets then
          targets[number] = targets[number] or {}
          target = targets[number]
        end
        target[key] = value
        spec.words[#spec.words + 1] = word
        if key == "w" or key == "ht" or key == "v" or key == "h" and value == "j" then spec.needs = true end
      else
        io.stderr:write("[pdfmd-lua:cellalign.lua] WARN  cell-tag-length: ignored an invalid table carrier setting (" .. key .. ")\n")
      end
    end
  end
  block.content = after_first(block.content)
  return spec
end

local function tex_wrap(letter, inlines, natural)
  local wrapped = pandoc.Inlines{}
  if natural then
    wrapped:insert(pandoc.RawInline("latex", "\\multicolumn{1}{" .. (letter == "j" and "l" or letter) .. "}{"))
    wrapped:extend(inlines)
    wrapped:insert(pandoc.RawInline("latex", "}"))
  else
    wrapped:insert(pandoc.RawInline("latex", "{" .. TEX_COMMAND[letter]))
    wrapped:extend(inlines)
    wrapped:insert(pandoc.RawInline("latex", "\\par}"))
  end
  return wrapped
end

-- the Markdown writers keep what the user wrote, as a `&...&` tag
local function restore_text(tag)
  if tag.covered then return tag.arrow == "u" and "&^^&" or "&<<&" end
  local words = {}
  if tag.halign then words[#words + 1] = tag.halign end
  if tag.valign then words[#words + 1] = tag.valign end
  if tag.shrink then words[#words + 1] = tag.shrink == "on" and "shrink" or "no-shrink" end
  if #words == 0 then return nil end
  return "&" .. table.concat(words, ",") .. "&"
end

-- the value of a setting for the cell at row `r`, column `c`: its row, then its column
local function tier(spec, key, r, c)
  if not spec then return nil end
  return (spec.rows[r] and spec.rows[r][key]) or (spec.cols[c] and spec.cols[c][key])
end

-- the least height of row `r` (a CSS length), for the HTML writers
local function row_height(spec, r)
  return spec and ((spec.rows[r] and spec.rows[r].ht) or spec.table.ht) or nil
end

local function pinned_height(spec, r)
  local height = row_height(spec, r)
  if not height then return nil end
  local mode = (spec.rows[r] and spec.rows[r].hm) or spec.table.hm or DEFAULTS.hm
  return mode == "pin" and height or nil
end

-- A vertical span can contribute a minimum to every row it covers. Bound
-- its content to the known space when any of those tracks is pinned.
local function pinned_span(spec, r, span)
  if not spec then return nil end
  if span == 1 then
    local height = pinned_height(spec, r)
    return height and {height}
  end
  local lengths, pinned = {}, false
  for number = r, r + span - 1 do
    local height = row_height(spec, number)
    if height then lengths[#lengths + 1] = height end
    if pinned_height(spec, number) then pinned = true end
  end
  return pinned and lengths
end

local function shrink_floor(spec, row, tag, span)
  if not DEFAULTS.hf then return nil end
  local on_row = spec and spec.rows[row] or {}
  local on_table = spec and spec.table or {}
  local enabled = (tag and tag.shrink) or on_row.hs or on_table.hs or DEFAULTS.hs
  if enabled == "on" and pinned_span(spec, row, span) then
    return on_row.hf or on_table.hf or DEFAULTS.hf
  end
end

local function prepend_inline(cell, inline)
  local block = cell.contents[1]
  if block and (block.t == "Plain" or block.t == "Para") then
    block.content:insert(1, inline)
    cell.contents[1] = block
  else
    cell.contents:insert(1, pandoc.Plain{inline})
  end
end

local function office_marker(cell, key, value)
  prepend_inline(cell, pandoc.RawInline(OFFICE[BASE], "<!--pdfmd-" .. key .. ":" .. value .. "-->"))
end

-- a merged cell's covered text was joined with a raw <br>; only HTML keeps that, so it becomes a real line break
local function line_breaks(inlines)
  local out = pandoc.Inlines{}
  for _, item in ipairs(inlines) do
    if item.t == "RawInline" and item.format:match("^html") and item.text:match("^<br%s*/?>$") then
      out:insert(pandoc.LineBreak())
    else
      out:insert(item)
    end
  end
  return out
end

local function fix_cell(cell, column, ctx)
  local single = #cell.contents == 1 and (cell.contents[1].t == "Plain" or cell.contents[1].t == "Para")
  local tag, rest
  if single then
    tag, rest = take_tag(cell.contents[1].content)
    rest = rest or cell.contents[1].content
  end
  if tag and tag.covered then
    if KEEP[BASE] then
      cell.contents = {pandoc.Plain(pandoc.Inlines{pandoc.RawInline(BASE, restore_text(tag))})}
    else
      cell.contents = {pandoc.Plain(pandoc.Inlines{})}
    end
    return tag
  end
  local effective = tag or {colspan = 1, rowspan = 1}
  local floor = shrink_floor(ctx.spec, ctx.row, tag, tag and tag.rowspan or cell.row_span)
  if floor then ctx.shrink = true end
  local from_tiers = false
  if not effective.halign then
    local letter = tier(ctx.spec, "h", ctx.row, ctx.column)
    if not letter and column and column[1] == "AlignDefault" then
      letter = (ctx.spec and ctx.spec.table.h) or DEFAULTS.h
    end
    if letter and (ALIGN[letter] or letter == "j") then effective.halign = letter; from_tiers = true end
  end
  if not effective.valign then
    local letter = tier(ctx.spec, "v", ctx.row, ctx.column) or (ctx.spec and ctx.spec.table.v) or DEFAULTS.v
    if letter and CSS_V[letter] then effective.valign = letter; from_tiers = true end
  end
  if KEEP[BASE] then
    if not tag then return nil end
    local text = restore_text(tag)
    local kept = pandoc.Inlines{}
    if text then
      if BASE == "gfm" and (tag.halign == "j" or tag.shrink) then
        -- The flat GFM writer drops raw inlines and blocks.
        ctx.keep_cell_tags = true
        kept:insert(pandoc.Str(text))
      else
        kept:insert(pandoc.RawInline(BASE, text))
      end
    end
    if text and #rest > 0 then kept:insert(pandoc.Space()) end
    kept:extend(rest)
    cell.contents = {pandoc.Plain(kept)}
    return tag
  end
  local html_height, html_clip
  if HTMLISH[BASE] then
    html_height = row_height(ctx.spec, ctx.row)
    html_clip = pinned_span(ctx.spec, ctx.row, tag and tag.rowspan or cell.row_span)
  end
  if not tag and not from_tiers and not html_height and not html_clip and not floor then return nil end
  if rest then rest = line_breaks(rest) end
  local letter = effective.halign
  local style = {}
  if letter == "j" then
    if HTMLISH[BASE] then
      style[#style + 1] = "text-align: justify;"
      cell.alignment = "AlignDefault"
    end
    if BASE == "typst" then
      local justify = pandoc.RawInline("typst", "#set par(justify: true); ")
      if tag then rest:insert(1, justify) else prepend_inline(cell, justify) end
    end
  end
  if effective.valign and (ctx.tblr or not TEX[BASE]) then
    cell.attr = pandoc.Attr("", {}, {valign = effective.valign})        -- longtblr reads it
    if HTMLISH[BASE] then style[#style + 1] = "vertical-align: " .. CSS_V[effective.valign] .. ";" end
  end
  if letter == "j" and (ctx.tblr or BASE == "typst") then cell.attributes["pdfmd-justify"] = "true" end
  if html_height then style[#style + 1] = "height: " .. html_height .. ";" end
  if html_clip then style[#style + 1] = "padding-top: 0; padding-bottom: 0;" end
  if #style > 0 then cell.attr = pandoc.Attr("", {}, {style = table.concat(style, " ")}) end
  if letter and TEX_COMMAND[letter] and TEX[BASE] and effective.colspan == 1 and not ctx.tblr and single then
    local width = column and column[2]
    local natural = width == nil or width == 0
    cell.contents = {pandoc.Plain(#rest > 0 and tex_wrap(letter, rest, natural) or pandoc.Inlines{})}
  else
    if letter and ALIGN[letter] then cell.alignment = ALIGN[letter] end
    if tag and single then cell.contents = {pandoc.Plain(rest)} end
  end
  if effective.colspan > 1 then cell.col_span = effective.colspan end
  if effective.rowspan > 1 then cell.row_span = effective.rowspan end
  if floor and (BASE == "typst" or ctx.tblr and SHRINK_TEX) then
    cell.attributes["pdfmd-shrink"] = floor
  end
  if html_clip then
    local limit = #html_clip == 1 and html_clip[1] or ("calc(" .. table.concat(html_clip, " + ") .. ")")
    cell.contents = {pandoc.Div(cell.contents, pandoc.Attr("", {}, {style = "max-height: " .. limit .. "; overflow: hidden;"}))}
  end
  if OFFICE[BASE] then
    if effective.valign then office_marker(cell, "cell-valign", effective.valign) end
    if letter == "j" then office_marker(cell, "cell-justify", "j") end
  end
  return effective
end

-- one row of the input is a regular grid, so a cell's place in the row is its column; covered cells are dropped afterwards
local function fix_rows(rows, colspecs, ctx)
  for _, row in ipairs(rows) do
    ctx.row = ctx.row + 1
    if HTMLISH[BASE] then
      local height = pinned_height(ctx.spec, ctx.row)
      if height then row.attributes.style = (row.attributes.style or "") .. "height: " .. height .. ";" end
    end
    local kept = {}
    for index, cell in ipairs(row.cells) do
      ctx.column = index
      local tag = fix_cell(cell, colspecs[index], ctx)
      if not (tag and tag.covered and not KEEP[BASE]) then kept[#kept + 1] = cell end
    end
    row.cells = kept
  end
end

-- a header cell that spans rows reaches into the body: those body rows become header rows
local function promote_header(tbl)
  local head = tbl.head.rows
  local body = tbl.bodies[1]
  if not body or #body.body == 0 then return end
  local need = #head
  for index, row in ipairs(head) do
    for _, cell in ipairs(row.cells) do
      if (cell.row_span or 1) > 1 then need = math.max(need, index + cell.row_span - 1) end
    end
  end
  while #head < need and #body.body > 0 do
    head[#head + 1] = table.remove(body.body, 1)
  end
  tbl.head.rows = head
end

local function has_spans(tbl)
  local function scan(rows)
    for _, row in ipairs(rows) do
      for _, cell in ipairs(row.cells) do
        if (cell.row_span or 1) > 1 or (cell.col_span or 1) > 1 then return true end
      end
    end
    return false
  end
  if scan(tbl.head.rows) then return true end
  for _, body in ipairs(tbl.bodies) do
    if scan(body.body) then return true end
  end
  return false
end

-- does LaTeX need tabularray for this table: a vertical alignment (a cell's tag, the table's settings or the default), a width, a height?
local function wants_tblr(tbl, spec)
  if not (USE_TBLR and TEX[BASE]) then return false end
  if DEFAULTS.v or DEFAULTS.h == "j" or (spec and spec.needs) then return true end
  local function scan(rows)
    for _, row in ipairs(rows) do
      for _, cell in ipairs(row.cells) do
        local block = #cell.contents >= 1 and cell.contents[1] or nil
        if block and (block.t == "Plain" or block.t == "Para") then
          local tag = read_tag(block.content[1])
          if tag and (tag.valign or tag.halign == "j") and not tag.covered then return true end
        end
      end
    end
    return false
  end
  if scan(tbl.head.rows) then return true end
  for _, body in ipairs(tbl.bodies) do
    if scan(body.head) or scan(body.body) then return true end
  end
  return scan(tbl.foot.rows)
end

-- tabularray's own words: `h` is the head (top) of the row, `m` the middle, `f` the foot (bottom). Its `t` and `b` are baseline
-- alignments, which are not what "top" and "bottom" mean to a reader.
local TBLR_V = {t = "h", m = "m", b = "f"}
local TBLR_H = {AlignLeft = "l", AlignRight = "r", AlignCenter = "c"}

local function latex_of(blocks)
  local text = pandoc.write(pandoc.Pandoc(blocks), "latex")
  text = text:gsub("^%s+", ""):gsub("%s+$", "")
  text = text:gsub("\n\n+", " \\par ")
  return text
end

-- Resolve a relative length in floating point before TeX scans a dimension.
-- If a different font makes it too large here, use the natural size.
local function tblr_length(word)
  local percent = word:match("^([%d.]+)%%$")
  if percent then return string.format("%.4f\\linewidth", tonumber(percent) / 100) end
  local number, unit = word:match("^([%d.]+)(e[mx])$")
  if number then
    local metric = unit == "em" and 6 or 5
    local points = number .. "*(\\number\\fontdimen" .. metric .. "\\font/65536)"
    return "{\\fpeval{" .. points .. " <= " .. MAX_POINTS .. " ? " .. points .. " : 0}pt}"
  end
  return word
end

-- The table as a `longtblr` (tabularray), built from Pandoc's own table model: spans, widths, alignments, header rows, caption, label.
local function to_tblr(tbl, spec)
  local ncols = #tbl.colspecs
  local row_style = tbl.attributes["data-pdfmd-table-style"]
  local ruled = GRID or row_style == "rules"
  local any_width, total = false, 0
  for _, colspec in ipairs(tbl.colspecs) do
    if colspec[2] and colspec[2] > 0 then any_width = true; total = total + colspec[2] end
  end
  local explicit, free = false, false
  for index = 1, ncols do
    if spec and spec.cols[index] and spec.cols[index].w then explicit = true end
  end
  local columns = {}
  for index, colspec in ipairs(tbl.colspecs) do
    local letter = TBLR_H[colspec[1]] or "l"
    local word = spec and spec.cols[index] and spec.cols[index].w
    if explicit then
      if word == "*" or not word then columns[index] = "X[1," .. letter .. "]"; free = true
      elseif word == "auto" then columns[index] = "Q[" .. letter .. "]"
      else columns[index] = "Q[" .. letter .. ",wd=" .. tblr_length(word) .. "]" end
    elseif any_width then
      columns[index] = string.format("X[%.4f,%s]", (colspec[2] and colspec[2] > 0) and colspec[2] or 0.05, letter)
    else
      columns[index] = "Q[" .. letter .. "]"
    end
  end
  local lines, cells, heights = {}, {}, {}
  local busy = {}
  for index = 1, ncols do busy[index] = 0 end
  local rownumber, has_pin = 0, false
  local function emit(rows)
    for _, row in ipairs(rows) do
      rownumber = rownumber + 1
      local height = row_height(spec, rownumber)
      local pin = PIN_TEX and pinned_height(spec, rownumber)
      if height then
        local pad = pin and ",rowsep=0pt" or ""
        heights[#heights + 1] = string.format("row{%d}={ht=%s%s}", rownumber, tblr_length(height), pad)
        if pin then has_pin = true end
      end
      if row_style == "zebra" and rownumber > #tbl.head.rows and (rownumber - #tbl.head.rows) % 2 == 1 then
        heights[#heights + 1] = string.format("row{%d}={bg=lightgray}", rownumber)
      end
      local parts, taken, column = {}, 1, 1
      while column <= ncols do
        if busy[column] > 0 then
          busy[column] = busy[column] - 1
          parts[#parts + 1] = ""
          column = column + 1
        else
          local cell = row.cells[taken]
          taken = taken + 1
          if not cell then
            parts[#parts + 1] = ""
            column = column + 1
          else
            local colspan, rowspan = cell.col_span or 1, cell.row_span or 1
            local style = {}
            local horizontal = cell.attributes["pdfmd-justify"] and "j" or TBLR_H[cell.alignment]
            if horizontal then style[#style + 1] = "halign=" .. horizontal end
            local vertical = TBLR_V[cell.attr.attributes.valign or ""]
            if vertical then style[#style + 1] = "valign=" .. vertical end
            local span = {}
            if rowspan > 1 then span[#span + 1] = "r=" .. rowspan end
            if colspan > 1 then span[#span + 1] = "c=" .. colspan end
            if #span > 0 or #style > 0 then
              cells[#cells + 1] = string.format("cell{%d}{%d}={%s}{%s}", rownumber, column, table.concat(span, ","), table.concat(style, ","))
            end
            local text = latex_of(cell.contents)
            local limits = PIN_TEX and pinned_span(spec, rownumber, rowspan)
            if limits then
              for i, limit in ipairs(limits) do limits[i] = (tblr_length(limit):gsub("^%{(.*)%}$", "%1")) end
              local height = #limits == 1 and limits[1] or ("\\dimexpr " .. table.concat(limits, "+") .. "\\relax")
              local align = cell.attributes.valign or "t"
              local floor = cell.attributes["pdfmd-shrink"]
              if floor then
                text = "\\pdfmdShrinkPinnedCell{" .. height .. "}{" .. align .. "}{" .. (horizontal or "l") ..
                  "}{" .. floor .. "}{" .. text .. "}"
              else
                text = "\\pdfmdPinnedCell{" .. height .. "}{" .. align .. "}{" .. text .. "}"
              end
            end
            parts[#parts + 1] = "{" .. text .. "}"
            for _ = 2, colspan do parts[#parts + 1] = "" end
            if rowspan > 1 then
              for offset = 0, colspan - 1 do busy[column + offset] = rowspan - 1 end
            end
            column = column + colspan
          end
        end
      end
      lines[#lines + 1] = table.concat(parts, " & ") .. " \\\\"
    end
  end
  if not ruled then lines[#lines + 1] = "\\toprule" end
  emit(tbl.head.rows)
  if #tbl.head.rows > 0 and not ruled then lines[#lines + 1] = "\\midrule" end
  for _, body in ipairs(tbl.bodies) do
    emit(body.head)
    emit(body.body)
  end
  emit(tbl.foot.rows)
  if not ruled then lines[#lines + 1] = "\\bottomrule" end
  local options = {}
  local caption = latex_of(tbl.caption.long)
  if caption ~= "" then
    options[#options + 1] = "caption={" .. caption .. "}"
    if tbl.attr.identifier ~= "" then options[#options + 1] = "label={" .. tbl.attr.identifier .. "}" end
  else
    -- no caption: tabularray would still print "Table N:" and step the counter; this is `\caption*{}`
    options[#options + 1] = "caption={},entry=none,label=none"
  end
  local edge = GRID and "" or "@{}"      -- a ruled grid keeps its padding at the outer edges, booktabs rules sit flush with the text
  local inner = {"colspec={" .. edge .. table.concat(columns) .. edge .. "}"}
  local table_width = spec and spec.table.w
  if table_width and table_width ~= "*" and table_width ~= "auto" then
    inner[#inner + 1] = "width=" .. tblr_length(table_width)
  elseif free then
    inner[#inner + 1] = "width=\\linewidth"
  elseif any_width and not explicit then
    inner[#inner + 1] = string.format("width=%.4f\\linewidth", total)
  end
  if has_pin then inner[#inner + 1] = "stretch=0" end
  if #tbl.head.rows > 0 then inner[#inner + 1] = "rowhead=" .. #tbl.head.rows end
  if GRID then inner[#inner + 1] = "hlines,vlines"
  elseif ruled then inner[#inner + 1] = "hlines" end
  inner[#inner + 1] = "cells={valign=h}"      -- every cell starts at the head of its row: a baseline cell (tabularray's default) beside a middle one misaligns
  for _, item in ipairs(heights) do inner[#inner + 1] = item end
  for _, item in ipairs(cells) do inner[#inner + 1] = item end
  local head = "\\begin{longtblr}" .. (#options > 0 and ("[" .. table.concat(options, ",") .. "]") or "")
    .. "{\n" .. table.concat(inner, ",\n") .. "}\n"
  if row_style then head = "\\rowcolors{1}{}{}\n" .. head end
  return pandoc.RawBlock("latex", head .. table.concat(lines, "\n") .. "\n\\end{longtblr}")
end

-- percentage widths outside LaTeX: the AST's column widths (the other columns keep their proportions, scaled to what is left)
local function percent_widths(tbl, spec)
  if not spec then return end
  local count = #tbl.colspecs
  local fixed, taken = {}, 0
  for index = 1, count do
    local word = spec.cols[index] and spec.cols[index].w
    local percent = word and word:match("^([%d.]+)%%$")
    if percent then fixed[index] = tonumber(percent) / 100; taken = taken + fixed[index] end
  end
  if taken == 0 then return end
  local rest = 0
  for index, colspec in ipairs(tbl.colspecs) do
    if not fixed[index] then rest = rest + ((colspec[2] and colspec[2] > 0) and colspec[2] or 1 / count) end
  end
  for index, colspec in ipairs(tbl.colspecs) do
    if fixed[index] then
      colspec[2] = fixed[index]
    elseif rest > 0 then
      colspec[2] = math.max(0, 1 - taken) * ((colspec[2] and colspec[2] > 0) and colspec[2] or 1 / count) / rest
    end
  end
end

-- The existing percentage-only path stays in charge where the AST can express the widths.
local function explicit_widths(tbl, spec)
  if not spec then return nil end
  local width = spec.table.w
  local native = width and width ~= "auto" and width ~= "*"
  local words, has_columns = {}, false
  for index = 1, #tbl.colspecs do
    local word = spec.cols[index] and spec.cols[index].w
    words[index] = word or "*"
    if word then
      has_columns = true
      if word:match("%a$") and word ~= "auto" then native = true end
    end
  end
  if native then return width, has_columns and words or nil, true end
end

local function html_widths(tbl, width, columns)
  if width and width ~= "*" and width ~= "auto" then
    tbl.attributes.style = (tbl.attributes.style or "") .. " width: " .. width .. ";"
  end
  if not columns then return tbl end
  html_table_number = html_table_number + 1
  local class = "pdfmd-table-width-" .. html_table_number
  tbl.classes:insert(class)
  local rules = {}
  for index, word in ipairs(columns) do
    -- Give Pandoc a colgroup when it would write none. Override each of its inline percentages.
    if not tbl.colspecs[index][2] or tbl.colspecs[index][2] == 0 then tbl.colspecs[index][2] = 1 / #columns end
    rules[index] = string.format("table.%s > colgroup > col:nth-child(%d) { width: %s !important; }",
      class, index, word == "*" and "auto" or word)
  end
  return {pandoc.RawBlock("html", '<style type="text/css">\n' .. table.concat(rules, "\n") .. "\n</style>"), tbl}
end

local function typst_length(word)
  local ex = word:match("^([%d.]+)ex$")
  if ex then return ex .. ' * measure(text(top-edge: "x-height", bottom-edge: "baseline")[x]).height' end
  return word
end

-- Use the same order as Pandoc. Before 3.1.13 the Typst writer expands each
-- spanned position to a placeholder, whereas later writers emit one owner.
local function typst_alignments(tbl)
  local plans, floors, occupied, needs_alignment, needs_shrink = {}, {}, {}, false, false
  local legacy = PANDOC_VERSION < {3, 1, 13}
  local function scan(rows)
    for _, row in ipairs(rows) do
      local plan, shrink, column = {}, {}, 1
      local function append(alignment, floor)
        plan[#plan + 1] = alignment
        shrink[#shrink + 1] = floor or "none"
        if floor then needs_shrink = true end
      end
      local function skip()
        while (occupied[column] or 0) >= #plans + 1 do
          if legacy then append("none") end
          column = column + 1
        end
      end
      for _, cell in ipairs(row.cells) do
        skip()
        local vertical = TYPST_V[cell.attributes.valign]
        local colspec = tbl.colspecs[column] or {}
        local justify = cell.attributes["pdfmd-justify"] == "true"
        local horizontal = not justify and (TYPST_H[cell.alignment] or TYPST_H[colspec[1]]) or "start"
        append(vertical and (horizontal .. " + " .. vertical) or (justify and horizontal or "none"),
          cell.attributes["pdfmd-shrink"])
        if vertical or justify then needs_alignment = true end
        for offset = 0, cell.col_span - 1 do
          occupied[column + offset] = #plans + cell.row_span
          if legacy and offset > 0 then append("none") end
        end
        column = column + cell.col_span
      end
      skip()
      if legacy then
        while #plan < #tbl.colspecs do append("none") end
      end
      plans[#plans + 1] = "(" .. table.concat(plan, ", ") .. (#plan == 1 and "," or "") .. ")"
      floors[#floors + 1] = "(" .. table.concat(shrink, ", ") .. (#shrink == 1 and "," or "") .. ")"
    end
  end
  scan(tbl.head.rows)
  for _, body in ipairs(tbl.bodies) do
    scan(body.head)
    scan(body.body)
  end
  scan(tbl.foot.rows)
  return plans, needs_alignment, needs_shrink and floors
end

local TYPST_SHRINK = [[
  let fit(height, floor, alignment, body) = layout(size => {
    // Include descenders in the fit. A text line's normal bottom edge can be its baseline.
    let content = { set text(top-edge: "ascender", bottom-edge: "descender"); body }
    let natural = measure(content, width: size.width).height
    if natural <= height or floor == 100 { return body }
    let factor = calc.max(floor / 100, height / natural)
    block(height: natural * factor, above: 0pt, below: 0pt,
      scale(x: factor * 100%, y: factor * 100%, origin: top + alignment.x, reflow: false, content))
  })
]]

local TYPST_ROW_LAYOUT_START = [[
  let ncols = columns.len()
  let spacer(row) = table.cell(x: ncols, y: row, inset: 0pt, stroke: none, fill: none,
    align: top + start, box(height: minimums.at(row)))
  let rebuild(items, row, index, limit) = {
    let result = ()
    for item in items {
      while row < limit and index == alignments.at(row).len() {
        if minimums != none { result.push(spacer(row)) }
        row += 1
        index = 0
      }
      if item.func() == table.header or item.func() == table.footer {
        let band = item.fields()
        let cells = band.remove("children")
        let end-row = if item.func() == table.header { header-rows } else { limit }
        let (placed, next-row, next-index) = rebuild(cells, row, index, end-row)
        result.push((item.func())(..band, ..placed))
        row = next-row
        index = next-index
      } else if item.func() == table.cell and row < limit {
]]
local TYPST_ALIGN_CELL = [[
        let align = alignments.at(row).at(index)
        if align != none {
          let fields = item.fields()
          let body = fields.remove("body")
          fields.insert("align", align)
          item = table.cell(..fields, body)
        }
]]
local TYPST_PIN_CELL = [[
        let alignment = alignments.at(row).at(index)
        let fields = item.fields()
        let body = fields.remove("body")
        if alignment != none { fields.insert("align", alignment) }
        let span = fields.at("rowspan", default: 1)
        let tracks = pins.slice(row, calc.min(row + span, pins.len()))
        if tracks.any(height => height != auto) {
          let height = 0pt
          for (offset, track) in tracks.enumerate() {
            height += if track == auto { minimums.at(row + offset) } else { track }
          }
          fields.insert("inset", (top: 0pt, bottom: 0pt))
          @SHRINK@
          if alignment != none { body = std.align(alignment, body) }
          body = block(height: height, clip: true, body)
        }
        item = table.cell(..fields, body)
]]
local TYPST_ROW_LAYOUT_END = [[
        index += 1
        result.push(item)
      } else { result.push(item) }
    }
    while row < limit and index == alignments.at(row).len() {
      if minimums != none { result.push(spacer(row)) }
      row += 1
      index = 0
    }
    (result, row, index)
  }
  let (cells, _, _) = rebuild(cells, 0, 0, alignments.len())
  if minimums != none {
    for (name, fallback) in (align: auto, fill: none, inset: 0pt, stroke: none) {
      let original = fields.at(name, default: fallback)
      if type(original) == function {
        fields.insert(name, (x, y) => if x < ncols { original(x, y) } else { fallback })
      }
    }
    let gutter = fields.at("column-gutter", default: ())
    if type(gutter) != array { gutter = (gutter,) * (ncols - 1) }
    if gutter.len() < ncols {
      gutter += (gutter.last(default: 0pt),) * (ncols - 1 - gutter.len())
    }
    fields.insert("column-gutter", gutter.slice(0, ncols - 1) + (0pt,))
    columns += (0pt,)
  }
]]

local function typst_layout(tbl, width, columns, heights, pins)
  local before = {"#["}
  local after = {"]"}
  if not columns and width then
    columns = {}
    for index, col in ipairs(tbl.colspecs) do
      columns[index] = col[2] and col[2] > 0 and (col[2] .. "fr") or "*"
    end
  end
  local plans, needs_alignment, floors = typst_alignments(tbl)
  if not (columns or heights or needs_alignment) then return tbl end
  do
    local lengths = {}
    for index, word in ipairs(columns or {}) do lengths[index] = word == "*" and "1fr" or typst_length(word) end
    local tracks = columns and ("(" .. table.concat(lengths, ", ") .. (#lengths == 1 and "," or "") .. ")")
    for index, word in ipairs(heights or {}) do heights[index] = word == "auto" and "0pt" or typst_length(word) end
    local minimums = heights and ("(" .. table.concat(heights, ", ") .. (#heights == 1 and "," or "") .. ")")
    local fixed
    if pins then
      for index, word in ipairs(pins) do pins[index] = word == "auto" and word or typst_length(word) end
      fixed = "(" .. table.concat(pins, ", ") .. (#pins == 1 and "," or "") .. ")"
    end
    local contextual = ((tracks or "") .. (minimums or "") .. (fixed or "")):find("measure(", 1, true) and "context " or ""
    before[#before + 1] = "#show table: it => " .. contextual .. "{"
    before[#before + 1] = '  if it.has("label") and it.label == <pdfmd-table-layout> { return it }'
    before[#before + 1] = '  let fields = it.fields()'
    before[#before + 1] = '  if "label" in fields { let _ = fields.remove("label") }'
    before[#before + 1] = '  let cells = fields.remove("children")'
    before[#before + 1] = '  let columns = ' .. (tracks or 'fields.at("columns")')
    if heights or needs_alignment then
      before[#before + 1] = '  if type(columns) == int { columns = (auto,) * columns }'
      before[#before + 1] = '  let alignments = (' .. table.concat(plans, ", ") .. ',)'
      before[#before + 1] = '  let header-rows = ' .. #tbl.head.rows
      before[#before + 1] = '  let minimums = ' .. (minimums or 'none')
      local cell_layout = TYPST_ALIGN_CELL
      if fixed then
        before[#before + 1] = '  let pins = ' .. fixed
        before[#before + 1] = '  fields.insert("rows", pins)'
        local fitting = ""
        if floors then
          before[#before + 1] = '  let shrink = (' .. table.concat(floors, ", ") .. ',)'
          before[#before + 1] = TYPST_SHRINK
          fitting = [[          let floor = shrink.at(row).at(index)
          if floor != none {
            let horizontal = fields.at("align", default: auto)
            if type(horizontal) != std.alignment { horizontal = start }
            body = fit(height, floor, horizontal, body)
          }
]]
        end
        cell_layout = TYPST_PIN_CELL:gsub("          @SHRINK@\n", fitting)
      end
      before[#before + 1] = TYPST_ROW_LAYOUT_START .. cell_layout .. TYPST_ROW_LAYOUT_END
    end
    before[#before + 1] = '  fields.insert("columns", columns)'
    before[#before + 1] = '  [#table(..fields, ..cells) <pdfmd-table-layout>]'
    before[#before + 1] = "}"
  end
  if width and width ~= "auto" and width ~= "*" then
    local length = typst_length(width)
    local contextual = length:find("measure(", 1, true) and "context " or ""
    before[#before + 1] = "#" .. contextual .. "block(width: " .. length .. ")["
    after[#after + 1] = "]"
  end
  return {pandoc.RawBlock("typst", table.concat(before, "\n")), tbl, pandoc.RawBlock("typst", table.concat(after, "\n"))}
end

-- the Markdown writers keep the attribute line the user wrote: the carrier's words back in its spelling
local function attribute_line(spec)
  local names = {w = "width", ht = "height", hm = "height-mode", hs = "height-shrink", hf = "height-shrink-min",
    h = "align", v = "valign"}
  local items = {}
  for _, word in ipairs(spec.words) do
    local scope, key, value = word:match("^([cr]?%d*)(%a+)=(.+)$")
    if key and names[key] then
      local prefix = ""
      if scope:sub(1, 1) == "c" and #scope > 1 then prefix = "col" .. scope:sub(2) .. "."
      elseif scope:sub(1, 1) == "r" and #scope > 1 then prefix = "row" .. scope:sub(2) .. "." end
      items[#items + 1] = prefix .. names[key] .. "=" .. value
    end
  end
  if #items == 0 then return nil end
  return "{" .. table.concat(items, " ") .. "}"
end

local function handle_table(tbl)
  local row = tbl.head.rows[1]
  local cell = row and row.cells[1]
  local block = cell and cell.contents[1]
  local first_tag = block and (block.t == "Plain" or block.t == "Para") and read_tag(block.content[1])
  if BOX_ONLY and not first_tag then return tbl end
  local spec = take_settings(tbl)
  if spec and spec.natural or first_tag and first_tag.natural then
    -- the tags made a line longer than Pandoc's column limit, and it read the dashes as widths: the table as it would have been without them
    for index, colspec in ipairs(tbl.colspecs) do tbl.colspecs[index] = {colspec[1]} end
  end
  local tblr = wants_tblr(tbl, spec)
  local ctx = {tblr = tblr, spec = spec, row = 0, column = 0}
  fix_rows(tbl.head.rows, tbl.colspecs, ctx)
  for _, body in ipairs(tbl.bodies) do
    fix_rows(body.head, tbl.colspecs, ctx)
    fix_rows(body.body, tbl.colspecs, ctx)
  end
  fix_rows(tbl.foot.rows, tbl.colspecs, ctx)
  if not KEEP[BASE] and has_spans(tbl) then promote_header(tbl) end
  if ctx.shrink and not (BASE == "typst" or tblr and SHRINK_TEX) and not shrink_unavailable_noted then
    shrink_unavailable_noted = true
    io.stderr:write("[pdfmd-lua:cellalign.lua] NOTE  table-height-shrink-unavailable: pinned cell content cannot shrink in " ..
      BASE .. ". The writer keeps its usual row-height behaviour.\n")
  end
  if KEEP[BASE] and spec then
    local line = attribute_line(spec)
    if line then
      local has_mode = false
      for _, word in ipairs(spec.words) do
        if word:match("hm=") or word:match("hs=") or word:match("hf=") then has_mode = true end
      end
      if BASE == "gfm" then
        local keep_line = ctx.keep_cell_tags or has_mode
        for _, word in ipairs(spec.words) do keep_line = keep_line or word:match("h=j$") end
        if keep_line then return {tbl, pandoc.Para{pandoc.Str(line)}} end
      elseif BASE == "markdown" and has_mode then
        -- Pandoc otherwise prefers simple tables, which cannot carry row modes on re-import.
        local pipes = pandoc.write(pandoc.Pandoc{tbl}, "markdown-simple_tables-multiline_tables-grid_tables",
                                   PANDOC_WRITER_OPTIONS)
        return pandoc.RawBlock(BASE, pipes:gsub("%s+$", "") .. "\n\n" .. line)
      end
      return {tbl, pandoc.RawBlock(BASE, line)}
    end
    return tbl
  end
  if not (OFFICE[BASE] or HTMLISH[BASE] or BASE == "typst" or tblr and PIN_TEX) and not pin_unavailable_noted then
    for number = 1, ctx.row do
      if pinned_height(spec, number) then
        pin_unavailable_noted = true
        local hint = TEX[BASE] and " LaTeX pinning needs tabularray and trimclip." or ""
        io.stderr:write("[pdfmd-lua:cellalign.lua] NOTE  table-height-pin-unavailable: exact row heights are unavailable for " .. BASE .. "." .. hint .. "\n")
        break
      end
    end
  end
  if tblr then return to_tblr(tbl, spec) end
  local heights, pins, has_heights, has_pin = {}, {}, false, false
  if OFFICE[BASE] or BASE == "typst" then
    for number = 1, ctx.row do
      local height = row_height(spec, number)
      local pin = pinned_height(spec, number)
      if height then has_heights = true end
      if pin then has_pin = true end
      pins[number] = pin or "auto"
      if pin then
        heights[number] = OFFICE[BASE] and (pin .. ":pin") or "auto"
      else
        heights[number] = height or "auto"
      end
    end
  end
  local width, columns, use_native = explicit_widths(tbl, spec)
  local first_row = tbl.head.rows[1]
  local first_cell = first_row and first_row.cells[1]
  if has_heights and OFFICE[BASE] and first_cell then
    office_marker(first_cell, "table-height", table.concat(heights, ","))
  end
  if use_native then
    if HTMLISH[BASE] and not BASE:match("^epub") then return html_widths(tbl, width, columns) end
    if OFFICE[BASE] and first_cell then
      office_marker(first_cell, "table-width", (width or "auto") .. ":" .. table.concat(columns or {}, ","))
    end
  end
  if not (BASE == "typst" and use_native) then percent_widths(tbl, spec) end
  if BASE == "typst" then return typst_layout(tbl, use_native and width, columns, has_heights and heights, has_pin and pins) end
  return tbl
end

return {
  {RawInline = authored_box_inline, RawBlock = authored_box_block},
  {
    Pandoc = function(doc)
      local function setting(name)
        local value = doc.meta[name]
        return value and pandoc.utils.stringify(value) or nil
      end
      GRID = (setting("tablestyle") or ""):lower() == "grid"
      local size = PANDOC_WRITER_OPTIONS.variables.fontsize
      size = size and tostring(size) or setting("fontsize") or ""
      -- Standard LaTeX text defaults to 10 pt, beamer to 11 pt. Office uses 12 pt for ems.
      font_points = tonumber(size:match("^%s*([%d.]+)pt%s*$"))
        or (OFFICE[BASE] and 12) or (BASE == "beamer" and 11) or 10
      if setting("pdfmd-tblr") == "off" then USE_TBLR = false end
      local h, v = setting("pdfmd-table-align"), setting("pdfmd-table-valign")
      DEFAULTS.h = h and h:sub(1, 1):lower() or nil
      DEFAULTS.v = v and v:sub(1, 1):lower() or nil
      local mode = PANDOC_WRITER_OPTIONS.variables["pdfmd-table-height-mode"]
      DEFAULTS.hm = mode and tostring(mode)
      local shrink = PANDOC_WRITER_OPTIONS.variables["pdfmd-table-height-shrink"]
      local floor = PANDOC_WRITER_OPTIONS.variables["pdfmd-table-height-shrink-min"]
      DEFAULTS.hs = shrink and tostring(shrink)
      floor = floor and tostring(floor)
      DEFAULTS.hf = floor and carrier_setting("hf", floor) and floor or nil
      return pandoc.Pandoc(doc.blocks:walk({Table = handle_table}), doc.meta)
    end,
  },
}
