import hashlib
import hmac
import json

from decimal import Decimal, InvalidOperation
from django.conf import settings
from django.db import transaction
from django.utils import timezone

from .models import Order, Product


def sign_payload(payload):
    body = json.dumps(
        payload,
        sort_keys=True,
        separators=(",", ":")
    ).encode("utf-8")

    return hmac.new(
        settings.PAYMENT_SIMULATION_SECRET.encode("utf-8"),
        body,
        hashlib.sha256
    ).hexdigest()


def process_notification(body, signature):
    secret = settings.PAYMENT_SIMULATION_SECRET.encode("utf-8")

    expected_signature = hmac.new(
        secret, body, hashlib.sha256
    ).hexdigest()

    if not hmac.compare_digest(expected_signature, signature):
        return False, "invalid_signature"

    try:
        payload = json.loads(body.decode("utf-8"))
        reference = payload["reference"]
        amount = Decimal(str(payload["amount"]))
        currency = payload["currency"]
        payment_status = payload["status"]
    except (ValueError, KeyError, TypeError, InvalidOperation):
        return False, "invalid_payload"

    if currency != "TND" or payment_status != "accepted":
        return False, "invalid_payment"

    with transaction.atomic():
        try:
            order = Order.objects.select_for_update().get(
                payment_reference=reference
            )
        except Order.DoesNotExist:
            return False, "order_not_found"

        if amount != order.total_price:
            return False, "amount_mismatch"

        if order.payment_status == "paid":
            return True, "already_processed"

        if (
            order.status != "validated"
            or order.stock_status != "reserved"
            or order.payment_status != "pending"
        ):
            return False, "invalid_order_status"

        if (
            not order.reservation_expires_at
            or order.reservation_expires_at <= timezone.now()
        ):
            release_reservation(order)
            order.status = "expired"
            order.payment_status = "failed"
            order.save(update_fields=[
                "status", "payment_status", "stock_status"
            ])
            return False, "reservation_expired"

        order.status = "paid"
        order.payment_status = "paid"
        order.paid_at = timezone.now()
        order.stock_status = "committed"
        order.save(update_fields=[
            "status",
            "payment_status",
            "paid_at",
            "stock_status",
        ])

    return True, "paid"


def release_reservation(order):
    if order.stock_status != "reserved":
        return

    items = order.items.select_related("product")

    for item in items:
        if item.product_id:
            product = Product.objects.select_for_update().get(
                pk=item.product_id
            )
            product.stock += item.quantity
            product.save(update_fields=["stock"])

    order.stock_status = "released"