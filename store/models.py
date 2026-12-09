from django.utils import timezone
from django.db import models


class Category(models.Model):
    name = models.CharField(max_length=100, unique=True)
    description = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return self.name


class Product(models.Model):
    category = models.ForeignKey(
        Category,
        on_delete=models.PROTECT,
        related_name="products"
    )
    name = models.CharField(max_length=200)
    description = models.TextField()
    price = models.DecimalField(max_digits=10, decimal_places=3)
    stock = models.PositiveIntegerField(default=0)
    sizes = models.CharField(max_length=100, blank=True)
    colors = models.CharField(max_length=150, blank=True)
    image = models.ImageField(upload_to="products/", blank=True, null=True)
    available = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return self.name


class Order(models.Model):

    PAYMENT_METHODS = [
        ("cash", "Cash on Delivery"),
        ("card", "Card"),
    ]

    STATUS_CHOICES = [
        ("awaiting_confirmation", "À confirmer"),
        ("validated", "Validée"),
        ("paid", "Payée"),
        ("expired", "Expirée"),
        ("preparing", "En préparation"),
        ("shipped", "Expédiée"),
        ("delivered", "Livrée"),
        ("cancelled", "Annulée"),
        ("returned", "Retournée"),
    ]

    PAYMENT_STATUS_CHOICES = [
        ("pending", "À encaisser"),
        ("paid", "Encaissé"),
        ("failed", "Échoué"),
        ("refunded", "Remboursé"),
    ]

    STOCK_STATUS_CHOICES = [
        ("reserved", "Réservé"),
        ("committed", "Décompté définitivement"),
        ("released", "Libéré"),
    ]

    first_name = models.CharField(max_length=100)
    last_name = models.CharField(max_length=100)
    email = models.EmailField()
    phone = models.CharField(max_length=20)

    address = models.CharField(max_length=255)
    city = models.CharField(max_length=100)
    postal_code = models.CharField(max_length=20, blank=True)

    payment_method = models.CharField(
        max_length=20,
        choices=PAYMENT_METHODS,
        default="cash"
    )

    payment_status = models.CharField(
        max_length=20,
        choices=PAYMENT_STATUS_CHOICES,
        default="pending"
    )

    stock_status = models.CharField(
        max_length=20,
        choices=STOCK_STATUS_CHOICES,
        default="reserved"
    )

    status = models.CharField(
        max_length=30,
        choices=STATUS_CHOICES,
        default="awaiting_confirmation"
    )

    total_price = models.DecimalField(
        max_digits=10,
        decimal_places=3
    )

    payment_reference = models.CharField(
        max_length=100,
        unique=True,
        null=True,
        blank=True
    )

    reservation_expires_at = models.DateTimeField(
        null=True,
        blank=True
    )

    paid_at = models.DateTimeField(
        null=True,
        blank=True
    )

    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return f"Order #{self.id} - {self.first_name} {self.last_name}"


class OrderItem(models.Model):

    order = models.ForeignKey(
        Order,
        on_delete=models.CASCADE,
        related_name="items"
    )

    product = models.ForeignKey(
        Product,
        on_delete=models.SET_NULL,
        null=True
    )

    product_name = models.CharField(max_length=200)
    price = models.DecimalField(max_digits=10, decimal_places=3)
    quantity = models.PositiveIntegerField(default=1)

    size = models.CharField(max_length=50, blank=True)
    color = models.CharField(max_length=50, blank=True)

    def __str__(self):
        return f"{self.product_name} - Order #{self.order.id}"

    def get_total_price(self):
        return self.price * self.quantity
