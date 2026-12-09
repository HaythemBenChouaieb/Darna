from django.contrib.auth import views as auth_views
from django.urls import path
from . import views

urlpatterns = [
    path("", views.home, name="home"),

    path("accounts/signup/", views.signup, name="signup"),

    path(
    "accounts/login/",
    auth_views.LoginView.as_view(
        template_name="registration/login.html"
    ),
    name="login"
),

path(
    "accounts/logout/",
    auth_views.LogoutView.as_view(),
    name="logout"
),

path(
    "accounts/password-reset/",
    auth_views.PasswordResetView.as_view(
        template_name="registration/password_reset_form.html",
        email_template_name="registration/password_reset_email.html",
        subject_template_name="registration/password_reset_subject.txt",
        success_url="/accounts/password-reset/done/"
    ),
    name="password_reset"
),

path(
    "accounts/password-reset/done/",
    auth_views.PasswordResetDoneView.as_view(
        template_name="registration/password_reset_done.html"
    ),
    name="password_reset_done"
),

path(
    "accounts/reset/<uidb64>/<token>/",
    auth_views.PasswordResetConfirmView.as_view(
        template_name="registration/password_reset_confirm.html"
    ),
    name="password_reset_confirm"
),

path(
    "accounts/reset/done/",
    auth_views.PasswordResetCompleteView.as_view(
        template_name="registration/password_reset_complete.html"
    ),
    name="password_reset_complete"
),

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
