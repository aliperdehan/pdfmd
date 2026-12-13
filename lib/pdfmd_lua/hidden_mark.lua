-- Preserve hidden containers around the content filters: calc and macros still read them.
local authored_id = "pdfmd-authored-heading-id"
local authored_token = PANDOC_WRITER_OPTIONS.variables["pdfmd-authored-heading-token"]

local function authored(header)
  return authored_token and header.attributes[authored_id] == tostring(authored_token)
end

local function clear_authored(element)
  if element.attributes[authored_id] == nil then return end
  element.attributes[authored_id] = nil
  return element
end

local function plain(element)
  return element.classes:includes("hide")
    and not (element.tag == "Div" and element.classes:includes("calc"))
end
-- The reader has already assigned heading IDs. Derive them again from the
-- public inlines using Pandoc's own identifier rules.
local function public_heading_ids(doc)
  local reader = "markdown"
  local extensions = {}
  for _, extension in ipairs(PANDOC_READER_OPTIONS.extensions) do extensions[extension] = true end
  if not (extensions.auto_identifiers or extensions.gfm_auto_identifiers) then return doc end
  for _, extension in ipairs({"ascii_identifiers", "gfm_auto_identifiers"}) do
    if extensions[extension] then reader = reader .. "+" .. extension end
  end
  local function identifier(inlines)
    if #inlines == 0 then return "section" end
    local header = pandoc.Header(2, inlines)
    local source = pandoc.write(pandoc.Pandoc({header}), "markdown", {wrap_text = "none"})
    local first = pandoc.read(source, reader).blocks[1]
    return first and first.tag == "Header" and first.identifier or "section"
  end

  local reserved, changes, redirects, authored_ids = {}, {}, {}, {}
  local function reserve(el)
    reserved[el.identifier] = true
  end
  doc:walk({traverse = "topdown", Div = function(el)
    if plain(el) then return el, false end
    reserve(el)
  end, Header = function(el)
    reserve(el)
    if authored(el) then authored_ids[el.identifier] = true; return end
    local removed = false
    local public = el:walk({Span = function(span)
      if plain(span) then removed = true; return {} end
    end})
    if not removed or el.identifier == "" then return end
    local base = identifier(el.content)
    -- Explicit IDs distinct from the reader's ID (including duplicate suffixes) stay.
    local suffix = el.identifier:sub(#base + 1)
    if el.identifier == base or el.identifier:sub(1, #base) == base and suffix:match("^%-%d+$") then
      changes[#changes + 1] = {old = el.identifier, base = identifier(public.content)}
    end
  end, Span = reserve, Table = reserve, CodeBlock = reserve, Figure = reserve})
  for _, change in ipairs(changes) do
    local id, suffix = change.base, 0
    while reserved[id] and id ~= change.old do
      suffix = suffix + 1
      id = change.base .. "-" .. suffix
    end
    reserved[id] = true
    redirects[change.old] = id
  end
  if not next(redirects) then return doc end
  return doc:walk({Header = function(el)
    if redirects[el.identifier] and not authored(el) then el.identifier = redirects[el.identifier]; return el end
  end, Link = function(el)
    if el.target:sub(1, 1) == "#" then
      local id = el.target:sub(2):gsub("%%(%x%x)", function(hex) return string.char(tonumber(hex, 16)) end)
      if redirects[id] and not authored_ids[id] then el.target = "#" .. redirects[id]; return el end
    end
  end})
end

return {{Pandoc = function(doc)
  local shown = doc.meta["pdfmd-show-hidden"] == true
  if not shown then doc = public_heading_ids(doc) end
  local labels, used = {}, {}
  local function label(el)
    if el.identifier and el.identifier ~= "" then labels[el.identifier] = true end
  end
  local function raw_labels(el)
    for id in el.text:gmatch("\\label{([^}]+)}") do labels[id] = true end
  end
  local function references(el)
    for command, ids in el.text:gmatch("\\([%a]+)%*?{([^}]+)}") do
      if command == "ref" or command == "eqref" or command == "autoref" or command == "cref"
        or command == "Cref" or command == "pageref" or command == "nameref" or command == "vref" then
        for id in ids:gmatch("[^,%s]+") do used[id] = true end
      end
    end
  end
  local function skip_hidden(el)
    if plain(el) and not shown then return el, false end
  end
  doc:walk({traverse = "topdown", Div = skip_hidden, Span = skip_hidden, Link = function(el)
    if el.target:sub(1, 1) == "#" then
      used[(el.target:sub(2):gsub("%%(%x%x)", function(hex) return string.char(tonumber(hex, 16)) end))] = true
    end
  end, Cite = function(el)
    for _, cite in ipairs(el.citations) do used[cite.id] = true end
  end, RawInline = references, RawBlock = references})
  local function mark(element)
    local cleared = clear_authored(element)
    if not plain(element) then return cleared end
    local classes = pandoc.List()
    for _, class in ipairs(element.classes) do
      if class ~= "hide" then classes:insert(class) end
    end
    element.classes = classes
    if shown then return element end
    label(element)
    element:walk({Header = label, Div = label, Span = label, Figure = label, Table = label,
      CodeBlock = label, Image = label, RawInline = raw_labels, RawBlock = raw_labels,
      Str = function(el) for id in el.text:gmatch("{#([^}]+)}") do labels[id] = true end end})
    -- The wrapper survives filters that replace the original div/span.
    local attr = pandoc.Attr("", {"pdfmd-hidden-content"})
    if element.tag == "Div" then return pandoc.Div({element}, attr) end
    return pandoc.Span({element}, attr)
  end
  -- A trailing attribute can belong to the final inline, depending on the reader.
  doc = doc:walk({Div = mark, Span = mark, Header = clear_authored,
                  Code = clear_authored, Link = clear_authored, Image = clear_authored})
  local dangling = {}
  for id in pairs(labels) do if used[id] then dangling[#dangling + 1] = id end end
  table.sort(dangling)
  if #dangling > 0 then
    io.stderr:write(os.getenv("PDFMD_LUA_IDS") and "[pdfmd-lua:hidden_mark.lua:hidden-label] " or "", "WARN  hidden: referenced label(s) " .. table.concat(dangling, ", ")
      .. " are hidden; references will dangle\n")
    doc.meta["pdfmd-hidden-labels"] = pandoc.MetaList(dangling)
  end
  return doc
end}}
