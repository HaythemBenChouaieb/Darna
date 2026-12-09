import json
import logging

from django.http import HttpResponse, HttpResponseForbidden
from django.views.decorators.csrf import csrf_exempt
from .payment import sign_payload, process_notification, release_reservation
import uuid
from datetime import timedelta
from django.utils import timezone
from django.conf import settings
from decimal import Decimal
from django.shortcuts import render, get_object_or_404, redirect
from django.db import transaction
from django.contrib import messages
from django.core.mail import send_mail
from django.utils.html import escape
from django.views.decorators.http import require_POST

from .models import Category, Product, Order, OrderItem
from .cart import Cart


def home(request):
    categories = Category.objects.all().order_by("name")

    products = (
        Product.objects
        .filter(available=True, stock__gt=0)
        .select_related("category")
        .order_by("-created_at")
    )

    context = {
        "categories": categories,
        "products": products,
        "cart_count": len(Cart(request)),
    }

    return render(request, "store/home.html", context)


def product_detail(request, product_id):
    product = get_object_or_404(
        Product,
        id=product_id,
        available=True
    )

    context = {
        "product": product,
        "sizes": [
            item.strip()
            for item in product.sizes.split(",")
            if item.strip()
        ],
        "colors": [
            item.strip()
            for item in product.colors.split(",")
            if item.strip()
        ],
        "cart_count": len(Cart(request)),
    }

    return render(request, "store/product_detail.html", context)


@require_POST
def cart_add(request, product_id):
    product = get_object_or_404(
        Product,
        id=product_id,
        available=True
    )

    try:
        quantity = int(request.POST.get("quantity", 1))
        size = request.POST.get("size", "").strip()
        color = request.POST.get("color", "").strip()

        if quantity < 1:
            raise ValueError

        cart = Cart(request)
        cart.add(
            product=product,
            quantity=quantity,
            size=size,
            color=color,
        )

        messages.success(request, "Produit ajouté au panier.")

    except ValueError:
        messages.error(request, "Quantité ou stock invalide.")

    return redirect("product_detail", product_id=product.id)



def cart_detail(request):
    cart = Cart(request)

    cart_items = []

    for item in cart:
        item["sizes"] = [
            size.strip()
            for size in item["product"].sizes.split(",")
            if size.strip()
        ]

        cart_items.append(item)

    return render(
        request,
        "store/cart/detail.html",
        {
            "cart": cart,
            "cart_items": cart_items,
            "cart_count": len(cart),
        }
    )




@require_POST
def cart_update_size(request, item_key):
    cart = Cart(request)
    new_size = request.POST.get("size", "").strip()

    try:
        cart.update_size(item_key, new_size)
        messages.success(request, "Taille modifiée avec succès.")
    except (ValueError, Product.DoesNotExist):
        messages.error(request, "Impossible de modifier la taille.")

    return redirect("cart_detail")

def cart_remove(request, item_key):
    cart = Cart(request)
    cart.remove(item_key)

    messages.success(request, "Produit supprimé du panier.")

    return redirect("cart_detail")


def checkout(request):
    cart = Cart(request)

    if len(cart) == 0:
        messages.error(request, "Votre panier est vide.")
        return redirect("cart_detail")

    if request.method == "POST":
        first_name = request.POST.get("first_name", "").strip()
        last_name = request.POST.get("last_name", "").strip()
        email = request.POST.get("email", "").strip()
        phone = request.POST.get("phone", "").strip()
        address = request.POST.get("address", "").strip()
        city = request.POST.get("city", "").strip()
        postal_code = request.POST.get("postal_code", "").strip()

        payment_method = request.POST.get("payment_method", "cash")

        if payment_method not in ("cash", "card"):
            messages.error(request, "Mode de paiement invalide.")
            return redirect("checkout")

        if payment_method == "card" and not settings.PAYMENT_SIMULATION_SECRET:
            messages.error(request, "Le paiement par carte est indisponible.")
            return redirect("checkout")
        if not all([first_name, last_name, email, phone, address, city]):
            messages.error(request, "Veuillez remplir tous les champs obligatoires.")
            return redirect("checkout")

        try:
            with transaction.atomic():
                prepared_items = []
                total_price = Decimal("0.000")

                locked_products = {}
                requested_quantities = {}

                for item in cart:
                    product_id = item["product"].id

                    if product_id not in locked_products:
                        locked_products[product_id] = (
                            Product.objects.select_for_update().get(
                                id=product_id
                            )
                        )

                    product = locked_products[product_id]
                    quantity = item["quantity"]

                    requested_quantities[product_id] = (
                        requested_quantities.get(product_id, 0) + quantity
                    )

                    prepared_items.append((product, item))
                    total_price += product.price * quantity

                for product_id, quantity in requested_quantities.items():
                    product = locked_products[product_id]

                    if not product.available or quantity > product.stock:
                        raise ValueError("Stock insuffisant pour un produit.")

                is_card = payment_method == "card"

                order = Order.objects.create(
                    first_name=first_name,
                    last_name=last_name,
                    email=email,
                    phone=phone,
                    address=address,
                    city=city,
                    postal_code=postal_code,
                    payment_method=payment_method,
                    payment_status="pending",
                    stock_status="reserved",
                    status="validated" if is_card else "awaiting_confirmation",
                    total_price=total_price,
                    payment_reference=uuid.uuid4().hex if is_card else None,
                    reservation_expires_at=(
                    timezone.now() + timedelta(minutes=15) if is_card else None
                    ),
                    )

                for product, item in prepared_items:
                    OrderItem.objects.create(
                        order=order,
                        product=product,
                        product_name=product.name,
                        price=product.price,
                        quantity=item["quantity"],
                        size=item["size"],
                        color=item["color"],
                    )

                for product_id, quantity in requested_quantities.items():
                    product = locked_products[product_id]
                    product.stock -= quantity
                    product.save(update_fields=["stock"])


            if is_card:
                cart.clear()
                request.session["pending_card_order_id"] = order.id
                return redirect("card_payment", order_id=order.id)

            email_subject = f"Confirmation de votre commande Darna #{order.id}"

            items_html = ""
            items_text = ""

            for item in order.items.all():
                items_html += f"""
                <tr>
                    <td style="padding:14px;border-bottom:1px solid #eee;">
                        {escape(item.product_name)}
                    </td>
                    <td style="padding:14px;text-align:center;border-bottom:1px solid #eee;">
                        {item.quantity}
                    </td>
                    <td style="padding:14px;text-align:right;border-bottom:1px solid #eee;">
                        {item.price} TND
                    </td>
                </tr>
                """

                items_text += (
                    f"- {item.product_name} | "
                    f"Quantity: {item.quantity} | "
                    f"Price: {item.price} TND\n"
                )

            customer_name = escape(order.first_name)
            customer_address = escape(order.address)
            customer_city = escape(order.city)
            customer_phone = escape(order.phone)

            html_message = f"""
            <!DOCTYPE html>
            <html lang="fr">
            <head>
                <meta charset="UTF-8">
                <meta name="viewport" content="width=device-width, initial-scale=1.0">
                <title>Confirmation Darna</title>
            </head>
            <body style="margin:0;padding:30px 10px;background:#f5f2e9;font-family:Arial,sans-serif;color:#333;">

                <div style="max-width:620px;margin:auto;background:#ffffff;border-radius:12px;overflow:hidden;">

                    <div style="background:#173f35;padding:30px;text-align:center;">
                        <h1 style="color:#d6b56d;margin:0;font-size:34px;letter-spacing:3px;">
                            DARNA
                        </h1>
                        <p style="color:#ffffff;margin:10px 0 0;">
                            L'élégance de la tradition
                        </p>
                    </div>

                    <div style="padding:30px;">

                        <h2 style="color:#173f35;">Merci pour votre commande !</h2>

                        <p>Bonjour {customer_name},</p>

                        <p>
                            Nous avons bien reçu votre commande.
                            Merci d'avoir choisi Darna !
                        </p>

                        <div style="background:#f5f2e9;padding:18px;border-radius:8px;margin:25px 0;">
                            <p style="margin:0;color:#666;">Numéro de commande</p>
                            <h2 style="margin:8px 0;color:#173f35;">#{order.id}</h2>
                        </div>

                        <h3 style="color:#173f35;">Détails de votre commande</h3>

                        <table style="width:100%;border-collapse:collapse;font-size:14px;">
                            <thead>
                                <tr style="background:#173f35;color:#ffffff;">
                                    <th style="padding:14px;text-align:left;">Produit</th>
                                    <th style="padding:14px;">Qté</th>
                                    <th style="padding:14px;text-align:right;">Prix</th>
                                </tr>
                            </thead>
                            <tbody>
                                {items_html}
                            </tbody>
                        </table>

                        <div style="text-align:right;padding:20px 0;">
                            <span style="color:#666;">Total à payer</span>
                            <h2 style="color:#b08b45;margin:8px 0;">
                                {order.total_price} TND
                            </h2>
                        </div>

                        <div style="background:#f5f2e9;padding:20px;border-radius:8px;">
                            <h3 style="margin-top:0;color:#173f35;">Livraison</h3>
                            <p style="margin:6px 0;">{customer_name}</p>
                            <p style="margin:6px 0;">{customer_address}</p>
                            <p style="margin:6px 0;">{customer_city}</p>
                            <p style="margin:6px 0;">Téléphone : {customer_phone}</p>
                            <p style="margin:6px 0;">Paiement à la livraison</p>
                        </div>

                        <p style="margin-top:30px;">
                            Merci pour votre confiance.
                        </p>

                        <p style="color:#173f35;font-weight:bold;">
                            L'équipe Darna
                        </p>

                    </div>

                    <div style="background:#173f35;padding:20px;text-align:center;color:#ffffff;font-size:12px;">
                        © Darna - Tous droits réservés
                    </div>

                </div>
            </body>
            </html>
            """

            plain_message = f"""
Bonjour {order.first_name},

Merci pour votre commande chez Darna !

Commande : #{order.id}

Produits :
{items_text}

Total : {order.total_price} TND
Paiement : Paiement à la livraison

Adresse : {order.address}, {order.city}
Téléphone : {order.phone}

L'équipe Darna
"""

            try:
                send_mail(
                    email_subject,
                    plain_message,
                    None,
                    [order.email],
                    fail_silently=False,
                    html_message=html_message,
                )
            except Exception as e:
                print(f"Email sending error: {e}")

            cart.clear()

            messages.success(
                request,
                "Votre commande a été reçue. Elle est en attente de confirmation."
            )

            return redirect("order_success", order_id=order.id)

        except (ValueError, Product.DoesNotExist):
            messages.error(request, "Stock insuffisant. Veuillez verifier votre panier.")
            return redirect("cart_detail")

    cart_items = list(cart)

    return render(
        request,
        "store/checkout.html",
        {
            "cart": cart,
            "cart_items": cart_items,
            "cart_count": len(cart),
        }
    )


def order_success(request, order_id):
    order = get_object_or_404(Order, id=order_id)

    return render(
        request,
        "store/order_success.html",
        {
            "order": order,
        }
    )


def card_payment(request, order_id):
    order = get_object_or_404(Order, id=order_id)

    if request.session.get("pending_card_order_id") != order.id:
        return HttpResponseForbidden("Accès refusé.")

    if order.payment_method != "card":
        return HttpResponseForbidden("Méthode de paiement invalide.")

    if request.method == "POST":
        decision = request.POST.get("decision")

        if decision == "accept":
            payload = {
                "reference": order.payment_reference,
                "amount": str(order.total_price),
                "currency": "TND",
                "status": "accepted",
            }

            body = json.dumps(
                payload,
                sort_keys=True,
                separators=(",", ":")
            ).encode("utf-8")

            signature = sign_payload(payload)
            success, result = process_notification(body, signature)

            if success:
                messages.success(request, "Paiement de test accepté.")
            else:
                messages.error(request, "Paiement non confirmé.")

        elif decision in ("decline", "abandon"):
            with transaction.atomic():
                locked_order = Order.objects.select_for_update().get(
                    pk=order.id
                )

                if (
                    locked_order.payment_status == "pending"
                    and locked_order.stock_status == "reserved"
                ):
                    release_reservation(locked_order)
                    locked_order.status = (
                        "cancelled" if decision == "decline" else "expired"
                    )
                    locked_order.payment_status = "failed"
                    locked_order.save(update_fields=[
                        "status",
                        "payment_status",
                        "stock_status",
                    ])

            messages.warning(request, "Paiement non effectué.")

        return redirect("card_return", order_id=order.id)

    return render(
        request,
        "store/card_payment.html",
        {"order": order}
    )


def card_return(request, order_id):
    order = get_object_or_404(Order, id=order_id)

    if request.session.get("pending_card_order_id") != order.id:
        return HttpResponseForbidden("Accès refusé.")

    return render(
        request,
        "store/card_return.html",
        {"order": order}
    )


@csrf_exempt
@require_POST
def payment_notification(request):
    signature = request.headers.get("X-Darna-Signature", "")

    success, result = process_notification(
        request.body,
        signature
    )

    if not success:
        logging.warning("Payment notification rejected: %s", result)
        return HttpResponse(status=400)

    return HttpResponse(status=200)




def signup(request):
    from django.contrib.auth import login
    from .forms import CustomerRegistrationForm

    if request.user.is_authenticated:
        return redirect("home")

    if request.method == "POST":
        form = CustomerRegistrationForm(request.POST)

        if form.is_valid():
            user = form.save()
            login(request, user)
            messages.success(
                request,
                "Votre compte a été créé avec succès."
            )
            return redirect("home")
    else:
        form = CustomerRegistrationForm()

    return render(
        request,
        "registration/signup.html",
        {"form": form}
    )
