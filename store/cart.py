
from decimal import Decimal

from .models import Product


class Cart:
    def __init__(self, request):
        self.session = request.session
        cart = self.session.get("cart")

        if cart is None:
            cart = self.session["cart"] = {}

        self.cart = cart

    def add(self, product, quantity=1, size="", color=""):
        product_id = str(product.id)


        item_key = f"{product_id}_{size}_{color}"

        quantity = int(quantity)

        if quantity < 1:
            raise ValueError("Quantity must be greater than zero.")

        if not product.available or quantity > product.stock:
            raise ValueError("Stock insuffisant.")

        if item_key in self.cart:
            new_quantity = self.cart[item_key]["quantity"] + quantity
        else:
            new_quantity = quantity

        if new_quantity > product.stock:
            raise ValueError("Stock insuffisant.")

        self.cart[item_key] = {
            "product_id": product_id,
            "quantity": new_quantity,
            "size": size,
            "color": color,
        }

        self.save()

    def save(self):
        self.session["cart"] = self.cart
        self.session.modified = True

    def update_size(self, item_key, new_size):
        if item_key not in self.cart:
            raise ValueError("Product not found in cart.")

        item = self.cart[item_key]
        product = Product.objects.get(id=item["product_id"])

        available_sizes = [
            value.strip()
            for value in product.sizes.split(",")
            if value.strip()
        ]

        if new_size not in available_sizes:
            raise ValueError("Invalid size.")

        product_id = str(product.id)
        color = item["color"]
        quantity = item["quantity"]

        new_key = f"{product_id}_{new_size}_{color}"

        if new_key != item_key:
            existing_quantity = 0

            if new_key in self.cart:
                existing_quantity = self.cart[new_key]["quantity"]

            if existing_quantity + quantity > product.stock:
                raise ValueError("Stock insuffisant.")

            del self.cart[item_key]

            if new_key in self.cart:
                self.cart[new_key]["quantity"] += quantity
            else:
                self.cart[new_key] = {
                    "product_id": product_id,
                    "quantity": quantity,
                    "size": new_size,
                    "color": color,
                }
        else:
            self.cart[item_key]["size"] = new_size

        self.save()

    def remove(self, item_key):
        if item_key in self.cart:
            del self.cart[item_key]
            self.save()

    def clear(self):
        self.session["cart"] = {}
        self.session.modified = True

    def __iter__(self):
        product_ids = {
            item["product_id"]
            for item in self.cart.values()
        }

        products = Product.objects.filter(id__in=product_ids)
        products_dict = {
            str(product.id): product
            for product in products
        }

        for item_key, item in self.cart.items():
            product = products_dict.get(item["product_id"])

            if product is None:
                continue

            quantity = item["quantity"]
            price = product.price

            available_sizes = [
                value.strip()
                for value in product.sizes.split(",")
                if value.strip()
            ]

            yield {
                "key": item_key,
                "product": product,
                "quantity": quantity,
                "size": item["size"],
                "sizes": available_sizes,
                "color": item["color"],
                "price": price,
                "total_price": price * quantity,
            }

    def __len__(self):
        return sum(
            item["quantity"]
            for item in self.cart.values()
        )

    def get_total_price(self):
        total = Decimal("0.000")

        for item in self:
            total += item["total_price"]

        return total
