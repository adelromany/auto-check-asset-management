# HQ Portal overview deck

`HQ-Portal-Overview.pptx` is a 20-slide overview of every function the portal
provides, grouped by workflow:

1. Title
2. Why the portal exists
3. Two workspaces: handover and maintenance
4. Architecture
5. Handover flow: nine operations in four lanes
6. Handover function map
7. Device status
8. Agent sync
9. Software checks and overrides
10. Company Word form fields
11. Form actions: print, open, download
12. Recipient search and options
13. Recipient items and checkout
14. Signed paper: upload and push
15. Handover outcomes and dashboard
16. Maintenance flow
17. Maintenance functions
18. Device history and audit
19. Security and operations
20. Function map summary

Each slide has speaker notes. The deck uses the portal's teal/mint palette and
a 16:9 canvas.

## Regenerate

```powershell
.\.venv\Scripts\python.exe docs\presentation\build_deck.py
```

The generator only needs `python-pptx`. To preview the result as a PDF/PNG,
LibreOffice is used in the same way as the application's PDF fallback:

```powershell
& "C:\Program Files\LibreOffice\program\soffice.exe" --headless `
  --convert-to pdf --outdir $env:TEMP\opencode\deck `
  "docs\presentation\HQ-Portal-Overview.pptx"
```
