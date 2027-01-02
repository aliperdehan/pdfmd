# Show the Page for Word files

Commits: `a57e7a23`, `629dd8f5`.

Show the Page opens a paginated preview beside the Word actions.
Leaving the file stops it. Without LibreOffice the other actions remain.
A Word page has its own short-lived LibreOffice process and profile.
It cannot replace a build or evict a saved result. Linked pictures stay
out even when they have been enabled for ordinary conversions. A
protected archive cannot start the renderer.

Windows tests covered cancellation with a substitute process. Edge
showed a sample PDF through the preview response. A real LibreOffice
installation is still needed to check layout and process shutdown.
