from io import BytesIO
from xml.sax.saxutils import escape

from flask import current_app
from reportlab.lib import colors
from reportlab.lib.enums import TA_RIGHT
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

from app.extensions import db
from app.services.storage import upload_pdf


def _lines(*values):
    return "<br/>".join(escape(value) for value in values if value)


def build_invoice_pdf(order):
    styles = getSampleStyleSheet()
    normal = styles["Normal"]
    right = ParagraphStyle("right", parent=normal, alignment=TA_RIGHT)
    config = current_app.config
    customer = order.customer

    rows = [["SKU", "Product", "Qty", "Unit price", "Total"]]
    for item in order.items:
        rows.append([
            item.product.sku,
            Paragraph(escape(item.product.name), normal),
            item.quantity,
            f"{item.unit_price:,.2f}",
            f"{item.line_total:,.2f}",
        ])
    rows.append(["", "", "", "Total", f"{order.total:,.2f}"])

    table = Table(rows, colWidths=[28 * mm, 66 * mm, 18 * mm, 28 * mm, 30 * mm], repeatRows=1)
    table.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#e9ecef")),
        ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
        ("FONTNAME", (3, -1), (-1, -1), "Helvetica-Bold"),
        ("ALIGN", (2, 0), (-1, -1), "RIGHT"),
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("LINEBELOW", (0, 0), (-1, -2), 0.25, colors.lightgrey),
        ("LINEABOVE", (3, -1), (-1, -1), 0.75, colors.black),
        ("TOPPADDING", (0, 0), (-1, -1), 5),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
    ]))

    story = [
        Paragraph(escape(config["SHOP_NAME"]), styles["Title"]),
        Paragraph(_lines(config["SHOP_ADDRESS"]), normal),
        Spacer(1, 8 * mm),
        Paragraph(f"Invoice {order.invoice_number}", styles["Heading2"]),
        Paragraph(f"Date: {order.order_date:%d %b %Y}", normal),
        Spacer(1, 6 * mm),
        Paragraph("Bill to", styles["Heading4"]),
        Paragraph(_lines(customer.name, customer.email, customer.phone, customer.address), normal),
        Spacer(1, 8 * mm),
        table,
    ]
    if order.notes:
        story += [Spacer(1, 6 * mm), Paragraph(f"Notes: {escape(order.notes)}", normal)]

    buffer = BytesIO()
    SimpleDocTemplate(
        buffer,
        pagesize=A4,
        leftMargin=20 * mm,
        rightMargin=20 * mm,
        topMargin=20 * mm,
        bottomMargin=20 * mm,
        title=order.invoice_number,
    ).build(story)
    return buffer.getvalue()


def store_invoice(order):
    key = f"invoices/{order.invoice_number}.pdf"
    upload_pdf(key, build_invoice_pdf(order))
    order.invoice_key = key
    db.session.commit()
    return key