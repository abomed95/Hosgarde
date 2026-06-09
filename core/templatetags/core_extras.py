"""Filtres et balises personnalisés pour les templates."""

from django import template

from core.roles import est_admin_hopital, est_responsable, est_super_admin

register = template.Library()


@register.filter
def est_super(user):
    return est_super_admin(user)


@register.filter
def est_admin_ou_super(user):
    return est_super_admin(user) or est_admin_hopital(user)


@register.filter
def est_resp(user):
    return est_responsable(user)


@register.filter
def fdj(montant):
    """Formate un entier en montant FDJ avec séparateur de milliers."""
    try:
        return f"{int(montant):,}".replace(",", " ") + " FDJ"
    except (TypeError, ValueError):
        return montant


@register.filter
def get_item(dictionnaire, cle):
    """Accès à dict[cle] depuis un template."""
    if hasattr(dictionnaire, "get"):
        return dictionnaire.get(cle)
    return None


@register.filter
def badge_statut(statut):
    """Renvoie la classe Bootstrap associée à un statut."""
    return {
        "BROUILLON": "secondary",
        "SOUMIS": "primary",
        "EN_COURS": "secondary",
        "SOUMIS_MINISTERE": "info",
        "VALIDE": "success",
        "REJETE": "danger",
    }.get(statut, "secondary")
