"""Configuration du site d'administration Django."""

from django.contrib import admin

from .models import (
    AuditLog,
    Consolidation,
    Hopital,
    LigneConsolidation,
    LignePlanning,
    Personnel,
    Planning,
    Preuve,
    Profil,
    Service,
)


class ServiceInline(admin.TabularInline):
    model = Service
    extra = 0


@admin.register(Hopital)
class HopitalAdmin(admin.ModelAdmin):
    list_display = ("nom", "code", "ville", "actif")
    list_filter = ("actif", "ville")
    search_fields = ("nom", "code")
    inlines = [ServiceInline]


@admin.register(Service)
class ServiceAdmin(admin.ModelAdmin):
    list_display = ("nom", "code", "hopital", "actif")
    list_filter = ("hopital", "actif")
    search_fields = ("nom", "code")


@admin.register(Personnel)
class PersonnelAdmin(admin.ModelAdmin):
    list_display = ("matricule", "nom", "prenom", "categorie", "service", "actif")
    list_filter = ("categorie", "service__hopital", "service", "actif")
    search_fields = ("matricule", "nom", "prenom")


class LignePlanningInline(admin.TabularInline):
    model = LignePlanning
    extra = 0


class PreuveInline(admin.TabularInline):
    model = Preuve
    extra = 0


@admin.register(Planning)
class PlanningAdmin(admin.ModelAdmin):
    list_display = ("service", "periode", "statut", "verrouille", "cree_par", "date_soumission")
    list_filter = ("statut", "verrouille", "service__hopital")
    date_hierarchy = "periode"
    inlines = [LignePlanningInline, PreuveInline]


class LigneConsolidationInline(admin.TabularInline):
    model = LigneConsolidation
    extra = 0
    readonly_fields = ("gardes_source", "is_fraude")


@admin.register(Consolidation)
class ConsolidationAdmin(admin.ModelAdmin):
    list_display = ("hopital", "periode", "statut", "cree_par", "valide_par", "date_decision")
    list_filter = ("statut", "hopital")
    date_hierarchy = "periode"
    inlines = [LigneConsolidationInline]


@admin.register(Profil)
class ProfilAdmin(admin.ModelAdmin):
    list_display = ("user", "hopital", "service", "telephone")
    list_filter = ("hopital",)
    search_fields = ("user__username",)


@admin.register(AuditLog)
class AuditLogAdmin(admin.ModelAdmin):
    list_display = ("date", "utilisateur", "action", "modele", "objet_id", "adresse_ip")
    list_filter = ("action", "modele")
    search_fields = ("description", "utilisateur__username")
    readonly_fields = ("utilisateur", "action", "modele", "objet_id", "description", "adresse_ip", "date")

    def has_add_permission(self, request):
        return False  # le journal d'audit est en lecture seule

    def has_change_permission(self, request, obj=None):
        return False
