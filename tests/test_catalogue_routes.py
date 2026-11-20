from sqlalchemy import func

from app.extensions import db
from app.models import Category, Product, StockMovement, Supplier, User
from tests.conftest import login

NEW_PRODUCT = {
    "sku": "ht-003",
    "name": "Screwdriver",
    "unit_price": "7.50",
    "cost_price": "3.20",
    "reorder_level": 4,
    "opening_stock": 12,
}


def count(model, **filters):
    return db.session.scalar(db.select(func.count()).select_from(model).filter_by(**filters))


def test_admin_can_create_a_product_with_opening_stock(client, sample):
    login(client, "admin")
    response = client.post(
        "/products/new",
        data={**NEW_PRODUCT, "category_id": sample.category.id},
        follow_redirects=True,
    )
    assert b"HT-003 created" in response.data

    db.session.rollback()
    product = db.session.scalar(db.select(Product).filter_by(sku="HT-003"))
    assert product.stock_qty == 12
    assert count(StockMovement, product_id=product.id, reason="adjustment") == 1


def test_duplicate_sku_is_rejected(client, sample):
    login(client, "admin")
    data = {**NEW_PRODUCT, "sku": "HT-001", "category_id": sample.category.id}
    response = client.post("/products/new", data=data)

    assert b"already used" in response.data
    db.session.rollback()
    assert count(Product) == 2


def test_staff_cannot_post_to_admin_forms(client, sample):
    login(client, "staff")

    assert client.post("/products/new", data=NEW_PRODUCT).status_code == 403
    assert client.post("/categories/new", data={"name": "Paint"}).status_code == 403
    assert client.post("/suppliers/new", data={"name": "Bright Paints"}).status_code == 403
    db.session.rollback()
    assert count(Product) == 2
    assert count(Category) == 1
    assert count(Supplier) == 1


def test_admin_can_create_a_category_and_a_supplier(client, sample):
    login(client, "admin")
    client.post("/categories/new", data={"name": "Paint"})
    client.post("/suppliers/new", data={"name": "Bright Paints", "phone": "555-2000"})

    db.session.rollback()
    assert count(Category, name="Paint") == 1
    supplier = db.session.scalar(db.select(Supplier).filter_by(name="Bright Paints"))
    assert supplier.phone == "555-2000"


def test_admin_can_link_a_product_and_make_the_supplier_preferred(client, sample):
    other = Supplier(name="Second Supplier")
    db.session.add(other)
    db.session.commit()
    login(client, "admin")

    client.post(
        f"/suppliers/{other.id}/products",
        data={"product_id": sample.hammer.id, "is_preferred": "y"},
    )

    db.session.rollback()
    assert sample.hammer.preferred_supplier.name == "Second Supplier"


def test_stock_adjustment_form_writes_a_movement(client, sample):
    login(client, "admin")
    response = client.post(
        f"/products/{sample.hammer.id}/adjust",
        data={"quantity_change": -2, "note": "Broke two"},
        follow_redirects=True,
    )
    assert b"Stock adjusted" in response.data

    db.session.rollback()
    assert sample.hammer.stock_qty == 8
    movement = db.session.scalar(
        db.select(StockMovement).filter_by(product_id=sample.hammer.id, note="Broke two")
    )
    assert movement.quantity_change == -2


def test_zero_stock_adjustment_is_rejected(client, sample):
    login(client, "admin")
    before = count(StockMovement)

    response = client.post(
        f"/products/{sample.hammer.id}/adjust", data={"quantity_change": 0, "note": "Nothing"}
    )

    assert b"be zero" in response.data
    db.session.rollback()
    assert count(StockMovement) == before


def test_admin_can_create_a_user_who_can_log_in(client, app, sample):
    login(client, "admin")
    client.post(
        "/auth/users/new",
        data={
            "username": "newstaff",
            "role": "staff",
            "password": "password123",
            "confirm": "password123",
        },
    )

    db.session.rollback()
    user = db.session.scalar(db.select(User).filter_by(username="newstaff"))
    assert user.role == "staff"

    with app.app_context():
        response = login(app.test_client(), "newstaff")
    assert b"Invalid username or password" not in response.data
    assert b"newstaff" in response.data
    # response = login(app.test_client(), "newstaff")
    # assert b"Invalid username or password" not in response.data


def test_deactivated_user_cannot_log_in(client, app, sample):
    login(client, "admin")
    client.post(f"/auth/users/{sample.staff.id}/toggle")
    
    with app.app_context():  # fresh app context so Flask-Login doesn't reuse the admin cached in g
        response = login(app.test_client(), "staff")
    assert b"Invalid username or password" in response.data

    # response = login(app.test_client(), "staff")

    # assert b"Invalid username or password" in response.data


def test_admin_cannot_deactivate_themselves(client, sample):
    login(client, "admin")
    response = client.post(f"/auth/users/{sample.admin.id}/toggle", follow_redirects=True)

    assert b"own account" in response.data
    db.session.rollback()
    assert sample.admin.is_active is True
