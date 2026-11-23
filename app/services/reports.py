from datetime import date, datetime, time, timedelta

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
    return db.session.execute(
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
        .limit(limit)
    ).all()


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
