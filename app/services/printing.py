"""Server-side printing of the filled handover form.

The server has Microsoft Word 2021 installed, so a generated ``.docx`` is
opened through Word COM and printed to the fixed queue in ``PRINT_PRINTER``.
No Ghostscript or PDF step is involved in printing.

Everything here is blocking and must run through ``asyncio.to_thread`` from a
service. Failures surface as :class:`PrintingError` with one actionable line;
server paths and raw stack traces never reach the browser.
"""

from __future__ import annotations

import base64
import subprocess
from pathlib import Path

from app import config


class PrintingError(RuntimeError):
    """A print step failed with an actionable message."""


def _quote(value: str) -> str:
    """Quote one PowerShell single-quoted string literal."""
    return "'" + value.replace("'", "''") + "'"


def _one_line(message: str) -> str:
    """Keep the first useful line of a tool message, bounded for the UI."""
    line = next((part.strip() for part in message.splitlines() if part.strip()), "")
    return (line or "The print system refused the job.")[:300]


def _powershell(script: str, timeout: int | None = None) -> str:
    """Run one PowerShell script and return stdout.

    ``-EncodedCommand`` avoids every quoting problem with Windows paths and
    printer names that contain spaces or backslashes.
    """
    encoded = base64.b64encode(script.encode("utf-16-le")).decode("ascii")
    try:
        completed = subprocess.run(
            [
                "powershell.exe",
                "-NoProfile",
                "-NonInteractive",
                "-ExecutionPolicy",
                "Bypass",
                "-EncodedCommand",
                encoded,
            ],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=timeout or config.PRINT_TIMEOUT_SECONDS,
        )
    except FileNotFoundError as exc:
        raise PrintingError(
            "PowerShell was not found. Server printing requires Windows."
        ) from exc
    except subprocess.TimeoutExpired as exc:
        raise PrintingError(
            "The print command timed out after "
            f"{timeout or config.PRINT_TIMEOUT_SECONDS}s."
        ) from exc
    if completed.returncode != 0:
        # A caught error is printed to stdout; PowerShell's own stderr is
        # CLIXML noise under -EncodedCommand, so only use it as a fallback.
        message = (completed.stdout or "").strip()
        if not message or message.startswith("#< CLIXML"):
            message = (completed.stderr or "").strip()
        raise PrintingError(_one_line(message))
    return completed.stdout


def configured_printer() -> str:
    """The fixed queue from config, or a clear configuration error."""
    printer = (config.PRINT_PRINTER or "").strip()
    if not printer:
        raise PrintingError(
            "No printer is configured. Set PRINT_PRINTER to the queue name."
        )
    return printer


def print_docx(docx_path: str | Path, printer: str | None = None) -> str:
    """Open one DOCX in Word and print it to ``printer``. Blocking.

    Word COM methods are late-bound, so ``Documents.Open`` and ``Quit`` need
    ``[ref]`` for their by-reference arguments; ``PrintOut`` takes none.
    """
    target = (printer or configured_printer()).strip()
    path = Path(docx_path)
    if not path.is_file():
        raise PrintingError("The filled form was not found on the server.")

    script = f"""
$ErrorActionPreference = 'Stop'
try {{
    $path = {_quote(str(path.resolve()))}
    $printer = {_quote(target)}
    if (-not (Get-Printer -Name $printer -ErrorAction SilentlyContinue)) {{
        throw "Printer '$printer' is not installed on the server. Ask an administrator to add it."
    }}
    $word = New-Object -ComObject Word.Application
    try {{
        $word.Visible = $false
        $word.DisplayAlerts = 0
        $word.ActivePrinter = $printer
        $doc = $word.Documents.Open($path, [ref]$false, [ref]$true)
        try {{
            $doc.PrintOut()
        }} finally {{
            $doc.Close([ref]$false)
        }}
    }} finally {{
        if ($word) {{
            $word.Quit([ref]$false)
            [System.Runtime.InteropServices.Marshal]::ReleaseComObject($word) | Out-Null
        }}
    }}
    'printed'
}} catch {{
    [Console]::Out.WriteLine($_.Exception.Message)
    exit 1
}}
"""
    try:
        _powershell(script)
    except PrintingError as exc:
        text = str(exc)
        lowered = text.casefold()
        # Word reports a generic "printer setup" error when the queue is
        # installed but its print server is offline or unreachable.
        if "printer setup" in lowered or (
            "printer" in lowered and "problem" in lowered
        ):
            raise PrintingError(
                f"Word could not reach the printer '{target}'. "
                "Check that the queue is installed and online on the server."
            ) from exc
        raise
    return target