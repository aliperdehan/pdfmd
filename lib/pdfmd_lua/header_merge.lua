-- Second of the two (see header_snap.lua), the last filter of the build: `header-includes` becomes the header files
-- pdfmd approved and passed in the writer variable, with whatever the other filters added to it
-- put in front of the packages header (packages-*.tex, which must see everything) or else at the end.
local utils = pandoc.utils

-- what an item of `header-includes` says, as LaTeX: stringify would give "" for a raw block, so every raw item would look alike
local function key(item)
  local kind = utils.type(item)
  local document
  if kind == "Blocks" then document = pandoc.Pandoc(item)
  elseif kind == "Inlines" then document = pandoc.Pandoc(pandoc.Blocks{pandoc.Plain(item)})
  elseif kind == "string" then return item
  else return utils.stringify(item) end
  local ok, text = pcall(pandoc.write, document, "latex")
  return ok and text or utils.stringify(item)
end

local function items_of(value)
  if value == nil then return {} end
  if utils.type(value) == "List" then return value end
  return { value }
end

function Meta(meta)
  local encoded = PANDOC_WRITER_OPTIONS.variables["pdfmd-header-files"]
  if not encoded then return nil end
  local config = pandoc.json.decode(tostring(encoded))
  local base = {}
  if not config.keep_metadata then
    for _, item in ipairs(items_of(meta["pdfmd-header-base"])) do base[key(item)] = true end
  end
  local added = {}
  for _, item in ipairs(items_of(meta["header-includes"])) do
    if not base[key(item)] then added[#added + 1] = item end
  end
  local merged, placed = pandoc.MetaList({}), false
  local function put_added()
    if placed then return end
    placed = true
    for _, item in ipairs(added) do merged[#merged + 1] = item end
  end
  for _, name in ipairs(config.files) do
    if name:match("^packages%-[^/\\]*$") or name:match("[/\\]packages%-[^/\\]*$") then put_added() end
    local handle = io.open(name, "rb")
    if handle then
      local text = handle:read("a")
      handle:close()
      -- opened in binary mode, so a CRLF file keeps its CR: Pandoc then writes CR CR LF on Windows, which pdfmd reads
      -- back as two line ends (a blank line after every header line, `\par` inside the page-number `\write`s)
      text = (text:gsub("\r\n", "\n"))
      merged[#merged + 1] = pandoc.MetaBlocks({ pandoc.RawBlock("latex", text) })
    else
      io.stderr:write("[pdfmd-lua:header_merge.lua] WARN  header-file-unreadable: could not read " .. name .. "\n")
    end
  end
  for name in pairs(meta) do
    if name:match("^pdfmd%-header%-file%-%d+$") then meta[name] = nil end
  end
  put_added()
  meta["header-includes"] = merged
  meta["pdfmd-header-base"] = nil
  return meta
end
