-- pdfmd reserves these top-level keys for its own communication with filters.
local protected = {
  {"pdfmd-column-measurements", "set pdfmd-options.column-estimate"},
  {"pdfmd-diagram-timeout", "set pdfmd-options.diagram-timeout"},
  {"pdfmd-diagram-python", "set pdfmd-options.diagram-timeout"},
  {"pdfmd-diagram-runner", "set pdfmd-options.diagram-timeout"},
  {"pdfmd-diagram-off", "set pdfmd-options.diagram-timeout"},
  {"pdfmd-diagram-tools", "pdfmd discovers diagram tools"},
  {"pdfmd-svg-plan", "pdfmd discovers diagram converters"},
  {"pdfmd-diagram-config", "set pdfmd-options.diagram-timeout"},
}

function Meta(meta)
  for _, entry in ipairs(protected) do
    local key, hint = entry[1], entry[2]
    if meta[key] ~= nil then
      meta[key] = nil
      io.stderr:write("WARN  internal-key-ignored: " .. key .. " is internal; " .. hint .. "\n")
    end
  end
  return meta
end
