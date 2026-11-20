from app.services.inventory import create_sale
from tests.conftest import login


def test_dashboard_lists_low_stock_products_with_their_draft(client, sample):
    create_sale(sample.customer.id, [(sample.hammer.id, 7)], sample.staff.id)
    login(client, "staff")

    response = client.get("/")

    assert b"HT-001" in response.data
    assert b"HT-002" not in response.data
    assert b"Draft #" in response.data


def test_dashboard_with_nothing_low_says_so(client, sample):
    login(client, "staff")
    response = client.get("/")
    assert b"Nothing is below its reorder level" in response.data


def test_dashboard_shows_todays_sales(client, sample):
    create_sale(sample.customer.id, [(sample.hammer.id, 2)], sample.staff.id)
    login(client, "staff")

    response = client.get("/")

    assert b"37.98" in response.data
