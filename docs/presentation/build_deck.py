r"""Build the HQ Portal overview deck.

Run from the repository root:

    .\.venv\Scripts\python.exe docs\presentation\build_deck.py

The output is ``docs/presentation/HQ-Portal-Overview.pptx``.
"""

from __future__ import annotations

from pathlib import Path

from pptx import Presentation
from pptx.dml.color import RGBColor
from pptx.enum.shapes import MSO_SHAPE
from pptx.enum.text import MSO_ANCHOR, PP_ALIGN
from pptx.util import Inches, Pt

OUT = Path(__file__).resolve().parent / "HQ-Portal-Overview.pptx"

# --- palette (matches the portal's calm teal / mint identity) ---------------
INK = RGBColor(0x1A, 0x1D, 0x21)
INK_SOFT = RGBColor(0x3A, 0x41, 0x49)
MUTED = RGBColor(0x6B, 0x72, 0x80)
BG = RGBColor(0xF6, 0xF8, 0xF8)
CARD = RGBColor(0xFF, 0xFF, 0xFF)
BORDER = RGBColor(0xE1, 0xE6, 0xE7)
TEAL = RGBColor(0x0E, 0x7C, 0x86)
TEAL_SOFT = RGBColor(0xE6, 0xF4, 0xF5)
MINT = RGBColor(0x71, 0xE3, 0xD9)
AMBER = RGBColor(0xB4, 0x53, 0x09)
AMBER_SOFT = RGBColor(0xFD, 0xF3, 0xE7)
GREEN = RGBColor(0x1A, 0x7F, 0x37)
GREEN_SOFT = RGBColor(0xE8, 0xF5, 0xEC)
RED = RGBColor(0xCF, 0x22, 0x2E)
RED_SOFT = RGBColor(0xFD, 0xEB, 0xEC)

FONT = "Segoe UI"
MONO = "Consolas"

W, H = 13.333, 7.5
M = 0.62
TOP = 1.46
TOTAL = 20


# --------------------------------------------------------------------------- #
# helpers
# --------------------------------------------------------------------------- #
def _solid(shape, color: RGBColor) -> None:
    shape.fill.solid()
    shape.fill.fore_color.rgb = color


def _no_line(shape) -> None:
    shape.line.fill.background()


def rect(slide, x, y, w, h, color, *, line=None, radius=None, shape_type=MSO_SHAPE.ROUNDED_RECTANGLE):
    kind = shape_type
    box = slide.shapes.add_shape(kind, Inches(x), Inches(y), Inches(w), Inches(h))
    _solid(box, color)
    if line is None:
        _no_line(box)
    else:
        box.line.color.rgb = line
        box.line.width = Pt(1)
    if radius is not None and kind == MSO_SHAPE.ROUNDED_RECTANGLE:
        box.adjustments[0] = radius
    box.shadow.inherit = False
    return box


def text(slide, x, y, w, h, value, *, size=16, bold=False, color=INK, font=FONT,
         align=PP_ALIGN.LEFT, anchor=MSO_ANCHOR.TOP, italic=False, spacing=None):
    box = slide.shapes.add_textbox(Inches(x), Inches(y), Inches(w), Inches(h))
    tf = box.text_frame
    tf.word_wrap = True
    tf.margin_left = tf.margin_right = tf.margin_top = tf.margin_bottom = 0
    tf.vertical_anchor = anchor
    p = tf.paragraphs[0]
    p.alignment = align
    if spacing:
        p.line_spacing = spacing
    run = p.add_run()
    run.text = value
    run.font.name = font
    run.font.size = Pt(size)
    run.font.bold = bold
    run.font.italic = italic
    run.font.color.rgb = color
    return box


def bullets(slide, x, y, w, h, items, *, size=15, color=INK_SOFT, gap=9,
            bullet_color=TEAL, anchor=MSO_ANCHOR.TOP):
    box = slide.shapes.add_textbox(Inches(x), Inches(y), Inches(w), Inches(h))
    tf = box.text_frame
    tf.word_wrap = True
    tf.margin_left = tf.margin_right = tf.margin_top = tf.margin_bottom = 0
    tf.vertical_anchor = anchor
    for index, item in enumerate(items):
        paragraph = tf.paragraphs[0] if index == 0 else tf.add_paragraph()
        paragraph.space_after = Pt(gap)
        lead, tail = (item, "") if isinstance(item, str) else item
        dot = paragraph.add_run()
        dot.text = "•  "
        dot.font.name = FONT
        dot.font.size = Pt(size)
        dot.font.bold = True
        dot.font.color.rgb = bullet_color
        if lead:
            first = paragraph.add_run()
            first.text = lead
            first.font.name = FONT
            first.font.size = Pt(size)
            first.font.bold = True
            first.font.color.rgb = color
        if tail:
            rest = paragraph.add_run()
            rest.text = tail
            rest.font.name = FONT
            rest.font.size = Pt(size)
            rest.font.color.rgb = color
    return box


def card(slide, x, y, w, h, *, fill=CARD, line=BORDER, radius=0.07):
    box = rect(slide, x, y, w, h, fill, line=line, radius=radius)
    return box


def chrome(slide, number: int, kicker: str, title: str) -> None:
    rect(slide, 0, 0, W, H, BG, shape_type=MSO_SHAPE.RECTANGLE)
    text(slide, M, 0.40, 10.0, 0.26, kicker.upper(), size=10, bold=True, color=TEAL)
    text(slide, M, 0.66, W - 2 * M, 0.52, title, size=27, bold=True, color=INK)
    rect(slide, M, 1.29, 1.1, 0.055, MINT, shape_type=MSO_SHAPE.RECTANGLE)
    # footer
    rect(slide, M, 7.02, W - 2 * M, 0.012, BORDER, shape_type=MSO_SHAPE.RECTANGLE)
    text(slide, M, 7.12, 8.0, 0.22, "HQ Portal  ·  Handover & Maintenance", size=9, color=MUTED)
    text(slide, W - M - 1.2, 7.12, 1.2, 0.22, f"{number:02d} / {TOTAL}", size=9, color=MUTED,
         align=PP_ALIGN.RIGHT)


def pill(slide, text_value, x, y, w, h, *, fill=TEAL_SOFT, color=TEAL, size=10):
    box = rect(slide, x, y, w, h, fill, radius=0.5)
    tf = box.text_frame
    tf.margin_left = tf.margin_right = Inches(0.06)
    tf.margin_top = tf.margin_bottom = 0
    tf.vertical_anchor = MSO_ANCHOR.MIDDLE
    p = tf.paragraphs[0]
    p.alignment = PP_ALIGN.CENTER
    run = p.add_run()
    run.text = text_value
    run.font.name = FONT
    run.font.size = Pt(size)
    run.font.bold = True
    run.font.color.rgb = color


def notes(slide, value: str) -> None:
    slide.notes_slide.notes_text_frame.text = value


def strip_theme_styles(prs) -> None:
    """Drop ``p:style`` so no renderer adds a theme drop shadow."""
    ns = "{http://schemas.openxmlformats.org/presentationml/2006/main}"
    for slide in prs.slides:
        for shape in slide.shapes:
            style = shape._element.find(f"{ns}style")
            if style is not None:
                shape._element.remove(style)


def feature_card(slide, x, y, w, h, number, title, body, *, accent=TEAL, tint=TEAL_SOFT):
    card(slide, x, y, w, h)
    rect(slide, x, y, 0.07, h, accent, shape_type=MSO_SHAPE.RECTANGLE)
    text(slide, x + 0.26, y + 0.18, 0.55, 0.24, number, size=10, bold=True, color=accent, font=MONO)
    text(slide, x + 0.74, y + 0.15, w - 0.95, 0.30, title, size=14, bold=True, color=INK)
    text(slide, x + 0.74, y + 0.50, w - 0.95, h - 0.62, body, size=11, color=INK_SOFT, spacing=1.05)


def lane(slide, x, y, w, h, label, operations, *, accent=TEAL, tint=TEAL_SOFT):
    card(slide, x, y, w, h)
    rect(slide, x, y, w, 0.42, tint, shape_type=MSO_SHAPE.RECTANGLE)
    text(slide, x + 0.18, y + 0.10, w - 0.3, 0.24, label.upper(), size=10, bold=True, color=accent)
    row_y = y + 0.60
    for number, title, detail in operations:
        text(slide, x + 0.18, row_y, 0.42, 0.24, number, size=10, bold=True, color=accent, font=MONO)
        text(slide, x + 0.62, row_y - 0.02, w - 0.80, 0.26, title, size=13, bold=True, color=INK)
        text(slide, x + 0.62, row_y + 0.24, w - 0.80, 0.44, detail, size=10, color=MUTED, spacing=0.98)
        row_y += 0.86


# --------------------------------------------------------------------------- #
# slides
# --------------------------------------------------------------------------- #
def slide_title(prs):
    s = prs.slides.add_slide(prs.slide_layouts[6])
    rect(s, 0, 0, W, H, INK, shape_type=MSO_SHAPE.RECTANGLE)
    rect(s, 0, 0, 0.16, H, MINT, shape_type=MSO_SHAPE.RECTANGLE)
    text(s, 1.0, 1.65, 8.0, 0.3, "IT ASSET OPERATIONS", size=12, bold=True, color=MINT)
    text(s, 1.0, 2.02, 11.0, 1.1, "HQ Portal", size=58, bold=True, color=RGBColor(0xF7, 0xF8, 0xF8))
    text(s, 1.0, 3.18, 10.6, 1.0,
         "Handover and maintenance for company laptops —\nverified end to end.",
         size=21, color=RGBColor(0xC9, 0xD1, 0xD6), spacing=1.12)
    rect(s, 1.0, 4.62, 2.2, 0.045, TEAL, shape_type=MSO_SHAPE.RECTANGLE)
    text(s, 1.0, 4.92, 9.0, 0.3,
         "Every function of the project, in one view", size=13, color=RGBColor(0x9A, 0xA4, 0xAF))
    text(s, 1.0, 6.55, 9.0, 0.3, "Internal overview  ·  November 2026", size=11, color=RGBColor(0x8B, 0x96, 0xA1))
    notes(s, "The portal replaces scattered email, paper and Snipe-IT updates with one recorded workflow. "
             "Snipe-IT remains the system of record; the portal records the work and the evidence.")


def slide_problem(prs):
    s = prs.slides.add_slide(prs.slide_layouts[6])
    chrome(s, 2, "Why it exists", "One recorded workflow instead of scattered steps")
    card(s, M, TOP, 5.8, 4.9)
    text(s, M + 0.35, TOP + 0.28, 5.1, 0.3, "TODAY", size=10, bold=True, color=RED)
    bullets(s, M + 0.35, TOP + 0.70, 5.05, 3.9, [
        ("Steps live in email. ", "Who checked what is hard to prove."),
        ("Paper forms. ", "Filled by hand, easy to lose."),
        ("Snipe-IT drift. ", "Status and holder change without a trail."),
        ("Maintenance blind spots. ", "No clear view of what is out and for how long."),
        ("No proof. ", "Signatures and checks are hard to audit later."),
        ("Rework. ", "The same device data is typed in three places."),
        ("Slow handover. ", "The same checks repeat for every device."),
        ("No owner. ", "Nobody can see who is mid-handover."),
    ], size=13)
    card(s, 6.85, TOP, 5.86, 4.9)
    text(s, 7.2, TOP + 0.28, 5.1, 0.3, "WITH THE PORTAL", size=10, bold=True, color=GREEN)
    bullets(s, 7.2, TOP + 0.70, 5.1, 3.9, [
        ("One case per device. ", "Nine handover operations, seven maintenance operations."),
        ("Evidence. ", "Agent report, filled Word form, signed scan."),
        ("Controlled writes. ", "Snipe-IT changes only after an engineer action."),
        ("Audit trail. ", "Every decision and retry is recorded."),
        ("Live state. ", "Reads Snipe-IT; never guesses a holder or status."),
        ("Repeatable. ", "Every operation can be retried or marked not done."),
        ("One board. ", "Outcome, company and engineer on one screen."),
        ("Same data. ", "Serial and model come from Snipe-IT, not a spreadsheet."),
    ], size=13, bullet_color=GREEN)
    rect(s, M, 6.55, W - 2 * M, 0.34, TEAL_SOFT, radius=0.2)
    text(s, M, 6.63, W - 2 * M, 0.22,
         "Snipe-IT stays the source of record  ·  the portal stores workflow state and evidence",
         size=10, bold=True, color=TEAL, align=PP_ALIGN.CENTER)
    notes(s, "The two workspaces share login and the Snipe-IT client but keep separate numbers and dashboards.")


def slide_workspaces(prs):
    s = prs.slides.add_slide(prs.slide_layouts[6])
    chrome(s, 3, "Two workspaces", "Handover prepares a device. Maintenance repairs one.")
    card(s, M, TOP, 6.0, 4.55)
    rect(s, M, TOP, 6.0, 0.5, TEAL_SOFT, shape_type=MSO_SHAPE.RECTANGLE)
    text(s, M + 0.3, TOP + 0.13, 5.4, 0.28, "HANDOVER", size=11, bold=True, color=TEAL)
    text(s, M + 0.3, TOP + 0.68, 5.4, 0.3, "Device → a person", size=20, bold=True, color=INK)
    bullets(s, M + 0.3, TOP + 1.20, 5.35, 3.2, [
        ("9 operations", " across Device, Form, Recipient and Paper."),
        ("Outcome", ": Complete, Ready lab, or Not complete."),
        ("Evidence", ": agent report, company form, signed scan."),
        ("Recipient", " can be a Snipe-IT user, none for now, or a pending user."),
        ("Form + paper", ": Word form printed, signed and attached."),
        ("Audit", ": every step recorded on one case."),
    ], size=13)
    card(s, 6.95, TOP, 5.76, 4.55)
    rect(s, 6.95, TOP, 5.76, 0.5, AMBER_SOFT, shape_type=MSO_SHAPE.RECTANGLE)
    text(s, 7.25, TOP + 0.13, 5.2, 0.28, "MAINTENANCE", size=11, bold=True, color=AMBER)
    text(s, 7.25, TOP + 0.68, 5.2, 0.3, "Device → a vendor", size=20, bold=True, color=INK)
    bullets(s, 7.25, TOP + 1.20, 5.1, 3.2, [
        ("7 operations", " across Intake, Status and Transit."),
        ("Outcome", ": Needs maintenance, In maintenance, Returned."),
        ("Batches", ": send and receive many devices with dates."),
        ("Vendors", ": a portal list, grouped dashboards and days at vendor."),
        ("Case per device", ": batches group the travel, the case keeps detail."),
        ("Days at vendor", ": aging from dispatch and receive dates."),
    ], size=13, bullet_color=AMBER)
    rect(s, M, 6.28, W - 2 * M, 0.5, CARD, line=BORDER, radius=0.25)
    text(s, M + 0.3, 6.40, W - 2 * M - 0.6, 0.26,
         "Shared: Entra ID login  ·  Snipe-IT client  ·  device history  ·  audit trail  ·  security headers",
         size=10, bold=True, color=INK_SOFT, align=PP_ALIGN.CENTER)
    notes(s, "Handover and maintenance never share counts or dashboards. They share only login and the Snipe-IT client.")


def slide_architecture(prs):
    s = prs.slides.add_slide(prs.slide_layouts[6])
    chrome(s, 4, "Architecture", "Thin browser, FastAPI portal, Snipe-IT behind it")
    # top row
    rect(s, 0.9, TOP + 0.10, 3.5, 0.82, CARD, line=BORDER, radius=0.12)
    text(s, 1.12, TOP + 0.24, 3.1, 0.26, "Engineer (browser)", size=13, bold=True)
    text(s, 1.12, TOP + 0.52, 3.1, 0.24, "case board, forms, history", size=10, color=MUTED)
    rect(s, 8.95, TOP + 0.10, 3.5, 0.82, CARD, line=BORDER, radius=0.12)
    text(s, 9.17, TOP + 0.24, 3.1, 0.26, "Employee device (agent)", size=13, bold=True)
    text(s, 9.17, TOP + 0.52, 3.1, 0.24, "one-line command, short code", size=10, color=MUTED)
    # arrows down
    for x in (2.55, 10.6):
        arrow = s.shapes.add_shape(MSO_SHAPE.DOWN_ARROW, Inches(x), Inches(TOP + 1.02), Inches(0.22), Inches(0.34))
        _solid(arrow, TEAL)
        _no_line(arrow)
    # portal
    rect(s, 1.6, TOP + 1.42, 10.1, 1.08, INK, radius=0.10)
    text(s, 1.95, TOP + 1.58, 9.4, 0.3, "FastAPI portal", size=19, bold=True, color=RGBColor(0xF7, 0xF8, 0xF8))
    text(s, 1.95, TOP + 1.98, 9.4, 0.3,
         "routers  →  services  →  domain rules  ·  repositories  ·  security middleware",
         size=11, color=RGBColor(0xC9, 0xD1, 0xD6), font=MONO)
    # three arrows down
    for x in (2.6, 5.95, 9.35):
        arrow = s.shapes.add_shape(MSO_SHAPE.DOWN_ARROW, Inches(x), Inches(TOP + 2.58), Inches(0.22), Inches(0.34))
        _solid(arrow, TEAL)
        _no_line(arrow)
    # bottom row
    bottoms = [
        (1.0, "Snipe-IT REST API", "devices, users, statuses,\ncheckout, files"),
        (4.55, "PostgreSQL / SQLite", "cases, operations, events\n+ local evidence files"),
        (8.35, "Word / LibreOffice", "fill .docx, PDF,\nserver print queue"),
    ]
    for x, title, detail in bottoms:
        rect(s, x, TOP + 3.00, 3.35, 0.95, CARD, line=BORDER, radius=0.12)
        text(s, x + 0.22, TOP + 3.12, 2.95, 0.28, title, size=13, bold=True)
        text(s, x + 0.22, TOP + 3.44, 2.95, 0.44, detail, size=10, color=MUTED, spacing=1.0)
    rect(s, M, 6.42, W - 2 * M, 0.4, TEAL_SOFT, radius=0.2)
    text(s, M, 6.52, W - 2 * M, 0.24,
         "Layer rule: routers → services → clients/repositories → database/external. Domain rules stay pure.",
         size=10, bold=True, color=TEAL, align=PP_ALIGN.CENTER)
    notes(s, "The browser never talks to Snipe-IT directly. The portal validates, records the operation, then performs the write.")


def slide_handover_flow(prs):
    s = prs.slides.add_slide(prs.slide_layouts[6])
    chrome(s, 5, "Handover · flow", "Nine operations in four readable lanes")
    lane(s, 0.62, TOP, 3.02, 3.05, "Device", [
        ("01", "Device status", "Read serial, status,\ncompany, holder"),
        ("02", "Agent report", "Hardware + software\nfrom the device"),
        ("03", "Software", "Rules, activation,\noverride with reason"),
    ])
    lane(s, 3.76, TOP, 2.55, 3.05, "Form", [
        ("04", "Print form", "Fill company template,\nprint / open / download"),
    ])
    lane(s, 6.43, TOP, 3.02, 3.05, "Recipient", [
        ("05", "Recipient", "Search, company rule,\nnone or pending user"),
        ("06", "Recipient items", "List and check in\ncurrent assets"),
        ("07", "Checkout", "Verified write\nto Snipe-IT"),
    ])
    lane(s, 9.57, TOP, 3.02, 3.05, "Paper", [
        ("08", "Scan", "Upload the\nsigned paper"),
        ("09", "Push", "Attach to the\ndevice in Snipe-IT"),
    ], accent=AMBER, tint=AMBER_SOFT)
    card(s, M, TOP + 3.32, W - 2 * M, 1.42)
    text(s, M + 0.3, TOP + 3.46, 6.0, 0.24, "HOW TO READ A CASE", size=9, bold=True, color=TEAL)
    pill(s, "PASSED", M + 0.3, TOP + 3.78, 1.45, 0.3, fill=GREEN_SOFT, color=GREEN)
    pill(s, "PENDING", M + 1.95, TOP + 3.78, 1.45, 0.3, fill=RGBColor(0xEE, 0xF1, 0xF2), color=MUTED)
    pill(s, "NOT DONE", M + 3.60, TOP + 3.78, 1.45, 0.3, fill=AMBER_SOFT, color=AMBER)
    pill(s, "FAILED", M + 5.25, TOP + 3.78, 1.45, 0.3, fill=RED_SOFT, color=RED)
    text(s, M + 7.1, TOP + 3.78, 5.4, 0.3,
         "One status per operation, never one status for the case.",
         size=10.5, color=INK_SOFT)
    text(s, M + 0.3, TOP + 4.22, W - 2 * M - 0.6, 0.3,
         "Order is advice, not a lock — every operation is independent and can be retried or marked not done.",
         size=10, color=MUTED, italic=True)
    notes(s, "The lane layout is the case board. Green means passed, amber means not done, red means failed, grey means pending.")


def slide_handover_map(prs):
    s = prs.slides.add_slide(prs.slide_layouts[6])
    chrome(s, 6, "Handover · function map", "What each operation actually does")
    rows = [
        ("01", "Device status", "Read the asset by serial in Snipe-IT. Show status, company, model and holder. Apply a new status.", "Status is “Ready to deploy”"),
        ("02", "Agent report", "Run the short-lived agent, collect hardware and software, submit with a 6-digit code.", "Valid report stored"),
        ("03", "Software", "Check required software, Windows/Office activation and antivirus. Override with a recorded reason.", "All required checks pass"),
        ("04", "Print form", "Fill the company Word template: engineer, serial, model, CPU, RAM, disk, technician, date. Print, open PDF or download.", "Print accepted by the queue"),
        ("05", "Recipient", "Search Snipe-IT by name, username or employee code. Enforce the company match. Choose user, none, or pending.", "A valid recipient is set"),
        ("06", "Recipient items", "List the recipient's current assets and check in any that must be returned.", "Items reviewed"),
        ("07", "Checkout", "Re-read the device, verify holder and status, then write the checkout to Snipe-IT.", "Checkout verified"),
        ("08", "Scan", "Upload the signed paper (PDF/PNG/JPEG) with a size limit.", "File stored"),
        ("09", "Push", "Attach the scan to the asset in Snipe-IT and verify the file list.", "File visible on the asset"),
    ]
    y = TOP
    for index, (number, title, body, passed) in enumerate(rows):
        col = index % 3
        row = index // 3
        x = M + col * 4.06
        top = TOP + row * 1.72
        card(s, x, top, 3.86, 1.56)
        text(s, x + 0.18, top + 0.12, 0.4, 0.22, number, size=9, bold=True, color=TEAL, font=MONO)
        text(s, x + 0.56, top + 0.10, 3.1, 0.26, title, size=12, bold=True)
        text(s, x + 0.56, top + 0.38, 3.12, 0.76, body, size=9.5, color=INK_SOFT, spacing=0.98)
        text(s, x + 0.56, top + 1.20, 3.12, 0.22, "PASSES: " + passed.upper(), size=8, bold=True, color=GREEN)
    notes(s, "This is the full handover function list. Each operation records its own status and detail; failures never block the other operations.")


def slide_device_status(prs):
    s = prs.slides.add_slide(prs.slide_layouts[6])
    chrome(s, 7, "Handover · device", "Device status is read live, changed deliberately")
    card(s, M, TOP, 7.2, 4.9)
    bullets(s, M + 0.35, TOP + 0.30, 6.5, 4.2, [
        ("Lookup by serial. ", "Model, company, status label and current holder come from Snipe-IT."),
        ("Company drives the form. ", "B.tech and Mylo have their own Word template; unknown company is blocked with a clear reason."),
        ("Apply a status. ", "The engineer picks a status label; the write is verified by reading the asset back."),
        ("Ready to deploy passes. ", "Any other label leaves the operation pending or failed with a reason."),
        ("One active case. ", "A second active case for the same serial is refused."),
        ("Unknown serial. ", "A serial not in Snipe-IT fails with one clear reason."),
        ("Model data. ", "Manufacturer and model feed the form."),
    ], size=13)
    card(s, 8.1, TOP, 4.6, 4.9, fill=TEAL_SOFT, line=TEAL_SOFT)
    text(s, 8.4, TOP + 0.30, 4.0, 0.26, "CASE SNAPSHOT", size=10, bold=True, color=TEAL)
    facts = [
        ("SERIAL", "TEST-SN-0001"),
        ("COMPANY", "B.tech"),
        ("MODEL", "Latitude 5440"),
        ("HOLDER", "Alice"),
        ("STATUS", "Ready to deploy"),
    ]
    fy = TOP + 0.72
    for label, value in facts:
        text(s, 8.4, fy, 1.25, 0.22, label, size=8, bold=True, color=MUTED)
        text(s, 9.65, fy - 0.02, 2.75, 0.24, value, size=11, bold=True, color=INK)
        fy += 0.72
    notes(s, "Status is the first gate: the device must be Ready to deploy before checkout. The portal never guesses.")


def slide_agent(prs):
    s = prs.slides.add_slide(prs.slide_layouts[6])
    chrome(s, 8, "Handover · agent", "A short code and one command collect the truth from the device")
    steps = [
        ("1", "Start", "Engineer opens Sync and gets a 6-digit code plus a one-line command."),
        ("2", "Run", "The agent runs on the employee device, reads hardware and software."),
        ("3", "Submit", "The agent posts the report with the code; the session is short-lived."),
        ("4", "Record", "Portal validates, stores the report, and fills the form fields."),
    ]
    x = M
    for number, title, body in steps:
        card(s, x, TOP, 2.92, 2.15)
        rect(s, x + 0.22, TOP + 0.22, 0.42, 0.42, TEAL, radius=0.5)
        text(s, x + 0.22, TOP + 0.28, 0.42, 0.24, number, size=12, bold=True,
             color=RGBColor(0xFF, 0xFF, 0xFF), align=PP_ALIGN.CENTER)
        text(s, x + 0.74, TOP + 0.24, 1.95, 0.28, title, size=14, bold=True)
        text(s, x + 0.22, TOP + 0.86, 2.5, 1.1, body, size=10.5, color=INK_SOFT, spacing=1.02)
        x += 3.04
    card(s, M, TOP + 2.42, 6.0, 2.45)
    text(s, M + 0.3, TOP + 2.58, 5.4, 0.26, "WHAT IT COLLECTS", size=10, bold=True, color=TEAL)
    bullets(s, M + 0.3, TOP + 2.96, 5.4, 1.8, [
        ("Hardware: ", "CPU, cores, RAM, disks, manufacturer, model."),
        ("Software: ", "installed applications and versions."),
        ("Activation: ", "Windows and Office state; partial keys are redacted."),
        ("Identity: ", "computer name, serial and signed-in user."),
    ], size=11.5)
    card(s, 6.9, TOP + 2.42, 5.8, 2.45, fill=AMBER_SOFT, line=AMBER_SOFT)
    text(s, 7.2, TOP + 2.58, 5.2, 0.26, "SAFETY", size=10, bold=True, color=AMBER)
    bullets(s, 7.2, TOP + 2.96, 5.2, 1.8, [
        "No inbound connection to the device.",
        "Rate-limited submit; the code expires.",
        "The report is evidence; the engineer still decides.",
        "No driver install; the agent runs once and exits.",
    ], size=11.5, bullet_color=AMBER)
    notes(s, "This is an outbound-report design: the portal never reaches into the employee machine.")


def slide_software(prs):
    s = prs.slides.add_slide(prs.slide_layouts[6])
    chrome(s, 9, "Handover · software", "Rules first, evidence second, override last")
    card(s, M, TOP, 5.9, 4.9)
    text(s, M + 0.32, TOP + 0.26, 5.2, 0.3, "CHECKS", size=10, bold=True, color=TEAL)
    bullets(s, M + 0.32, TOP + 0.66, 5.2, 3.9, [
        ("Required software. ", "Each package must be present with an acceptable version."),
        ("Windows activation. ", "Activated or explain why not."),
        ("Office activation. ", "Detected edition and state."),
        ("Antivirus. ", "A recognised product must be present."),
        ("Result per rule. ", "Every rule stores pass, fail or overridden, with the reason."),
        ("Installed list. ", "Detected applications stay searchable on the case."),
        ("Version floor. ", "The rule knows the minimum acceptable version."),
        ("Fresh evidence. ", "A newer agent report replaces the old result."),
    ], size=13)
    card(s, 6.85, TOP, 5.86, 4.9)
    text(s, 7.18, TOP + 0.26, 5.2, 0.3, "OVERRIDE", size=10, bold=True, color=AMBER)
    bullets(s, 7.18, TOP + 0.66, 5.2, 3.9, [
        ("A failed check is never hidden. ", "It stays visible on the case."),
        ("Override with a reason. ", "The engineer accepts the gap explicitly."),
        ("Re-evaluate later. ", "A new report re-runs the rules."),
        ("Not done. ", "Choose a preset or free-text reason; nothing is blocked."),
        ("One source. ", "The agent report supplies the evidence; nothing is typed by hand."),
        ("On the record. ", "Each check and override becomes an event on the case."),
    ], size=13, bullet_color=AMBER)
    rect(s, M, 6.55, W - 2 * M, 0.34, TEAL_SOFT, radius=0.2)
    text(s, M, 6.63, W - 2 * M, 0.22,
         "The portal shows the difference between “checked and passed”, “checked and overridden” and “not checked”.",
         size=10, bold=True, color=TEAL, align=PP_ALIGN.CENTER)
    notes(s, "Software is advisory evidence, not a silent gate. The engineer can proceed but the gap is recorded.")


def slide_form(prs):
    s = prs.slides.add_slide(prs.slide_layouts[6])
    chrome(s, 10, "Handover · form", "The company Word form is filled from the case")
    card(s, M, TOP, 6.2, 4.9)
    text(s, M + 0.32, TOP + 0.26, 5.5, 0.3, "FIELDS WRITTEN", size=10, bold=True, color=TEAL)
    fields = [
        ("Engineer", "signed-in SSO name"),
        ("Serial", "device serial from Snipe-IT"),
        ("Model", "manufacturer + model"),
        ("Processor", "CPU and core count"),
        ("RAM", "GB"),
        ("Hard disk", "size and type"),
        ("Technician", "engineer name"),
        ("Employee code", "from the engineer email"),
        ("Date", "the day the form is generated"),
    ]
    fy = TOP + 0.66
    for label, value in fields:
        text(s, M + 0.32, fy, 1.55, 0.22, label, size=9, bold=True, color=MUTED)
        text(s, M + 1.95, fy - 0.02, 3.9, 0.24, value, size=11, color=INK)
        fy += 0.44
    card(s, 7.05, TOP, 5.66, 4.9, fill=TEAL_SOFT, line=TEAL_SOFT)
    text(s, 7.38, TOP + 0.28, 5.0, 0.3, "HOW IT WORKS", size=10, bold=True, color=TEAL)
    bullets(s, 7.38, TOP + 0.70, 5.0, 3.9, [
        ("Template by company. ", "forms/B.tech.docx and forms/Mylo.docx; Nexta is pending."),
        ("Live values. ", "The agent report supplies hardware; the case supplies serial and model."),
        ("Missing hardware. ", "The case shows a “No device report” chip instead of inventing values."),
        ("No company template. ", "The operation fails with one clear reason."),
        ("Built on demand. ", "Every click rebuilds the DOCX from the values on the case today."),
        ("PDF is the same file. ", "Open and Print never use a second, divergent copy."),
        ("Arabic layout kept. ", "RTL paragraphs and table cells stay intact in the template."),
    ], size=12.5)
    notes(s, "The form is generated on demand, so it always reflects the current case. The DOCX is kept for download.")


def slide_form_actions(prs):
    s = prs.slides.add_slide(prs.slide_layouts[6])
    chrome(s, 11, "Handover · form actions", "Print, open, or download — one filled form")
    actions = [
        ("PRINT", "Server-side Word", "Microsoft Word 2021 COM opens the filled .docx and prints to the fixed queue.", "\\10.42.60.22\\MDT", TEAL, TEAL_SOFT),
        ("OPEN", "PDF in a new tab", "Word docx2pdf first, LibreOffice fallback. Inline PDF, no download.", "format=pdf", INK_SOFT, RGBColor(0xEE, 0xF1, 0xF2)),
        ("DOWNLOAD", "Word attachment", "The same filled .docx as an attachment. Always available.", "format=docx", GREEN, GREEN_SOFT),
    ]
    x = M
    for label, title, body, endpoint, accent, tint in actions:
        card(s, x, TOP, 3.95, 2.85)
        rect(s, x, TOP, 3.95, 0.5, tint, shape_type=MSO_SHAPE.RECTANGLE)
        text(s, x + 0.24, TOP + 0.12, 3.4, 0.26, label, size=10, bold=True, color=accent)
        text(s, x + 0.24, TOP + 0.72, 3.45, 0.3, title, size=16, bold=True)
        text(s, x + 0.24, TOP + 1.16, 3.45, 1.1, body, size=11, color=INK_SOFT, spacing=1.02)
        text(s, x + 0.24, TOP + 2.38, 3.45, 0.24, endpoint, size=9, bold=True, color=MUTED, font=MONO)
        x += 4.07
    card(s, M, TOP + 3.10, W - 2 * M, 1.72, fill=AMBER_SOFT, line=AMBER_SOFT)
    text(s, M + 0.3, TOP + 3.24, W - 2 * M - 0.6, 0.26, "IF THE PRINTER IS OFFLINE", size=9, bold=True, color=AMBER)
    text(s, M + 0.3, TOP + 3.54, W - 2 * M - 0.6, 0.5,
         "The case stays usable: Download and Open still work. Print returns one plain line naming the queue, and the "
         "Print form operation is recorded as failed with the printer detail.",
         size=11, color=INK_SOFT, spacing=1.04)
    text(s, M + 0.3, TOP + 4.06, W - 2 * M - 0.6, 0.5,
         "No browser driver is needed: Word opens the filled file on the server and sends it to the fixed queue.",
         size=11, color=INK_SOFT, spacing=1.04)
    notes(s, "Printing is server-side by design: the browser does not need a printer driver. The queue is a one-time admin install.")


def slide_recipient(prs):
    s = prs.slides.add_slide(prs.slide_layouts[6])
    chrome(s, 12, "Handover · recipient", "Find the right person, or deliberately leave it open")
    card(s, M, TOP, 6.0, 4.9)
    text(s, M + 0.32, TOP + 0.26, 5.4, 0.3, "SEARCH & RULES", size=10, bold=True, color=TEAL)
    bullets(s, M + 0.32, TOP + 0.66, 5.35, 3.9, [
        ("Search. ", "Name, username or employee code, with exact code first."),
        ("Company rule. ", "Recipient company must equal device company when both are known."),
        ("Confirm. ", "The chosen Snipe-IT user is stored on the case and re-read on next load."),
        ("Replace holder. ", "If the device is already with someone else, the UI asks explicitly."),
        ("Throttled. ", "The search endpoint is rate-limited and debounced as you type."),
        ("Pending match. ", "Name + email are kept until a matching Snipe-IT user appears."),
        ("One case only. ", "A serial with an active case cannot start a second one."),
    ], size=12.5)
    card(s, 6.95, TOP, 5.76, 4.9)
    text(s, 7.28, TOP + 0.26, 5.1, 0.3, "THREE RECIPIENT OPTIONS", size=10, bold=True, color=TEAL)
    options = [
        ("Snipe-IT user", "Linked to a real user id and company."),
        ("None for now", "The case becomes Ready lab; assign later."),
        ("Not in Snipe-IT yet", "Free name + email; a pending user is created and checked later."),
    ]
    oy = TOP + 0.72
    for title, body in options:
        rect(s, 7.28, oy, 5.05, 1.24, TEAL_SOFT, radius=0.08)
        text(s, 7.48, oy + 0.16, 4.6, 0.26, title, size=12.5, bold=True, color=INK)
        text(s, 7.48, oy + 0.48, 4.65, 0.62, body, size=10, color=INK_SOFT, spacing=1.0)
        oy += 1.36
    notes(s, "The company rule prevents handing a B.tech laptop to a Mylo user. The pending-user path keeps the workflow moving.")


def slide_checkout(prs):
    s = prs.slides.add_slide(prs.slide_layouts[6])
    chrome(s, 13, "Handover · checkout", "Check in what they hold, then check out the device")
    card(s, M, TOP, 6.2, 4.9)
    text(s, M + 0.32, TOP + 0.26, 5.5, 0.3, "RECIPIENT ITEMS", size=10, bold=True, color=TEAL)
    bullets(s, M + 0.32, TOP + 0.66, 5.5, 3.9, [
        ("List live assets. ", "Everything currently assigned to the recipient in Snipe-IT."),
        ("Take back. ", "Check in any item that should return before the new device goes out."),
        ("Confirm the list. ", "The reviewed set is recorded on the operation."),
        ("No silent writes. ", "Each check-in is a verified Snipe-IT call with a result."),
        ("Current holder. ", "The list is read live, not from the case cache."),
        ("Empty is fine. ", "A recipient with no assets simply confirms an empty list."),
        ("Stops on failure. ", "A rejected check-in surfaces the exact reason."),
    ], size=13)
    card(s, 7.05, TOP, 5.66, 4.9)
    text(s, 7.38, TOP + 0.26, 5.0, 0.3, "CHECKOUT", size=10, bold=True, color=GREEN)
    bullets(s, 7.38, TOP + 0.66, 5.0, 3.9, [
        ("Preview first. ", "Re-read the device, holder and status."),
        ("Verified write. ", "Checkout runs in Snipe-IT, then the asset is read back."),
        ("Repeatable. ", "The owner wants Check out again available."),
        ("Conflict. ", "Held by someone else returns a clear 409 and a replace action."),
        ("Status guard. ", "Only a device that is ready can be checked out."),
        ("Audit. ", "The Snipe-IT answer is stored on the case event."),
        ("Refresh. ", "The operator can re-read the device before confirming."),
    ], size=13, bullet_color=GREEN)
    notes(s, "Checkout is the write that matters: the portal verifies it, not just fires a request.")


def slide_evidence(prs):
    s = prs.slides.add_slide(prs.slide_layouts[6])
    chrome(s, 14, "Handover · paper", "The signed scan is stored and attached to the asset")
    card(s, M, TOP, 6.1, 4.9)
    text(s, M + 0.32, TOP + 0.26, 5.4, 0.3, "UPLOAD", size=10, bold=True, color=TEAL)
    bullets(s, M + 0.32, TOP + 0.66, 5.35, 3.9, [
        ("Accepted. ", "PDF, PNG, JPEG, with a configurable size cap."),
        ("Safe name. ", "The stored file is renamed; the original name is metadata."),
        ("Local evidence. ", "Bytes are kept under DOCUMENTS_DIR with a hash."),
        ("One latest. ", "The case points at the current signed document."),
        ("Rejected early. ", "Wrong type or oversized files never reach storage."),
        ("Two copies. ", "The portal keeps evidence even if Snipe-IT is wiped."),
        ("Metadata. ", "Type, size and hash are stored with the file."),
    ], size=13)
    card(s, 6.95, TOP, 5.76, 4.9)
    text(s, 7.28, TOP + 0.26, 5.1, 0.3, "PUSH TO SNIPE-IT", size=10, bold=True, color=AMBER)
    bullets(s, 7.28, TOP + 0.66, 5.1, 3.9, [
        ("Attach. ", "Upload the file to the asset in Snipe-IT."),
        ("Verify. ", "Read the asset file list; pass only when the file is there."),
        ("Retry. ", "A failed push keeps the case open and can be retried."),
        ("Trail. ", "Every upload and push is an append-only event."),
        ("No duplicates. ", "The latest upload is the one attached to the asset."),
        ("Error line. ", "The case shows the exact Snipe-IT message."),
        ("File id. ", "Snipe-IT's file id is stored on the case."),
        ("Order. ", "Upload must succeed before Push can pass."),
    ], size=13, bullet_color=AMBER)
    notes(s, "Two records: the portal keeps the evidence, Snipe-IT keeps the attachment. Both are verifiable.")


def slide_outcomes(prs):
    s = prs.slides.add_slide(prs.slide_layouts[6])
    chrome(s, 15, "Handover · outcomes", "Three clear outcomes, one dashboard")
    outcomes = [
        ("COMPLETE", "All operations passed. The device is handed over and the paper is attached.", GREEN, GREEN_SOFT),
        ("READY LAB", "Device prepared, waiting for a recipient. Assign later without redoing the work.", TEAL, TEAL_SOFT),
        ("NOT COMPLETE", "Something is missing. Continue later; each operation keeps its own state.", AMBER, AMBER_SOFT),
    ]
    x = M
    for label, body, accent, tint in outcomes:
        card(s, x, TOP, 3.95, 1.62)
        pill(s, label, x + 0.24, TOP + 0.20, 1.55, 0.3, fill=tint, color=accent, size=9)
        text(s, x + 0.24, TOP + 0.68, 3.45, 0.82, body, size=11.5, color=INK_SOFT, spacing=1.04)
        x += 4.07
    card(s, M, TOP + 1.92, W - 2 * M, 2.92)
    text(s, M + 0.32, TOP + 2.06, 5.0, 0.3, "DASHBOARD", size=10, bold=True, color=TEAL)
    bullets(s, M + 0.32, TOP + 2.50, 5.6, 2.1, [
        ("Outcome tiles. ", "Complete, Ready lab, Not complete."),
        ("Attention. ", "Stalled cases and missing parts."),
        ("Activity. ", "Per-day flow and recent cases."),
        ("Click-through. ", "Every tile opens the matching case list."),
        ("Aging. ", "Cases stalled past the cutoff are called out."),
    ], size=12)
    bullets(s, 6.6, TOP + 2.50, 5.9, 2.1, [
        ("Company grouping. ", "Ready labs grouped by owning company."),
        ("Filters + paging. ", "Outcome, company, engineer, date."),
        ("Case board. ", "One row per serial with its nine operation states."),
        ("Read only. ", "The dashboard never changes a case."),
        ("Recent. ", "Last cases with owner and current status."),
    ], size=12)
    notes(s, "The dashboard is read-only. It never changes a case; it only points the engineer at the next action.")


def slide_maintenance_flow(prs):
    s = prs.slides.add_slide(prs.slide_layouts[6])
    chrome(s, 16, "Maintenance · flow", "Seven operations in three lanes")
    lane(s, 0.62, TOP, 3.75, 3.55, "Intake", [
        ("01", "Received", "Device is in IT hands;\nstatus Maintenance"),
        ("02", "Reason", "Preset or free-text\ndiagnosis reason"),
    ], accent=AMBER, tint=AMBER_SOFT)
    lane(s, 4.60, TOP, 3.75, 3.55, "Status", [
        ("03", "Status Maintenance", "Snipe-IT status is\nthe maintenance label"),
        ("04", "Taken back", "Device removed\nfrom the user"),
        ("05", "Status Ready", "Receive restores\nReady to deploy"),
    ], accent=AMBER, tint=AMBER_SOFT)
    lane(s, 8.58, TOP, 3.75, 3.55, "Transit", [
        ("06", "Sent", "Batch dispatched to\na vendor on a date"),
        ("07", "Returned", "Batch received back\nfrom the vendor"),
    ], accent=AMBER, tint=AMBER_SOFT)
    card(s, M, TOP + 3.80, W - 2 * M, 1.05)
    text(s, M + 0.3, TOP + 3.94, 5.2, 0.24, "WHERE THE STATE LIVES", size=9, bold=True, color=AMBER)
    text(s, M + 0.3, TOP + 4.22, 7.5, 0.5,
         "Snipe-IT receives three writes: Maintenance status, check-in from the user, Ready to deploy on return.",
         size=10.5, color=INK_SOFT)
    text(s, 8.2, TOP + 4.22, 4.4, 0.5,
         "Vendor, batch and dates stay in the portal; days at vendor come from those dates.",
         size=10.5, color=INK_SOFT)
    notes(s, "Maintenance records its own operations and never mixes with handover counts.")


def slide_maintenance_functions(prs):
    s = prs.slides.add_slide(prs.slide_layouts[6])
    chrome(s, 17, "Maintenance · functions", "Add, send, receive, and see where every device is")
    items = [
        ("ADD DEVICE", "Type a serial; pull model, company, category, status and holder from Snipe-IT."),
        ("RESTORE STATUS", "Set Maintenance, take the device back from the user, and later restore Ready to deploy."),
        ("REASONS", "Preset chips plus “Other” with a required free-text reason."),
        ("VENDORS", "Create, rename and remove maintenance companies inside the portal."),
        ("SEND BATCH", "Select devices, choose the vendor and date, send as one batch."),
        ("RECEIVE BATCH", "Select devices and date; returned devices become Ready to deploy."),
        ("DASHBOARD", "Needs maintenance and in maintenance, grouped by model, company and vendor."),
        ("DAYS AT VENDOR", "Age from dispatch and receive dates, surfaced per device and in groups."),
    ]
    for index, (title, body) in enumerate(items):
        col = index % 2
        row = index // 2
        x = M + col * 6.1
        y = TOP + row * 1.24
        card(s, x, y, 5.92, 1.08)
        rect(s, x, y, 0.06, 1.08, AMBER, shape_type=MSO_SHAPE.RECTANGLE)
        text(s, x + 0.22, y + 0.14, 5.4, 0.24, title, size=9, bold=True, color=AMBER)
        text(s, x + 0.22, y + 0.40, 5.45, 0.6, body, size=10.5, color=INK_SOFT, spacing=1.0)
    notes(s, "Maintenance is batch-first because devices usually travel together, while the case stays per device.")


def slide_history(prs):
    s = prs.slides.add_slide(prs.slide_layouts[6])
    chrome(s, 18, "History & devices", "A device page that tells the story, a case page that shows the detail")
    card(s, M, TOP, 6.0, 4.9)
    text(s, M + 0.32, TOP + 0.26, 5.4, 0.3, "DEVICE PAGE", size=10, bold=True, color=TEAL)
    bullets(s, M + 0.32, TOP + 0.66, 5.35, 3.9, [
        ("Summary strip. ", "Now, handovers, maintenance, last activity."),
        ("Milestone cards. ", "Handover complete, Ready lab, received, sent, returned."),
        ("Grouped by date. ", "One card per milestone, newest first."),
        ("No noise. ", "Prints, uploads and retries stay in the case history."),
        ("Any serial. ", "Open a device straight from the list or by search."),
        ("Search. ", "By serial, model, holder or company."),
        ("Now. ", "Holder, company and open case at a glance."),
        ("Timeline. ", "Handovers and maintenance in one sequence."),
    ], size=12.5)
    card(s, 6.85, TOP, 5.86, 4.9)
    text(s, 7.18, TOP + 0.26, 5.2, 0.3, "DEVICES & AUDIT", size=10, bold=True, color=TEAL)
    bullets(s, 7.18, TOP + 0.66, 5.2, 3.9, [
        ("Device list. ", "Search, company filter, current place, last activity."),
        ("Case history. ", "Append-only event trail: who, when, what, result."),
        ("Business events. ", "Every operation, failure, retry and write."),
        ("Correlation. ", "Request IDs tie an error to one server log line."),
        ("Paged. ", "Long trails load newest first, a page at a time."),
        ("Linked. ", "Each milestone opens the case that produced it."),
        ("Filters. ", "Company and text filter on the device list."),
        ("Evidence. ", "History points at the files kept for each case."),
    ], size=12.5)
    notes(s, "Two levels: a short milestone story for the device, and the full audit trail inside each case.")


def slide_security(prs):
    s = prs.slides.add_slide(prs.slide_layouts[6])
    chrome(s, 19, "Security & operations", "Safe by default, observable when something fails")
    groups = [
        ("ACCESS", TEAL, TEAL_SOFT, [
            "Entra ID SSO; role from the token.",
            "Fail-closed startup on a placeholder secret.",
            "CSRF token + Origin check on writes.",
            "Strict CSP; self-hosted scripts only.",
            "Engineer role required for writes.",
        ]),
        ("DATA", GREEN, GREEN_SOFT, [
            "PostgreSQL in production; SQLite for dev.",
            "Evidence files under one configured folder.",
            "Activation keys redacted before storage.",
            "Snipe-IT is never replaced as the record.",
            "Uploads checked for type and size.",
        ]),
        ("OPERATIONS", AMBER, AMBER_SOFT, [
            "Request IDs in every error response.",
            "Rate limits on agent submit and search.",
            "Health endpoint for DB and PDF/print.",
            "/api/health shows converter availability.",
            "Structured logs with the same request ID.",
        ]),
    ]
    x = M
    for title, accent, tint, items in groups:
        card(s, x, TOP, 3.95, 2.85)
        rect(s, x, TOP, 3.95, 0.5, tint, shape_type=MSO_SHAPE.RECTANGLE)
        text(s, x + 0.24, TOP + 0.13, 3.4, 0.26, title, size=10, bold=True, color=accent)
        bullets(s, x + 0.24, TOP + 0.72, 3.45, 2.0, items, size=10.5, bullet_color=accent)
        x += 4.07
    card(s, M, TOP + 3.12, W - 2 * M, 1.72)
    text(s, M + 0.3, TOP + 3.26, 6.0, 0.24, "DEPLOY ON WINDOWS", size=9, bold=True, color=TEAL)
    steps = [
        (M + 0.3, "1 · Install", "Word 2021 and LibreOffice on the server."),
        (M + 4.35, "2 · Configure", "Add the MDT queue; set PRINT_PRINTER."),
        (M + 8.30, "3 · Verify", "Run migrations, then open /api/health."),
    ]
    for sx, step, detail in steps:
        text(s, sx, TOP + 3.58, 3.7, 0.24, step, size=11.5, bold=True, color=INK)
        text(s, sx, TOP + 3.86, 3.7, 0.5, detail, size=10, color=MUTED, spacing=1.0)
    text(s, M + 0.3, TOP + 4.46, W - 2 * M - 0.6, 0.24,
         "The test suite covers the workflow, security, architecture and UI budgets.",
         size=9.5, color=MUTED, italic=True)
    notes(s, "Security is part of the feature work: strict CSP, CSRF and redaction are enforced by tests.")


def slide_summary(prs):
    s = prs.slides.add_slide(prs.slide_layouts[6])
    chrome(s, 20, "Summary", "The function map at a glance")
    chips = [
        ("Device status", "live Snipe-IT lookup"),
        ("Agent sync", "short code + one command"),
        ("Software check", "rules + recorded override"),
        ("Form fill", "serial, model, hardware, date"),
        ("Print", "server Word COM queue"),
        ("Open / Download", "PDF tab + DOCX"),
        ("Recipient", "search + company rule"),
        ("Checkout", "verified Snipe-IT write"),
        ("Signed paper", "store + attach"),
        ("Maintenance", "add, send, receive"),
        ("History", "milestones + audit trail"),
        ("Security", "SSO, CSRF, CSP, redaction"),
    ]
    for index, (title, body) in enumerate(chips):
        col = index % 4
        row = index // 4
        x = M + col * 3.06
        y = TOP + row * 1.36
        card(s, x, y, 2.9, 1.08)
        text(s, x + 0.18, y + 0.14, 2.55, 0.24, title, size=11.5, bold=True)
        text(s, x + 0.18, y + 0.44, 2.55, 0.52, body, size=10, color=MUTED, spacing=1.0)
    rect(s, M, TOP + 4.22, W - 2 * M, 0.5, INK, radius=0.2)
    text(s, M, TOP + 4.34, W - 2 * M, 0.26,
         "One case. Every operation recorded. Every Snipe-IT write verified.",
         size=12, bold=True, color=RGBColor(0xF7, 0xF8, 0xF8), align=PP_ALIGN.CENTER)
    notes(s, "Close on the core promise: one case, recorded work, verified writes. The deck maps every function to that promise.")


def build() -> Path:
    prs = Presentation()
    prs.slide_width = Inches(W)
    prs.slide_height = Inches(H)
    for builder in (
        slide_title,
        slide_problem,
        slide_workspaces,
        slide_architecture,
        slide_handover_flow,
        slide_handover_map,
        slide_device_status,
        slide_agent,
        slide_software,
        slide_form,
        slide_form_actions,
        slide_recipient,
        slide_checkout,
        slide_evidence,
        slide_outcomes,
        slide_maintenance_flow,
        slide_maintenance_functions,
        slide_history,
        slide_security,
        slide_summary,
    ):
        builder(prs)
    strip_theme_styles(prs)
    OUT.parent.mkdir(parents=True, exist_ok=True)
    prs.save(OUT)
    return OUT


if __name__ == "__main__":
    path = build()
    print(f"Wrote {path} ({path.stat().st_size:,} bytes, {TOTAL} slides)")
