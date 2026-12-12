from django.urls import path
from . import views

app_name = "store"

urlpatterns = [
    path("", views.home, name="home"),
    path("product/<int:pk>/", views.product_detail, name="product_detail"),
    path("register/", views.signup, name="register"),
    path("login/", views.login_view, name="login"),
    path("logout/", views.logout_view, name="logout"),
    path("stripe/config/", views.stripe_config, name="stripe_config"),
    path("create-checkout-session/", views.create_checkout_session, name="create_checkout_session"),
    path("stripe/success/", views.stripe_success, name="stripe_success"),
    path("cart/", views.cart_view, name="cart"),
    path("add-to-cart/<int:product_id>/", views.add_to_cart, name="add_to_cart"),
    path("updatecart/", views.updatecart, name="updatecart"),
path("gpay/<int:order_id>/", views.gpay_checkout, name="gpay_checkout"),
    path("checkout/", views.checkout_view, name="checkout"),
path("after-thankyou/", views.after_thankyou_view, name="after_thankyou"),
]