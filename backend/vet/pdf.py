"""PDF prescription generation — spec's tooling choice is ReportLab."""

import io

from django.core.files.base import ContentFile
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.units import mm
from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle, HRFlowable
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle


def render_prescription_pdf(prescription) -> ContentFile:
    appointment = prescription.appointment
    vet = prescription.vet
    patient = appointment.patient

    buffer = io.BytesIO()
    doc = SimpleDocTemplate(
        buffer, pagesize=A4,
        topMargin=20 * mm, bottomMargin=20 * mm, leftMargin=20 * mm, rightMargin=20 * mm,
    )

    styles = getSampleStyleSheet()
    title_style = ParagraphStyle("FarmoraTitle", parent=styles["Title"], textColor=colors.HexColor("#1F3A3D"))
    heading_style = ParagraphStyle("FarmoraHeading", parent=styles["Heading3"], textColor=colors.HexColor("#2F4A34"), spaceBefore=14)
    body_style = ParagraphStyle("FarmoraBody", parent=styles["Normal"], leading=15)

    elements = [
        Paragraph("Farmora — Veterinary Prescription", title_style),
        Paragraph("Vet-on-Demand Consultation Record", styles["Normal"]),
        Spacer(1, 8),
        HRFlowable(width="100%", color=colors.HexColor("#DAD3C0")),
        Spacer(1, 12),
    ]

    meta_table = Table(
        [
            ["Patient", patient.get_full_name() or patient.username, "Date", prescription.created_at.strftime("%d %b %Y")],
            ["Veterinarian", f"Dr. {vet.get_full_name() or vet.username}", "PVMC License", vet.pvmc_license_number or "—"],
            ["Animal Type", appointment.get_animal_type_display() if appointment.animal_type else "—", "Consultation ID", str(appointment.id)[:8]],
        ],
        colWidths=[35 * mm, 60 * mm, 35 * mm, 45 * mm],
    )
    meta_table.setStyle(TableStyle([
        ("FONTSIZE", (0, 0), (-1, -1), 9),
        ("TEXTCOLOR", (0, 0), (0, -1), colors.HexColor("#1F3A3D")),
        ("FONTNAME", (0, 0), (0, -1), "Helvetica-Bold"),
        ("FONTNAME", (2, 0), (2, -1), "Helvetica-Bold"),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 6),
        ("TOPPADDING", (0, 0), (-1, -1), 6),
    ]))
    elements.append(meta_table)
    elements.append(Spacer(1, 10))
    elements.append(HRFlowable(width="100%", color=colors.HexColor("#DAD3C0")))

    for label, text in [
        ("Reason for consultation", appointment.reason),
        ("Diagnosis", prescription.diagnosis),
        ("Treatment", prescription.treatment),
        ("Recommendations", prescription.recommendations or "—"),
    ]:
        elements.append(Paragraph(label, heading_style))
        elements.append(Paragraph((text or "—").replace("\n", "<br/>"), body_style))

    elements.append(Spacer(1, 24))
    elements.append(HRFlowable(width="100%", color=colors.HexColor("#DAD3C0")))
    elements.append(Spacer(1, 6))
    elements.append(Paragraph(
        "This prescription was issued through the Farmora Vet-on-Demand platform following a remote "
        "consultation. It does not replace an in-person veterinary examination where one is warranted.",
        ParagraphStyle("Disclaimer", parent=styles["Normal"], fontSize=8, textColor=colors.HexColor("#1F3A3D80")),
    ))

    doc.build(elements)
    buffer.seek(0)
    filename = f"prescription_{str(appointment.id)[:8]}.pdf"
    return ContentFile(buffer.read(), name=filename)
