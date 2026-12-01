import csv
from datetime import date, datetime, time, timedelta
from io import BytesIO, StringIO
from xml.sax.saxutils import escape

from flask import current_app
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle
from sqlalchemy import func

from app.extensions import db
from app.models import (
    Product,
    PurchaseOrder,
    PurchaseOrderItem,
    SalesOrder,
    SalesOrderItem,
    Supplier,
)

SALE_VALUE = func.sum(SalesOrderItem.quantity * SalesOrderItem.unit_price)
PURCHASE_VALUE = func.sum(PurchaseOrderItem.quantity * PurchaseOrderItem.unit_cost)


def day_range(first, last):
    return datetime.combine(first, time.min), datetime.combine(last + timedelta(days=1), time.min)


def month_start(today=None):
    return (today or date.today()).replace(day=1)


def sales_totals(start, end):
    count, total = db.session.execute(
        db.select(
            func.count(func.distinct(SalesOrder.id)),
            func.coalesce(SALE_VALUE, 0),
        )
        .select_from(SalesOrder)
        .outerjoin(SalesOrder.items)
        .where(SalesOrder.order_date >= start, SalesOrder.order_date < end)
    ).one()
    return count, total


def purchase_totals(start, end):
    count, total = db.session.execute(
        db.select(
            func.count(func.distinct(PurchaseOrder.id)),
            func.coalesce(PURCHASE_VALUE, 0),
        )
        .select_from(PurchaseOrder)
        .outerjoin(PurchaseOrder.items)
        .where(
            PurchaseOrder.status == "received",
            PurchaseOrder.received_date >= start,
            PurchaseOrder.received_date < end,
        )
    ).one()
    return count, total


def sales_by_day(start, end):
    day = func.date(SalesOrder.order_date)
    return db.session.execute(
        db.select(day.label("day"), func.count(func.distinct(SalesOrder.id)).label("orders"), SALE_VALUE.label("total"))
        .select_from(SalesOrder)
        .join(SalesOrder.items)
        .where(SalesOrder.order_date >= start, SalesOrder.order_date < end)
        .group_by(day)
        .order_by(day.desc())
    ).all()


def top_products(start, end, limit=10):
    stmt = (
        db.select(
            Product.id,
            Product.sku,
            Product.name,
            func.sum(SalesOrderItem.quantity).label("units"),
            SALE_VALUE.label("revenue"),
        )
        .select_from(SalesOrderItem)
        .join(SalesOrderItem.product)
        .join(SalesOrderItem.sales_order)
        .where(SalesOrder.order_date >= start, SalesOrder.order_date < end)
        .group_by(Product.id, Product.sku, Product.name)
        .order_by(SALE_VALUE.desc(), Product.sku)
    )
    if limit is not None:
        stmt = stmt.limit(limit)
    return db.session.execute(stmt).all()


def purchases_by_supplier(start, end):
    return db.session.execute(
        db.select(
            Supplier.id,
            Supplier.name,
            func.count(func.distinct(PurchaseOrder.id)).label("orders"),
            PURCHASE_VALUE.label("total"),
        )
        .select_from(PurchaseOrderItem)
        .join(PurchaseOrderItem.purchase_order)
        .join(PurchaseOrder.supplier)
        .where(
            PurchaseOrder.status == "received",
            PurchaseOrder.received_date >= start,
            PurchaseOrder.received_date < end,
        )
        .group_by(Supplier.id, Supplier.name)
        .order_by(PURCHASE_VALUE.desc(), Supplier.name)
    ).all()


def _csv_money(value):
    return f"{value:.2f}"


def _pdf_money(value):
    return f"{value:,.2f}"


def _pdf_table(rows, col_widths, right_from=1):
    table = Table(rows, colWidths=col_widths, repeatRows=1)
    table.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#e9ecef")),
        ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
        ("ALIGN", (right_from, 0), (-1, -1), "RIGHT"),
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("LINEBELOW", (0, 0), (-1, -1), 0.25, colors.lightgrey),
        ("TOPPADDING", (0, 0), (-1, -1), 4),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
    ]))
    return table


def build_report_csv(first, last, section="all"):
    start, end = day_range(first, last)
    buffer = StringIO()
    writer = csv.writer(buffer)

    if section == "products":
        writer.writerow(["SKU", "Product", "Units", "Revenue"])
        for row in top_products(start, end, limit=None):
            writer.writerow([row.sku, row.name, row.units, _csv_money(row.revenue)])
        return buffer.getvalue()

    if section == "daily":
        writer.writerow(["Date", "Orders", "Total"])
        for row in sales_by_day(start, end):
            writer.writerow([str(row.day), row.orders, _csv_money(row.total)])
        return buffer.getvalue()

    if section == "suppliers":
        writer.writerow(["Supplier", "Orders", "Total"])
        for row in purchases_by_supplier(start, end):
            writer.writerow([row.name, row.orders, _csv_money(row.total)])
        return buffer.getvalue()

    sales_count, sales_total = sales_totals(start, end)
    purchase_count, purchase_total = purchase_totals(start, end)
    average_sale = sales_total / sales_count if sales_count else 0

    writer.writerow(["Report period", first.isoformat(), last.isoformat()])
    writer.writerow([])

    writer.writerow(["Summary"])
    writer.writerow(["Metric", "Value", "Orders"])
    writer.writerow(["Sales", _csv_money(sales_total), sales_count])
    writer.writerow(["Average sale", _csv_money(average_sale), ""])
    writer.writerow(["Purchases received", _csv_money(purchase_total), purchase_count])
    writer.writerow(["Sales minus purchases", _csv_money(sales_total - purchase_total), ""])
    writer.writerow([])

    writer.writerow(["Top products"])
    writer.writerow(["SKU", "Product", "Units", "Revenue"])
    for row in top_products(start, end, limit=None):
        writer.writerow([row.sku, row.name, row.units, _csv_money(row.revenue)])
    writer.writerow([])

    writer.writerow(["Sales by day"])
    writer.writerow(["Date", "Orders", "Total"])
    for row in sales_by_day(start, end):
        writer.writerow([str(row.day), row.orders, _csv_money(row.total)])
    writer.writerow([])

    writer.writerow(["Purchases by supplier"])
    writer.writerow(["Supplier", "Orders", "Total"])
    for row in purchases_by_supplier(start, end):
        writer.writerow([row.name, row.orders, _csv_money(row.total)])

    return buffer.getvalue()


def build_report_pdf(first, last):
    start, end = day_range(first, last)
    sales_count, sales_total = sales_totals(start, end)
    purchase_count, purchase_total = purchase_totals(start, end)
    average_sale = sales_total / sales_count if sales_count else 0
    products = top_products(start, end, limit=None)
    daily = sales_by_day(start, end)
    suppliers = purchases_by_supplier(start, end)

    styles = getSampleStyleSheet()
    normal = styles["Normal"]
    shop_name = current_app.config.get("SHOP_NAME", "IMS Store")

    summary_rows = [
        ["Metric", "Value", "Orders"],
        ["Sales", _pdf_money(sales_total), sales_count],
        ["Average sale", _pdf_money(average_sale), ""],
        ["Purchases received", _pdf_money(purchase_total), purchase_count],
        ["Sales minus purchases", _pdf_money(sales_total - purchase_total), ""],
    ]

    story = [
        Paragraph(escape(shop_name), styles["Title"]),
        Paragraph(
            f"Sales &amp; Purchases Report ({first.isoformat()} to {last.isoformat()})",
            styles["Heading2"],
        ),
        Spacer(1, 4 * mm),
        _pdf_table(summary_rows, [80 * mm, 50 * mm, 40 * mm], right_from=1),
        Spacer(1, 6 * mm),
        Paragraph("Top products", styles["Heading3"]),
    ]

    if products:
        rows = [["SKU", "Product", "Units", "Revenue"]]
        for row in products:
            rows.append([
                row.sku,
                Paragraph(escape(row.name), normal),
                row.units,
                _pdf_money(row.revenue),
            ])
        story.append(_pdf_table(rows, [28 * mm, 88 * mm, 22 * mm, 32 * mm], right_from=2))
    else:
        story.append(Paragraph("No sales in this period.", normal))

    story += [Spacer(1, 6 * mm), Paragraph("Sales by day", styles["Heading3"])]
    if daily:
        rows = [["Date", "Orders", "Total"]]
        for row in daily:
            rows.append([str(row.day), row.orders, _pdf_money(row.total)])
        story.append(_pdf_table(rows, [70 * mm, 40 * mm, 60 * mm], right_from=1))
    else:
        story.append(Paragraph("No sales in this period.", normal))

    story += [Spacer(1, 6 * mm), Paragraph("Purchases by supplier", styles["Heading3"])]
    if suppliers:
        rows = [["Supplier", "Orders", "Total"]]
        for row in suppliers:
            rows.append([Paragraph(escape(row.name), normal), row.orders, _pdf_money(row.total)])
        story.append(_pdf_table(rows, [90 * mm, 30 * mm, 50 * mm], right_from=1))
    else:
        story.append(Paragraph("No purchase orders were received in this period.", normal))

    buffer = BytesIO()
    SimpleDocTemplate(
        buffer,
        pagesize=A4,
        leftMargin=20 * mm,
        rightMargin=20 * mm,
        topMargin=20 * mm,
        bottomMargin=20 * mm,
        title=f"IMS Report {first.isoformat()} to {last.isoformat()}",
    ).build(story)
    return buffer.getvalue()
