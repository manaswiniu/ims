from app.extensions import db
from app.models import PurchaseOrder
from app.services.inventory import (
    create_purchase_order,
    create_sale,
    receive_purchase_order,
)
from tests.conftest import login


def make_draft(sample):
    create_sale(sample.customer.id, [(sample.hammer.id, 7)], sample.staff.id)
    return db.session.scalar(db.select(PurchaseOrder).filter_by(status="draft"))


def make_order(sample, quantity=10):
    return create_purchase_order(
        sample.supplier.id, [(sample.hammer.id, quantity, None)], sample.admin.id
    )


def test_staff_can_create_a_purchase_order_through_the_form(client, sample):
    login(client, "staff")
    response = client.post(
        "/purchases/new",
        data={
            "supplier_id": sample.supplier.id,
            "lines-0-product_id": sample.hammer.id,
            "lines-0-quantity": 6,
            "lines-0-unit_cost": "9.00",
        },
        follow_redirects=True,
    )
    assert b"created" in response.data

    db.session.rollback()
    po = db.session.scalar(db.select(PurchaseOrder))
    assert po.status == "ordered"
    assert [(item.product_id, item.quantity) for item in po.items] == [(sample.hammer.id, 6)]


def test_purchase_order_form_needs_a_product(client, sample):
    login(client, "staff")
    response = client.post("/purchases/new", data={"supplier_id": sample.supplier.id})

    assert b"Add at least one product" in response.data
    db.session.rollback()
    assert db.session.scalar(db.select(PurchaseOrder)) is None


def test_receiving_adds_stock_and_cannot_be_repeated(client, sample):
    po = make_order(sample)
    login(client, "staff")

    response = client.post(f"/purchases/{po.id}/receive", follow_redirects=True)
    assert b"Stock updated" in response.data
    db.session.rollback()
    assert sample.hammer.stock_qty == 20

    response = client.post(f"/purchases/{po.id}/receive", follow_redirects=True)
    assert b"Only ordered purchase orders" in response.data
    db.session.rollback()
    assert sample.hammer.stock_qty == 20


def test_placing_a_draft_orders_it_once(client, sample):
    po = make_draft(sample)
    login(client, "staff")

    client.post(f"/purchases/{po.id}/place")
    db.session.rollback()
    assert po.status == "ordered"

    response = client.post(f"/purchases/{po.id}/place", follow_redirects=True)
    assert b"not a draft" in response.data


def test_cancel_works_until_the_order_is_received(client, sample):
    draft = make_draft(sample)
    ordered = make_order(sample)
    received = make_order(sample)
    receive_purchase_order(received.id, sample.admin.id)
    login(client, "staff")

    client.post(f"/purchases/{draft.id}/cancel")
    client.post(f"/purchases/{ordered.id}/cancel")
    response = client.post(f"/purchases/{received.id}/cancel", follow_redirects=True)

    assert b"already received" in response.data
    db.session.rollback()
    assert draft.status == "cancelled"
    assert ordered.status == "cancelled"
    assert received.status == "received"


def test_draft_quantities_can_be_edited(client, sample):
    po = make_draft(sample)
    item_id = po.items[0].id
    login(client, "staff")

    client.post(f"/purchases/{po.id}/quantities", data={f"qty-{item_id}": "12"})

    db.session.rollback()
    assert po.items[0].quantity == 12


def test_bad_draft_quantities_are_rejected(client, sample):
    po = make_draft(sample)
    item_id = po.items[0].id
    login(client, "staff")

    response = client.post(
        f"/purchases/{po.id}/quantities", data={f"qty-{item_id}": "lots"}, follow_redirects=True
    )
    assert b"whole numbers" in response.data

    response = client.post(
        f"/purchases/{po.id}/quantities", data={f"qty-{item_id}": "0"}, follow_redirects=True
    )
    assert b"at least one line" in response.data

    db.session.rollback()
    assert po.items[0].quantity == 6


def test_ordered_purchase_order_quantities_are_locked(client, sample):
    po = make_order(sample, quantity=10)
    item_id = po.items[0].id
    login(client, "staff")

    response = client.post(
        f"/purchases/{po.id}/quantities", data={f"qty-{item_id}": "99"}, follow_redirects=True
    )

    assert b"not a draft" in response.data
    db.session.rollback()
    assert po.items[0].quantity == 10


def test_purchase_list_can_be_filtered_by_status(client, sample):
    draft = make_draft(sample)
    ordered = make_order(sample)
    login(client, "staff")

    response = client.get("/purchases?status=draft")

    assert f"/purchases/{draft.id}".encode() in response.data
    assert f"/purchases/{ordered.id}\"".encode() not in response.data
