"""The agent scripts must stay usable through the browser one-liner.

``iwr $url/static/agent.ps1 | iex`` decodes the file as text. A UTF-16 file
(or a BOM) reaches ``iex`` as separated characters and fails to parse, so the
Windows agent must stay plain UTF-8 without null bytes.
"""

from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def test_windows_agent_is_plain_utf8_text() -> None:
    raw = (ROOT / "static" / "agent.ps1").read_bytes()

    assert not raw.startswith((b"\xff\xfe", b"\xfe\xff")), (
        "agent.ps1 must not be UTF-16: iwr | iex would see separated characters"
    )
    assert b"\x00" not in raw, "agent.ps1 must not contain null bytes"
    text = raw.decode("utf-8")
    assert "dsregcmd.exe" in text


def test_windows_agent_only_asks_dsregcmd_for_status() -> None:
    text = (ROOT / "static" / "agent.ps1").read_text(encoding="utf-8")

    assert "dsregcmd.exe" in text
    assert "/status" in text
    for mutating in ("/join", "/leave", "/register", "/unregister"):
        assert mutating not in text, f"agent.ps1 must not run dsregcmd {mutating}"


def test_non_windows_agent_marks_entra_as_not_applicable() -> None:
    text = (ROOT / "static" / "agent.sh").read_text(encoding="utf-8")

    assert '"entra_join"' in text
    assert '"applicable": false' in text
