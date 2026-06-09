"""Signaux : maintien d'un profil pour chaque utilisateur."""

from django.contrib.auth.models import User
from django.db.models.signals import post_save
from django.dispatch import receiver

from .models import Profil


@receiver(post_save, sender=User)
def creer_profil_utilisateur(sender, instance, created, **kwargs):
    """Crée automatiquement un profil à la création d'un utilisateur."""
    if created:
        Profil.objects.get_or_create(user=instance)
