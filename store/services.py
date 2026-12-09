
from django.core.exceptions import ValidationError
from django.db import transaction

from .models import Order, Product


@transaction.atomic
def confirm_order(order_id):
    order = Order.objects.select_for_update().get(id=order_id)

    if order.status != "awaiting_confirmation":
        raise ValidationError("Only unconfirmed orders can be confirmed.")

    if order.payment_method != "cash":
        raise ValidationError("This action is for COD orders only.")

    if order.stock_status != "reserved":
        raise ValidationError("Order stock is not reserved.")

    order.status = "preparing"
    order.save(update_fields=["status"])

    return order


@transaction.atomic
def cancel_order(order_id):
    order = Order.objects.select_for_update().get(id=order_id)

    if order.status not in ("awaiting_confirmation", "preparing"):
        raise ValidationError("This order can no longer be cancelled.")

    if order.stock_status != "reserved":
        raise ValidationError("Stock has already been released or committed.")

    items = list(order.items.all())

    quantities = {}
    for item in items:
        if item.product_id is None:
            raise ValidationError(
                f"Product missing for order item: {item.product_name}"
            )

        quantities[item.product_id] = (
            quantities.get(item.product_id, 0) + item.quantity
        )

    products = {
        product.id: product
        for product in Product.objects.select_for_update()
        .filter(id__in=sorted(quantities))
        .order_by("id")
    }

    if len(products) != len(quantities):
        raise ValidationError("A product linked to this order no longer exists.")

    for product_id, quantity in quantities.items():
        product = products[product_id]
        product.stock += quantity
        product.save(update_fields=["stock"])

    order.status = "cancelled"
    order.stock_status = "released"
    order.save(update_fields=["status", "stock_status"])

    return order


@transaction.atomic
def ship_order(order_id):
    order = Order.objects.select_for_update().get(id=order_id)

    if order.status != "preparing":
        raise ValidationError("Only orders in preparation can be shipped.")

    if order.payment_method != "cash":
        raise ValidationError("This action is for COD orders only.")

    if order.stock_status != "reserved":
        raise ValidationError("Order stock is not reserved.")

    order.status = "shipped"
    order.save(update_fields=["status"])

    return order


@transaction.atomic
def deliver_order(order_id):
    order = Order.objects.select_for_update().get(id=order_id)

    if order.status != "shipped":
        raise ValidationError("Only shipped orders can be delivered.")

    if order.payment_method != "cash":
        raise ValidationError("This action is for COD orders only.")

    if order.payment_status != "pending":
        raise ValidationError("COD payment is not pending.")

    if order.stock_status != "reserved":
        raise ValidationError("Order stock is not reserved.")

    order.status = "delivered"
    order.payment_status = "paid"
    order.stock_status = "committed"

    order.save(
        update_fields=["status", "payment_status", "stock_status"]
    )

    return order


@transaction.atomic
def return_order(order_id, restock=False):
    order = Order.objects.select_for_update().get(id=order_id)

    if order.status != "delivered":
        raise ValidationError("Only delivered orders can be returned.")

    if order.payment_status != "paid":
        raise ValidationError("Only collected orders can be refunded.")

    if order.stock_status != "committed":
        raise ValidationError("Order stock is not committed.")

    if order.payment_method != "cash":
        raise ValidationError("This action is for COD orders only.")

    if restock:
        items = list(order.items.all())

        quantities = {}
        for item in items:
            if item.product_id is None:
                raise ValidationError(
                    f"Product missing for order item: {item.product_name}"
                )

            quantities[item.product_id] = (
                quantities.get(item.product_id, 0) + item.quantity
            )

        products = {
            product.id: product
            for product in Product.objects.select_for_update()
            .filter(id__in=sorted(quantities))
            .order_by("id")
        }

        if len(products) != len(quantities):
            raise ValidationError(
                "A product linked to this order no longer exists."
            )

        for product_id, quantity in quantities.items():
            product = products[product_id]
            product.stock += quantity
            product.save(update_fields=["stock"])

        order.stock_status = "released"

    order.status = "returned"
    order.payment_status = "refunded"

    order.save(
        update_fields=["status", "payment_status", "stock_status"]
    )

    return order
