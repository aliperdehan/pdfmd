-- Apply an explicit CSL path before citeproc processes the defaults' metadata.
function Meta(meta)
  local encoded = pandoc.utils.stringify(meta["pdfmd-csl-override"])
  meta["pdfmd-csl-override"] = nil
  meta.csl = encoded:gsub("..", function(byte) return string.char(tonumber(byte, 16)) end)
  return meta
end
