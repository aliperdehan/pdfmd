-- Citeproc collects citations across the AST. Keep the text inside hidden
-- wrappers for later filters, with no Cite node to feed the bibliography.
local function hide_citations(element)
  if element.classes:includes("pdfmd-hidden-content") then
    return element:walk({Cite = function(cite) return cite.content end}), false
  end
end

return {{traverse = "topdown", Div = hide_citations, Span = hide_citations}}
