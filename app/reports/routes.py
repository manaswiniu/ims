from datetime import date, timedelta

from flask import flash, render_template, request

from app.decorators import admin_required
from app.reports import bp
from app.services import reports


def _date_arg(name, default):
    value = request.args.get(name, "")
    if not value:
        return default
    try:
        return date.fromisoformat(value)
    except ValueError:
        flash(f"'{value}' is not a valid date.", "warning")
        return default


@bp.route("/reports")
@admin_required
def index():
    today = date.today()
    first = _date_arg("from", reports.month_start(today))
    last = _date_arg("to", today)
    if first > last:
        flash("The start date is after the end date, so they were swapped.", "warning")
        first, last = last, first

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
