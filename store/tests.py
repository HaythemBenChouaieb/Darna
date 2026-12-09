
from datetime import timedelta
from decimal import Decimal

from django.test import TestCase, override_settings
from django.utils import timezone
from django.core.exceptions import ValidationError

from .models import Category, Product, Order, OrderItem
from .services import (
    confirm_order,
    cancel_order,
    ship_order,
    deliver_order,
    return_order,
)
from .payment import sign_payload, process_notification
import json


PAYMENT_SECRET = "test-secret-for-darna"


@override_settings(PAYMENT_SIMULATION_SECRET=PAYMENT_SECRET)
class DarnaOrderTests(TestCase):

    def setUp(self):
        self.category = Category.objects.create(
            name="Test Category"
        )

        self.product = Product.objects.create(
            category=self.category,
            name="Test Product",
            description="Product for automated tests",
            price=Decimal("49.000"),
            stock=8,
            available=True,
        )

    def create_order(self, method="cash", status=None):
        is_card = method == "card"

        order = Order.objects.create(
            first_name="Test",
            last_name="Customer",
            email="test@example.com",
            phone="12345678",
            address="Test address",
            city="Tunis",
            payment_method=method,
            payment_status="pending",
            stock_status="reserved",
            status=status or (
                "validated" if is_card
                else "awaiting_confirmation"
            ),
            total_price=Decimal("98.000"),
            payment_reference=(
                "TEST-REFERENCE-001" if is_card else None
            ),
            reservation_expires_at=(
                timezone.now() + timedelta(minutes=15)
                if is_card else None
            ),
        )

        OrderItem.objects.create(
            order=order,
            product=self.product,
            product_name=self.product.name,
            price=Decimal("49.000"),
            quantity=2,
        )

        # Simulate stock already reserved at checkout.
        self.product.stock -= 2
        self.product.save(update_fields=["stock"])

        return order

    def test_confirm_cod_order(self):
        order = self.create_order()

        result = confirm_order(order.id)

        self.assertEqual(result.status, "preparing")
        self.assertEqual(result.payment_status, "pending")

    def test_cancel_order_restores_stock(self):
        order = self.create_order()

        result = cancel_order(order.id)
        self.product.refresh_from_db()

        self.assertEqual(result.status, "cancelled")
        self.assertEqual(result.stock_status, "released")
        self.assertEqual(self.product.stock, 8)

    def test_cancel_order_cannot_restore_stock_twice(self):
        order = self.create_order()
        cancel_order(order.id)

        with self.assertRaises(ValidationError):
            cancel_order(order.id)

        self.product.refresh_from_db()
        self.assertEqual(self.product.stock, 8)

    def test_ship_and_deliver_cod_order(self):
        order = self.create_order()
        confirm_order(order.id)
        ship_order(order.id)

        result = deliver_order(order.id)

        self.product.refresh_from_db()

        self.assertEqual(result.status, "delivered")
        self.assertEqual(result.payment_status, "paid")
        self.assertEqual(result.stock_status, "committed")
        self.assertEqual(self.product.stock, 6)

    def test_return_cod_order_and_restock(self):
        order = self.create_order()
        confirm_order(order.id)
        ship_order(order.id)
        deliver_order(order.id)

        result = return_order(order.id, restock=True)

        self.product.refresh_from_db()

        self.assertEqual(result.status, "returned")
        self.assertEqual(result.payment_status, "refunded")
        self.assertEqual(result.stock_status, "released")
        self.assertEqual(self.product.stock, 8)


@override_settings(PAYMENT_SIMULATION_SECRET=PAYMENT_SECRET)
class DarnaPaymentTests(TestCase):

    def setUp(self):
        self.category = Category.objects.create(
            name="Payment Category"
        )

        self.product = Product.objects.create(
            category=self.category,
            name="Payment Product",
            description="Payment test product",
            price=Decimal("49.000"),
            stock=8,
        )

        self.order = Order.objects.create(
            first_name="Test",
            last_name="Customer",
            email="test@example.com",
            phone="12345678",
            address="Test address",
            city="Tunis",
            payment_method="card",
            payment_status="pending",
            stock_status="reserved",
            status="validated",
            total_price=Decimal("98.000"),
            payment_reference="CARD-TEST-001",
            reservation_expires_at=(
                timezone.now() + timedelta(minutes=15)
            ),
        )

        OrderItem.objects.create(
            order=self.order,
            product=self.product,
            product_name=self.product.name,
            price=Decimal("49.000"),
            quantity=2,
        )

        self.product.stock = 6
        self.product.save(update_fields=["stock"])

    def make_payload(self, amount="98.000"):
        return {
            "reference": self.order.payment_reference,
            "amount": amount,
            "currency": "TND",
            "status": "accepted",
        }

    def send_notification(self, payload):
        body = json.dumps(
            payload,
            sort_keys=True,
            separators=(",", ":"),
        ).encode("utf-8")

        signature = sign_payload(payload)

        return process_notification(body, signature)

    def test_card_payment_is_accepted(self):
        success, result = self.send_notification(
            self.make_payload()
        )

        self.order.refresh_from_db()

        self.assertTrue(success)
        self.assertEqual(result, "paid")
        self.assertEqual(self.order.payment_status, "paid")
        self.assertEqual(self.order.status, "paid")
        self.assertEqual(self.order.stock_status, "committed")
        self.assertIsNotNone(self.order.paid_at)

    def test_duplicate_notification_is_idempotent(self):
        payload = self.make_payload()

        first = self.send_notification(payload)
        second = self.send_notification(payload)

        self.product.refresh_from_db()

        self.assertTrue(first[0])
        self.assertTrue(second[0])
        self.assertEqual(second[1], "already_processed")
        self.assertEqual(self.product.stock, 6)

    def test_invalid_signature_is_rejected(self):
        payload = self.make_payload()

        body = json.dumps(
            payload,
            sort_keys=True,
            separators=(",", ":"),
        ).encode("utf-8")

        success, result = process_notification(
            body,
            "invalid-signature",
        )

        self.assertFalse(success)
        self.assertEqual(result, "invalid_signature")

        self.order.refresh_from_db()
        self.assertEqual(self.order.payment_status, "pending")

    def test_amount_mismatch_is_rejected(self):
        success, result = self.send_notification(
            self.make_payload(amount="97.000")
        )

        self.order.refresh_from_db()

        self.assertFalse(success)
        self.assertEqual(result, "amount_mismatch")
        self.assertEqual(self.order.payment_status, "pending")
