"""Formulaires du système de primes de garde."""

from django import forms
from django.forms import inlineformset_factory

from .models import (
    Consolidation,
    LigneConsolidation,
    LignePlanning,
    Personnel,
    Planning,
    Preuve,
)


class _BootstrapMixin:
    """Applique les classes Bootstrap à tous les widgets du formulaire."""

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for field in self.fields.values():
            widget = field.widget
            if isinstance(widget, (forms.CheckboxInput,)):
                widget.attrs.setdefault("class", "form-check-input")
            elif isinstance(widget, forms.Select):
                widget.attrs.setdefault("class", "form-select")
            else:
                widget.attrs.setdefault("class", "form-control")


class PlanningForm(_BootstrapMixin, forms.ModelForm):
    """Création d'un planning de service pour une période donnée."""

    class Meta:
        model = Planning
        fields = ["service", "periode"]
        widgets = {
            "periode": forms.DateInput(
                attrs={"type": "date"}, format="%Y-%m-%d"
            ),
        }

    def __init__(self, *args, services=None, **kwargs):
        super().__init__(*args, **kwargs)
        if services is not None:
            self.fields["service"].queryset = services
        self.fields["periode"].help_text = (
            "Choisissez n'importe quel jour du mois concerné "
            "(la période sera ramenée au 1er du mois)."
        )

    def clean_periode(self):
        periode = self.cleaned_data["periode"]
        # On normalise au 1er du mois.
        return periode.replace(day=1)


class LignePlanningForm(_BootstrapMixin, forms.ModelForm):
    class Meta:
        model = LignePlanning
        fields = ["personnel", "nombre_gardes"]

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        # Le modèle définit ``default=0`` ; sans cette neutralisation, une
        # ligne « extra » laissée vide serait considérée comme modifiée
        # (0 ≠ vide) et déclencherait à tort une erreur « champ obligatoire ».
        self.fields["nombre_gardes"].initial = None


# Formset pour saisir plusieurs lignes de planning d'un coup.
LignePlanningFormSet = inlineformset_factory(
    Planning,
    LignePlanning,
    form=LignePlanningForm,
    extra=3,
    can_delete=True,
)


class PreuveForm(_BootstrapMixin, forms.ModelForm):
    class Meta:
        model = Preuve
        fields = ["fichier", "description"]


class ConsolidationForm(_BootstrapMixin, forms.ModelForm):
    """Création d'une consolidation pour un hôpital et une période."""

    class Meta:
        model = Consolidation
        fields = ["hopital", "periode"]
        widgets = {
            "periode": forms.DateInput(attrs={"type": "date"}, format="%Y-%m-%d"),
        }

    def __init__(self, *args, hopitaux=None, **kwargs):
        super().__init__(*args, **kwargs)
        if hopitaux is not None:
            self.fields["hopital"].queryset = hopitaux

    def clean_periode(self):
        return self.cleaned_data["periode"].replace(day=1)


class LigneConsolidationForm(_BootstrapMixin, forms.ModelForm):
    """
    Édition d'une ligne de consolidation.

    L'administration ne peut ajuster que ``gardes_retenu`` et fournir
    une justification. Les champs source restent en lecture seule.
    """

    class Meta:
        model = LigneConsolidation
        fields = ["gardes_retenu", "commentaire"]

    def clean(self):
        cleaned = super().clean()
        # Un écart par rapport à la source doit être justifié.
        if self.instance and self.instance.pk:
            retenu = cleaned.get("gardes_retenu", self.instance.gardes_retenu)
            if retenu != self.instance.gardes_source and not cleaned.get("commentaire"):
                self.add_error(
                    "commentaire",
                    "Tout écart par rapport au planning source doit être justifié.",
                )
        return cleaned


# Formset en lecture/édition des lignes de consolidation (pas d'ajout/suppression).
LigneConsolidationFormSet = inlineformset_factory(
    Consolidation,
    LigneConsolidation,
    form=LigneConsolidationForm,
    extra=0,
    can_delete=False,
)


class RejetForm(_BootstrapMixin, forms.Form):
    """Motif de rejet d'une consolidation par le Ministère."""

    motif = forms.CharField(
        label="Motif du rejet",
        widget=forms.Textarea(attrs={"rows": 3}),
        help_text="Expliquez pourquoi la consolidation est renvoyée à l'hôpital.",
    )


class PersonnelForm(_BootstrapMixin, forms.ModelForm):
    class Meta:
        model = Personnel
        fields = ["matricule", "nom", "prenom", "categorie", "service", "actif"]
