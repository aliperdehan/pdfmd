-- pdfmd: images in a .tex that pdfmd compiles itself (--cache). When Pandoc makes the PDF, it looks each image up through its
-- resource path; when it only writes the .tex, it writes the name as it stands, and LaTeX looks in other
-- folders. So an image that Pandoc finds in a folder where LaTeX would not look, or not first, is written with that folder. LaTeX adds
-- a missing extension itself. The writer variable `pdfmd-cache-images` is a JSON object (lib/pdfmd_tex/missing_images.py): `folder`,
-- the cache folder, for copies and for the pictures of `data:` addresses, which the LaTeX writer leaves out without a word; `latex`,
-- the folders in which LaTeX looks, in its order; `extensions`, those it tries.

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

-- where LaTeX finds it: each extension in every folder before the next; `./x` and `../x` only in its working folder, the last one
local function by_latex(folders, name)
  if name:match("^%.%.?/") then folders = {folders[#folders]} end
  for _, extension in ipairs({"", table.unpack(settings.extensions)}) do
    local folder = first(folders, name .. extension)
    if folder then return folder, extension end
  end
end

-- characters that TeX or the writer's escaping would not leave alone in a file name
local function safe(path)
  return not path:find("[%%#{}$&^\\]")
end

-- a picture's own name that stops the engine; `&`, `$` and `~` do not, the writer escapes them
local function stops_tex(name)
  return name:find("[%%#{}^\\\"]") ~= nil
end

-- where the file made from `source` lies in the cache folder; nil when TeX could not read the name
local function cached(source, extension)
  return safe(settings.folder) and settings.folder .. "/picture-" .. pandoc.utils.sha1(source) .. extension or nil
end

local function filled(path)
  local handle = io.open(path, "rb")
  local size = handle and handle:seek("end") or 0
  if handle then handle:close() end
  return size > 0
end

-- by way of a name of its own, so that another build never reads half a file
local function store(path, contents)
  local part = path .. "." .. pandoc.utils.sha1(os.time() .. os.clock() .. tostring({}) .. math.random(1 << 40)):sub(1, 12) .. ".part"
  local handle = io.open(part, "wb")
  if not handle then return nil end
  local written = handle:write(contents)
  handle:close()
  -- Windows renames onto no existing file
  if written and (os.rename(part, path) or os.remove(path) and os.rename(part, path)) then return path end
  os.remove(part)
  return filled(path) and path or nil
end

local function copy(contents, extension)
  local path = cached(contents, extension)
  return path and (filled(path) and path or store(path, contents))
end

local function absolute(path)
  if not pandoc.path.is_absolute(path) then path = pandoc.path.join({pandoc.system.get_working_directory(), path}) end
  return path
end

local dpi = tostring(math.floor(PANDOC_WRITER_OPTIONS.dpi or 96))

-- an SVG as a PDF, with Pandoc's options for a PDF of its own; nil without rsvg-convert or when it fails. A file is given by its
-- absolute path: pictures that it links to are looked for beside it, and no name is taken for an option or an address
local function svg_to_pdf(contents, file)
  local arguments = {"-f", "pdf", "-a", "--dpi-x", dpi, "--dpi-y", dpi}
  if file then
    arguments[#arguments + 1] = absolute(file)
    contents = ""
  end
  local done, pdf = pcall(pandoc.pipe, "rsvg-convert", arguments, contents)
  return done and pdf ~= "" and pdf or nil
end

-- the pictures that an SVG links to, as it names them
local function linked_pictures(contents)
  local found = {}
  for tag, attributes in contents:gsub("<!%-%-.-%-%->", ""):gmatch("<([%w:]+)(%s[^>]*)>") do
    if tag:match("image$") or tag:match("feImage$") then
      local link = attributes:match("href%s*=%s*\"([^\"]*)\"") or attributes:match("href%s*=%s*'([^']*)'")
      if link and link ~= "" and not link:match("^#") and not link:match("^%s*[Dd][Aa][Tt][Aa]:") then
        found[#found + 1] = (link:gsub("&amp;", "&"))
      end
    end
  end
  return found
end

-- whether the SVG can show anything that is in another file
local function has_links(contents)
  if contents:find("@import") or contents:find("<%?xml%-stylesheet") or contents:find("<!ENTITY") or contents:find("include[%s>]") then return true end
  for _, pattern in ipairs({"href%s*=%s*[\"']%s*([^\"']*)", "url%(%s*[\"']?%s*([^\"')]*)"}) do
    for link in contents:gmatch(pattern) do
      if link ~= "" and not link:match("^#") and not link:match("^[Dd][Aa][Tt][Aa]:") then return true end
    end
  end
  return false
end

-- The PDF of an SVG in the cache folder: its path, false when the folder cannot take it, nil when there is no PDF. The name comes from
-- what goes in (a PDF holds its date), so the next build finds the file. An SVG with links to files is drawn every time, because they
-- may have changed, and its own place counts too
local function draw(contents, file)
  local links = file and has_links(contents)
  local path = cached(table.concat({"rsvg-convert", dpi, links and absolute(file) or "", contents}, "\n"), ".pdf")
  if path and not links and filled(path) then return path end
  local pdf = svg_to_pdf(contents, file)
  return pdf and (path and store(path, pdf) or false)
end

local function collapsed(path)
  local parts = {}
  for part in path:gsub("\\", "/"):gmatch("[^/]+") do
    if part == ".." then parts[#parts] = nil elseif part ~= "." then parts[#parts + 1] = part end
  end
  return "/" .. table.concat(parts, "/")
end

-- the first linked picture that rsvg-convert leaves out without a word: not there, or not below the SVG's folder
local function left_out(contents, file)
  local folder = collapsed(pandoc.path.directory(absolute(file)))
  for _, link in ipairs(linked_pictures(contents)) do
    local path = decoded(link):gsub("^[Ff][Ii][Ll][Ee]://", "")
    if path:match("^%a[%w+.-]+:") then return link end
    if not pandoc.path.is_absolute(path) then path = folder .. "/" .. path end
    path = collapsed(path)
    if path:sub(1, #folder + 1) ~= folder .. "/" and folder ~= "/" then return link end
    if pandoc.path.separator == "/" and not is_file(path) then return link end
  end
end

local types = {["image/png"] = ".png", ["image/jpeg"] = ".jpg", ["image/jpg"] = ".jpg", ["application/pdf"] = ".pdf"}
local warned = {}

local function embedded(image)
  local ok, kind, contents = pcall(pandoc.mediabag.fetch, image.src)
  kind = ok and kind and kind:lower():gsub("%s*;.*", "") or ""
  local extension, problem, path = types[kind], nil, nil
  if kind == "image/svg+xml" then
    path = draw(contents)
    if path == nil then problem = "rsvg-convert did not turn it into a PDF" end
  elseif not extension then
    problem = "LaTeX shows PNG, JPEG, PDF and SVG, not " .. (kind ~= "" and kind or "an address without a type")
  end
  if extension then path = copy(contents, extension) end
  if not path and not problem and not safe(settings.folder) then
    problem = "the cache folder's name has a character that TeX cannot read in a file name"
  end
  if path then
    image.src = path
    return image
  end
  problem = problem or "it cannot be written into the cache folder"
  if not warned[problem] then
    warned[problem] = true
    io.stderr:write(os.getenv("PDFMD_LUA_IDS") and "[pdfmd-lua:cache_images.lua:data-image] " or "",
                    "WARN  data-image: a picture given as a data: address is replaced by its description: " .. problem ..
                    " (--no-cache may show it)\n")
  end
  return pandoc.Span(image.caption, pandoc.Attr(image.identifier, {"image"}))
end

-- what the document's own TeX says: the header files (as Pandoc or header_merge.lua gets them), header-includes and the raw pieces
local function own_tex(doc)
  local texts = {}
  local function add(text) texts[#texts + 1] = tostring(text) end
  local variables = PANDOC_WRITER_OPTIONS.variables
  for _, name in ipairs({"header-includes", "include-before", "include-after"}) do
    local value = variables[name]
    for _, item in ipairs(type(value) == "table" and value or {value}) do add(item) end
    if type(doc.meta[name]) == "string" then add(doc.meta[name]) end
  end
  local ok, merged = pcall(pandoc.json.decode, tostring(variables["pdfmd-header-files"] or ""))
  for _, name in ipairs(ok and type(merged) == "table" and merged.files or {}) do
    local handle = io.open(name, "rb")
    if handle then
      add(handle:read("a"))
      handle:close()
    end
  end
  local function raw(element)
    if element.format:match("tex$") then add(element.text) end
  end
  doc:walk({RawBlock = raw, RawInline = raw})
  return ("\n" .. table.concat(texts, "\n")):gsub("([^\\])%%[^\n]*", "%1")      -- without comments
end

-- how the TeX loads the svg package itself: with options, without, or not at all (nil)
local function own_load(tex)
  local function has_svg(command, names)
    return (command == "usepackage" or command == "RequirePackage")
      and ("," .. names:gsub("%s", "") .. ","):find(",svg,", 1, true) ~= nil
  end
  for command, options, names in tex:gmatch("\\(%a+)%s*(%b[])%s*{([^{}]*)}") do
    if has_svg(command, names) then return options:match("%w") and "options" or "plain" end
  end
  for command, names in tex:gmatch("\\(%a+)%s*{([^{}]*)}") do
    if has_svg(command, names) then return "plain" end
  end
end

local drawn = {}
local inkscape_folder = "svg-inkscape"      -- where the svg package looks for Inkscape's drawings
local replaced = false      -- an SVG file became a PDF, so Pandoc's writer no longer sees that the document has one

-- the PDF of an SVG file: its path in the cache folder, false when that folder cannot take it, nil when there is no PDF
local function drawing(file)
  if drawn[file] == nil then
    local handle = io.open(file, "rb")
    local contents = handle and handle:read("a")
    if handle then handle:close() end
    local path = contents and draw(contents, file)
    local link = path and left_out(contents, file)
    if link then
      io.stderr:write(os.getenv("PDFMD_LUA_IDS") and "[pdfmd-lua:cache_images.lua:svg-inner-picture] " or "",
                      "WARN  svg-inner-picture: " .. file:gsub("%c", " ") .. " is shown without its picture " .. link:gsub("%c", " "):sub(1, 200) ..
                      ": rsvg-convert takes only a file that is there, in the SVG's folder or below it\n")
    end
    drawn[file] = {path = path}
  end
  return drawn[file].path
end

-- the picture `path` as a copy in the cache folder; nil keeps the name as written
local function copied(image, path, extension)
  local handle = io.open(path, "rb")
  local copy_path = handle and copy(handle:read("a"), extension)
  if handle then handle:close() end
  if not copy_path then return nil end
  image.src = copy_path
  return image
end

-- a picture that is not there, under a name that would stop the engine: what Pandoc does when it makes the PDF itself
local function described(image)
  io.stderr:write(os.getenv("PDFMD_LUA_IDS") and "[pdfmd-lua:cache_images.lua:asset-skipped] " or "",
                  "[WARNING] Could not fetch resource " .. image.src .. ": replacing image with description\n")
  return pandoc.Span(image.caption, pandoc.Attr(image.identifier, {"image"}))
end

-- whether Inkscape's drawing of an SVG is there, for LaTeX's svg package
local function has_drawing(name)
  local inkscape = inkscape_folder:gsub("/+$", "") .. "/" .. pandoc.path.filename(name):sub(1, -5)
  return is_file(inkscape .. "_svg-tex.pdf") or is_file(inkscape .. "_svg-raw.pdf")
end

-- an absolute path that TeX cannot read, or one to an SVG without a drawing: a copy, or the drawing
local function from_absolute(image, name)
  local unreadable = stops_tex(name)
  if not unreadable and (not name:lower():match("%.svg$") or has_drawing(name)) then return nil end
  local folder, extension = by_pandoc({"."}, name)
  if not folder then return described(image) end        -- for an SVG too: LaTeX's svg package stops at one that is not there
  local path = name .. extension
  if path:lower():match("%.svg$") then
    local pdf = drawing(path)
    if not pdf then return nil end
    replaced = true
    image.src = pdf
    return image
  end
  return copied(image, path, path:match("%.%w+$") or "")
end

local function with_folder(image)
  if image.src:match("^[Dd][Aa][Tt][Aa]:") then return embedded(image) end
  local name = decoded(image.src)
  if name == "" or name:match("^%a[%w+.-]+:") or name:match("^//") then return nil end
  if pandoc.path.is_absolute(name) then
    return from_absolute(image, name)
  end
  local folder, extension = by_pandoc(PANDOC_STATE.resource_path or {"."}, name)
  if not folder then
    if not stops_tex(name) then return nil end      -- LaTeX may find it, in its own tree
    return described(image)
  end
  local place, suffix = by_latex(settings.latex, name)
  local same = folder == place and extension == suffix
  if extension == "" and name:lower():match("%.svg$") then
    -- LaTeX's svg package shows an SVG only through a PDF that Inkscape made: one that is there already stays in use
    local finished = has_drawing(name)
    if same and finished then return nil end
    -- one from another folder is written with its folder below; not where it would be copied, under a name that has no drawing
    local path
    if not finished or not safe(folder) then path = drawing(pandoc.path.join({folder, name})) end
    if path then
      replaced = true
      image.src = path
      return image
    elseif path == false then
      return nil
    end
  end
  local unreadable = stops_tex(name .. extension)
  if same and not unreadable then return nil end
  if pandoc.path.separator == "\\" then folder = folder:gsub("\\", "/") end
  if unreadable or not safe(folder) then
    -- when it cannot be copied, the name stays as written: its description takes its place, where the folder would stop TeX
    return copied(image, pandoc.path.join({folder, name .. extension}), extension ~= "" and extension or name:match("%.%w+$") or "")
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
  local tex = own_tex(doc)
  inkscape_folder = tex:match("inkscapepath%s*=%s*{([^{}]+)}") or tex:match("inkscapepath%s*=%s*([^%s,{}%]]+)") or inkscape_folder
  doc = doc:walk({Image = with_folder})
  -- `svg` is the variable of Pandoc's template, which loads the package without options, before the document's own TeX
  local load = own_load(tex)
  if load == "options" then
    doc.meta.svg = false      -- twice would be "Option clash for package svg"
  elseif replaced and not load and (tex:find("\\includesvg") or tex:find("\\svgsetup")) then
    doc.meta.svg = true
  end
  return doc
end
