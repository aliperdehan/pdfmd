-- pdfmd: images in a .tex that pdfmd compiles itself (--cache). When Pandoc makes the PDF, it looks each image up through its
-- resource path; when it only writes the .tex, it writes the name as it stands, and LaTeX looks in other
-- folders. So an image that Pandoc finds in a folder where LaTeX would not look, or not first, is written with that folder. LaTeX adds
-- a missing extension itself. The writer variable `pdfmd-cache-images` is a JSON object (lib/pdfmd_tex/missing_images.py): `folder`,
-- the cache folder, for copies; `latex`, the folders in which LaTeX looks, in its order; `extensions`, those it tries.

local settings = {}
local listed = {}

local function decoded(text)
  return (text:gsub("%%(%x%x)", function(hex) return string.char(tonumber(hex, 16)) end))
end

local function encoded(path)
  return (path:gsub("%%", "%%25"))
end

local function is_file(path)
  local folder, name = pandoc.path.directory(path), pandoc.path.filename(path)
  if listed[path] == nil then
    local handle = io.open(path, "rb")
    listed[path] = handle ~= nil and name ~= "" and not pcall(pandoc.system.list_directory, path)
    if handle then handle:close() end
  end
  return listed[path]
end

-- the first of `folders` that has the image as it is named
local function first(folders, name)
  for _, folder in ipairs(folders) do
    if is_file(pandoc.path.join({folder, name})) then return folder end
  end
end

-- where Pandoc finds it, and the extension: a name without one belongs to the first folder that has a picture for it
-- (image_extension.lua)
local function by_pandoc(folders, name)
  local folder = first(folders, name)
  if folder then return folder, "" end
  for _, place in ipairs(folders) do
    for _, extension in ipairs(settings.extensions) do
      if first({place}, name .. extension) then return place, extension end
    end
  end
end

-- where LaTeX finds it: each extension in every folder before the next
local function by_latex(folders, name)
  for _, extension in ipairs({"", table.unpack(settings.extensions)}) do
    local folder = first(folders, name .. extension)
    if folder then return folder, extension end
  end
end

-- characters that TeX or the writer's escaping would not leave alone in a file name
local function safe(path)
  return not path:find("[%%#{}$&^~\\]")
end

local function copy(contents, extension)
  if not safe(settings.folder) then return nil end
  local path = settings.folder .. "/picture-" .. pandoc.utils.sha1(contents) .. extension
  local handle = io.open(path, "wb")
  if not handle then return nil end
  handle:write(contents)
  handle:close()
  return path
end

local function with_folder(image)
  local name = decoded(image.src)
  if name == "" or name:match("^%a[%w+.-]+:") or name:match("^//") or pandoc.path.is_absolute(name) then return nil end
  local folder, extension = by_pandoc(PANDOC_STATE.resource_path or {"."}, name)
  if not folder then return nil end
  local place, suffix = by_latex(settings.latex, name)
  if folder == place and extension == suffix then return nil end
  if pandoc.path.separator == "\\" then folder = folder:gsub("\\", "/") end
  if not safe(folder) then
    local handle = io.open(pandoc.path.join({folder, name .. extension}), "rb")
    local path = handle and copy(handle:read("a"), extension ~= "" and extension or name:match("%.%w+$") or "")
    if handle then handle:close() end
    if path then
      image.src = path
      return image
    end
  end
  -- `img/a.png` would be looked for in every folder of TeX's path, `./img/a.png` is not
  if not pandoc.path.is_absolute(folder) and not folder:match("^%.%.?/") and folder ~= ".." then
    folder = folder == "." and "." or "./" .. folder
  end
  image.src = encoded(folder:gsub("/$", "")) .. "/" .. image.src
  return image
end

function Pandoc(doc)
  local ok, given = pcall(pandoc.json.decode, tostring(PANDOC_WRITER_OPTIONS.variables["pdfmd-cache-images"] or ""))
  if not ok or type(given) ~= "table" or not given.folder then return nil end
  settings = given
  return doc:walk({Image = with_folder})
end
