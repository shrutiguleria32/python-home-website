from django.db import models

# Create your models here.
from django.contrib.auth.models import User

class Product(models.Model):
    title = models.CharField(max_length=100,null=False)
    description = models.TextField()
    price = models.FloatField()
    image = models.ImageField(null=True)
    date_added = models.DateField(auto_now_add=True)

    def __str__(self):
        return self.title


class Customer(models.Model):
    user = models.OneToOneField(User,on_delete=models.CASCADE)
    first_name = models.CharField(max_length=100)
    last_name = models.CharField(max_length=100)
    email = models.EmailField(max_length=100)
    phone_number = models.IntegerField()

    def __str__(self):
        return  self.user.username


class Order(models.Model):

    customer = models.ForeignKey(Customer,on_delete=models.CASCADE)

    shipping_status=models.BooleanField(default=False)
    date_ordered = models.DateField(auto_now_add=True)
    completed = models.BooleanField(default=False)


    def __str__(self):
        return self.customer.user.username

class OrderItem(models.Model):
    order = models.ForeignKey(Order,on_delete=models.CASCADE)
    product = models.ForeignKey(Product,on_delete=models.CASCADE)
    quantity = models.IntegerField()
    date_added = models.DateField(auto_now_add=True)

    def __str__(self):
        return self.product.title

class Shippingaddress(models.Model):
    order = models.ForeignKey(Order,on_delete=models.CASCADE)
    customer = models.ForeignKey(Customer,on_delete=models.CASCADE)
    address = models.TextField()
    city = models.CharField(max_length=100)
    state = models.CharField(max_length=100)
    zipcode = models.IntegerField()
    datecode = models.DateField(auto_now_add=True)

    def __str__(self):
        return self.customer.user.username
from django.db import models

PAYMENTCHOICES = (
    ("COD", "Cash on Delivery"),
    ("UPI", "UPI"),
    ("CARD", "Credit / Debit Card"),
)

class Payment(models.Model):
    customer = models.ForeignKey("Customer", on_delete=models.CASCADE, null=True, blank=True)
    order = models.ForeignKey("Order", on_delete=models.CASCADE, null=True, blank=True)
    method = models.CharField(max_length=20, choices=PAYMENTCHOICES, default="COD")
    amount = models.FloatField()
    paid = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return f"{self.get_method_display()} - {self.amount}"