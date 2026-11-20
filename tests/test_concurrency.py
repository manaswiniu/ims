import threading

from app.extensions import db
from app.models import StockMovement
from app.services.inventory import InsufficientStockError, create_sale


def test_two_sales_for_the_same_stock_cannot_both_succeed(app, sample):
    customer_id = sample.customer.id
    staff_id = sample.staff.id
    product_id = sample.hammer.id
    barrier = threading.Barrier(2)
    results = []

    def sell():
        with app.app_context():
            barrier.wait()
            try:
                create_sale(customer_id, [(product_id, 6)], staff_id)
                results.append("sold")
            except InsufficientStockError:
                results.append("refused")

    threads = [threading.Thread(target=sell) for _ in range(2)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(timeout=30)

    assert sorted(results) == ["refused", "sold"]
    db.session.rollback()
    assert sample.hammer.stock_qty == 4
    sale_movements = db.session.scalars(db.select(StockMovement).filter_by(reason="sale")).all()
    assert [m.quantity_change for m in sale_movements] == [-6]
