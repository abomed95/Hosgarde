"""
Définition des rôles et utilitaires de contrôle d'accès.

Trois rôles, matérialisés par des groupes Django :

* ``ResponsableService``   — saisit et soumet les plannings de SON service.
* ``AdminHopital``         — consolide les plannings de SON hôpital.
* ``SuperAdminMinistere``  — valide/rejette ; accès à TOUS les hôpitaux.
                             (équivalent : compte ``is_superuser``).
"""

from functools import wraps

from django.contrib.auth.models import Group
from django.core.exceptions import PermissionDenied

GROUPE_RESPONSABLE = "ResponsableService"
GROUPE_ADMIN_HOPITAL = "AdminHopital"
GROUPE_SUPER_ADMIN = "SuperAdminMinistere"

TOUS_LES_GROUPES = [GROUPE_RESPONSABLE, GROUPE_ADMIN_HOPITAL, GROUPE_SUPER_ADMIN]


def creer_groupes():
    """Crée les groupes s'ils n'existent pas (idempotent)."""
    for nom in TOUS_LES_GROUPES:
        Group.objects.get_or_create(name=nom)


def est_super_admin(user):
    return user.is_authenticated and (
        user.is_superuser or user.groups.filter(name=GROUPE_SUPER_ADMIN).exists()
    )


def est_admin_hopital(user):
    return user.is_authenticated and user.groups.filter(
        name=GROUPE_ADMIN_HOPITAL
    ).exists()


def est_responsable(user):
    return user.is_authenticated and user.groups.filter(
        name=GROUPE_RESPONSABLE
    ).exists()


def role_principal(user):
    """Renvoie une étiquette lisible du rôle principal de l'utilisateur."""
    if est_super_admin(user):
        return "Super Admin — Ministère"
    if est_admin_hopital(user):
        return "Administrateur Hospitalier"
    if est_responsable(user):
        return "Responsable de service"
    return "Utilisateur"


def hopital_de(user):
    """Hôpital de rattachement (None pour le Super Admin, accès global)."""
    profil = getattr(user, "profil", None)
    if profil and profil.hopital:
        return profil.hopital
    if profil and profil.service:
        return profil.service.hopital
    return None


def role_requis(*verificateurs):
    """
    Décorateur de vue : autorise l'accès si l'un des ``verificateurs``
    (fonctions prenant ``user``) renvoie True. Sinon : 403.
    """

    def decorateur(vue):
        @wraps(vue)
        def _vue(request, *args, **kwargs):
            if any(check(request.user) for check in verificateurs):
                return vue(request, *args, **kwargs)
            raise PermissionDenied(
                "Vous n'avez pas les droits nécessaires pour cette action."
            )

        return _vue

    return decorateur
