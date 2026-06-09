"""
Commande de chargement de données de démonstration.

Usage :
    python manage.py seed_data

Crée :
    * les groupes de rôles ;
    * un Super Admin (Ministère), un Admin Hôpital, deux responsables de service ;
    * un hôpital, des services, des personnels ;
    * des plannings soumis et une consolidation contenant un cas de fraude.

Tous les comptes de démonstration ont le mot de passe : ``demo1234``
"""

import datetime

from django.contrib.auth.models import Group, User
from django.core.management.base import BaseCommand
from django.db import transaction

from core.models import (
    Consolidation,
    Hopital,
    LignePlanning,
    Personnel,
    Planning,
    Service,
)
from core.roles import (
    GROUPE_ADMIN_HOPITAL,
    GROUPE_RESPONSABLE,
    GROUPE_SUPER_ADMIN,
    creer_groupes,
)
from core.services import generer_lignes_consolidation

MDP_DEMO = "demo1234"


class Command(BaseCommand):
    help = "Charge un jeu de données de démonstration."

    @transaction.atomic
    def handle(self, *args, **options):
        creer_groupes()
        self.stdout.write("Groupes de rôles créés.")

        # --- Hôpital et services ------------------------------------------- #
        hopital, _ = Hopital.objects.get_or_create(
            code="HGP",
            defaults={"nom": "Hôpital Général Peltier", "ville": "Djibouti"},
        )
        services_def = [
            ("URG", "Urgences"),
            ("MAT", "Maternité"),
            ("REA", "Réanimation"),
        ]
        services = {}
        for code, nom in services_def:
            services[code], _ = Service.objects.get_or_create(
                hopital=hopital, code=code, defaults={"nom": nom}
            )
        self.stdout.write(f"Hôpital « {hopital.nom} » et {len(services)} services créés.")

        # --- Personnels ---------------------------------------------------- #
        personnels_def = [
            # (matricule, nom, prenom, categorie, service)
            ("M001", "Hassan", "Amina", Personnel.CATEGORIE_MEDECIN, "URG"),
            ("M002", "Robleh", "Idriss", Personnel.CATEGORIE_MEDECIN, "REA"),
            ("M003", "Farah", "Saïd", Personnel.CATEGORIE_MEDECIN, "MAT"),
            ("P010", "Ahmed", "Fatouma", Personnel.CATEGORIE_PARAMEDICAL, "URG"),
            ("P011", "Omar", "Khadija", Personnel.CATEGORIE_PARAMEDICAL, "URG"),
            ("P012", "Guelleh", "Houssein", Personnel.CATEGORIE_PARAMEDICAL, "MAT"),
            ("P013", "Ismael", "Nima", Personnel.CATEGORIE_PARAMEDICAL, "REA"),
            ("P014", "Moussa", "Asli", Personnel.CATEGORIE_PARAMEDICAL, "REA"),
            # Agent NON utilisé dans les plannings : servira à illustrer une fraude.
            ("P099", "Bourhan", "Warsama", Personnel.CATEGORIE_PARAMEDICAL, "URG"),
        ]
        personnels = {}
        for mat, nom, prenom, cat, scode in personnels_def:
            personnels[mat], _ = Personnel.objects.get_or_create(
                matricule=mat,
                defaults={
                    "nom": nom,
                    "prenom": prenom,
                    "categorie": cat,
                    "service": services[scode],
                },
            )
        self.stdout.write(f"{len(personnels)} personnels créés.")

        # --- Utilisateurs et rôles ----------------------------------------- #
        super_admin = self._creer_user(
            "ministere", "Super Admin Ministère", GROUPE_SUPER_ADMIN,
            is_staff=True, is_superuser=True,
        )
        admin_hop = self._creer_user(
            "admin_hgp", "Admin Hôpital Peltier", GROUPE_ADMIN_HOPITAL,
            is_staff=True, hopital=hopital,
        )
        resp_urg = self._creer_user(
            "resp_urgences", "Responsable Urgences", GROUPE_RESPONSABLE,
            service=services["URG"],
        )
        resp_rea = self._creer_user(
            "resp_reanimation", "Responsable Réanimation", GROUPE_RESPONSABLE,
            service=services["REA"],
        )
        self.stdout.write("Comptes utilisateurs créés (mot de passe : demo1234).")

        # --- Plannings soumis (sources) ------------------------------------ #
        periode = datetime.date(2026, 5, 1)

        plan_urg = self._planning(services["URG"], periode, resp_urg, {
            "M001": 6, "P010": 8, "P011": 5,
        })
        plan_mat = self._planning(services["MAT"], periode, admin_hop, {
            "M003": 4, "P012": 7,
        })
        plan_rea = self._planning(services["REA"], periode, resp_rea, {
            "M002": 5, "P013": 6, "P014": 9,
        })
        for p in (plan_urg, plan_mat, plan_rea):
            if p.statut != Planning.STATUT_SOUMIS:
                p.soumettre()
        self.stdout.write("3 plannings de service soumis et verrouillés.")

        # --- Consolidation + injection d'un cas de fraude ------------------ #
        consolidation, cree = Consolidation.objects.get_or_create(
            hopital=hopital, periode=periode,
            defaults={"cree_par": admin_hop},
        )
        generer_lignes_consolidation(consolidation)

        if cree:
            # Cas 1 : ajout d'un agent ABSENT des plannings sources (fraude).
            from core.models import LigneConsolidation
            LigneConsolidation.objects.get_or_create(
                consolidation=consolidation,
                personnel=personnels["P099"],
                defaults={"gardes_source": 0, "gardes_retenu": 10, "is_fraude": True,
                          "commentaire": "Ajout suspect — absent des plannings"},
            )
            # Cas 2 : gonflage d'un nombre de gardes au-delà de la source (écart).
            ligne = consolidation.lignes.filter(personnel=personnels["P010"]).first()
            if ligne:
                ligne.gardes_retenu = ligne.gardes_source + 4
                ligne.commentaire = "Écart non justifié à contrôler"
                ligne.save()
            # On resynchronise pour bien marquer la fraude détectée.
            generer_lignes_consolidation(consolidation)
        self.stdout.write(
            self.style.WARNING(
                f"Consolidation créée avec {consolidation.nb_alertes} alerte(s) "
                "anti-fraude pour démonstration."
            )
        )

        self.stdout.write(self.style.SUCCESS("\nDonnées de démonstration chargées avec succès."))
        self.stdout.write(
            "\nComptes (mot de passe : demo1234) :\n"
            "  - ministere        (Super Admin — Ministère)\n"
            "  - admin_hgp        (Administrateur Hospitalier)\n"
            "  - resp_urgences    (Responsable de service)\n"
            "  - resp_reanimation (Responsable de service)\n"
        )

    # ------------------------------------------------------------------ #
    def _creer_user(self, username, full_name, groupe, *, is_staff=False,
                     is_superuser=False, hopital=None, service=None):
        user, cree = User.objects.get_or_create(
            username=username,
            defaults={
                "first_name": full_name,
                "is_staff": is_staff,
                "is_superuser": is_superuser,
            },
        )
        if cree:
            user.set_password(MDP_DEMO)
            user.save()
        user.groups.add(Group.objects.get(name=groupe))
        # Le profil est créé par signal ; on le complète.
        profil = user.profil
        profil.hopital = hopital
        profil.service = service
        profil.save()
        return user

    def _planning(self, service, periode, cree_par, gardes_par_matricule):
        planning, _ = Planning.objects.get_or_create(
            service=service, periode=periode, defaults={"cree_par": cree_par}
        )
        for matricule, nb in gardes_par_matricule.items():
            LignePlanning.objects.get_or_create(
                planning=planning,
                personnel=Personnel.objects.get(matricule=matricule),
                defaults={"nombre_gardes": nb},
            )
        return planning
