
from django.contrib import admin, messages
from django.core.exceptions import ValidationError

from .models import Category, Product, Order, OrderItem
from . import services


@admin.register(Category)
class CategoryAdmin(admin.ModelAdmin):
    list_display = ("name", "created_at")
    search_fields = ("name",)


@admin.register(Product)
class ProductAdmin(admin.ModelAdmin):
    list_display = ("name", "category", "price", "stock", "available")
    list_filter = ("category", "available")
    search_fields = ("name", "description")


class OrderItemInline(admin.TabularInline):
    model = OrderItem
    extra = 0
    readonly_fields = ("product_name", "price", "quantity", "size", "color")


@admin.register(Order)
class OrderAdmin(admin.ModelAdmin):
    list_display = (
        "id",
        "first_name",
        "last_name",
        "phone",
        "city",
        "total_price",
        "payment_method",
        "status",
        "payment_status",
        "stock_status",
        "created_at",
    )

    list_filter = (
        "status",
        "payment_method",
        "payment_status",
        "stock_status",
        "created_at",
    )

    search_fields = ("first_name", "last_name", "phone", "email")
    readonly_fields = ("created_at",)
    inlines = [OrderItemInline]
    ordering = ("-created_at",)
    list_per_page = 20

    actions = [
        "confirm_selected_orders",
        "cancel_selected_orders",
        "ship_selected_orders",
        "deliver_selected_orders",
        "return_and_restock_orders",
        "return_without_restock_orders",
    ]

    def run_order_action(self, request, queryset, service_function, action_name):
        success_count = 0
        error_count = 0

        for order in queryset.iterator():
            try:
                service_function(order.id)
                success_count += 1

            except (ValidationError, Order.DoesNotExist) as error:
                error_count += 1

                if isinstance(error, ValidationError):
                    error_message = "; ".join(error.messages)
                else:
                    error_message = str(error)

                self.message_user(
                    request,
                    f"Order #{order.id}: {error_message}",
                    level=messages.ERROR,
                )

        if success_count:
            self.message_user(
                request,
                f"{action_name}: {success_count} order(s) processed.",
                level=messages.SUCCESS,
            )

        if error_count:
            self.message_user(
                request,
                f"{error_count} order(s) could not be processed.",
                level=messages.WARNING,
            )

    @admin.action(description="Confirm selected COD orders")
    def confirm_selected_orders(self, request, queryset):
        self.run_order_action(
            request, queryset, services.confirm_order, "Confirmed"
        )

    @admin.action(description="Cancel selected orders and release stock")
    def cancel_selected_orders(self, request, queryset):
        self.run_order_action(
            request, queryset, services.cancel_order, "Cancelled"
        )

    @admin.action(description="Ship selected COD orders")
    def ship_selected_orders(self, request, queryset):
        self.run_order_action(
            request, queryset, services.ship_order, "Shipped"
        )

    @admin.action(description="Deliver selected COD orders and collect payment")
    def deliver_selected_orders(self, request, queryset):
        self.run_order_action(
            request, queryset, services.deliver_order, "Delivered and collected"
        )

    @admin.action(description="Return selected orders and restock products")
    def return_and_restock_orders(self, request, queryset):
        self.run_order_action(
            request,
            queryset,
            lambda order_id: services.return_order(order_id, restock=True),
            "Returned and restocked",
        )

    @admin.action(description="Return selected orders without restocking")
    def return_without_restock_orders(self, request, queryset):
        self.run_order_action(
            request,
            queryset,
            lambda order_id: services.return_order(order_id, restock=False),
            "Returned without restocking",
        )
