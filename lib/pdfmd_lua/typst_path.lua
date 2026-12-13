-- Filesystem operations need the original name. Only the final Typst source uses
-- forward slashes and interprets an absolute path from the project's drive or share.
local windows = package.config:sub(1, 1) == "\\"
return function(name)
  if not windows or name:match("^%a[%w+.-]+:") then return name end
  local path = name:gsub("\\", "/")
  path = path:gsub("^//%?/[Uu][Nn][Cc]/", "//"):gsub("^//%?/", "")
  return (path:gsub("^%a:/", "/"):gsub("^//[^/]+/[^/]+/", "/"))
end
