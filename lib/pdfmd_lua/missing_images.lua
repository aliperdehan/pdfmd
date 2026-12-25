-- pdfmd: an image that LaTeX did not find, when pdfmd compiles the .tex itself (--cache): its description takes its place, as
-- when Pandoc makes the PDF. The names come in the writer variable `pdfmd-missing-images`, a JSON list
-- (lib/pdfmd_tex/missing_images.py, which also gives the warnings).

local missing = {}

local function plain(src)
  return (src:gsub("%%(%x%x)", function(hex) return string.char(tonumber(hex, 16)) end):gsub("\\", "/"))
end

function Pandoc(doc)
  local ok, names = pcall(pandoc.json.decode, tostring(PANDOC_WRITER_OPTIONS.variables["pdfmd-missing-images"] or "[]"))
  if not ok or type(names) ~= "table" then return nil end
  for _, name in ipairs(names) do missing[name] = true end
  return doc:walk({
    Image = function(image)
      if not missing[plain(image.src)] then return nil end
      return pandoc.Span(image.caption, pandoc.Attr(image.identifier, {"image"},
        {["original-image-src"] = image.src, ["original-image-title"] = image.title}))
    end,
  })
end
