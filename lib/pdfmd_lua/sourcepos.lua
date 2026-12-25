-- pdfmd: for the live view of `pdfmd --serve` (entry 3do). Pandoc's `sourcepos` wraps every word of a paragraph in a span of its
-- own and every block that has no attributes in a div, and splits "{=}" into three words, so that each element has a position. The
-- filters that read a document's own syntax look at the document as the reader gives it (calc: code followed at once by "{=}",
-- the paragraphs inside its div), and a wrapper between them hides the pair.
-- This filter runs FIRST and puts the document back the way the reader gives it: the word wrappers go, neighbouring words are
-- one again, and so are the wrappers inside another block. The wrappers of the blocks of the document itself stay: they carry the
-- positions the source mirror of the live view reads (a block that has its own attributes keeps its position there).

-- Pandoc marks its wrappers with `wrapper="1"`; an older one (3.1.3 is the oldest pdfmd is tested with) does not, and its wrapper is
-- known by what it is: no identifier, no class and nothing but positions as its attributes (the wrapper of a list item has two of
-- them there, the item's and its paragraph's). Something the author wrote that carries nothing but a position, `[word]{}`, loses
-- nothing when it is taken for one.
local function wrapper(el)
  if el.attributes["wrapper"] == "1" then return true end
  if el.identifier ~= "" or #el.classes > 0 or el.attributes["data-pos"] == nil then return false end
  for name in pairs(el.attributes) do
    if name ~= "data-pos" then return false end
  end
  return true
end

local function strip_inline(el)
  if wrapper(el) then return el.content end
end

local function merge_words(inlines)
  local out, last = pandoc.Inlines({}), nil
  for _, item in ipairs(inlines) do
    if item.t == "Str" and last and last.t == "Str" then
      last = pandoc.Str(last.text .. item.text)
      out[#out] = last
    else
      out:insert(item)
      last = item
    end
  end
  return out
end

local function strip_block(el)
  if wrapper(el) then return el.content end
end

local function inside(block)
  return pandoc.walk_block(block, {Div = strip_block})
end

-- The view marks one row of a table and one item of a list, so their places are kept before the words lose theirs. A row carries its
-- own; an item is no element and cannot: a list of the document itself carries the places of all its items in `data-items`, those of
-- the lists in it too, in the order of the page's <li> (`place_items` in lib/pdfmd_serve/core.py hands them out).
local function place_rows(el)
  local function place(row)
    local first, last
    for _, cell in ipairs(row.cells) do
      cell.contents:walk({Span = function(span)
        local line = wrapper(span) and tonumber(span.attributes["data-pos"]:match("^(%d+):"))
        if line then first, last = math.min(first or line, line), math.max(last or line, line) end
      end})
    end
    if first and row.attributes["data-pos"] == nil then row.attributes["data-pos"] = first .. ":1-" .. (last + 1) .. ":1" end
    return row
  end
  el.head.rows = pandoc.List(el.head.rows):map(place)
  for _, body in ipairs(el.bodies) do body.body = pandoc.List(body.body):map(place) end
  el.foot.rows = pandoc.List(el.foot.rows):map(place)
  return el
end

local function item_places(blocks, places)
  for _, block in ipairs(blocks) do
    if block.t == "BulletList" or block.t == "OrderedList" then
      for _, item in ipairs(block.content) do
        local first = item[1]
        places[#places + 1] = first and first.attributes and first.attributes["data-pos"] or ""
        item_places(item, places)
      end
    elseif block.t == "Div" or block.t == "BlockQuote" then
      item_places(block.content, places)
    end
  end
  return places
end

return {
  {Table = place_rows},
  {Span = strip_inline},
  {Inlines = merge_words},
  {Pandoc = function(doc)
    local blocks = pandoc.Blocks({})
    for _, block in ipairs(doc.blocks) do
      if block.t == "Div" and wrapper(block) then
        local list = block.content[1]
        if list and (list.t == "BulletList" or list.t == "OrderedList") then
          block.attributes["data-items"] = table.concat(item_places(block.content, {}), ",")
        end
        block.content = pandoc.Blocks(block.content:map(inside))
        blocks:insert(block)
      else
        blocks:insert(inside(block))
      end
    end
    return pandoc.Pandoc(blocks, doc.meta)
  end},
}
