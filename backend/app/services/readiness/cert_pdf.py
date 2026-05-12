"""Certificate PDF generator using ReportLab.

Single-page A4 certificate with a layout modelled after the modern
compliance/assurance attestations (AWS Certified, SOC 2 attestation,
ISO conformance certificates):

  - Inset border frame
  - Brand mark + "Issued / ID" strip
  - Hero serif title block stating the conformance
  - Large tier seal + overall score
  - 5-pillar bar breakdown
  - Standards alignment row
  - Certifier signature block + QR verification anchor
  - Compact footer

Output: bytes (PDF binary). Caller decides delivery (HTTP response, S3, email).
"""
from __future__ import annotations

import io
from datetime import datetime, timezone

from reportlab.graphics import renderPDF
from reportlab.graphics.barcode.qr import QrCodeWidget
from reportlab.graphics.shapes import Drawing
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.units import mm
from reportlab.pdfgen import canvas as canvas_mod

from app.models.dataset import Dataset
from app.models.readiness_v2 import ReadinessAssessmentV2
from app.models.user import User


# -----------------------------------------------------------------------------
# Palette
# -----------------------------------------------------------------------------

BRAND = colors.HexColor("#4338ca")        # indigo-700
BRAND_DEEP = colors.HexColor("#312e81")   # indigo-900
GOLD = colors.HexColor("#b45309")         # amber-700 — "official" accent
INK = colors.HexColor("#0f172a")          # slate-900
INK_MID = colors.HexColor("#475569")      # slate-600
INK_SOFT = colors.HexColor("#94a3b8")     # slate-400
RULE = colors.HexColor("#e2e8f0")         # slate-200
PAPER = colors.HexColor("#f8fafc")        # slate-50

TIER_COLORS = {
    0: colors.HexColor("#dc2626"),  # red-600
    1: colors.HexColor("#ea580c"),  # orange-600
    2: colors.HexColor("#ca8a04"),  # yellow-600
    3: colors.HexColor("#65a30d"),  # lime-600
    4: colors.HexColor("#16a34a"),  # green-600
    5: colors.HexColor("#059669"),  # emerald-600
}
TIER_TINTS = {
    0: colors.HexColor("#fee2e2"),
    1: colors.HexColor("#ffedd5"),
    2: colors.HexColor("#fef3c7"),
    3: colors.HexColor("#ecfccb"),
    4: colors.HexColor("#dcfce7"),
    5: colors.HexColor("#d1fae5"),
}

PILLAR_LABELS = {
    "A": "Intrinsic Quality",
    "B": "Documentation & Findability",
    "C": "Governance & Trust",
    "D": "AI Risk Readiness",
    "E": "ML Operational Fitness",
}

# Standards we claim alignment with — ordered for visual rhythm.
STANDARDS = (
    "ISO/IEC 5259-2",
    "ISO/IEC 5259-3",
    "PDPD 2023",
    "GDPR Art.35",
    "NIST AI RMF",
    "FAIR",
)


# -----------------------------------------------------------------------------
# Helpers
# -----------------------------------------------------------------------------


def _draw_border(c: canvas_mod.Canvas, page_w: float, page_h: float) -> None:
    """Thin double-line border framing the page — classic certificate look."""
    inset = 9 * mm
    inset2 = inset + 1.6 * mm
    c.setStrokeColor(BRAND)
    c.setLineWidth(0.9)
    c.rect(inset, inset, page_w - 2 * inset, page_h - 2 * inset, stroke=1, fill=0)
    c.setStrokeColor(BRAND_DEEP)
    c.setLineWidth(0.3)
    c.rect(inset2, inset2, page_w - 2 * inset2, page_h - 2 * inset2, stroke=1, fill=0)


def _draw_corner_flourish(c: canvas_mod.Canvas, page_w: float, page_h: float) -> None:
    """Minimal corner accents — keeps the formal feel without baroque ornamentation."""
    inset = 9 * mm
    arm = 14 * mm
    c.setStrokeColor(GOLD)
    c.setLineWidth(1.6)
    # Four corners
    for cx, cy, dx, dy in [
        (inset, inset, 1, 1),
        (page_w - inset, inset, -1, 1),
        (inset, page_h - inset, 1, -1),
        (page_w - inset, page_h - inset, -1, -1),
    ]:
        c.line(cx, cy, cx + dx * arm, cy)
        c.line(cx, cy, cx, cy + dy * arm)


def _draw_header(
    c: canvas_mod.Canvas,
    page_w: float,
    page_h: float,
    cert_id: int,
    issued_at: datetime,
) -> None:
    """Top strip with logo on the left, certificate number + issue date on the right."""
    y = page_h - 22 * mm

    # Logo box
    box_x = 20 * mm
    box_size = 13 * mm
    c.setFillColor(BRAND)
    c.roundRect(box_x, y - box_size + 2 * mm, box_size, box_size, 2, fill=1, stroke=0)
    c.setFillColor(colors.white)
    c.setFont("Helvetica-Bold", 11)
    c.drawCentredString(box_x + box_size / 2, y - box_size / 2 - 0.5 * mm, "20K")

    # Brand wordmark
    c.setFillColor(INK)
    c.setFont("Helvetica-Bold", 12)
    c.drawString(box_x + box_size + 4 * mm, y - 1 * mm, "AI20K · Data Catalog")
    c.setFillColor(INK_SOFT)
    c.setFont("Helvetica", 8)
    c.drawString(
        box_x + box_size + 4 * mm,
        y - 5.5 * mm,
        "Conformance attestation issued by the Catalog Governance Engine",
    )

    # Right: cert id + issued date
    right_x = page_w - 20 * mm
    c.setFillColor(INK_MID)
    c.setFont("Helvetica-Bold", 8)
    c.drawRightString(right_x, y - 1 * mm, f"CERTIFICATE No.")
    c.setFillColor(INK)
    c.setFont("Helvetica-Bold", 11)
    c.drawRightString(right_x, y - 5.5 * mm, f"AI20K-{cert_id:06d}")
    c.setFillColor(INK_SOFT)
    c.setFont("Helvetica", 8)
    c.drawRightString(
        right_x,
        y - 9.5 * mm,
        f"Issued  {issued_at.strftime('%d %B %Y').lstrip('0')}",
    )


def _draw_hero(
    c: canvas_mod.Canvas,
    page_w: float,
    y_top: float,
    dataset: Dataset,
) -> float:
    """Title block. Returns the y-coordinate where the hero ends."""
    cx = page_w / 2
    y = y_top

    # Eyebrow
    c.setFillColor(GOLD)
    c.setFont("Helvetica-Bold", 9)
    c.drawCentredString(cx, y, "ISO/IEC 5259  ·  AI-READINESS CONFORMANCE")
    y -= 3 * mm
    c.setStrokeColor(GOLD)
    c.setLineWidth(0.6)
    c.line(cx - 28 * mm, y, cx + 28 * mm, y)
    y -= 9 * mm

    # Main title in serif
    c.setFillColor(INK)
    c.setFont("Times-Bold", 30)
    c.drawCentredString(cx, y, "Certificate of Data Conformance")
    y -= 9 * mm

    # Lead-in
    c.setFillColor(INK_MID)
    c.setFont("Times-Italic", 11)
    c.drawCentredString(
        cx, y, "This is to attest that the dataset hereunder identified"
    )
    y -= 11 * mm

    # Dataset display name
    c.setFillColor(BRAND_DEEP)
    name = dataset.name or "(unnamed dataset)"
    # Scale down if very long
    font = "Times-Bold"
    size = 26
    while c.stringWidth(name, font, size) > page_w - 80 * mm and size > 14:
        size -= 1
    c.setFont(font, size)
    c.drawCentredString(cx, y, name)
    y -= 7 * mm

    # Source + sensitivity
    sens = (dataset.sensitivity_level or "unclassified").lower()
    source = dataset.source_system or "—"
    c.setFillColor(INK_MID)
    c.setFont("Helvetica", 10)
    c.drawCentredString(
        cx,
        y,
        f"Source system: {source}    ·    Sensitivity: {sens}",
    )
    y -= 8 * mm

    # Closing lead-in
    c.setFillColor(INK_MID)
    c.setFont("Times-Italic", 11)
    c.drawCentredString(
        cx,
        y,
        "has been independently assessed and is hereby recognised as",
    )
    y -= 4 * mm
    return y


def _draw_tier_seal(
    c: canvas_mod.Canvas,
    page_w: float,
    y_top: float,
    tier: int,
    score: float,
) -> float:
    """Big circular tier seal. Returns y after seal."""
    cx = page_w / 2
    color = TIER_COLORS.get(tier, INK_SOFT)
    tint = TIER_TINTS.get(tier, RULE)
    radius = 22 * mm
    cy = y_top - radius - 1 * mm

    # Outer ring
    c.setStrokeColor(color)
    c.setLineWidth(1.8)
    c.setFillColor(tint)
    c.circle(cx, cy, radius, stroke=1, fill=1)
    # Inner ring
    c.setLineWidth(0.4)
    c.circle(cx, cy, radius - 2.4 * mm, stroke=1, fill=0)

    # TIER label (top of seal)
    c.setFillColor(color)
    c.setFont("Helvetica-Bold", 9)
    c.drawCentredString(cx, cy + 9 * mm, "TIER")
    # Number — vertically centered in the inner ring.
    # 36pt Times-Bold has cap-height ~25pt ≈ 8.8mm; offset baseline so the
    # digit sits at the optical centre (slightly below geometric centre).
    c.setFont("Times-Bold", 36)
    c.drawCentredString(cx, cy - 4.4 * mm, str(tier))

    # Score below seal — separated by enough vertical room so label + value
    # never collide.
    y = cy - radius - 8 * mm
    c.setFillColor(INK_MID)
    c.setFont("Helvetica-Bold", 8)
    c.drawCentredString(cx, y, "OVERALL SCORE")
    y -= 8 * mm
    c.setFillColor(INK)
    c.setFont("Helvetica-Bold", 18)
    c.drawCentredString(cx, y, f"{score:.1f}")
    c.setFillColor(INK_SOFT)
    c.setFont("Helvetica", 11)
    c.drawString(
        cx + c.stringWidth(f"{score:.1f}", "Helvetica-Bold", 18) / 2 + 2 * mm,
        y,
        "/ 100",
    )
    return y - 7 * mm


def _draw_pillar_bars(
    c: canvas_mod.Canvas,
    page_w: float,
    y_top: float,
    pillar_scores: dict,
) -> float:
    """5 horizontal bars (one per pillar). Returns y after the block."""
    left = 28 * mm
    right = page_w - 28 * mm
    width = right - left
    row_h = 11 * mm  # baseline → next baseline; ample room for bar + spacing

    c.setFillColor(INK_MID)
    c.setFont("Helvetica-Bold", 8)
    c.drawString(left, y_top, "PILLAR BREAKDOWN")
    c.setStrokeColor(RULE)
    c.setLineWidth(0.4)
    c.line(left, y_top - 1.5 * mm, right, y_top - 1.5 * mm)

    y = y_top - 7 * mm
    for code in "ABCDE":
        ps = (pillar_scores or {}).get(code, {})
        tier = int(ps.get("tier", 0) or 0)
        score = float(ps.get("score", 0) or 0)
        label = PILLAR_LABELS.get(code, code)
        color = TIER_COLORS.get(tier, INK_SOFT)

        # Code letter
        c.setFillColor(INK)
        c.setFont("Helvetica-Bold", 10)
        c.drawString(left, y, code)
        # Pillar name
        c.setFillColor(INK_MID)
        c.setFont("Helvetica", 9)
        c.drawString(left + 6 * mm, y, label)

        # Right side: "Tx  ·  XX.X" — score sits next to tier so it never
        # collides with the bar drawn below.
        score_text = f"{score:.1f}"
        c.setFillColor(INK)
        c.setFont("Helvetica", 9)
        score_w = c.stringWidth(score_text, "Helvetica", 9)
        c.drawRightString(right, y, score_text)
        c.setFillColor(INK_SOFT)
        c.setFont("Helvetica", 9)
        c.drawRightString(right - score_w - 2 * mm, y, "·")
        c.setFillColor(color)
        c.setFont("Helvetica-Bold", 10)
        c.drawRightString(
            right - score_w - 5 * mm,
            y,
            f"T{tier}",
        )

        # Bar (well below the text row — no overlap possible)
        bar_top = y - 4.5 * mm
        bar_h = 1.6 * mm
        c.setFillColor(RULE)
        c.roundRect(left, bar_top, width, bar_h, bar_h / 2, fill=1, stroke=0)
        filled = max(0.0, min(1.0, score / 100.0)) * width
        if filled > 0:
            c.setFillColor(color)
            c.roundRect(left, bar_top, filled, bar_h, bar_h / 2, fill=1, stroke=0)

        y -= row_h

    return y + 4 * mm


def _draw_standards(
    c: canvas_mod.Canvas, page_w: float, y_top: float
) -> float:
    """Compliance alignment row — chip-style labels."""
    left = 28 * mm
    c.setFillColor(INK_MID)
    c.setFont("Helvetica-Bold", 8)
    c.drawString(left, y_top, "ALIGNED WITH")
    c.setStrokeColor(RULE)
    c.setLineWidth(0.4)
    c.line(left, y_top - 1.5 * mm, page_w - 28 * mm, y_top - 1.5 * mm)

    y = y_top - 7 * mm
    x = left
    pad_x = 3 * mm
    pad_y = 1.5 * mm
    c.setFont("Helvetica", 9)
    for s in STANDARDS:
        w = c.stringWidth(s, "Helvetica", 9) + 2 * pad_x
        h = 4.5 * mm + 2 * pad_y
        if x + w > page_w - 28 * mm:
            x = left
            y -= h + 1.5 * mm
        c.setFillColor(PAPER)
        c.setStrokeColor(RULE)
        c.setLineWidth(0.4)
        c.roundRect(x, y - h + pad_y, w, h, 1.5 * mm, fill=1, stroke=1)
        c.setFillColor(INK_MID)
        c.drawString(x + pad_x, y - h + pad_y + 2 * mm, s)
        x += w + 2 * mm

    return y - 12 * mm


def _draw_signature_and_qr(
    c: canvas_mod.Canvas,
    page_w: float,
    y_top: float,
    certifier: User,
    assessment: ReadinessAssessmentV2,
    profile_name: str,
) -> None:
    """Bottom block: signature on the left, QR + meta on the right."""
    left = 28 * mm
    right = page_w - 28 * mm
    mid = (left + right) / 2
    qr_size = 26 * mm
    qr_x = right - qr_size
    qr_y = y_top - qr_size - 4 * mm

    # Signature line
    sig_line_y = y_top - 2 * mm
    sig_right = mid - 8 * mm
    c.setStrokeColor(INK)
    c.setLineWidth(0.6)
    c.line(left, sig_line_y, sig_right, sig_line_y)

    c.setFillColor(INK)
    c.setFont("Helvetica-Bold", 11)
    name = certifier.full_name or certifier.email or "Authorised certifier"
    c.drawString(left, sig_line_y - 5 * mm, name)

    c.setFillColor(INK_MID)
    c.setFont("Helvetica", 8.5)
    c.drawString(left, sig_line_y - 9.5 * mm, "Data Quality Officer · AI20K Catalog")

    cert_at = assessment.certified_at or datetime.now(timezone.utc)
    c.drawString(
        left,
        sig_line_y - 14 * mm,
        f"Signed on {cert_at.strftime('%d %B %Y').lstrip('0')}",
    )

    # Profile + expiry meta on left bottom of this block
    c.setFillColor(INK_SOFT)
    c.setFont("Helvetica", 8)
    c.drawString(left, sig_line_y - 19 * mm, f"Assessment profile: {profile_name}")
    if assessment.expires_at:
        c.drawString(
            left,
            sig_line_y - 23 * mm,
            f"Valid through {assessment.expires_at.strftime('%d %B %Y').lstrip('0')}",
        )

    # Veto warning (if any) — rendered subtly in the signature region
    if assessment.veto_failed:
        c.setFillColor(TIER_COLORS[0])
        c.setFont("Helvetica-Bold", 8)
        c.drawString(
            left,
            sig_line_y - 28 * mm,
            "Hard-veto active: " + ", ".join(assessment.veto_failed),
        )

    # QR code
    verify_url = f"https://catalog.local/readiness/cert/{assessment.id}"
    qr = QrCodeWidget(verify_url, barLevel="M")
    bounds = qr.getBounds()
    qr_w = bounds[2] - bounds[0]
    qr_h = bounds[3] - bounds[1]
    d = Drawing(
        qr_size,
        qr_size,
        transform=[qr_size / qr_w, 0, 0, qr_size / qr_h, 0, 0],
    )
    d.add(qr)
    renderPDF.draw(d, c, qr_x, qr_y)

    # QR caption
    c.setFillColor(INK_MID)
    c.setFont("Helvetica-Bold", 8)
    c.drawRightString(right, qr_y - 3 * mm, "VERIFY AUTHENTICITY")
    c.setFillColor(INK_SOFT)
    c.setFont("Helvetica", 7.5)
    c.drawRightString(
        right, qr_y - 6.5 * mm, f"catalog.local/readiness/cert/{assessment.id}"
    )


def _draw_footer(
    c: canvas_mod.Canvas, page_w: float, page_h: float, cert_id: int
) -> None:
    inset = 9 * mm
    c.setFillColor(INK_SOFT)
    c.setFont("Helvetica", 7.5)
    c.drawCentredString(
        page_w / 2,
        inset + 3 * mm,
        f"AI20K-153 · Generated by Catalog Governance Engine · Document ID AI20K-{cert_id:06d}",
    )


# -----------------------------------------------------------------------------
# Public entry point
# -----------------------------------------------------------------------------


def generate_certificate(
    *,
    dataset: Dataset,
    assessment: ReadinessAssessmentV2,
    certifier: User,
    profile_name: str,
) -> bytes:
    """Render a PDF certificate as bytes."""
    buffer = io.BytesIO()
    c = canvas_mod.Canvas(
        buffer,
        pagesize=A4,
        pageCompression=1,
    )
    c.setTitle(f"AI-Readiness Certificate — {dataset.name}")
    c.setAuthor("AI20K Catalog Governance Engine")
    c.setSubject("ISO/IEC 5259 AI-Readiness Conformance Attestation")
    c.setCreator("AI20K-153")

    page_w, page_h = A4

    _draw_border(c, page_w, page_h)
    _draw_corner_flourish(c, page_w, page_h)
    _draw_header(
        c,
        page_w,
        page_h,
        cert_id=assessment.id,
        issued_at=assessment.certified_at or datetime.now(timezone.utc),
    )

    # Layout the body. Coordinates are top-down.
    y = page_h - 50 * mm
    y = _draw_hero(c, page_w, y, dataset)
    y = _draw_tier_seal(
        c, page_w, y, tier=int(assessment.tier), score=float(assessment.score)
    )
    y = _draw_pillar_bars(c, page_w, y - 4 * mm, assessment.pillar_scores or {})
    y = _draw_standards(c, page_w, y)

    _draw_signature_and_qr(
        c,
        page_w,
        y,
        certifier=certifier,
        assessment=assessment,
        profile_name=profile_name,
    )

    _draw_footer(c, page_w, page_h, cert_id=assessment.id)

    c.showPage()
    c.save()
    return buffer.getvalue()
