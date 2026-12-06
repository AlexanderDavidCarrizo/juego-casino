from django.db.models.signals import post_save
from django.dispatch import receiver

from accounts.models import User
from .models import Wallet


@receiver(post_save, sender=User)
def create_player_wallet(sender, instance, created, **kwargs):
    if created and instance.role == User.Role.PLAYER:
        Wallet.objects.get_or_create(owner=instance)
