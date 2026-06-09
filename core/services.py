"""
Logique métier réutilisable : audit, génération de consolidation, exports.
"""

import csv

from django.db.models import Sum
from django.http import HttpResponse

from .models import (
    AuditLog,
    Consolidation,
    LigneConsolidation,
    LignePlanning,
    Personnel,
    Planning,
)


# --------------------------------------------------------------------------- #
# Audit
# --------------------------------------------------------------------------- #
def journaliser(request, action, objet=None, description=""):
    """Enregistre une entrée d'audit. ``objet`` est un modèle Django."""
    AuditLog.objects.create(
        utilisateur=getattr(request, "user", None)
        if getattr(request, "user", None) and request.user.is_authenticated
        else None,
        action=action,
        modele=objet.__class__.__name__ if objet is not None else "",
        objet_id=str(objet.pk) if objet is not None else "",
        description=description,
        adresse_ip=_adresse_ip(request),
    )


def _adresse_ip(request):
    if request is None:
        return None
    xff = request.META.get("HTTP_X_FORWARDED_FOR")
    if xff:
        return xff.split(",")[0].strip()
    return request.META.get("REMOTE_ADDR")


# --------------------------------------------------------------------------- #
# Consolidation : génération automatique à partir des sources
# --------------------------------------------------------------------------- #
def generer_lignes_consolidation(consolidation):
    """
    (Re)génère les lignes de la consolidation à partir des plannings
    SOUMIS de l'hôpital pour la période.

    Règle anti-fraude :
      * On agrège les gardes par agent sur l'ensemble des services.
      * ``gardes_source`` = somme issue des plannings verrouillés.
      * Pour une nouvelle ligne, ``gardes_retenu`` = ``gardes_source``.
      * On NE supprime PAS les lignes existantes ajoutées hors source :
        au contraire on les marque ``is_fraude`` afin qu'elles restent
        visibles et signalées au Ministère.

    Renvoie le couple (nb_lignes_sources, nb_fraudes_detectees).
    """
    hopital = consolidation.hopital
    periode = consolidation.periode

    # Somme des gardes par personnel, sur tous les plannings soumis.
    sommes = (
        LignePlanning.objects.filter(
            planning__service__hopital=hopital,
            planning__periode=periode,
            planning__statut=Planning.STATUT_SOUMIS,
        )
        .values("personnel")
        .annotate(total=Sum("nombre_gardes"))
    )
    source_par_personnel = {row["personnel"]: row["total"] for row in sommes}

    # Mise à jour / création des lignes issues des sources.
    for personnel_id, total in source_par_personnel.items():
        ligne, cree = LigneConsolidation.objects.get_or_create(
            consolidation=consolidation,
            personnel_id=personnel_id,
            defaults={"gardes_source": total, "gardes_retenu": total},
        )
        if not cree:
            # La source fait foi : on rafraîchit la valeur source.
            ligne.gardes_source = total
            ligne.is_fraude = False
            ligne.save(update_fields=["gardes_source", "is_fraude"])

    # Toute ligne SANS correspondance dans les sources = ajout frauduleux.
    fraudes = 0
    for ligne in consolidation.lignes.all():
        if ligne.personnel_id not in source_par_personnel:
            if not ligne.is_fraude or ligne.gardes_source != 0:
                ligne.is_fraude = True
                ligne.gardes_source = 0
                ligne.save(update_fields=["is_fraude", "gardes_source"])
            fraudes += 1

    return len(source_par_personnel), fraudes


def detail_sources_par_personnel(consolidation):
    """
    Renvoie, pour l'écran de comparaison, le détail des gardes par
    service (source) pour chaque personnel de la consolidation.

    Structure : { personnel_id: {service_nom: gardes, ...}, ... }
    """
    lignes = LignePlanning.objects.filter(
        planning__service__hopital=consolidation.hopital,
        planning__periode=consolidation.periode,
        planning__statut=Planning.STATUT_SOUMIS,
    ).select_related("planning__service", "personnel")

    detail = {}
    for l in lignes:
        detail.setdefault(l.personnel_id, {})[l.planning.service.nom] = l.nombre_gardes
    return detail


# --------------------------------------------------------------------------- #
# Export CSV
# --------------------------------------------------------------------------- #
def export_consolidation_csv(consolidation):
    """Génère une réponse HTTP contenant le CSV nominatif de la consolidation."""
    response = HttpResponse(content_type="text/csv; charset=utf-8")
    nom_fichier = (
        f"primes_{consolidation.hopital.code}_{consolidation.periode:%Y_%m}.csv"
    )
    response["Content-Disposition"] = f'attachment; filename="{nom_fichier}"'
    # BOM pour qu'Excel reconnaisse l'UTF-8.
    response.write("﻿")

    writer = csv.writer(response, delimiter=";")
    writer.writerow(
        [
            "Matricule",
            "Nom",
            "Prénom",
            "Catégorie",
            "Service",
            "Gardes (source)",
            "Gardes (retenu)",
            "Écart",
            "Taux (FDJ)",
            "Montant (FDJ)",
            "Alerte",
        ]
    )
    for l in consolidation.lignes.select_related("personnel__service"):
        writer.writerow(
            [
                l.personnel.matricule,
                l.personnel.nom,
                l.personnel.prenom,
                l.personnel.get_categorie_display(),
                l.personnel.service.nom,
                l.gardes_source,
                l.gardes_retenu,
                l.ecart,
                l.personnel.taux_garde,
                l.montant,
                "OUI" if l.en_alerte else "",
            ]
        )
    writer.writerow([])
    writer.writerow(
        ["", "", "", "", "TOTAL", "", consolidation.total_gardes_retenu, "", "",
         consolidation.montant_total, ""]
    )
    return response
