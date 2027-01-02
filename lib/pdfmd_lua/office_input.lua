-- pdfmd: sanitize Word (.docx), OpenDocument (.odt) and Rich Text (.rtf) input read by Pandoc.
--
-- Text stays text:
-- - Only title, subtitle, author, date and abstract metadata are kept (and their values are sanitized).
-- - Raw blocks/inlines become plain text (container XML is dropped).
-- - Code blocks and inline code lose all classes, identifiers and attributes (so no diagram, smiles,
--   calc, csv or raw block can trigger).
-- - Divs are unwrapped; Spans lose classes/attributes (RTF .underline becomes native Underline).
-- - Headers lose classes/attributes. A place that a link points to gets a name of ours, every other heading keeps the id
--   that Pandoc made, when it holds letters, digits and dashes only.
-- - Citations become plain text.
-- - Links only keep internal #anchors and http(s)/mailto URLs; local file links become plain text.
-- - Images only keep media embedded inside the input container (pandoc.mediabag); external paths,
--   URLs and missing media become alt text. Each gets a name of its own (picture_name).
--
-- The build reads what is left as Pandoc's JSON, so that no text of the file is read a second time. office_markdown.lua
-- writes Markdown from it, for --stop-at markdown and an import.

local ALLOWED_META = {
  title = true,
  subtitle = true,
  author = true,
  date = true,
  abstract = true,
}

local REVIEW_CLASSES = {
  insertion = true,
  deletion = true,
  ["comment-start"] = true,
  ["comment-end"] = true,
}

local REVIEW_ATTRS = { "id", "comment-id", "author", "date" }

local function safe_link_target(target)
  if not target or target == "" then return false end
  if target:sub(1, 1) == "#" then return true end
  local lower = target:lower()
  return lower:match("^https?://") ~= nil or lower:match("^mailto:") ~= nil
end

local function safe_dimension(value)
  if type(value) ~= "string" then return nil end
  local trimmed = value:match("^%s*(.-)%s*$")
  if trimmed:match("^[0-9]+%.?[0-9]*[eE]?[+-]?[0-9]*[a-z%%]*$") then
    return trimmed
  end
  return nil
end

-- Pictures only: what else a file calls a picture (a script, a page) does not leave it.
local PICTURES = {
  png = true, jpg = true, jpeg = true, gif = true, svg = true, webp = true, tif = true, tiff = true, bmp = true,
  emf = true, wmf = true, pdf = true, eps = true, ico = true, avif = true, heic = true,
}
local BY_MIME = {
  ["image/png"] = "png", ["image/jpeg"] = "jpg", ["image/gif"] = "gif", ["image/svg+xml"] = "svg", ["image/webp"] = "webp",
  ["image/tiff"] = "tiff", ["image/bmp"] = "bmp", ["image/x-emf"] = "emf", ["image/x-wmf"] = "wmf",
}

local function extension_of(path, mime)
  local ext = (path:match("%.([A-Za-z0-9]+)$") or ""):lower()
  return PICTURES[ext] and ext or BY_MIME[(mime or ""):lower()]
end

-- The picture's own name with a part of its hash: Word calls the first picture of every file image1.png, and the
-- pictures of two files land in one media/ folder. Only letters that no system or path reads as anything else.
local function picture_name(path, mime, contents)
  local ext = extension_of(path, mime)
  if not ext then return nil end
  local base = (path:match("([^/\\]+)$") or ""):gsub("%.[^.]*$", ""):gsub("[^A-Za-z0-9_-]", "")
  if base == "" then base = "image" end
  return base:sub(1, 40) .. "-" .. pandoc.utils.sha1(contents):sub(1, 10) .. "." .. ext
end

function Pandoc(doc)
  local keep_changes = false
  if doc.meta and doc.meta["pdfmd-office-track-changes"] then
    local flag = pandoc.utils.stringify(doc.meta["pdfmd-office-track-changes"]):lower()
    keep_changes = (flag == "true" or flag == "1" or flag == "yes")
  end
  local targets = {}
  local used_media = {}
  local remapped_media = {}

  local count, headings = 0, 0

  -- Pass 1: the places that a link of the file points to. Each gets a name of ours: the file's own may hold anything.
  doc:walk({
    Link = function(link)
      if link.target and link.target:sub(1, 1) == "#" then
        local id = link.target:sub(2)
        if id ~= "" and not targets[id] then
          count = count + 1
          targets[id] = "ref-" .. count
        end
      end
    end,
  })

  local sanitizer
  sanitizer = {
    RawBlock = function(el)
      if el.format == "openxml" or el.format == "opendocument" then
        return {}
      end
      if el.text and el.text:match("%S") then
        return pandoc.Para({pandoc.Str(el.text)})
      end
      return {}
    end,

    RawInline = function(el)
      if el.format == "openxml" or el.format == "opendocument" then
        return {}
      end
      if el.text and el.text ~= "" then
        return pandoc.Str(el.text)
      end
      return {}
    end,

    CodeBlock = function(el)
      el.attr = pandoc.Attr("", {}, {})
      return el
    end,

    Code = function(el)
      el.attr = pandoc.Attr("", {}, {})
      return el
    end,

    Cite = function(el)
      return el.content
    end,

    Header = function(el)
      local ident = targets[el.identifier] or el.identifier
      if not ident:match("^[%w\x80-\xFF_.-]+$") then
        headings = headings + 1
        ident = "heading-" .. headings
      end
      el.attr = pandoc.Attr(ident, {}, {})
      return el
    end,

    Div = function(el)
      local ident = targets[el.identifier]
      if ident then
        local out = pandoc.List({pandoc.Plain({pandoc.Span({}, pandoc.Attr(ident, {}, {}))})})
        out:extend(el.content)
        return out
      end
      return el.content
    end,

    Span = function(el)
      if keep_changes then
        local review_cls = nil
        for _, cls in ipairs(el.classes or {}) do
          if REVIEW_CLASSES[cls] then
            review_cls = cls
            break
          end
        end
        if review_cls then
          local ident = ""
          if el.identifier and el.identifier:match("^[A-Za-z0-9_.-]+$") then
            ident = el.identifier
          end
          local kept = {}
          for _, key in ipairs(REVIEW_ATTRS) do
            local val = el.attributes and el.attributes[key]
            if type(val) == "string" then
              val = val:gsub("[\r\n%z]+", " "):match("^%s*(.-)%s*$")
              if val ~= "" then
                kept[key] = val
              end
            end
          end
          return pandoc.Span(el.content, pandoc.Attr(ident, {review_cls}, kept))
        end
      end
      local is_underline = false
      for _, cls in ipairs(el.classes or {}) do
        if cls == "underline" then
          is_underline = true
          break
        end
      end
      if is_underline and #el.content > 0 then
        return pandoc.Underline(el.content)
      end
      local ident = targets[el.identifier]
      if ident then
        return pandoc.Span(el.content, pandoc.Attr(ident, {}, {}))
      end
      if #el.content == 0 then
        return {}
      end
      return el.content
    end,

    Link = function(el)
      if safe_link_target(el.target) then
        el.attr, el.title = pandoc.Attr("", {}, {}), ""
        el.target = el.target:sub(1, 1) == "#" and "#" .. (targets[el.target:sub(2)] or "") or el.target
        return el
      end
      return el.content
    end,

    Image = function(el)
      local src = el.src or ""
      if remapped_media[src] then
        src = remapped_media[src]
      else
        local mime, contents = pandoc.mediabag.lookup(src)
        if contents == nil then
          return el.caption
        end
        local name = picture_name(src, mime, contents)
        if not name then
          return el.caption
        end
        pandoc.mediabag.insert(name, mime or "application/octet-stream", contents)
        remapped_media[src] = name
        src = name
      end
      used_media[src] = true
      local kept_attrs = {}
      for _, key in ipairs({"width", "height"}) do
        local val = safe_dimension(el.attributes and el.attributes[key])
        if val then
          kept_attrs[key] = val
        end
      end
      el.src, el.title = src, ""
      el.attr = pandoc.Attr("", {}, kept_attrs)
      return el
    end,
  }

  local function sanitize_meta_value(value)
    local kind = pandoc.utils.type(value)
    if kind == "Inlines" then
      return pandoc.Plain(value):walk(sanitizer).content
    elseif kind == "Blocks" then
      return pandoc.Div(value):walk(sanitizer).content
    elseif kind == "List" then
      local out = pandoc.MetaList({})
      for _, item in ipairs(value) do
        out:insert(sanitize_meta_value(item))
      end
      return out
    elseif kind == "table" then
      local out = pandoc.MetaMap({})
      for k, v in pairs(value) do
        out[k] = sanitize_meta_value(v)
      end
      return out
    elseif kind == "string" then
      return pandoc.Inlines({pandoc.Str(value)})
    end
    return value
  end

  local clean_meta = {}
  for key, value in pairs(doc.meta or {}) do
    if ALLOWED_META[key] then
      clean_meta[key] = sanitize_meta_value(value)
    end
  end
  doc.meta = clean_meta
  doc = doc:walk(sanitizer)

  -- Drop what the file held under its own names from the mediabag so --extract-media never writes them.
  local to_delete = {}
  for _, item in ipairs(pandoc.mediabag.list()) do
    local path = type(item) == "table" and (item.path or item[1]) or nil
    if path and not used_media[path] then
      to_delete[#to_delete + 1] = path
    end
  end
  for _, path in ipairs(to_delete) do
    pandoc.mediabag.delete(path)
  end

  return doc
end
