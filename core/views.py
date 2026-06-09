"""
Vues du système de suivi des primes de garde.

Organisation :
    * Tableau de bord adapté au rôle
    * Plannings de service (saisie, soumission, preuves)
    * Consolidation hospitalière (écran de comparaison anti-fraude)
    * Validation par le Ministère
    * Rapports et exports (CSV / PDF)
    * Journal d'audit
"""

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.db.models import Count, Q
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone

from .forms import (
    ConsolidationForm,
    LigneConsolidationFormSet,
    LignePlanningFormSet,
    PlanningForm,
    PreuveForm,
    RejetForm,
)
from .models import (
    AuditLog,
    Consolidation,
    Hopital,
    Personnel,
    Planning,
    Service,
)
from .pdf import rapport_consolidation_pdf
from .roles import (
    est_admin_hopital,
    est_responsable,
    est_super_admin,
    hopital_de,
    role_requis,
)
from .services import (
    detail_sources_par_personnel,
    export_consolidation_csv,
    generer_lignes_consolidation,
    journaliser,
)


# --------------------------------------------------------------------------- #
# Helpers de périmètre
# --------------------------------------------------------------------------- #
def _services_visibles(user):
    """Services que l'utilisateur peut gérer selon son rôle/périmètre."""
    if est_super_admin(user):
        return Service.objects.filter(actif=True)
    profil = getattr(user, "profil", None)
    if est_responsable(user) and profil and profil.service:
        return Service.objects.filter(pk=profil.service.pk)
    hop = hopital_de(user)
    if hop:
        return Service.objects.filter(hopital=hop, actif=True)
    return Service.objects.none()


def _plannings_visibles(user):
    if est_super_admin(user):
        return Planning.objects.all()
    return Planning.objects.filter(service__in=_services_visibles(user))


def _consolidations_visibles(user):
    if est_super_admin(user):
        return Consolidation.objects.all()
    hop = hopital_de(user)
    if hop:
        return Consolidation.objects.filter(hopital=hop)
    return Consolidation.objects.none()


# --------------------------------------------------------------------------- #
# Tableau de bord
# --------------------------------------------------------------------------- #
@login_required
def dashboard(request):
    user = request.user
    ctx = {"hopital_courant": hopital_de(user)}

    if est_super_admin(user):
        ctx.update(
            {
                "nb_hopitaux": Hopital.objects.count(),
                "nb_personnels": Personnel.objects.count(),
                "consolidations_a_valider": Consolidation.objects.filter(
                    statut=Consolidation.STATUT_SOUMIS
                ).select_related("hopital"),
                "dernieres_consolidations": Consolidation.objects.select_related(
                    "hopital"
                )[:8],
                "derniers_audits": AuditLog.objects.select_related("utilisateur")[:10],
            }
        )
        gabarit = "core/dashboard_ministere.html"

    elif est_admin_hopital(user):
        plannings = _plannings_visibles(user)
        consolidations = _consolidations_visibles(user)
        ctx.update(
            {
                "nb_services": _services_visibles(user).count(),
                "plannings_soumis": plannings.filter(
                    statut=Planning.STATUT_SOUMIS
                ).count(),
                "plannings_attente": plannings.filter(
                    statut=Planning.STATUT_BROUILLON
                ).count(),
                "consolidations": consolidations.select_related("hopital")[:10],
            }
        )
        gabarit = "core/dashboard_hopital.html"

    else:  # responsable de service (ou utilisateur de base)
        plannings = _plannings_visibles(user)
        ctx.update(
            {
                "plannings": plannings.select_related("service")[:15],
                "plannings_brouillon": plannings.filter(
                    statut=Planning.STATUT_BROUILLON
                ).count(),
                "plannings_soumis": plannings.filter(
                    statut=Planning.STATUT_SOUMIS
                ).count(),
            }
        )
        gabarit = "core/dashboard_service.html"

    return render(request, gabarit, ctx)


# --------------------------------------------------------------------------- #
# Plannings de service
# --------------------------------------------------------------------------- #
@login_required
def planning_list(request):
    plannings = _plannings_visibles(request.user).select_related(
        "service__hopital", "cree_par"
    )
    return render(request, "core/planning_list.html", {"plannings": plannings})


@login_required
@role_requis(est_responsable, est_admin_hopital, est_super_admin)
def planning_create(request):
    services = _services_visibles(request.user)
    if request.method == "POST":
        form = PlanningForm(request.POST, services=services)
        if form.is_valid():
            planning = form.save(commit=False)
            planning.cree_par = request.user
            try:
                planning.save()
            except Exception:
                messages.error(
                    request,
                    "Un planning existe déjà pour ce service et cette période.",
                )
                return redirect("planning_list")
            journaliser(
                request, "CREATION_PLANNING", planning,
                f"Création du planning {planning}",
            )
            messages.success(request, "Planning créé. Ajoutez les lignes de garde.")
            return redirect("planning_detail", pk=planning.pk)
    else:
        form = PlanningForm(services=services)
    return render(request, "core/planning_form.html", {"form": form})


@login_required
def planning_detail(request, pk):
    planning = get_object_or_404(
        _plannings_visibles(request.user).select_related("service__hopital"), pk=pk
    )
    preuve_form = PreuveForm()
    return render(
        request,
        "core/planning_detail.html",
        {"planning": planning, "preuve_form": preuve_form},
    )


@login_required
@role_requis(est_responsable, est_admin_hopital, est_super_admin)
def planning_lignes(request, pk):
    """Saisie des lignes de garde via un formset."""
    planning = get_object_or_404(_plannings_visibles(request.user), pk=pk)
    if not planning.est_modifiable:
        messages.warning(request, "Ce planning est verrouillé : il n'est plus modifiable.")
        return redirect("planning_detail", pk=pk)

    # On limite le choix du personnel au service du planning.
    personnels = Personnel.objects.filter(service=planning.service, actif=True)

    if request.method == "POST":
        formset = LignePlanningFormSet(request.POST, instance=planning)
        for form in formset.forms:
            form.fields["personnel"].queryset = personnels
        if formset.is_valid():
            formset.save()
            journaliser(
                request, "MAJ_LIGNES_PLANNING", planning,
                f"Mise à jour des lignes — total {planning.total_gardes} garde(s)",
            )
            messages.success(request, "Lignes de garde enregistrées.")
            return redirect("planning_detail", pk=pk)
    else:
        formset = LignePlanningFormSet(instance=planning)
        for form in formset.forms:
            form.fields["personnel"].queryset = personnels

    return render(
        request,
        "core/planning_lignes.html",
        {"planning": planning, "formset": formset},
    )


@login_required
@role_requis(est_responsable, est_admin_hopital, est_super_admin)
def planning_soumettre(request, pk):
    planning = get_object_or_404(_plannings_visibles(request.user), pk=pk)
    if request.method != "POST":
        return redirect("planning_detail", pk=pk)
    if not planning.est_modifiable:
        messages.warning(request, "Ce planning est déjà soumis.")
        return redirect("planning_detail", pk=pk)
    if planning.total_gardes == 0:
        messages.error(request, "Impossible de soumettre un planning sans aucune garde.")
        return redirect("planning_detail", pk=pk)

    planning.soumettre()
    journaliser(
        request, "SOUMISSION_PLANNING", planning,
        f"Planning verrouillé — {planning.total_gardes} garde(s)",
    )
    messages.success(
        request,
        "Planning soumis et verrouillé. Il constitue désormais une source "
        "officielle pour la consolidation.",
    )
    return redirect("planning_detail", pk=pk)


@login_required
@role_requis(est_responsable, est_admin_hopital, est_super_admin)
def preuve_upload(request, pk):
    planning = get_object_or_404(_plannings_visibles(request.user), pk=pk)
    if request.method == "POST":
        form = PreuveForm(request.POST, request.FILES)
        if form.is_valid():
            preuve = form.save(commit=False)
            preuve.planning = planning
            preuve.televerse_par = request.user
            preuve.save()
            journaliser(
                request, "AJOUT_PREUVE", planning,
                f"Preuve ajoutée : {preuve.fichier.name}",
            )
            messages.success(request, "Preuve téléversée.")
        else:
            messages.error(request, "Le téléversement a échoué. Vérifiez le fichier.")
    return redirect("planning_detail", pk=pk)


# --------------------------------------------------------------------------- #
# Consolidation hospitalière
# --------------------------------------------------------------------------- #
@login_required
@role_requis(est_admin_hopital, est_super_admin)
def consolidation_list(request):
    consolidations = _consolidations_visibles(request.user).select_related(
        "hopital", "cree_par"
    ).annotate(nb_lignes=Count("lignes"))
    return render(
        request, "core/consolidation_list.html", {"consolidations": consolidations}
    )


@login_required
@role_requis(est_admin_hopital, est_super_admin)
def consolidation_create(request):
    if est_super_admin(request.user):
        hopitaux = Hopital.objects.filter(actif=True)
    else:
        hop = hopital_de(request.user)
        hopitaux = Hopital.objects.filter(pk=hop.pk) if hop else Hopital.objects.none()

    if request.method == "POST":
        form = ConsolidationForm(request.POST, hopitaux=hopitaux)
        if form.is_valid():
            consolidation = form.save(commit=False)
            consolidation.cree_par = request.user
            try:
                consolidation.save()
            except Exception:
                messages.error(
                    request,
                    "Une consolidation existe déjà pour cet hôpital et cette période.",
                )
                return redirect("consolidation_list")
            nb_src, nb_fraude = generer_lignes_consolidation(consolidation)
            journaliser(
                request, "CREATION_CONSOLIDATION", consolidation,
                f"Consolidation générée — {nb_src} agent(s) issus des sources",
            )
            messages.success(
                request,
                f"Consolidation générée automatiquement à partir de {nb_src} "
                "agent(s) présents dans les plannings soumis.",
            )
            return redirect("consolidation_detail", pk=consolidation.pk)
    else:
        form = ConsolidationForm(hopitaux=hopitaux)
    return render(request, "core/consolidation_form.html", {"form": form})


@login_required
@role_requis(est_admin_hopital, est_super_admin)
def consolidation_regenerer(request, pk):
    """Re-synchronise les lignes à partir des plannings sources."""
    consolidation = get_object_or_404(_consolidations_visibles(request.user), pk=pk)
    if request.method != "POST":
        return redirect("consolidation_detail", pk=pk)
    if not consolidation.est_modifiable:
        messages.warning(request, "Cette consolidation n'est plus modifiable.")
        return redirect("consolidation_detail", pk=pk)
    nb_src, nb_fraude = generer_lignes_consolidation(consolidation)
    journaliser(
        request, "REGENERATION_CONSOLIDATION", consolidation,
        f"Resynchronisation — {nb_src} source(s), {nb_fraude} alerte(s)",
    )
    messages.info(
        request,
        f"Consolidation resynchronisée : {nb_src} agent(s) source(s)."
        + (f" {nb_fraude} ajout(s) hors source signalé(s)." if nb_fraude else ""),
    )
    return redirect("consolidation_detail", pk=pk)


@login_required
@role_requis(est_admin_hopital, est_super_admin)
def consolidation_detail(request, pk):
    """
    Écran de consolidation : comparaison source vs retenu, avec détection
    et mise en évidence des écarts et des ajouts hors source.
    """
    consolidation = get_object_or_404(
        _consolidations_visibles(request.user).select_related("hopital"), pk=pk
    )
    detail_sources = detail_sources_par_personnel(consolidation)
    lignes = consolidation.lignes.select_related("personnel__service")

    # On prépare des lignes enrichies pour l'affichage comparatif.
    lignes_affichees = []
    for l in lignes:
        lignes_affichees.append(
            {
                "obj": l,
                "detail_services": detail_sources.get(l.personnel_id, {}),
            }
        )

    return render(
        request,
        "core/consolidation_detail.html",
        {
            "consolidation": consolidation,
            "lignes": lignes_affichees,
            "peut_editer": consolidation.est_modifiable
            and (est_admin_hopital(request.user) or est_super_admin(request.user)),
        },
    )


@login_required
@role_requis(est_admin_hopital, est_super_admin)
def consolidation_editer(request, pk):
    """Ajustement des nombres de gardes retenus (avec justification des écarts)."""
    consolidation = get_object_or_404(_consolidations_visibles(request.user), pk=pk)
    if not consolidation.est_modifiable:
        messages.warning(request, "Cette consolidation n'est plus modifiable.")
        return redirect("consolidation_detail", pk=pk)

    if request.method == "POST":
        formset = LigneConsolidationFormSet(request.POST, instance=consolidation)
        if formset.is_valid():
            formset.save()
            journaliser(
                request, "AJUSTEMENT_CONSOLIDATION", consolidation,
                f"Ajustement des gardes retenues — {consolidation.nb_alertes} alerte(s)",
            )
            messages.success(request, "Ajustements enregistrés.")
            return redirect("consolidation_detail", pk=pk)
    else:
        formset = LigneConsolidationFormSet(instance=consolidation)

    return render(
        request,
        "core/consolidation_editer.html",
        {"consolidation": consolidation, "formset": formset},
    )


@login_required
@role_requis(est_admin_hopital, est_super_admin)
def consolidation_soumettre(request, pk):
    """Soumission de la consolidation au Ministère pour validation."""
    consolidation = get_object_or_404(_consolidations_visibles(request.user), pk=pk)
    if request.method != "POST":
        return redirect("consolidation_detail", pk=pk)
    if not consolidation.est_modifiable:
        messages.warning(request, "Cette consolidation a déjà été soumise.")
        return redirect("consolidation_detail", pk=pk)
    if not consolidation.lignes.exists():
        messages.error(request, "La consolidation est vide.")
        return redirect("consolidation_detail", pk=pk)

    consolidation.statut = Consolidation.STATUT_SOUMIS
    consolidation.date_soumission = timezone.now()
    consolidation.motif_rejet = ""
    consolidation.save(update_fields=["statut", "date_soumission", "motif_rejet"])
    journaliser(
        request, "SOUMISSION_CONSOLIDATION", consolidation,
        f"Soumise au Ministère — {consolidation.nb_alertes} alerte(s)",
    )
    messages.success(request, "Consolidation soumise au Ministère pour validation.")
    return redirect("consolidation_detail", pk=pk)


# --------------------------------------------------------------------------- #
# Validation par le Ministère (Super Admin)
# --------------------------------------------------------------------------- #
@login_required
@role_requis(est_super_admin)
def validation_queue(request):
    consolidations = Consolidation.objects.filter(
        statut=Consolidation.STATUT_SOUMIS
    ).select_related("hopital").annotate(nb_lignes=Count("lignes"))
    return render(
        request, "core/validation_queue.html", {"consolidations": consolidations}
    )


@login_required
@role_requis(est_super_admin)
def consolidation_valider(request, pk):
    consolidation = get_object_or_404(Consolidation, pk=pk)
    if request.method != "POST":
        return redirect("consolidation_detail", pk=pk)
    if consolidation.statut != Consolidation.STATUT_SOUMIS:
        messages.warning(request, "Cette consolidation n'est pas en attente de validation.")
        return redirect("consolidation_detail", pk=pk)

    consolidation.statut = Consolidation.STATUT_VALIDE
    consolidation.valide_par = request.user
    consolidation.date_decision = timezone.now()
    consolidation.save(update_fields=["statut", "valide_par", "date_decision"])
    journaliser(
        request, "VALIDATION_CONSOLIDATION", consolidation,
        f"Validée — montant {consolidation.montant_total} FDJ",
    )
    messages.success(request, "Consolidation validée par le Ministère.")
    return redirect("consolidation_detail", pk=pk)


@login_required
@role_requis(est_super_admin)
def consolidation_rejeter(request, pk):
    consolidation = get_object_or_404(Consolidation, pk=pk)
    if consolidation.statut != Consolidation.STATUT_SOUMIS:
        messages.warning(request, "Cette consolidation n'est pas en attente de validation.")
        return redirect("consolidation_detail", pk=pk)

    if request.method == "POST":
        form = RejetForm(request.POST)
        if form.is_valid():
            consolidation.statut = Consolidation.STATUT_REJETE
            consolidation.valide_par = request.user
            consolidation.date_decision = timezone.now()
            consolidation.motif_rejet = form.cleaned_data["motif"]
            consolidation.save(
                update_fields=["statut", "valide_par", "date_decision", "motif_rejet"]
            )
            journaliser(
                request, "REJET_CONSOLIDATION", consolidation,
                f"Rejetée — motif : {consolidation.motif_rejet}",
            )
            messages.warning(request, "Consolidation rejetée et renvoyée à l'hôpital.")
            return redirect("consolidation_detail", pk=pk)
    else:
        form = RejetForm()
    return render(
        request,
        "core/consolidation_rejeter.html",
        {"consolidation": consolidation, "form": form},
    )


# --------------------------------------------------------------------------- #
# Rapports et exports
# --------------------------------------------------------------------------- #
@login_required
@role_requis(est_admin_hopital, est_super_admin)
def export_csv(request, pk):
    consolidation = get_object_or_404(_consolidations_visibles(request.user), pk=pk)
    journaliser(request, "EXPORT_CSV", consolidation, "Export CSV généré")
    return export_consolidation_csv(consolidation)


@login_required
@role_requis(est_admin_hopital, est_super_admin)
def export_pdf(request, pk):
    consolidation = get_object_or_404(_consolidations_visibles(request.user), pk=pk)
    journaliser(request, "EXPORT_PDF", consolidation, "Rapport PDF généré")
    return rapport_consolidation_pdf(consolidation)


# --------------------------------------------------------------------------- #
# Journal d'audit
# --------------------------------------------------------------------------- #
@login_required
@role_requis(est_super_admin)
def audit_list(request):
    audits = AuditLog.objects.select_related("utilisateur")
    q = request.GET.get("q", "").strip()
    if q:
        audits = audits.filter(
            Q(action__icontains=q)
            | Q(description__icontains=q)
            | Q(utilisateur__username__icontains=q)
            | Q(modele__icontains=q)
        )
    return render(request, "core/audit_list.html", {"audits": audits[:500], "q": q})
