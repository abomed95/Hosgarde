"""
Tests automatisés — priorité au cœur anti-fraude du système.
"""

import datetime

from django.contrib.auth.models import User
from django.test import TestCase

from core.models import (
    Consolidation,
    Hopital,
    LigneConsolidation,
    LignePlanning,
    Personnel,
    Planning,
    Service,
)
from core.roles import creer_groupes
from core.services import generer_lignes_consolidation


class BaseDonnees(TestCase):
    """Jeu de données minimal partagé par les tests."""

    def setUp(self):
        creer_groupes()
        self.hop = Hopital.objects.create(nom="Hôpital Test", code="HT")
        self.urg = Service.objects.create(hopital=self.hop, nom="Urgences", code="URG")
        self.rea = Service.objects.create(hopital=self.hop, nom="Réa", code="REA")
        self.periode = datetime.date(2026, 5, 1)

        self.medecin = Personnel.objects.create(
            matricule="M1", nom="A", prenom="B",
            categorie=Personnel.CATEGORIE_MEDECIN, service=self.urg,
        )
        self.para = Personnel.objects.create(
            matricule="P1", nom="C", prenom="D",
            categorie=Personnel.CATEGORIE_PARAMEDICAL, service=self.urg,
        )
        self.intrus = Personnel.objects.create(
            matricule="P9", nom="E", prenom="F",
            categorie=Personnel.CATEGORIE_PARAMEDICAL, service=self.urg,
        )

    def _planning_soumis(self, service, lignes):
        p = Planning.objects.create(service=service, periode=self.periode)
        for personnel, nb in lignes:
            LignePlanning.objects.create(planning=p, personnel=personnel, nombre_gardes=nb)
        p.soumettre()
        return p


class TauxPrimeTest(BaseDonnees):
    def test_taux_selon_categorie(self):
        self.assertEqual(self.medecin.taux_garde, 50000)
        self.assertEqual(self.para.taux_garde, 28000)


class PlanningVerrouillageTest(BaseDonnees):
    def test_soumission_verrouille(self):
        p = self._planning_soumis(self.urg, [(self.medecin, 3)])
        self.assertTrue(p.verrouille)
        self.assertFalse(p.est_modifiable)
        self.assertEqual(p.total_gardes, 3)
        self.assertEqual(p.montant_total, 3 * 50000)


class ConsolidationGenerationTest(BaseDonnees):
    def test_agregation_multi_services(self):
        # Le même agent garde dans deux plannings : les gardes s'additionnent.
        self._planning_soumis(self.urg, [(self.medecin, 2), (self.para, 4)])
        self._planning_soumis(self.rea, [(self.medecin, 3)])

        cons = Consolidation.objects.create(hopital=self.hop, periode=self.periode)
        nb_src, nb_fraude = generer_lignes_consolidation(cons)

        self.assertEqual(nb_src, 2)
        self.assertEqual(nb_fraude, 0)
        ligne_med = cons.lignes.get(personnel=self.medecin)
        self.assertEqual(ligne_med.gardes_source, 5)   # 2 + 3
        self.assertEqual(ligne_med.gardes_retenu, 5)   # retenu = source par défaut
        self.assertEqual(cons.nb_alertes, 0)

    def test_detection_ajout_hors_source(self):
        """Un agent absent des plannings doit être marqué comme fraude."""
        self._planning_soumis(self.urg, [(self.para, 4)])
        cons = Consolidation.objects.create(hopital=self.hop, periode=self.periode)
        generer_lignes_consolidation(cons)

        # Injection manuelle d'un intrus (simulation d'un ajout administratif).
        LigneConsolidation.objects.create(
            consolidation=cons, personnel=self.intrus,
            gardes_source=0, gardes_retenu=10,
        )
        nb_src, nb_fraude = generer_lignes_consolidation(cons)

        self.assertEqual(nb_fraude, 1)
        ligne = cons.lignes.get(personnel=self.intrus)
        self.assertTrue(ligne.is_fraude)
        self.assertTrue(ligne.en_alerte)
        self.assertEqual(cons.nb_alertes, 1)

    def test_detection_ecart(self):
        """Un nombre retenu supérieur à la source génère un écart signalé."""
        self._planning_soumis(self.urg, [(self.para, 4)])
        cons = Consolidation.objects.create(hopital=self.hop, periode=self.periode)
        generer_lignes_consolidation(cons)

        ligne = cons.lignes.get(personnel=self.para)
        ligne.gardes_retenu = 9          # gonflé au-delà de la source (4)
        ligne.save()

        self.assertEqual(ligne.ecart, 5)
        self.assertTrue(ligne.en_alerte)
        self.assertEqual(cons.nb_alertes, 1)


class WorkflowValidationTest(BaseDonnees):
    def test_cycle_complet(self):
        self._planning_soumis(self.urg, [(self.medecin, 2)])
        cons = Consolidation.objects.create(hopital=self.hop, periode=self.periode)
        generer_lignes_consolidation(cons)
        self.assertTrue(cons.est_modifiable)

        cons.statut = Consolidation.STATUT_SOUMIS
        cons.save()
        self.assertFalse(cons.est_modifiable)

        cons.statut = Consolidation.STATUT_VALIDE
        cons.save()
        self.assertEqual(cons.montant_total, 2 * 50000)
