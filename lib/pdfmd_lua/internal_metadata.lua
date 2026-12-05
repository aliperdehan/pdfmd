-- pdfmd reserves these top-level keys for its own communication with filters.
local protected = {
  {"pdfmd-column-measurements", "set pdfmd-options.column-estimate"},
  {"pdfmd-document-headers", "name extra headers with pdfmd-header-file-N"},
  {"pdfmd-header-files", "name extra headers with pdfmd-header-file-N"},
  {"pdfmd-merged", "pdfmd merges the metadata layers"},
  {"pdfmd-merged-file", "pdfmd merges the metadata layers"},
  {"pdfmd-diagram-timeout", "set pdfmd-options.diagram-timeout"},
  {"pdfmd-diagram-python", "set pdfmd-options.diagram-timeout"},
  {"pdfmd-diagram-runner", "set pdfmd-options.diagram-timeout"},
  {"pdfmd-diagram-off", "set pdfmd-options.diagram-timeout"},
  {"pdfmd-diagram-tools", "pdfmd discovers diagram tools"},
  {"pdfmd-svg-plan", "pdfmd discovers diagram converters"},
  {"pdfmd-diagram-config", "set pdfmd-options.diagram-timeout"},
  {"pdfmd-smiles", "set pdfmd-options.smiles"},
  {"pdfmd-smiles-dir", "set pdfmd-options.smiles"},
  {"pdfmd-smiles-python", "set pdfmd-options.smiles"},
  {"pdfmd-raw", "set pdfmd-options.raw for raw syntax"},
  {"pdfmd-raw-cache", "set pdfmd-options.raw for raw syntax"},
  {"pdfmd-raw-rel", "set pdfmd-options.raw for raw syntax"},
  {"pdfmd-raw-preamble", "set pdfmd-options.raw for raw syntax"},
  {"pdfmd-raw-work", "set pdfmd-options.raw for raw syntax"},
  {"pdfmd-raw-config", "set pdfmd-options.raw for raw syntax"},
  {"pdfmd-flat", "choose --to gfm or --to txt"},
  {"pdfmd-ascii", "choose --to ascii"},
  {"pdfmd-office-profile", "configure profiles in the user config"},
  {"pdfmd-office-chem-cache", "pdfmd prepares the Office conversion"},
  {"pdfmd-office-fragments", "pdfmd prepares the Office conversion"},
  {"pdfmd-office-labels", "pdfmd prepares the Office conversion"},
  {"pdfmd-office-latex", "pdfmd prepares the Office conversion"},
  {"pdfmd-office-mode", "pdfmd prepares the Office conversion"},
  {"pdfmd-office-path", "pdfmd prepares the Office conversion"},
  {"pdfmd-office-preamble", "pdfmd prepares the Office conversion"},
  {"pdfmd-office-python", "pdfmd prepares the Office conversion"},
  {"pdfmd-office-report", "pdfmd prepares the Office conversion"},
  {"pdfmd-office-typst-document", "pdfmd prepares the Office conversion"},
  {"pdfmd-office-wanted", "pdfmd prepares the Office conversion"},
  {"pdfmd-chem-python", "pdfmd prepares the Office conversion"},
  {"pdfmd-chem-preamble", "pdfmd prepares the Office conversion"},
  {"pdfmd-measure-assets", "pdfmd manages table measurement"},
  {"pdfmd-measure-python", "pdfmd manages table measurement"},
  {"pdfmd-measure-role", "pdfmd manages table measurement"},
  {"pdfmd-width-cache-dir", "pdfmd manages table measurement"},
  {"pdfmd-width-cache-layout", "pdfmd manages table measurement"},
  {"pdfmd-pagecite-config", "set pdfmd-options.pagecite"},
  {"pdfmd-calc-seed", "pdfmd seeds calculator parts"},
  {"pdfmd-sheet-map", "name spreadsheets with file= on a .csv block"},
  {"pdfmd-sheet-root", "name spreadsheets with file= on a .csv block"},
  {"pdfmd-sheet-map-sha1", "name spreadsheets with file= on a .csv block"},
  {"pdfmd-csv-paths", "name CSV files with file= on a .csv block"},
  {"pdfmd-mkdocs-callouts", "choose the mkdocs flavour for MkDocs callouts"},
  {"pdfmd-image-map", "pdfmd prepares converted images"},
  {"pdfmd-image-map-sha1", "pdfmd prepares converted images"},
  {"pdfmd-image-map-bytes", "pdfmd prepares converted images"},
  {"pdfmd-pagebreak-marker", "set pdfmd-options.pagebreak-marker or use --pagebreak-marker"},
  {"pdfmd-authored-heading-token", "set the heading's identifier in its attributes"},
  {"pdfmd-box-span-token", "use public cell tags to set spans in a pipe table"},
}

-- Document-facing keys used by pdfmd before the filters run.
local public = {
  ["pdfmd-options"] = true, ["pdfmd-title"] = true, ["pdfmd-assembled"] = true,
  ["pdfmd-partial"] = true, ["pdfmd-excerpts"] = true,
}

function Meta(meta)
  local encoded = PANDOC_WRITER_OPTIONS.variables["pdfmd-internal-meta"]
  local allowed, hints, keys = {}, {}, {}
  for _, key in ipairs(encoded and pandoc.json.decode(tostring(encoded)) or {}) do allowed[key] = true end
  for _, entry in ipairs(protected) do
    hints[entry[1]] = entry[2]
  end
  for key in pairs(meta) do
    if key:match("^pdfmd%-") and not public[key] and not key:match("^pdfmd%-header%-file%-%d+$")
        and (hints[key] or not allowed[key]) then
      keys[#keys + 1] = key
    end
  end
  table.sort(keys)
  for _, key in ipairs(keys) do
    meta[key] = nil
    local shown = key:match("^pdfmd%-[%w%-]+$") and key or string.format("%q", key)
    local hint = hints[key] or "use the documented pdfmd options"
    io.stderr:write("[pdfmd-lua:internal_metadata.lua] WARN  internal-key-ignored: " .. shown .. " is internal; " .. hint .. "\n")
  end
  return meta
end
