"""
Génération du rapport PDF nominatif d'une consolidation (reportlab).
"""

from django.conf import settings
from django.http import HttpResponse
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4, landscape
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.lib.units import mm
from reportlab.platypus import (
    Paragraph,
    SimpleDocTemplate,
    Spacer,
    Table,
    TableStyle,
)


def _fdj(montant):
    """Formate un montant en FDJ avec séparateur de milliers."""
    return f"{montant:,.0f}".replace(",", " ") + " FDJ"


def rapport_consolidation_pdf(consolidation):
    """Renvoie une réponse HTTP contenant le PDF nominatif."""
    response = HttpResponse(content_type="application/pdf")
    nom = f"primes_{consolidation.hopital.code}_{consolidation.periode:%Y_%m}.pdf"
    response["Content-Disposition"] = f'inline; filename="{nom}"'

    doc = SimpleDocTemplate(
        response,
        pagesize=landscape(A4),
        leftMargin=12 * mm,
        rightMargin=12 * mm,
        topMargin=12 * mm,
        bottomMargin=12 * mm,
        title=f"Primes de garde — {consolidation.hopital.nom}",
    )

    styles = getSampleStyleSheet()
    titre = ParagraphStyle(
        "Titre", parent=styles["Title"], fontSize=15, spaceAfter=4
    )
    soustitre = ParagraphStyle(
        "Sous", parent=styles["Normal"], fontSize=10, textColor=colors.grey
    )
    petit = ParagraphStyle("Petit", parent=styles["Normal"], fontSize=8)

    elements = [
        Paragraph(settings.MINISTERE, titre),
        Paragraph(
            f"État nominatif des primes de garde — {consolidation.hopital.nom} "
            f"({consolidation.hopital.ville})",
            soustitre,
        ),
        Paragraph(
            f"Période : {consolidation.periode:%m/%Y} — "
            f"Statut : {consolidation.get_statut_display()}",
            soustitre,
        ),
        Spacer(1, 6 * mm),
    ]

    data = [
        [
            "Matricule",
            "Nom et prénom",
            "Catégorie",
            "Service",
            "Gardes\n(source)",
            "Gardes\n(retenu)",
            "Écart",
            "Taux",
            "Montant",
        ]
    ]
    lignes_alerte = []
    for i, l in enumerate(consolidation.lignes.select_related("personnel__service"), start=1):
        data.append(
            [
                l.personnel.matricule,
                Paragraph(l.personnel.nom_complet, petit),
                l.personnel.get_categorie_display(),
                Paragraph(l.personnel.service.nom, petit),
                str(l.gardes_source),
                str(l.gardes_retenu),
                f"{l.ecart:+d}" if l.ecart else "0",
                _fdj(l.personnel.taux_garde),
                _fdj(l.montant),
            ]
        )
        if l.en_alerte:
            lignes_alerte.append(i)

    data.append(
        [
            "", "", "", "TOTAL",
            "", str(consolidation.total_gardes_retenu), "", "",
            _fdj(consolidation.montant_total),
        ]
    )

    table = Table(
        data,
        repeatRows=1,
        colWidths=[24 * mm, 55 * mm, 26 * mm, 40 * mm, 18 * mm, 18 * mm,
                   14 * mm, 28 * mm, 35 * mm],
    )
    style = [
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#0d6efd")),
        ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
        ("FONTSIZE", (0, 0), (-1, -1), 8),
        ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#cccccc")),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("ALIGN", (4, 1), (-1, -1), "CENTER"),
        ("ALIGN", (7, 1), (-1, -1), "RIGHT"),
        ("BACKGROUND", (0, -1), (-1, -1), colors.HexColor("#e9ecef")),
        ("FONTNAME", (0, -1), (-1, -1), "Helvetica-Bold"),
        ("SPAN", (0, -1), (3, -1)),
    ]
    # Surligne en rouge clair les lignes en alerte (fraude / écart).
    for idx in lignes_alerte:
        style.append(
            ("BACKGROUND", (0, idx), (-1, idx), colors.HexColor("#ffe5e5"))
        )
    table.setStyle(TableStyle(style))
    elements.append(table)

    elements.append(Spacer(1, 6 * mm))
    if lignes_alerte:
        elements.append(
            Paragraph(
                f"<b>{len(lignes_alerte)} ligne(s) signalée(s)</b> "
                "(ajout hors source et/ou écart par rapport aux plannings).",
                ParagraphStyle("Alerte", parent=petit, textColor=colors.red),
            )
        )
    if consolidation.valide_par:
        elements.append(Spacer(1, 4 * mm))
        elements.append(
            Paragraph(
                f"Décision : {consolidation.get_statut_display()} — "
                f"par {consolidation.valide_par.get_full_name() or consolidation.valide_par.username} "
                f"le {consolidation.date_decision:%d/%m/%Y %H:%M}",
                petit,
            )
        )

    doc.build(elements)
    return response
