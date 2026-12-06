from django.urls import path

from .views import audit_history


app_name = "audit"

urlpatterns = [path("", audit_history, name="history")]
