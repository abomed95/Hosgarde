"""Contexte global injecté dans tous les templates."""

from django.conf import settings

from .roles import role_principal


def parametres_globaux(request):
    ctx = {
        "MINISTERE": settings.MINISTERE,
        "DEVISE": settings.DEVISE,
        "TAUX_MEDECIN": settings.TAUX_GARDE_MEDECIN,
        "TAUX_PARAMEDICAL": settings.TAUX_GARDE_PARAMEDICAL,
    }
    if request.user.is_authenticated:
        ctx["role_utilisateur"] = role_principal(request.user)
    return ctx
