from django.urls import path

from . import views


app_name = "wallets"

urlpatterns = [
    path("", views.my_wallet, name="mine"),
    path("users/<int:user_id>/", views.account_wallet, name="account"),
    path("users/<int:user_id>/adjust/", views.adjust_account_wallet, name="adjust"),
    path("ledger/", views.transaction_ledger, name="ledger"),
]
