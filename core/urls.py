"""Routes de l'application métier (core)."""

from django.urls import path

from . import views

urlpatterns = [
    path("", views.dashboard, name="dashboard"),

    # Plannings de service
    path("plannings/", views.planning_list, name="planning_list"),
    path("plannings/nouveau/", views.planning_create, name="planning_create"),
    path("plannings/<int:pk>/", views.planning_detail, name="planning_detail"),
    path("plannings/<int:pk>/lignes/", views.planning_lignes, name="planning_lignes"),
    path("plannings/<int:pk>/soumettre/", views.planning_soumettre, name="planning_soumettre"),
    path("plannings/<int:pk>/preuve/", views.preuve_upload, name="preuve_upload"),

    # Consolidations
    path("consolidations/", views.consolidation_list, name="consolidation_list"),
    path("consolidations/nouvelle/", views.consolidation_create, name="consolidation_create"),
    path("consolidations/<int:pk>/", views.consolidation_detail, name="consolidation_detail"),
    path("consolidations/<int:pk>/regenerer/", views.consolidation_regenerer, name="consolidation_regenerer"),
    path("consolidations/<int:pk>/editer/", views.consolidation_editer, name="consolidation_editer"),
    path("consolidations/<int:pk>/soumettre/", views.consolidation_soumettre, name="consolidation_soumettre"),

    # Validation Ministère
    path("validation/", views.validation_queue, name="validation_queue"),
    path("consolidations/<int:pk>/valider/", views.consolidation_valider, name="consolidation_valider"),
    path("consolidations/<int:pk>/rejeter/", views.consolidation_rejeter, name="consolidation_rejeter"),

    # Rapports / exports
    path("consolidations/<int:pk>/export.csv", views.export_csv, name="export_csv"),
    path("consolidations/<int:pk>/export.pdf", views.export_pdf, name="export_pdf"),

    # Audit
    path("audit/", views.audit_list, name="audit_list"),
]
