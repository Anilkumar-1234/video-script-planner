"""Build a printable presenter copy in memory."""
from html import escape
from io import BytesIO
from pathlib import Path

import reportlab
from reportlab.lib.colors import HexColor
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import KeepTogether, Paragraph, SimpleDocTemplate, Spacer

from direction import timecode

fonts = Path(reportlab.__file__).parent / "fonts"
pdfmetrics.registerFont(TTFont("Vera", str(fonts / "Vera.ttf")))
pdfmetrics.registerFont(TTFont("VeraBold", str(fonts / "VeraBd.ttf")))


def paragraph(value, size=11, color="#17283D", bold=False):
    style = ParagraphStyle("script", fontName="VeraBold" if bold else "Vera",
                           fontSize=size, leading=size * 1.48, textColor=HexColor(color),
                           spaceAfter=6, splitLongWords=True)
    return Paragraph(escape(value.replace("₹", "INR ")), style)


def make_pdf(plan):
    output = BytesIO()
    doc = SimpleDocTemplate(output, pagesize=A4, topMargin=72, bottomMargin=62,
                            leftMargin=46, rightMargin=46, title="Video script")

    def frame(canvas, document):
        canvas.setFillColor(HexColor("#14283D"))
        canvas.rect(0, A4[1] - 48, A4[0], 48, fill=1, stroke=0)
        canvas.setFillColor(HexColor("#FFFFFF"))
        canvas.setFont("VeraBold", 10)
        canvas.drawString(50, A4[1] - 30, "VIDEO SCRIPT PLANNER")
        canvas.drawRightString(A4[0] - 50, A4[1] - 30, f"{plan.mode}   /   {plan.prompt_version}")
        canvas.setFillColor(HexColor("#4A6174"))
        canvas.setFont("Vera", 9)
        canvas.drawString(50, 32, "Planned timings   /   Rehearse aloud before recording")
        canvas.drawRightString(A4[0] - 50, 32, f"Page {document.page}")

    story = [paragraph(plan.source.product, 23, bold=True),
             paragraph(f"{timecode(plan.source.seconds)}   /   {len(plan.scenes)} scenes   /   Presenter copy",
                       10, "#00675F"), Spacer(1, 12)]
    for scene in plan.scenes:
        stamp = f"{timecode(scene.start)} – {timecode(scene.end)}     /     {scene.feature_id}"
        story.append(KeepTogether([
            paragraph(stamp, 12, "#00675F", True),
            paragraph("VOICEOVER", 8, "#56667C", True),
            paragraph(scene.narration, 12),
            paragraph("ON SCREEN", 8, "#56667C", True),
            paragraph(scene.screen, 10, "#344B60"), Spacer(1, 14)]))
    if plan.warnings:
        story.append(paragraph("Review before recording", 12, "#924514", True))
        story.extend(paragraph(note, 10) for note in plan.warnings)
    doc.build(story, onFirstPage=frame, onLaterPages=frame)
    return output.getvalue()
