-- Filesystem operations need the original name. Only the final Typst source uses
-- forward slashes and interprets an absolute path from the project's drive or share.
local windows = package.config:sub(1, 1) == "\\"
local settings = os.getenv("PDFMD_TYPST_PROJECT")
local project = settings and pandoc.json.decode(settings)
local function normal(name)
  local path = name:gsub("\\", "/")
  return (path:gsub("^//%?/[Uu][Nn][Cc]/", "//"):gsub("^//%?/", ""))
end

local function rooted(path)
  if path:match("^%a:/") then return (path:gsub("^%a:/+", "/")) end
  return (path:gsub("^//[^/]+/[^/]+/+", "/"))
end

local export = os.getenv("PDFMD_TYPST_EXPORT")
local destination = project or (export and pandoc.json.decode(export))

-- Opening even for a moment can block on a named pipe. Cache probes for this pass.
local probes, embedded = {}, {}
local function readable(path)
  if probes[path] == nil then
    if destination then
      local status = pandoc.pipe(destination.python, {"-I", destination.helper, "exists"}, path)
      embedded[path] = status == "embedded"
      probes[path] = status == "1" or embedded[path]
      if status == "special" then
        io.stderr:write(os.getenv("PDFMD_LUA_IDS") and "[pdfmd-lua:typst_path.lua:typst-resource-type] " or "",
          "WARN  typst: skipping " .. path .. " because it is not a regular file.\n")
      end
    else
      -- POSIX PDF writers and standalone filter runs have no export settings.
      probes[path] = not windows and pcall(pandoc.pipe, "/bin/test", {"-f", path}, "")
    end
  end
  return probes[path]
end

local function local_picture(selected, relative)
  local directory = destination and destination.directory
  if not directory then
    local output = PANDOC_STATE.output_file
    if not output or output == "-" then return true end
    directory = pandoc.path.directory(output)
    if not pandoc.path.is_absolute(directory) then
      directory = pandoc.path.join({pandoc.system.get_working_directory(), directory})
    end
  end
  -- Pandoc decodes escapes before writing an image name into Typst.
  local decoded = relative:gsub("%%(%x%x)", function(hex) return string.char(tonumber(hex, 16)) end)
  local candidate = pandoc.path.normalize(pandoc.path.join({directory, decoded}))
  if windows then selected, candidate = normal(selected), normal(candidate) end
  if selected == candidate then return true end
  return destination and pandoc.pipe(destination.python, {"-I", destination.helper, "same-file"},
    pandoc.json.encode({selected, candidate})) == "1"
end

local function source_path(name, relative, kind)
  if project and type(project.embedded) == "string" and kind ~= "fetch"
      and (kind == "export" or kind == "bibliography" or kind == "csl")
      and not name:match("^%a[%w+.-]+:") and readable(name) and embedded[name] then
    local resource = kind == "export" and "image" or kind
    local copy = pandoc.pipe(project.python, {"-I", project.helper, resource}, name)
    io.stderr:write(os.getenv("PDFMD_LUA_IDS") and "[pdfmd-lua:typst_path.lua:typst-export-embedded] " or "",
      "WARN  typst: keeping an embedded resource beside the export. Keep " .. copy .. " with it.\n")
    if windows then copy = rooted(normal(copy)) end
    if kind == "export" then return (copy:gsub("%%", "%%25")) end
    return copy
  end
  if not windows then
    if kind == "export" and relative then
      if local_picture(name, relative) then return relative end
      return (name:gsub("%%", "%%25")), true
    end
    return name
  end
  if name:match("^%a[%w+.-]+:") then return name end
  local path = normal(name)
  if path:match("^%a://") then
    path = path:gsub("^(%a:)/+", "%1/")
    name = path
    io.stderr:write(os.getenv("PDFMD_LUA_IDS") and "[pdfmd-lua:typst_path.lua:typst-drive-separators] " or "",
      "WARN  typst: collapsed repeated drive separators in " .. path .. ".\n")
  end
  local drive = path:match("^(%a:)/") or path:match("^(//[^/]+/[^/]+)/")
  if project and drive and drive:lower() ~= normal(project.drive):lower() then
    -- Keep the drive until the last filesystem read. Only Typst sees a root-relative name.
    local resource = (kind == "bibliography" or kind == "csl") and kind or "image"
    local args = {"-I", project.helper, resource}
    if kind == "fetch" then args[#args + 1] = "fetch" end
    local copied = pandoc.pipe(project.python, args, name)
    if kind == "fetch" then return copied end
    path = normal(copied)
  elseif project and type(project.confine) == "string" and kind == "bibliography" then
    -- A later filter can introduce a new path even on the project drive.
    path = normal(pandoc.pipe(project.python, {"-I", project.helper, "bibliography", "check"}, name))
    io.stderr:write(os.getenv("PDFMD_LUA_IDS") and "[pdfmd-lua:typst_path.lua:typst-bibliography-snapshot] " or "",
      "WARN  typst: using a checked bibliography copy under outside-project-bibliography: refuse.\n")
  elseif kind == "fetch" then
    return relative or name
  elseif relative then
    if kind == "export" and not local_picture(name, relative) then
      return (rooted(path):gsub("%%", "%%25")), true
    end
    path = normal(relative)
  end
  return rooted(path)
end

-- Newer Pandoc decodes %XX in a picture name before its Typst writer prints it (3.13 does, 3.1.3 does
-- not), and the names above are made for that writer: a literal % is doubled to %25. Ask the writer in
-- use once, with a name only a decoding writer changes, so that an export reads the same with both.
local decoding
local function writer_decodes()
  if decoding == nil then
    local ok, text = pcall(pandoc.write, pandoc.Pandoc({pandoc.Plain({pandoc.Image({}, "%41.png")})}), "typst")
    decoding = not ok or type(text) ~= "string" or text:find("%41", 1, true) == nil
  end
  return decoding
end

-- Newer Pandoc fetches PDF images itself, as does the measuring pass.
-- Old PDF writers need absolute Typst names. Exports keep local relative names.
local locate
local function image_path(src, mode)
  local path, changed = locate(src, mode)
  if mode == "export" and path ~= "" and not path:match("^data:") and not writer_decodes() then
    path = path:gsub("%%(%x%x)", function(hex) return string.char(tonumber(hex, 16)) end)
  end
  return path, changed
end

function locate(src, mode)
  if mode == "fetch" and not project then return src end
  if src == "" or src:match("^%a[%w+.-]*:") or pandoc.path.is_absolute(src) then
    return source_path(src, nil, mode)
  end
  local here = pandoc.system.get_working_directory()
  local decoded = src:gsub("%%(%x%x)", function(hex) return string.char(tonumber(hex, 16)) end)
  for _, folder in ipairs(PANDOC_STATE.resource_path or {"."}) do
    for _, name in ipairs({src, decoded}) do
      local candidate = pandoc.path.join({folder, name})
      if not pandoc.path.is_absolute(candidate) then candidate = pandoc.path.join({here, candidate}) end
      if readable(candidate) then
        return source_path(pandoc.path.normalize(candidate), mode ~= "absolute" and src or nil, mode)
      end
    end
  end
  return source_path(src, nil, mode)
end

return source_path, image_path, readable
