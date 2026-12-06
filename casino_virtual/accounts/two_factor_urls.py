from django.urls import path
from two_factor.urls import urlpatterns as package_urls

from .views import CasinoLoginView


app_name = "two_factor"
package_patterns, _ = package_urls
urlpatterns = [
    path("account/login/", CasinoLoginView.as_view(), name="login"),
]
urlpatterns.extend(pattern for pattern in package_patterns if pattern.name != "login")
