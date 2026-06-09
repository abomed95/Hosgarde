"""
Modèles métier du système de suivi des primes de garde.

Chaîne de responsabilité (anti-fraude) :

    Responsable de service  →  Administration de l'hôpital  →  Ministère

    1. Le responsable d'un service saisit le planning des gardes de son
       service pour une période donnée, puis le SOUMET. Le planning est
       alors VERROUILLÉ : il devient une « source » immuable.

    2. L'administrateur de l'hôpital CONSOLIDE les plannings soumis. La
       consolidation est générée AUTOMATIQUEMENT à partir des sources :
       l'administration ne peut pas inventer du personnel. Tout écart
       entre la source et la valeur retenue est tracé et signalé.

    3. Le Ministère (Super Admin) VALIDE ou REJETTE la consolidation.
"""

from django.conf import settings
from django.contrib.auth.models import User
from django.db import models
from django.urls import reverse
from django.utils import timezone


# --------------------------------------------------------------------------- #
# Référentiels : hôpitaux, services, personnels
# --------------------------------------------------------------------------- #
class Hopital(models.Model):
    """Un hôpital public de Djibouti."""

    nom = models.CharField("Nom de l'hôpital", max_length=150)
    code = models.CharField("Code", max_length=20, unique=True)
    ville = models.CharField("Ville", max_length=100, default="Djibouti")
    actif = models.BooleanField("Actif", default=True)
    date_creation = models.DateTimeField("Créé le", auto_now_add=True)

    class Meta:
        verbose_name = "Hôpital"
        verbose_name_plural = "Hôpitaux"
        ordering = ["nom"]

    def __str__(self):
        return f"{self.nom} ({self.code})"


class Service(models.Model):
    """Un service hospitalier (Urgences, Maternité, Réanimation, ...)."""

    hopital = models.ForeignKey(
        Hopital, on_delete=models.CASCADE, related_name="services",
        verbose_name="Hôpital",
    )
    nom = models.CharField("Nom du service", max_length=120)
    code = models.CharField("Code", max_length=20)
    actif = models.BooleanField("Actif", default=True)

    class Meta:
        verbose_name = "Service"
        verbose_name_plural = "Services"
        ordering = ["hopital", "nom"]
        constraints = [
            models.UniqueConstraint(
                fields=["hopital", "code"], name="unique_service_par_hopital"
            )
        ]

    def __str__(self):
        return f"{self.nom} — {self.hopital.nom}"


class Personnel(models.Model):
    """Agent de l'hôpital (médecin ou paramédical) rattaché à un service."""

    CATEGORIE_MEDECIN = "MEDECIN"
    CATEGORIE_PARAMEDICAL = "PARAMEDICAL"
    CATEGORIE_CHOICES = [
        (CATEGORIE_MEDECIN, "Médecin"),
        (CATEGORIE_PARAMEDICAL, "Paramédical"),
    ]

    matricule = models.CharField("Matricule", max_length=30, unique=True)
    nom = models.CharField("Nom", max_length=80)
    prenom = models.CharField("Prénom", max_length=80)
    categorie = models.CharField(
        "Catégorie", max_length=20, choices=CATEGORIE_CHOICES
    )
    service = models.ForeignKey(
        Service, on_delete=models.PROTECT, related_name="personnels",
        verbose_name="Service",
    )
    actif = models.BooleanField("Actif", default=True)

    class Meta:
        verbose_name = "Personnel"
        verbose_name_plural = "Personnels"
        ordering = ["nom", "prenom"]

    def __str__(self):
        return f"{self.nom} {self.prenom} [{self.matricule}]"

    @property
    def nom_complet(self):
        return f"{self.nom} {self.prenom}"

    @property
    def taux_garde(self):
        """Montant en FDJ d'une garde selon la catégorie."""
        if self.categorie == self.CATEGORIE_MEDECIN:
            return settings.TAUX_GARDE_MEDECIN
        return settings.TAUX_GARDE_PARAMEDICAL


# --------------------------------------------------------------------------- #
# Niveau 1 : plannings soumis par les services (les « sources »)
# --------------------------------------------------------------------------- #
class Planning(models.Model):
    """Planning de gardes d'un service pour une période (mois) donnée."""

    STATUT_BROUILLON = "BROUILLON"
    STATUT_SOUMIS = "SOUMIS"
    STATUT_CHOICES = [
        (STATUT_BROUILLON, "Brouillon"),
        (STATUT_SOUMIS, "Soumis (verrouillé)"),
    ]

    service = models.ForeignKey(
        Service, on_delete=models.CASCADE, related_name="plannings",
        verbose_name="Service",
    )
    # 1er jour du mois concerné — sert de clé de période.
    periode = models.DateField("Période (mois)")
    statut = models.CharField(
        "Statut", max_length=15, choices=STATUT_CHOICES, default=STATUT_BROUILLON
    )
    verrouille = models.BooleanField("Verrouillé", default=False)

    cree_par = models.ForeignKey(
        User, on_delete=models.SET_NULL, null=True, related_name="plannings_crees",
        verbose_name="Créé par",
    )
    date_creation = models.DateTimeField("Créé le", auto_now_add=True)
    date_soumission = models.DateTimeField("Soumis le", null=True, blank=True)

    class Meta:
        verbose_name = "Planning de service"
        verbose_name_plural = "Plannings de service"
        ordering = ["-periode", "service"]
        constraints = [
            models.UniqueConstraint(
                fields=["service", "periode"], name="unique_planning_service_periode"
            )
        ]

    def __str__(self):
        return f"Planning {self.service.nom} — {self.periode:%m/%Y}"

    def get_absolute_url(self):
        return reverse("planning_detail", args=[self.pk])

    @property
    def est_modifiable(self):
        return self.statut == self.STATUT_BROUILLON and not self.verrouille

    @property
    def total_gardes(self):
        return sum(l.nombre_gardes for l in self.lignes.all())

    @property
    def montant_total(self):
        return sum(l.montant for l in self.lignes.all())

    def soumettre(self):
        """Verrouille définitivement le planning : il devient une source."""
        self.statut = self.STATUT_SOUMIS
        self.verrouille = True
        self.date_soumission = timezone.now()
        self.save(update_fields=["statut", "verrouille", "date_soumission"])


class LignePlanning(models.Model):
    """Une ligne du planning : un agent et son nombre de gardes."""

    planning = models.ForeignKey(
        Planning, on_delete=models.CASCADE, related_name="lignes",
        verbose_name="Planning",
    )
    personnel = models.ForeignKey(
        Personnel, on_delete=models.PROTECT, verbose_name="Personnel"
    )
    nombre_gardes = models.PositiveIntegerField("Nombre de gardes", default=0)

    class Meta:
        verbose_name = "Ligne de planning"
        verbose_name_plural = "Lignes de planning"
        ordering = ["personnel__nom"]
        constraints = [
            models.UniqueConstraint(
                fields=["planning", "personnel"], name="unique_personnel_par_planning"
            )
        ]

    def __str__(self):
        return f"{self.personnel.nom_complet} — {self.nombre_gardes} garde(s)"

    @property
    def montant(self):
        return self.nombre_gardes * self.personnel.taux_garde


class Preuve(models.Model):
    """Pièce justificative (scan d'émargement, feuille de garde signée...)."""

    planning = models.ForeignKey(
        Planning, on_delete=models.CASCADE, related_name="preuves",
        verbose_name="Planning",
    )
    fichier = models.FileField("Fichier", upload_to="preuves/%Y/%m/")
    description = models.CharField("Description", max_length=200, blank=True)
    televerse_par = models.ForeignKey(
        User, on_delete=models.SET_NULL, null=True, verbose_name="Téléversé par"
    )
    date = models.DateTimeField("Téléversé le", auto_now_add=True)

    class Meta:
        verbose_name = "Preuve"
        verbose_name_plural = "Preuves"
        ordering = ["-date"]

    def __str__(self):
        return f"Preuve {self.pk} — {self.planning}"


# --------------------------------------------------------------------------- #
# Niveau 2 : consolidation par l'administration de l'hôpital
# --------------------------------------------------------------------------- #
class Consolidation(models.Model):
    """
    Liste consolidée d'un hôpital pour une période.

    Elle agrège tous les plannings SOUMIS des services de l'hôpital.
    Le contenu est généré automatiquement : l'administration ne peut
    pas y introduire un agent absent des plannings sources.
    """

    STATUT_EN_COURS = "EN_COURS"
    STATUT_SOUMIS = "SOUMIS_MINISTERE"
    STATUT_VALIDE = "VALIDE"
    STATUT_REJETE = "REJETE"
    STATUT_CHOICES = [
        (STATUT_EN_COURS, "En cours de consolidation"),
        (STATUT_SOUMIS, "Soumise au Ministère"),
        (STATUT_VALIDE, "Validée par le Ministère"),
        (STATUT_REJETE, "Rejetée par le Ministère"),
    ]

    hopital = models.ForeignKey(
        Hopital, on_delete=models.CASCADE, related_name="consolidations",
        verbose_name="Hôpital",
    )
    periode = models.DateField("Période (mois)")
    statut = models.CharField(
        "Statut", max_length=20, choices=STATUT_CHOICES, default=STATUT_EN_COURS
    )

    cree_par = models.ForeignKey(
        User, on_delete=models.SET_NULL, null=True,
        related_name="consolidations_creees", verbose_name="Consolidé par",
    )
    date_creation = models.DateTimeField("Créée le", auto_now_add=True)
    date_soumission = models.DateTimeField("Soumise le", null=True, blank=True)

    valide_par = models.ForeignKey(
        User, on_delete=models.SET_NULL, null=True, blank=True,
        related_name="consolidations_validees", verbose_name="Décision par",
    )
    date_decision = models.DateTimeField("Décision le", null=True, blank=True)
    motif_rejet = models.TextField("Motif du rejet", blank=True)

    class Meta:
        verbose_name = "Consolidation"
        verbose_name_plural = "Consolidations"
        ordering = ["-periode", "hopital"]
        constraints = [
            models.UniqueConstraint(
                fields=["hopital", "periode"],
                name="unique_consolidation_hopital_periode",
            )
        ]

    def __str__(self):
        return f"Consolidation {self.hopital.nom} — {self.periode:%m/%Y}"

    def get_absolute_url(self):
        return reverse("consolidation_detail", args=[self.pk])

    @property
    def est_modifiable(self):
        return self.statut in (self.STATUT_EN_COURS, self.STATUT_REJETE)

    @property
    def total_gardes_retenu(self):
        return sum(l.gardes_retenu for l in self.lignes.all())

    @property
    def montant_total(self):
        return sum(l.montant for l in self.lignes.all())

    @property
    def lignes_en_alerte(self):
        """Lignes présentant un écart ou une suspicion de fraude."""
        return [l for l in self.lignes.all() if l.en_alerte]

    @property
    def nb_alertes(self):
        return len(self.lignes_en_alerte)


class LigneConsolidation(models.Model):
    """
    Une ligne de la liste consolidée.

    * ``gardes_source``  : nombre de gardes issu des plannings soumis
                           (somme sur tous les services) — NON modifiable.
    * ``gardes_retenu``  : nombre retenu par l'administration — modifiable,
                           mais tout écart est tracé et signalé.
    * ``is_fraude``      : True si l'agent ne figure dans AUCUNE source
                           (ajout hors planning = fraude potentielle).
    """

    consolidation = models.ForeignKey(
        Consolidation, on_delete=models.CASCADE, related_name="lignes",
        verbose_name="Consolidation",
    )
    personnel = models.ForeignKey(
        Personnel, on_delete=models.PROTECT, verbose_name="Personnel"
    )
    gardes_source = models.PositiveIntegerField("Gardes (source)", default=0)
    gardes_retenu = models.PositiveIntegerField("Gardes (retenu)", default=0)
    is_fraude = models.BooleanField("Ajout hors source", default=False)
    commentaire = models.CharField("Justification de l'écart", max_length=255, blank=True)

    class Meta:
        verbose_name = "Ligne de consolidation"
        verbose_name_plural = "Lignes de consolidation"
        ordering = ["personnel__nom"]
        constraints = [
            models.UniqueConstraint(
                fields=["consolidation", "personnel"],
                name="unique_personnel_par_consolidation",
            )
        ]

    def __str__(self):
        return f"{self.personnel.nom_complet} — {self.gardes_retenu} garde(s)"

    @property
    def ecart(self):
        """Écart entre la valeur retenue et la source."""
        return self.gardes_retenu - self.gardes_source

    @property
    def en_alerte(self):
        """Ligne à surveiller : ajout hors source ou écart non nul."""
        return self.is_fraude or self.ecart != 0

    @property
    def montant(self):
        return self.gardes_retenu * self.personnel.taux_garde


# --------------------------------------------------------------------------- #
# Profil utilisateur : rattachement à un hôpital / service (périmètre)
# --------------------------------------------------------------------------- #
class Profil(models.Model):
    """Étend l'utilisateur Django avec son périmètre d'action."""

    user = models.OneToOneField(
        User, on_delete=models.CASCADE, related_name="profil",
        verbose_name="Utilisateur",
    )
    hopital = models.ForeignKey(
        Hopital, on_delete=models.SET_NULL, null=True, blank=True,
        verbose_name="Hôpital de rattachement",
    )
    service = models.ForeignKey(
        Service, on_delete=models.SET_NULL, null=True, blank=True,
        verbose_name="Service de rattachement",
    )
    telephone = models.CharField("Téléphone", max_length=30, blank=True)

    class Meta:
        verbose_name = "Profil"
        verbose_name_plural = "Profils"

    def __str__(self):
        return f"Profil de {self.user.username}"


# --------------------------------------------------------------------------- #
# Audit : journal complet « qui a fait quoi, quand »
# --------------------------------------------------------------------------- #
class AuditLog(models.Model):
    """Journal d'audit immuable de toutes les actions sensibles."""

    utilisateur = models.ForeignKey(
        User, on_delete=models.SET_NULL, null=True, verbose_name="Utilisateur"
    )
    action = models.CharField("Action", max_length=60)
    modele = models.CharField("Objet concerné", max_length=60, blank=True)
    objet_id = models.CharField("Identifiant", max_length=40, blank=True)
    description = models.TextField("Description", blank=True)
    adresse_ip = models.GenericIPAddressField("Adresse IP", null=True, blank=True)
    date = models.DateTimeField("Date", auto_now_add=True)

    class Meta:
        verbose_name = "Entrée d'audit"
        verbose_name_plural = "Journal d'audit"
        ordering = ["-date"]

    def __str__(self):
        qui = self.utilisateur.username if self.utilisateur else "système"
        return f"[{self.date:%d/%m/%Y %H:%M}] {qui} — {self.action}"
