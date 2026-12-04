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
}

function Meta(meta)
  for _, entry in ipairs(protected) do
    local key, hint = entry[1], entry[2]
    if meta[key] ~= nil then
      meta[key] = nil
      io.stderr:write("[pdfmd-lua:internal_metadata.lua] WARN  internal-key-ignored: " .. key .. " is internal; " .. hint .. "\n")
    end
  end
  return meta
end
