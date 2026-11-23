"""Canal recherche : une panne remonte, jamais éteinte en silence (corrections D2 et D1 de la réfutation du 23/11/2026).

La garde générale d'``update_potential_growth`` (``except Exception``) met à zéro TOUS les canaux d'offre de l'année et
ne laisse qu'une trace ERROR : la réponse reste « valide » (HTTP 200). Deux pannes du canal recherche y tombaient :
- D2 (panne P3) : une erreur dans la construction de la simulation de référence, avant son ``simulate()`` : effets
  d'offre faux les années où le stock bouge ;
- D1 (panne P1) : une erreur de programmation dans l'entrée au stock ou la contribution du canal, qui tourne chaque
  année, même sans programme : tous les effets d'offre de tous les programmes éteints.
Elles remontent désormais, en moteur direct (exception nommée) et par l'API (HTTP 500). La garde générale reste en
place pour les autres canaux (question réservée au mainteneur) : dernier test.
"""
import importlib.util
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from budget_simulator.simulator import BudgetSimulatorV45

RACINE = Path(__file__).resolve().parent.parent
CLE = 'recherche_publique'
SANS_RECHERCHE = {'transition_ecologique': {'investissement': 30.0}}
AVEC_RECHERCHE = {CLE: {'budget': 20.0}}


@pytest.fixture(scope='module')
def client():
    spec = importlib.util.spec_from_file_location('api_recherche_pannes', RACINE / 'api.py')
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return TestClient(module.app, raise_server_exceptions=False)


def _simuler(mesures):
    return BudgetSimulatorV45(periods=10, mesures=mesures, annee_debut=2028).simulate()


def _par_api(client, mesures):
    return client.post('/simulate', json={'mesures': mesures, 'periods': 10, 'annee_debut': 2028})


def _reference_en_panne(self):
    raise KeyError('clé manquante simulée avant la simulation de référence')


def test_d2_une_erreur_de_construction_de_la_reference_remonte_nommee(monkeypatch):
    from budget_simulator.engine.growth import PibDeReferenceIndisponible
    monkeypatch.setattr(BudgetSimulatorV45, '_simuler_le_pib_de_reference', _reference_en_panne)
    with pytest.raises(PibDeReferenceIndisponible, match='KeyError'):
        _simuler(AVEC_RECHERCHE)


def test_d2_par_l_api_la_reponse_est_une_erreur_serveur(monkeypatch, client):
    monkeypatch.setattr(BudgetSimulatorV45, '_simuler_le_pib_de_reference', _reference_en_panne)
    assert _par_api(client, AVEC_RECHERCHE).status_code == 500
    # Un programme qui ne déplace pas le stock de recherche ne lit pas la référence : il n'est pas touché.
    assert _par_api(client, SANS_RECHERCHE).status_code == 200


def _entree_en_panne(flux, decalage):
    return 1 / 0


@pytest.mark.parametrize('mesures', [SANS_RECHERCHE, AVEC_RECHERCHE, {}], ids=['sans_recherche', 'avec_recherche', 'budget_vote'])
def test_d1_une_erreur_du_canal_recherche_remonte_meme_sans_programme(monkeypatch, mesures):
    from budget_simulator.engine.growth import ErreurDuCanalStock
    monkeypatch.setattr(BudgetSimulatorV45, '_entree_au_stock', staticmethod(_entree_en_panne))
    with pytest.raises(ErreurDuCanalStock, match='ZeroDivisionError'):
        _simuler(mesures)


def test_d1_par_l_api_la_reponse_est_une_erreur_serveur(monkeypatch, client):
    monkeypatch.setattr(BudgetSimulatorV45, '_entree_au_stock', staticmethod(_entree_en_panne))
    assert _par_api(client, SANS_RECHERCHE).status_code == 500
    assert _par_api(client, AVEC_RECHERCHE).status_code == 500


def test_la_garde_generale_reste_en_place_pour_les_autres_canaux(monkeypatch, caplog):
    """Une erreur hors du canal recherche (ici, la lecture des parts investies du canal des collectivités) garde le
    comportement de la garde générale : bonus d'offre de l'année nul, trace ERROR, simulation rendue."""
    def en_panne(self, *args, **kwargs):
        raise KeyError('panne simulée hors du canal recherche')
    monkeypatch.setattr(BudgetSimulatorV45, 'references_d_offre_des_parts_investies', en_panne)
    with caplog.at_level('ERROR', logger='budget_simulator.engine.growth'):
        df, detail, _ = _simuler(SANS_RECHERCHE)
    assert len(df) == 11
    assert all(v == 0.0 for v in detail['Bonus_Potentiel_Supply %'])
    assert any('supply-side bonus désactivé' in r.getMessage() for r in caplog.records)
