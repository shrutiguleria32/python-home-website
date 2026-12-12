import json
import stripe
from django.conf import settings
from django.contrib import messages
from django.contrib.auth import authenticate, login, logout
from django.contrib.auth.decorators import login_required
from django.contrib.auth.forms import UserCreationForm
from django.core.exceptions import ValidationError
from django.core.validators import validate_email
from django.http import JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_POST

from .models import Customer, Order, OrderItem, Payment, Product, Shippingaddress


def home(request):
    query = request.GET.get("q")
    prds = Product.objects.all().order_by("-date_added")
    if query:
        prds = prds.filter(title__icontains=query)
    return render(request, "store/home.html", {"prds": prds})


def product_detail(request, pk):
    product = get_object_or_404(Product, pk=pk)
    return render(request, "store/product_detail.html", {"product": product})


def signup(request):
    if request.method == "POST":
        form = UserCreationForm(request.POST)
        if form.is_valid():
            form.save()
            return redirect("store:login")
    else:
        form = UserCreationForm()
    return render(request, "registration/signup.html", {"form": form})


def login_view(request):
    if request.user.is_authenticated:
        return redirect("store:home")

    if request.method == "POST":
        username = request.POST.get("username", "").strip()
        password = request.POST.get("password", "")
        user = authenticate(request, username=username, password=password)
        if user is not None:
            login(request, user)
            return redirect("store:home")
        messages.error(request, "Invalid username or password.")

    return render(request, "registration/login.html")


def logout_view(request):
    logout(request)
    return redirect("store:home")


def add_to_cart(request, product_id):
    product = get_object_or_404(Product, id=product_id)
    cart = request.session.get("cart", {})
    key = str(product.id)

    product_name = getattr(product, "title", None) or getattr(product, "name", "Item")
    image_url = product.image.url if getattr(product, "image", None) else ""

    if key in cart and isinstance(cart[key], dict):
        cart[key]["quantity"] = int(cart[key].get("quantity", 0)) + 1
    else:
        cart[key] = {
            "title": product_name,
            "price": float(product.price),
            "quantity": 1,
            "image": image_url,
        }

    request.session["cart"] = cart
    request.session.modified = True
    return redirect("store:cart")


def cart_view(request):
    cart = request.session.get("cart", {})
    cart_items = []
    total_price = 0.0
    total_qty = 0

    if isinstance(cart, dict):
        for product_id, item in cart.items():
            if isinstance(item, dict):
                price = float(item.get("price", 0))
                quantity = int(item.get("quantity", 0))
                title = item.get("title") or item.get("name", "Item")
                image = item.get("image", "")
            else:
                product = Product.objects.filter(pk=product_id).first()
                if not product:
                    continue
                price = float(product.price)
                quantity = int(item)
                title = product.title
                image = product.image.url if product.image else ""

            line_total = price * quantity
            total_price += line_total
            total_qty += quantity

            cart_items.append({
                "id": product_id,
                "title": title,
                "price": price,
                "quantity": quantity,
                "image": image,
                "line_total": line_total,
            })

    context = {
        "cart_items": cart_items,
        "total_price": total_price,
        "total_qty": total_qty,
    }
    return render(request, "store/cart.html", context)


def updatecart(request):
    if request.method == "POST":
        product_id = str(request.POST.get("product_id", ""))
        cart = request.session.get("cart", {})

        if "btndel" in request.POST:
            cart.pop(product_id, None)
        elif "btnupd" in request.POST:
            qty_str = request.POST.get(f"txt{product_id}")
            try:
                qty = max(1, int(qty_str))
            except (TypeError, ValueError):
                qty = 1

            if isinstance(cart.get(product_id), dict):
                cart[product_id]["quantity"] = qty
            else:
                cart[product_id] = qty

        request.session["cart"] = cart
        request.session.modified = True

    return redirect("store:cart")


@login_required(login_url="store:login")
def checkout_view(request):
    customer, _ = Customer.objects.get_or_create(
        user=request.user,
        defaults={
            "first_name": request.user.first_name or request.user.username,
            "last_name": request.user.last_name or "",
            "email": request.user.email or f"{request.user.username}@example.com",
            "phone_number": 0,
        },
    )

    session_cart = request.session.get("cart") or {}
    items = []
    total_amount = 0.0

    if isinstance(session_cart, dict):
        for product_id, item_data in session_cart.items():
            try:
                product = Product.objects.get(pk=int(product_id))
                if isinstance(item_data, dict):
                    qty_int = int(item_data.get("quantity", 1))
                    unit_price = float(item_data.get("price", product.price))
                else:
                    qty_int = int(item_data)
                    unit_price = float(product.price)

                if qty_int <= 0:
                    continue

                line_total = unit_price * qty_int
                total_amount += line_total
                items.append({
                    "product": product,
                    "quantity": qty_int,
                    "line_total": line_total,
                })
            except (Product.DoesNotExist, ValueError, TypeError):
                continue

    if request.method == "POST":
        if not items:
            return redirect("store:home")

        first_name = (
            request.POST.get("first_name", "").strip()
            or customer.first_name
            or request.user.username
        )
        last_name = request.POST.get("last_name", "").strip() or customer.last_name
        email = (
            request.POST.get("email", "").strip()
            or customer.email
            or request.user.email
        )
        phone_raw = request.POST.get("phone_number", "").strip()
        address = request.POST.get("address", "").strip()
        city = request.POST.get("city", "").strip()
        state = request.POST.get("state", "").strip()
        zipcode_raw = request.POST.get("zipcode", "").strip()

        payment_method = request.POST.get("payment_method", "COD").strip()
        if "submit_cod" in request.POST:
            payment_method = "COD"
        elif "submit_gpay" in request.POST:
            payment_method = "GPAY"

        if payment_method not in ("COD", "GPAY", "UPI", "CARD"):
            payment_method = "COD"

        if payment_method == "COD" and not (address and city and state and zipcode_raw):
            messages.error(
                request,
                "Please fill in Delivery Address, City, State, and Zipcode for Cash on Delivery.",
            )
            return render(
                request,
                "store/checkout.html",
                {
                    "customer": customer,
                    "items": items,
                    "total_amount": total_amount,
                    "payment_completed": False,
                },
            )

        customer.first_name = first_name
        customer.last_name = last_name
        customer.email = email
        if phone_raw.isdigit():
            customer.phone_number = int(phone_raw)
        customer.save()

        order = Order.objects.create(
            customer=customer,
            completed=True,
            shipping_status=False,
        )

        for item in items:
            OrderItem.objects.create(
                order=order,
                product=item["product"],
                quantity=item["quantity"],
            )

        shipping = Shippingaddress.objects.create(
            order=order,
            customer=customer,
            address=address or "N/A",
            city=city or "N/A",
            state=state or "N/A",
            zipcode=int(zipcode_raw) if zipcode_raw.isdigit() else 0,
        )

        payment = Payment.objects.create(
            customer=customer,
            order=order,
            method=payment_method,
            amount=total_amount,
            paid=(payment_method != "COD"),
        )

        request.session["cart"] = {}
        request.session.modified = True

        return render(
            request,
            "store/thsnkyou.html",
            {
                "order_id": order.id,
                "order": order,
                "customer": customer,
                "shipping": shipping,
                "payment": payment,
                "items": items,
                "total_amount": total_amount,
                "payment_method": payment_method,
                "payment_completed": True,
            },
        )

    context = {
        "customer": customer,
        "items": items,
        "total_amount": total_amount,
        "payment_completed": False,
    }
    return render(request, "store/checkout.html", context)

def second_view(request):
    return render(request, "store/home.html")


def stripe_config(request):
    return JsonResponse({"publicKey": settings.STRIPE_PUBLISHABLE_KEY})


def after_thankyou_view(request):
    product_id = request.GET.get("product_id")
    if product_id and product_id.isdigit():
        return redirect("store:product_detail", pk=int(product_id))

    product = Product.objects.first()
    return render(request, "store/after_thankyou.html", {"product": product})

@login_required
@require_POST
def create_checkout_session(request):
    stripe.api_key = settings.STRIPE_SECRET_KEY

    try:
        data = json.loads(request.body.decode("utf-8"))
    except json.JSONDecodeError:
        return JsonResponse({"error": "Invalid JSON payload."}, status=400)

    session_cart = request.session.get("cart") or {}
    if not isinstance(session_cart, dict) or not session_cart:
        return JsonResponse({"error": "Your cart is empty."}, status=400)

    customer, _ = Customer.objects.get_or_create(
        user=request.user,
        defaults={
            "first_name": request.user.first_name or request.user.username,
            "last_name": request.user.last_name or "",
            "email": "",
            "phone_number": 0,
        },
    )

    posted_email = (data.get("email") or "").strip()
    candidate_email = (
        posted_email
        or (customer.email or "").strip()
        or (request.user.email or "").strip()
    )

    try:
        validate_email(candidate_email)
        valid_email = candidate_email
        if customer.email != valid_email:
            customer.email = valid_email
            customer.save(update_fields=["email"])
    except ValidationError:
        valid_email = None

    address = (data.get("address") or "").strip()
    city = (data.get("city") or "").strip()
    state = (data.get("state") or "").strip()
    zipcode_raw = (data.get("zipcode") or "").strip()

    if not address or not city or not state or not zipcode_raw:
        return JsonResponse({"error": "Please fill in all delivery address fields."}, status=400)

    try:
        zipcode = int(zipcode_raw)
    except ValueError:
        return JsonResponse({"error": "Zipcode must be a valid number."}, status=400)

    parsed_items = []
    line_items = []
    total_amount = 0.0

    for product_id, item_data in session_cart.items():
        try:
            product = Product.objects.get(pk=int(product_id))
            if isinstance(item_data, dict):
                qty = int(item_data.get("quantity", 1))
                unit_price = float(item_data.get("price", product.price))
            else:
                qty = int(item_data)
                unit_price = float(product.price)

            if qty <= 0:
                continue

            total_amount += unit_price * qty
            parsed_items.append((product, qty))

            line_items.append({
                "price_data": {
                    "currency": "usd",
                    "unit_amount": int(round(unit_price * 100)),
                    "product_data": {
                        "name": product.title,
                    },
                },
                "quantity": qty,
            })
        except (Product.DoesNotExist, ValueError, TypeError):
            continue

    if not parsed_items:
        return JsonResponse({"error": "Your cart is empty."}, status=400)

    order = Order.objects.create(
        customer=customer,
        completed=False,
        shipping_status=False,
    )

    for product, qty in parsed_items:
        OrderItem.objects.create(
            order=order,
            product=product,
            quantity=qty,
        )

    Shippingaddress.objects.create(
        order=order,
        customer=customer,
        address=address,
        city=city,
        state=state,
        zipcode=zipcode,
    )

    payment = Payment.objects.create(
        customer=customer,
        order=order,
        method="CARD",
        amount=total_amount,
        paid=False,
    )

    domain_url = request.build_absolute_uri("/")[:-1]

    try:
        session_kwargs = {
            "allowed_payment_method_types": ["card"],
            "mode": "payment",
            "line_items": line_items,
            "metadata": {
                "order_id": str(order.id),
                "payment_id": str(payment.id),
                "customer_id": str(customer.id),
            },
            "success_url": (
                f"{domain_url}/stripe/success/"
                f"?session_id={{CHECKOUT_SESSION_ID}}&order_id={order.id}&payment_id={payment.id}"
            ),
            "cancel_url": f"{domain_url}/checkout/",
        }
        if valid_email:
            session_kwargs["customer_email"] = valid_email

        checkout_session = stripe.checkout.Session.create(**session_kwargs)
        return JsonResponse({"sessionId": checkout_session.id, "url": checkout_session.url})
    except Exception as e:
        print("STRIPE SESSION ERROR:", e)
        return JsonResponse({"error": str(e)}, status=400)


@login_required
def stripe_success(request):
    stripe.api_key = settings.STRIPE_SECRET_KEY
    session_id = request.GET.get("session_id")
    order_id = request.GET.get("order_id")
    payment_id = request.GET.get("payment_id")

    if not session_id:
        return redirect("store:checkout")

    try:
        session = stripe.checkout.Session.retrieve(session_id)
        if session.payment_status == "paid":
            if order_id:
                order = get_object_or_404(Order, id=order_id)
                order.completed = True
                order.save(update_fields=["completed"])
            if payment_id:
                payment = get_object_or_404(Payment, id=payment_id)
                payment.paid = True
                payment.save(update_fields=["paid"])

            request.session["cart"] = {}
            request.session.modified = True
            return render(
                request,
                "store/thsnkyou.html",
                {"order_id": order_id, "payment_completed": True},
            )
    except Exception as e:
        print("STRIPE SUCCESS VERIFY ERROR:", e)

    return redirect("store:checkout")

from decimal import Decimal, InvalidOperation
from urllib.parse import quote
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.db import transaction
from django.db.models import Q
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse


def _format_upi_amount(value):
    if value is None:
        return Decimal("0.00"), "0.00"
    try:
        dec_val = Decimal(str(value)).quantize(Decimal("0.01"))
    except (InvalidOperation, ValueError):
        dec_val = Decimal("0.00")
    return dec_val, f"{dec_val:.2f}"


@login_required
def gpay_checkout(request, order_id):
    order = get_object_or_404(
        Order.objects.select_related("customer", "customer__user"),
        Q(id=order_id) & (Q(customer__user=request.user) | Q(customer__user__isnull=True)),
    )
    payment = Payment.objects.filter(order=order).order_by("-id").first()

    upi_id = "yourname@okaxis"
    payee_name = "FOODS Store"
    raw_amount, amount = _format_upi_amount(payment.amount if payment else None)

    upi_link = (
        f"upi://pay?pa={quote(upi_id)}"
        f"&pn={quote(payee_name)}"
        f"&am={quote(amount)}"
        f"&cu=INR"
        f"&tn={quote(f'Order {order.id}')}"
    )

    if request.method == "POST":
        with transaction.atomic():
            if payment:
                payment.method = "GPAY"
                payment.amount = raw_amount
                payment.paid = True
                payment.save(update_fields=["method", "amount", "paid"])
            else:
                Payment.objects.create(
                    customer=order.customer,
                    order=order,
                    method="GPAY",
                    amount=raw_amount,
                    paid=True,
                )

            order.completed = True
            order.save(update_fields=["completed"])

        request.session["cart"] = {}
        request.session["gpay_order_id"] = order.id
        request.session["payment_completed"] = True
        request.session.modified = True

        messages.success(request, f"Google Pay payment confirmed for Order #{order.id}.")
        checkout_url = reverse("store:checkout")
        return redirect(f"{checkout_url}?order_id={order.id}&completed=1")

    return render(
        request,
        "store/gpay_payment.html",
        {
            "order": order,
            "payment": payment,
            "upi_id": upi_id,
            "payee_name": payee_name,
            "amount": amount,
            "upi_link": upi_link,
        },
    )



from django.http import HttpResponse
from django.shortcuts import redirect
from django.urls import NoReverseMatch, reverse


def _resolve_url(candidates, fallback="/"):
    for name in candidates:
        try:
            return reverse(name)
        except NoReverseMatch:
            continue
    return fallback


def after_thankyou_view(request):
    product_id = request.GET.get("product_id")
    if product_id and product_id.isdigit():
        return redirect("store:product_detail", pk=int(product_id))

    product = Product.objects.first()
    register_url = _resolve_url(["store:signup", "store:register", "signup", "register"])
    login_url = _resolve_url(["store:login", "login"])

    if product:
        detail_url = reverse("store:product_detail", args=[product.pk])
        product_option = f"""
            <a href="{detail_url}"
               style="display:block; padding:12px; margin-top:12px; background:#0d6efd; color:#fff; text-decoration:none; border-radius:6px; font-weight:600;">
                Product Detail ({product.title})
            </a>
        """
    else:
        after_url = reverse("store:after_thankyou")
        product_option = f"""
            <form method="GET" action="{after_url}" style="margin-top:12px; display:flex; gap:8px;">
                <input type="number" name="product_id" min="1" placeholder="Enter Product ID" required
                       style="flex:1; padding:10px; border:1px solid #ccc; border-radius:6px;">
                <button type="submit"
                        style="padding:10px 16px; background:#0d6efd; color:#fff; border:none; border-radius:6px; font-weight:600; cursor:pointer;">
                    Product Detail
                </button>
            </form>
        """

    html = f"""
    <!DOCTYPE html>
    <html lang="en">
    <head>
        <meta charset="UTF-8">
        <meta name="viewport" content="width=device-width, initial-scale=1.0">
        <title>Register, Login & Product Detail</title>
    </head>
    <body style="font-family: Arial, sans-serif; background:#f8f9fa; display:flex; justify-content:center; align-items:center; min-height:100vh; margin:0;">
        <div style="background:#fff; padding:32px; border-radius:10px; box-shadow:0 4px 16px rgba(0,0,0,0.08); width:100%; max-width:420px; text-align:center;">
            <h2 style="margin-top:0; margin-bottom:24px;">Choose an Option</h2>
            <a href="{register_url}"
               style="display:block; padding:12px; margin-bottom:12px; border:2px solid #0d6efd; color:#0d6efd; text-decoration:none; border-radius:6px; font-weight:600;">
                Register
            </a>
            <a href="{login_url}"
               style="display:block; padding:12px; background:#198754; color:#fff; text-decoration:none; border-radius:6px; font-weight:600;">
                Login
            </a>
            {product_option}
        </div>
    </body>
    </html>
    """
    return HttpResponse(html)