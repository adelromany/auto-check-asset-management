"""Unit tests for the Word COM printing helper (no real printer needed)."""

from __future__ import annotations

from pathlib import Path

import pytest

from app import config
from app.services import printing


def test_configured_printer_returns_the_configured_queue(monkeypatch) -> None:
    monkeypatch.setattr(config, "PRINT_PRINTER", r"\\10.42.60.22\MDT")
    assert printing.configured_printer() == r"\\10.42.60.22\MDT"


def test_configured_printer_rejects_an_empty_value(monkeypatch) -> None:
    monkeypatch.setattr(config, "PRINT_PRINTER", "")
    with pytest.raises(printing.PrintingError, match="No printer is configured"):
        printing.configured_printer()


def test_print_docx_requires_the_rendered_file(tmp_path: Path) -> None:
    with pytest.raises(printing.PrintingError, match="was not found"):
        printing.print_docx(tmp_path / "missing.docx", r"\\10.42.60.22\MDT")


def test_print_docx_translates_word_printer_setup_errors(
    tmp_path: Path, monkeypatch
) -> None:
    path = tmp_path / "form.docx"
    path.write_bytes(b"docx")

    def fail(script: str, timeout: int | None = None) -> str:
        raise printing.PrintingError("Word can't print due to a problem with the printer setup.")

    monkeypatch.setattr(printing, "_powershell", fail)

    with pytest.raises(printing.PrintingError) as error:
        printing.print_docx(path, r"\\10.42.60.22\MDT")

    message = str(error.value)
    assert "could not reach" in message
    assert "installed and online" in message


def test_print_docx_keeps_the_not_installed_message(tmp_path: Path, monkeypatch) -> None:
    path = tmp_path / "form.docx"
    path.write_bytes(b"docx")

    def fail(script: str, timeout: int | None = None) -> str:
        raise printing.PrintingError(
            "Printer '\\\\10.42.60.22\\MDT' is not installed on the server."
        )

    monkeypatch.setattr(printing, "_powershell", fail)

    with pytest.raises(printing.PrintingError, match="not installed"):
        printing.print_docx(path, r"\\10.42.60.22\MDT")


def test_print_docx_returns_the_target_queue(tmp_path: Path, monkeypatch) -> None:
    path = tmp_path / "form.docx"
    path.write_bytes(b"docx")
    calls: list[str] = []

    def ok(script: str, timeout: int | None = None) -> str:
        calls.append(script)
        return "printed"

    monkeypatch.setattr(printing, "_powershell", ok)

    assert printing.print_docx(path, r"\\10.42.60.22\MDT") == r"\\10.42.60.22\MDT"
    assert calls and r"\\10.42.60.22\MDT" in calls[0]
