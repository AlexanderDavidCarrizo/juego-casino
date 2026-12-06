from django.urls import path

from . import views


app_name = "requests_manager"

urlpatterns = [
    path("", views.my_requests, name="mine"),
    path("deposits/new/", views.create_deposit, name="create_deposit"),
    path("withdrawals/new/", views.create_withdrawal, name="create_withdrawal"),
    path("manage/", views.manage_requests, name="manage"),
    path("manage/deposits/<uuid:pk>/", views.review_deposit, name="review_deposit"),
    path("manage/withdrawals/<uuid:pk>/", views.review_withdrawal, name="review_withdrawal"),
    path("deposits/<uuid:pk>/cancel/", views.cancel_deposit, name="cancel_deposit"),
    path("withdrawals/<uuid:pk>/cancel/", views.cancel_withdrawal, name="cancel_withdrawal"),
]
