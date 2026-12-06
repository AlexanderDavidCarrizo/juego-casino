from django.urls import path

from . import views


app_name = "accounts"

urlpatterns = [
    path("login/", views.CasinoLoginView.as_view(), name="login"),
    path("logout/", views.post_logout, name="logout"),
    path("", views.account_home, name="home"),
    path("player/", views.player_home, name="player_home"),
    path("users/new/", views.account_create, name="create"),
    path("users/<int:pk>/edit/", views.account_update, name="update"),
    path("users/<int:pk>/deactivate/", views.account_deactivate, name="deactivate"),
    path("profile/", views.profile, name="profile"),
    path("password/", views.CasinoPasswordChangeView.as_view(), name="password_change"),
]
