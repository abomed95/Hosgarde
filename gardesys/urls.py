"""Configuration des URL du projet gardesys."""

from django.conf import settings
from django.conf.urls.static import static
from django.contrib import admin
from django.contrib.auth import views as auth_views
from django.urls import include, path

# Personnalisation de l'en-tête du site d'administration.
admin.site.site_header = "Administration — Primes de garde"
admin.site.site_title = "Primes de garde"
admin.site.index_title = "Gestion du système"

urlpatterns = [
    path("admin/", admin.site.urls),

    # Authentification
    path(
        "connexion/",
        auth_views.LoginView.as_view(template_name="registration/login.html"),
        name="login",
    ),
    path("deconnexion/", auth_views.LogoutView.as_view(), name="logout"),

    # Application métier
    path("", include("core.urls")),
]

# Service des fichiers médias (preuves) en développement.
if settings.DEBUG:
    urlpatterns += static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)
    urlpatterns += static(settings.STATIC_URL, document_root=settings.BASE_DIR / "static")
