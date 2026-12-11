from django.contrib import admin
from .models import  Product,Customer,Order,OrderItem,Payment,Shippingaddress
from .models import Product

admin.site.register(Product)
# Register your models here.
admin.site.register(Customer)
admin.site.register(Order)
admin.site.register(OrderItem)
admin.site.register(Payment)
admin.site.register(Shippingaddress)