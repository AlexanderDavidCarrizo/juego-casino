from django.contrib.auth.models import AbstractUser


class User(AbstractUser):
    """Usuario base del proyecto; los roles de negocio se incorporan en etapa 2."""

