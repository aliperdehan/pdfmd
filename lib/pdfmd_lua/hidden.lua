-- Last content pass, before writer-specific flattening.
local commands = {newcommand = true, renewcommand = true, providecommand = true}
local primitives = {def = true, gdef = true, edef = true, xdef = true}

local function definitions_only(text)
  if not text:match("^%s*\\") then return false end
  -- Remove TeX comments and mask escaped delimiters before matching balanced groups.
  local rest = text:gsub("\\[^%a@]", function(token)
    if token:match("[{}%%[%]\\]") then return "xx" end
    return token
  end):gsub("%%[^\n]*", ""):match("^%s*(.-)%s*$")
  if rest == "" then return false end
  repeat
    local command, tail = rest:match("^\\([%a@]+)%s*(.*)$")
    if primitives[command] then
      tail = tail:match("^\\[%a@]+[^{}]*(%b{}.*)$")
    elseif commands[command] then
      tail = tail:gsub("^%*%s*", "")
      tail = tail:match("^{%s*\\[%a@]+%s*}%s*(.*)$") or tail:match("^\\[%a@]+%s*(.*)$")
      if tail then
        tail = tail:gsub("^%b[]%s*", "", 1):gsub("^%b[]%s*", "", 1)
      end
    else
      return false
    end
    rest = tail and tail:match("^%b{}%s*(.*)$")
    if not rest then return false end
  until rest == ""
  return true
end

return {{Pandoc = function(doc)
  local definitions = {}
  local latex = FORMAT:match("^latex") or FORMAT == "beamer"

  local function collect(element)
    if not element.classes:includes("pdfmd-hidden-content") then return end
    local kept = pandoc.List()
    local function keep(text)
      if definitions_only(text) then
        definitions[#definitions + 1] = text
        kept:insert(text)
      end
    end
    local function raw(el)
      if el.format == "tex" or el.format == "latex" then keep(el.text) end
    end
    element:walk({traverse = "topdown", RawBlock = raw, RawInline = raw,
                  Math = function(el) keep(el.text) end})
    return kept
  end

  doc = doc:walk({
    traverse = "topdown",
    Div = function(el)
      local kept = collect(el)
      if not kept then return end
      if latex and #kept > 0 then return {pandoc.RawBlock("latex", table.concat(kept, "\n"))}, false end
      return {}, false
    end,
    Span = function(el)
      local kept = collect(el)
      if not kept then return end
      if latex and #kept > 0 then return {pandoc.RawInline("latex", table.concat(kept, "\n"))}, false end
      return {}, false
    end,
    Math = function(el)
      if latex or #definitions == 0 or not el.text:find("\\", 1, true) then return end
      local ok, parsed = pcall(pandoc.read, table.concat(definitions, "\n\n") .. "\n\n$$" .. el.text .. "$$",
                               "markdown+latex_macros")
      local block = ok and parsed.blocks[#parsed.blocks]
      local formula = block and block.tag == "Para" and #block.content == 1 and block.content[1]
      if formula and formula.tag == "Math" then el.text = formula.text; return el end
    end,
  })
  if FORMAT:match("^typst") then
    local hidden = {}
    for _, id in ipairs(doc.meta["pdfmd-hidden-labels"] or {}) do hidden[pandoc.utils.stringify(id)] = true end
    doc = doc:walk({Link = function(el)
      if hidden[el.target:sub(2)] then return el.content end
    end})
  end
  doc.meta["pdfmd-hidden-labels"] = nil
  return doc
end}}
