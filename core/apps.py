from django.apps import AppConfig


class CoreConfig(AppConfig):
    default_auto_field = "django.db.models.BigAutoField"
    name = "core"
    verbose_name = "Primes de garde"

    def ready(self):
        # Branche les signaux (création automatique du profil utilisateur).
        from . import signals  # noqa: F401
