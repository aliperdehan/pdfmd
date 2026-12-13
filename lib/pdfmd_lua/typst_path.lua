-- Filesystem operations need the original name. Only the final Typst source uses
-- forward slashes and interprets an absolute path from the project's drive or share.
local windows = package.config:sub(1, 1) == "\\"
local settings = windows and os.getenv("PDFMD_TYPST_PROJECT")
local project = settings and pandoc.json.decode(settings)
local function normal(name)
  local path = name:gsub("\\", "/")
  return (path:gsub("^//%?/[Uu][Nn][Cc]/", "//"):gsub("^//%?/", ""))
end

local function readable(path)
  local handle = io.open(path, "rb")
  if handle then handle:close(); return true end
  -- Windows Lua's narrow file API misses names outside the local code page.
  return project and path:find("[\128-\255]") and
    pandoc.pipe(project.python, {"-I", project.helper, "exists"}, path) == "1"
end

local function source_path(name, relative, kind)
  if not windows or name:match("^%a[%w+.-]+:") then return name end
  local path = normal(name)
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
    pandoc.pipe(project.python, {"-I", project.helper, "bibliography", "check"}, name)
  elseif kind == "fetch" then
    return relative or name
  elseif relative then
    path = normal(relative)
  end
  return (path:gsub("^%a:/", "/"):gsub("^//[^/]+/[^/]+/", "/"))
end

-- Newer Pandoc fetches PDF images itself, as does the measuring pass.
-- Old PDF writers need absolute Typst names. Exports keep local relative names.
local function image_path(src, mode)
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
