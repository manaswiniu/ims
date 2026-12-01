from datetime import date, timedelta

from flask import Response, abort, flash, render_template, request

from app.decorators import admin_required
from app.reports import bp
from app.services import reports

EXPORT_SECTIONS = {
    "all": "ims-report",
    "products": "ims-top-products",
    "daily": "ims-sales-by-day",
    "suppliers": "ims-purchases-by-supplier",
}


def _date_arg(name, default, flash_errors=True):
    value = request.args.get(name, "")
    if not value:
        return default
    try:
        return date.fromisoformat(value)
    except ValueError:
        if flash_errors:
            flash(f"'{value}' is not a valid date.", "warning")
        return default


def _resolve_date_range(flash_errors=True):
    today = date.today()
    first = _date_arg("from", reports.month_start(today), flash_errors=flash_errors)
    last = _date_arg("to", today, flash_errors=flash_errors)
    if first > last:
        if flash_errors:
            flash("The start date is after the end date, so they were swapped.", "warning")
        first, last = last, first
    return today, first, last


@bp.route("/reports")
@admin_required
def index():
    today, first, last = _resolve_date_range(flash_errors=True)

    start, end = reports.day_range(first, last)
    sales_count, sales_total = reports.sales_totals(start, end)
    purchase_count, purchase_total = reports.purchase_totals(start, end)

    return render_template(
        "reports/index.html",
        first=first,
        last=last,
        month_start=reports.month_start(today),
        thirty_days_ago=today - timedelta(days=29),
        today=today,
        sales_count=sales_count,
        sales_total=sales_total,
        average_sale=sales_total / sales_count if sales_count else 0,
        purchase_count=purchase_count,
        purchase_total=purchase_total,
        daily=reports.sales_by_day(start, end),
        top_products=reports.top_products(start, end),
        suppliers=reports.purchases_by_supplier(start, end),
    )


@bp.route("/reports/export")
@admin_required
def export():
    _, first, last = _resolve_date_range(flash_errors=False)
    fmt = request.args.get("format", "csv").lower()
    section = request.args.get("section", "all").lower()

    if fmt not in ("csv", "pdf") or section not in EXPORT_SECTIONS:
        abort(400)

    date_span = f"{first.isoformat()}_to_{last.isoformat()}"
    if fmt == "pdf":
        filename = f"ims-report_{date_span}.pdf"
        return Response(
            reports.build_report_pdf(first, last),
            mimetype="application/pdf",
            headers={"Content-Disposition": f'attachment; filename="{filename}"'},
        )

    filename = f"{EXPORT_SECTIONS[section]}_{date_span}.csv"
    return Response(
        reports.build_report_csv(first, last, section=section),
        mimetype="text/csv",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )
