import csv
from datetime import date, datetime, timedelta
from decimal import Decimal
from io import StringIO

import pytest

from app.services import reports
from app.services.inventory import (
    create_purchase_order,
    create_sale,
    receive_purchase_order,
)
from tests.conftest import login

SIXTY_DAYS_AGO = datetime.now() - timedelta(days=60)


@pytest.fixture
def history(sample):
    create_sale(
        sample.customer.id,
        [(sample.hammer.id, 2), (sample.tape.id, 1)],
        sample.staff.id,
        send_alerts=False,
    )
    create_sale(
        sample.customer.id,
        [(sample.hammer.id, 1)],
        sample.staff.id,
        when=SIXTY_DAYS_AGO,
        send_alerts=False,
    )
    po = create_purchase_order(
        sample.supplier.id, [(sample.hammer.id, 4, Decimal("9.50"))], sample.admin.id
    )
    receive_purchase_order(po.id, sample.admin.id, send_alerts=False)
    return sample


def test_reports_need_login(client):
    response = client.get("/reports")
    assert response.status_code == 302
    assert "/auth/login" in response.headers["Location"]


def test_staff_cannot_open_reports(client, sample):
    login(client, "staff")
    assert client.get("/reports").status_code == 403


def test_admin_sees_this_months_totals(client, history):
    login(client, "admin")
    page = client.get("/reports").get_data(as_text=True)

    assert "50.97" in page
    assert "1 order" in page
    assert "38.00" in page
    assert "56.97" not in page
    assert "69.96" not in page


def test_date_range_can_reach_older_sales(client, history):
    login(client, "admin")
    first = (SIXTY_DAYS_AGO - timedelta(days=1)).date().isoformat()
    page = client.get(f"/reports?from={first}&to={date.today().isoformat()}").get_data(as_text=True)

    assert "69.96" in page
    assert "2 orders" in page


def test_top_products_are_ranked_by_revenue(client, history):
    login(client, "admin")
    page = client.get("/reports").get_data(as_text=True)

    assert page.index("HT-001") < page.index("HT-002")


def test_purchases_are_grouped_by_supplier(client, history):
    login(client, "admin")
    page = client.get("/reports").get_data(as_text=True)

    assert "Northline Tool Supply" in page
    assert "Purchases received" in page


def test_bad_dates_fall_back_to_the_default_range(client, history):
    login(client, "admin")
    response = client.get("/reports?from=not-a-date&to=2026-13-45")

    assert response.status_code == 200
    assert b"is not a valid date" in response.data
    assert b"50.97" in response.data


def test_reversed_dates_are_swapped(client, history):
    login(client, "admin")
    today = date.today().isoformat()
    first = (date.today() - timedelta(days=3)).isoformat()
    response = client.get(f"/reports?from={today}&to={first}")

    assert b"were swapped" in response.data
    assert b"50.97" in response.data


def test_empty_period_says_so(client, sample):
    login(client, "admin")
    page = client.get("/reports").get_data(as_text=True)

    assert "No sales in this period." in page
    assert "No purchase orders were received in this period." in page


def test_multi_line_sale_is_counted_once(history):
    start, end = reports.day_range(reports.month_start(), date.today())
    count, total = reports.sales_totals(start, end)

    assert count == 1
    assert total == Decimal("50.97")


def test_dashboard_shows_the_month_total_and_links_admins_to_reports(client, history):
    login(client, "staff")
    staff_page = client.get("/").get_data(as_text=True)
    client.post("/auth/logout")
    login(client, "admin")
    admin_page = client.get("/").get_data(as_text=True)

    assert "Sales this month" in staff_page and "50.97" in staff_page
    assert 'href="/reports"' not in staff_page
    assert 'href="/reports"' in admin_page


def test_report_export_requires_admin(client, sample):
    anon = client.get("/reports/export")
    assert anon.status_code == 302
    assert "/auth/login" in anon.headers["Location"]

    login(client, "staff")
    assert client.get("/reports/export").status_code == 403


def test_report_export_full_csv_matches_filtered_range(client, history):
    login(client, "admin")
    today = date.today().isoformat()
    month_start = reports.month_start().isoformat()

    response = client.get(f"/reports/export?from={month_start}&to={today}")
    assert response.status_code == 200
    assert response.mimetype == "text/csv"
    assert f'filename="ims-report_{month_start}_to_{today}.csv"' in response.headers["Content-Disposition"]

    rows = list(csv.reader(StringIO(response.get_data(as_text=True))))
    assert ["Report period", month_start, today] in rows
    assert ["Sales", "50.97", "1"] in rows
    assert ["Purchases received", "38.00", "1"] in rows
    assert ["HT-001", "Claw Hammer", "2", "37.98"] in rows
    assert ["Northline Tool Supply", "1", "38.00"] in rows

    older_from = (SIXTY_DAYS_AGO - timedelta(days=1)).date().isoformat()
    wider = client.get(f"/reports/export?from={older_from}&to={today}")
    wider_rows = list(csv.reader(StringIO(wider.get_data(as_text=True))))
    assert ["Sales", "69.96", "2"] in wider_rows
    assert ["HT-001", "Claw Hammer", "3", "56.97"] in wider_rows


def test_report_export_individual_sections_csv(client, history):
    login(client, "admin")
    today = date.today().isoformat()
    month_start = reports.month_start().isoformat()

    products_resp = client.get(f"/reports/export?from={month_start}&to={today}&section=products")
    assert products_resp.status_code == 200
    assert "ims-top-products_" in products_resp.headers["Content-Disposition"]
    product_rows = list(csv.reader(StringIO(products_resp.get_data(as_text=True))))
    assert product_rows[0] == ["SKU", "Product", "Units", "Revenue"]
    assert product_rows[1][0] == "HT-001"
    assert product_rows[2][0] == "HT-002"

    daily_resp = client.get(f"/reports/export?from={month_start}&to={today}&section=daily")
    assert daily_resp.status_code == 200
    daily_rows = list(csv.reader(StringIO(daily_resp.get_data(as_text=True))))
    assert daily_rows[0] == ["Date", "Orders", "Total"]
    assert daily_rows[1][1:] == ["1", "50.97"]

    suppliers_resp = client.get(f"/reports/export?from={month_start}&to={today}&section=suppliers")
    assert suppliers_resp.status_code == 200
    supplier_rows = list(csv.reader(StringIO(suppliers_resp.get_data(as_text=True))))
    assert supplier_rows == [
        ["Supplier", "Orders", "Total"],
        ["Northline Tool Supply", "1", "38.00"],
    ]


def test_report_export_pdf_downloads_filtered_report(client, history):
    login(client, "admin")
    today = date.today().isoformat()
    month_start = reports.month_start().isoformat()

    response = client.get(f"/reports/export?from={month_start}&to={today}&format=pdf")
    assert response.status_code == 200
    assert response.mimetype == "application/pdf"
    assert response.data.startswith(b"%PDF")
    assert f'filename="ims-report_{month_start}_to_{today}.pdf"' in response.headers["Content-Disposition"]


def test_report_export_rejects_unknown_format_or_section(client, sample):
    login(client, "admin")
    assert client.get("/reports/export?format=xlsx").status_code == 400
    assert client.get("/reports/export?section=unknown").status_code == 400


def test_reports_page_links_export_with_applied_filter(client, history):
    login(client, "admin")
    first = (SIXTY_DAYS_AGO - timedelta(days=1)).date().isoformat()
    today = date.today().isoformat()
    page = client.get(f"/reports?from={first}&to={today}").get_data(as_text=True)

    assert f"/reports/export?from={first}&amp;to={today}" in page
    assert "Download CSV" in page
    assert "Full report (PDF)" in page
