"""
Configuration Django pour le projet « gardesys ».

Système de suivi et de vérification des primes de garde
des hôpitaux publics de Djibouti — Ministère de la Santé.

Documentation : https://docs.djangoproject.com/en/5.2/ref/settings/
"""

import os
from pathlib import Path

# Répertoire racine du projet : BASE_DIR / 'sous-dossier'
BASE_DIR = Path(__file__).resolve().parent.parent


# --------------------------------------------------------------------------- #
# Sécurité
# --------------------------------------------------------------------------- #
# AVERTISSEMENT : en production, charger la clé depuis une variable
# d'environnement et NE JAMAIS la versionner.
SECRET_KEY = os.environ.get(
    "GARDESYS_SECRET_KEY",
    "django-insecure-^k*yj&rv6r-qhe-eo&7-qauih(8&s60#^)_b(4gw(i@&#vbri#",
)

# AVERTISSEMENT : passer à False en production.
DEBUG = os.environ.get("GARDESYS_DEBUG", "1") == "1"

ALLOWED_HOSTS = os.environ.get(
    "GARDESYS_ALLOWED_HOSTS", "localhost,127.0.0.1,0.0.0.0"
).split(",")

# Origines de confiance pour le CSRF (utile derrière un proxy / domaine public)
CSRF_TRUSTED_ORIGINS = [
    o for o in os.environ.get("GARDESYS_CSRF_TRUSTED_ORIGINS", "").split(",") if o
]


# --------------------------------------------------------------------------- #
# Applications
# --------------------------------------------------------------------------- #
INSTALLED_APPS = [
    "django.contrib.admin",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
    # Application métier
    "core",
]

MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.locale.LocaleMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
]

ROOT_URLCONF = "gardesys.urls"

TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "DIRS": [BASE_DIR / "templates"],
        "APP_DIRS": True,
        "OPTIONS": {
            "context_processors": [
                "django.template.context_processors.request",
                "django.contrib.auth.context_processors.auth",
                "django.contrib.messages.context_processors.messages",
                # Contexte global (nom du ministère, taux, etc.)
                "core.context_processors.parametres_globaux",
            ],
        },
    },
]

WSGI_APPLICATION = "gardesys.wsgi.application"


# --------------------------------------------------------------------------- #
# Base de données
# --------------------------------------------------------------------------- #
DATABASES = {
    "default": {
        "ENGINE": "django.db.backends.sqlite3",
        "NAME": BASE_DIR / "db.sqlite3",
    }
}


# --------------------------------------------------------------------------- #
# Validation des mots de passe
# --------------------------------------------------------------------------- #
AUTH_PASSWORD_VALIDATORS = [
    {"NAME": "django.contrib.auth.password_validation.UserAttributeSimilarityValidator"},
    {"NAME": "django.contrib.auth.password_validation.MinimumLengthValidator"},
    {"NAME": "django.contrib.auth.password_validation.CommonPasswordValidator"},
    {"NAME": "django.contrib.auth.password_validation.NumericPasswordValidator"},
]


# --------------------------------------------------------------------------- #
# Internationalisation — interface en français, fuseau de Djibouti
# --------------------------------------------------------------------------- #
LANGUAGE_CODE = "fr-fr"
TIME_ZONE = "Africa/Djibouti"
USE_I18N = True
USE_TZ = True


# --------------------------------------------------------------------------- #
# Fichiers statiques et médias (preuves / scans téléversés)
# --------------------------------------------------------------------------- #
STATIC_URL = "static/"
STATICFILES_DIRS = [BASE_DIR / "static"]
STATIC_ROOT = BASE_DIR / "staticfiles"

MEDIA_URL = "media/"
MEDIA_ROOT = BASE_DIR / "media"

DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"


# --------------------------------------------------------------------------- #
# Authentification
# --------------------------------------------------------------------------- #
LOGIN_URL = "login"
LOGIN_REDIRECT_URL = "dashboard"
LOGOUT_REDIRECT_URL = "login"


# --------------------------------------------------------------------------- #
# Paramètres métier — taux des primes de garde (en Francs Djibouti, FDJ)
# --------------------------------------------------------------------------- #
TAUX_GARDE_MEDECIN = 50000      # FDJ par garde — médecins
TAUX_GARDE_PARAMEDICAL = 28000  # FDJ par garde — personnel paramédical
DEVISE = "FDJ"
MINISTERE = "Ministère de la Santé — République de Djibouti"

# Messages : utiliser les classes Bootstrap
from django.contrib.messages import constants as messages  # noqa: E402

MESSAGE_TAGS = {
    messages.DEBUG: "secondary",
    messages.INFO: "info",
    messages.SUCCESS: "success",
    messages.WARNING: "warning",
    messages.ERROR: "danger",
}
