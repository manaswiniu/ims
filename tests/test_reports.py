from datetime import date, datetime, timedelta
from decimal import Decimal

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
