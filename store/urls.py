
from django.urls import path
from . import views

urlpatterns = [
    path("", views.home, name="home"),

    path(
        "product/<int:product_id>/",
        views.product_detail,
        name="product_detail"
    ),

    path(
        "cart/",
        views.cart_detail,
        name="cart_detail"
    ),

    path(
        "cart/add/<int:product_id>/",
        views.cart_add,
        name="cart_add"
    ),

    path(
        "cart/remove/<str:item_key>/",
        views.cart_remove,
        name="cart_remove"
    ),

    path(
        "cart/update-size/<str:item_key>/",
        views.cart_update_size,
        name="cart_update_size"
    ),

        path(
        "checkout/",
        views.checkout,
        name="checkout"
    ),


   path(
        "order-success/<int:order_id>/",
        views.order_success,
        name="order_success"
    ),

        path(
        "payment/card/<int:order_id>/",
        views.card_payment,
        name="card_payment"
    ),

    path(
        "payment/return/<int:order_id>/",
        views.card_return,
        name="card_return"
    ),

    path(
        "payment/notification/",
        views.payment_notification,
        name="payment_notification"
    ),

]
