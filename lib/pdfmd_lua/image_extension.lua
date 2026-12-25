-- pdfmd: an image named without its extension, `![Cap](pic)`, gets the one of the file that is there. Only when no file has the plain
-- name and exactly one picture that this output can show does: `pic.png` and `pic.jpg` side by side are left alone. LaTeX tries the
-- extensions itself, so a .tex that pdfmd or the reader compiles keeps the name as written; when Pandoc makes the PDF, it looks for the
-- file first and needs the extension. Writers that give the document's source again (Markdown, rst, Org ...) keep it too.

local rasters = {png = true, jpg = true, jpeg = true, gif = true, svg = true, webp = true}
local latex = {pdf = true, png = true, jpg = true, jpeg = true}
local writers = {typst = rasters, docx = rasters, odt = rasters, opendocument = rasters, pptx = rasters, rtf = rasters, gfm = rasters,
                 html = rasters, html4 = rasters, html5 = rasters, chunkedhtml = rasters, epub = rasters, epub2 = rasters, epub3 = rasters,
                 revealjs = rasters, slidy = rasters, slideous = rasters, dzslides = rasters, s5 = rasters,
                 latex = latex, beamer = latex, context = latex}
local suffixes = writers[FORMAT]
if suffixes == latex and not (PANDOC_STATE.output_file or ""):lower():match("%.pdf$") then suffixes = nil end
if not suffixes then return {} end

local known = {pdf = true, eps = true, ps = true, tif = true, tiff = true, bmp = true, avif = true, emf = true, wmf = true}
for suffix in pairs(rasters) do known[suffix] = true end

local listings = {}
local function files_of(folder)
  if listings[folder] == nil then
    listings[folder] = {}
    -- the live view lists no folder outside the project (pdfmd_serve/contain.py)
    if not pdfmd_live_project_path or pdfmd_live_project_path(folder) then
      local ok, names = pcall(pandoc.system.list_directory, folder)
      if ok then listings[folder] = names end
    end
  end
  return listings[folder]
end

-- a folder called `pic` beside `pic.png` is no picture; one that the live view may not list counts as a file
local function is_folder(path)
  if pdfmd_live_project_path and not pdfmd_live_project_path(path) then return false end
  return (pcall(pandoc.system.list_directory, path))
end

local function extension_for(src)
  if src == "" or src:match("^%a[%w+.-]+:") or src:match("^//") or src:match("[?#]") or src:match("[/\\]$") then return nil end
  local path = src:gsub("%%(%x%x)", function(hex) return string.char(tonumber(hex, 16)) end)
  local written = path:match("%.(%w+)$")
  if written and known[written:lower()] then return nil end
  local directory, name = pandoc.path.directory(path), pandoc.path.filename(path)
  local roots = pandoc.path.is_absolute(path) and {""} or PANDOC_STATE.resource_path or {"."}
  local found, count, place = nil, 0, nil
  for _, root in ipairs(roots) do
    local fits, here = nil, 0
    local folder = root == "" and directory or pandoc.path.join({root, directory})
    for _, file in ipairs(files_of(folder)) do
      if file == name and not is_folder(pandoc.path.join({folder, name})) then return nil end
      if file:sub(1, #name + 1) == name .. "." and suffixes[file:sub(#name + 2):lower()] then
        fits, here = file:sub(#name + 1), here + 1
      end
    end
    if count == 0 then found, count, place = fits, here, folder end      -- the first folder that has one, as for a whole name
  end
  if count ~= 1 then return nil end
  -- the live view does not show a picture that a link takes from outside the project: its name stays, as for `../pic`
  if pdfmd_live_project_path and not pdfmd_live_project_path(pandoc.path.join({place, name .. found})) then return nil end
  return found
end

return {{
  Image = function(image)
    local extension = extension_for(image.src)
    if not extension then return nil end
    image.src = image.src .. extension
    return image
  end,
}}
