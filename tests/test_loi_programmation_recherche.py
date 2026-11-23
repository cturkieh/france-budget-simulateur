"""Loi de programmation de la recherche DANS la dépense de base ; curseur recherche publique en écart au voté.

Décisions du mainteneur du 23/11/2026 (sujet 4, lecture littérale de la loi n° 2020-1674 du 24 décembre 2020 de
programmation de la recherche pour les années 2021 à 2030) :
- programme 172 = crédits de paiement de la loi de finances initiale pour 2020 (état B) + écart de l'article 2 ;
- programme 193 = cible du Sénat pour 2026 (1 938 M€), puis 1 938 + (écart de l'année − écart de 2026, 169 M€) :
  l'article 2 se lit, pour ce programme, hors remboursement de la dette française auprès de l'Agence spatiale
  européenne (rapport annexé à la loi) ;
- programme 150 = incidence de l'année inscrite à l'article 2 ;
- composante votée S_t = M_t / I_t − M_2025 jusqu'en 2030 (le montant voté de 2025 × l'indice des prix retranché),
  puis volume stable ;
- 2026 au budget voté : la loi de finances de l'année prime sur la loi de programmation pour cette année-là (état B
  de la loi n° 2026-103 pour les programmes 172 et 193, l'incidence de la loi pour le programme 150, faute de montant
  observé) ; voté, pas exécuté (les mouvements de fin de gestion de 2026 ne sont pas lus). Un montant de 2026 non
  dépensé deviendrait, par l'atterrissage, une recette permanente ;
- la loi entre dans la dépense seulement, jamais dans le canal d'offre de la recherche : le curseur
  ``recherche_publique.budget`` se lit en écart au voté, 10 = suivre la trajectoire votée, loi comprise.

Limite (lot Documentation) : la ligne revient à la cible de la loi dès 2027, un niveau et non une marche annuelle,
alors que les budgets 2025 et 2026 sont sous la trajectoire : 10,83 → 12,02 Md€ entre 2026 et 2027 (+1,19), dont
0,50 de marche de la loi et 0,69 de rattrapage de l'écart de 2026 à la cible.

Montants recalculés ICI depuis les nombres imprimés, jamais relus dans le fichier livré.
"""
import pytest

from budget_simulator.depense import trajectoires as T
import budget_simulator.simulator as SIM
from budget_simulator.simulator import BudgetSimulatorV45

ID = 'loi_programmation_recherche'
# Loi de finances pour 2020 (loi n° 2019-1479), état B, crédits de paiement, euros : programme 172.
LFI_2020_P172 = 6_941_119_469
# Loi n° 2020-1674, art. 2 : écarts à la loi de finances initiale pour 2020, M€ courants (programmes 172 et 193) ;
# incidence des mesures de la loi sur le programme 150, M€ courants.
ECART_172 = {2025: 1455, 2026: 1816, 2027: 2193, 2028: 2499, 2029: 2805, 2030: 3110}
ECART_193 = {2025: 138, 2026: 169, 2027: 201, 2028: 232, 2029: 263, 2030: 294}
INCIDENCE_150 = {2025: 713, 2026: 820, 2027: 911, 2028: 1175, 2029: 1438, 2030: 1701}
# Sénat, rapport général sur le projet de loi de finances pour 2026, programme 193 : cible 2026 de la loi, M€.
CIBLE_SENAT_P193_2026 = 1938
# Loi de finances pour 2025 (loi n° 2025-127), état B, crédits de paiement, euros.
LFI_2025 = {'172': 8_168_080_700, '193': 1_809_190_845}
# Loi de finances pour 2026 (loi n° 2026-103), état B, crédits de paiement, euros.
LFI_2026 = {'172': 8_176_112_918, '193': 1_830_751_132}


def _m_eur(euros):
    return euros / 1e6


def _montants_attendus():
    """Md€ courants, année par année : la somme des trois programmes."""
    m = {2025: (_m_eur(LFI_2025['172']) + _m_eur(LFI_2025['193']) + INCIDENCE_150[2025]) / 1000,
         2026: (_m_eur(LFI_2026['172']) + _m_eur(LFI_2026['193']) + INCIDENCE_150[2026]) / 1000}
    for a in range(2027, 2031):
        p172 = _m_eur(LFI_2020_P172) + ECART_172[a]
        p193 = CIBLE_SENAT_P193_2026 + (ECART_193[a] - ECART_193[2026])
        m[a] = (p172 + p193 + INCIDENCE_150[a]) / 1000
    return m


def _loi():
    trouvees = [t for t in T.trajectoires_en_vigueur() if t.id == ID]
    assert len(trouvees) == 1, [t.id for t in T.trajectoires_en_vigueur()]
    return trouvees[0]


def test_la_table_livree_porte_la_loi_recherche_lue_comme_le_texte():
    loi = _loi()
    assert (loi.ligne, loi.mode, loi.apres, loi.sous_masse) == (
        'investissements', 'hausses_sur_2025', 'volume_stable', None)
    attendus = _montants_attendus()
    assert [a for a, _m in loi.montants] == list(range(2025, 2031))
    for a, m in loi.montants:
        assert m == pytest.approx(attendus[a], abs=1e-12), (a, m, attendus[a])


def test_le_programme_193_se_lit_sur_la_cible_du_senat_pas_sur_l_etat_b_de_2020():
    """La lecture « état B 2020 + écart » donnerait 2 021,6 + 169 = 2 190,6 M€ en 2026 pour le programme 193 ; le
    Sénat imprime 1 938 : la table suit le Sénat (252,6 M€ de moins chaque année de 2027 à 2030)."""
    etat_b_2020_p193 = 2_021_625_716 / 1e6
    loi = _loi()
    for a in range(2027, 2031):
        avec_etat_b = (_m_eur(LFI_2020_P172) + ECART_172[a] + etat_b_2020_p193 + ECART_193[a]
                       + INCIDENCE_150[a]) / 1000
        assert avec_etat_b - loi.montant(a) == pytest.approx(
            (etat_b_2020_p193 - (CIBLE_SENAT_P193_2026 - ECART_193[2026])) / 1000, abs=1e-12), a


def test_la_source_cite_les_textes_et_la_phrase_du_rapport_annexe():
    source = _loi().source
    for passage in ('n° 2020-1674', 'art. 2', '6 941 119 469', '1 938', '8 168 080 700', '1 809 190 845',
                    '8 176 112 918', '1 830 751 132', 'n° 2026-103', 'n° 2025-127',
                    'déduction faite du remboursement de la dette française auprès de l\'Agence spatiale européenne',
                    '277', 'volume stable', 'JORFARTI000053509625', 'pas exécuté', 'rattrapage',
                    '10,83 à 12,02 Md€'):
        assert passage in source, passage


@pytest.fixture
def sans_la_loi(monkeypatch):
    """La table livrée privée de la seule loi recherche, pour la simulation ET pour toute simulation de référence."""
    table = tuple(t for t in T.trajectoires_en_vigueur() if t.id != ID)
    assert len(table) == len(T.trajectoires_en_vigueur()) - 1
    monkeypatch.setattr(SIM, 'trajectoires_en_vigueur', lambda: table)


class _Releve(BudgetSimulatorV45):
    """Relève la contribution du canal recherche posée chaque année et compte les simulations de référence."""
    references = 0

    def update_potential_growth(self, *args, **kwargs):
        out = super().update_potential_growth(*args, **kwargs)
        self.__dict__.setdefault('_contributions_recherche', []).append(
            self._supply_bonus_by_key.get('recherche_publique', 0.0))
        return out

    def _simuler_le_pib_de_reference(self):
        type(self).references += 1
        return super()._simuler_le_pib_de_reference()


def _derouler(debut, mesures):
    _Releve.references = 0
    sim = _Releve(periods=10, mesures=dict(mesures), annee_debut=debut)
    sim.simulate()
    return sim


MODES = {'cadre 2028': 2028, 'historique': None}


@pytest.mark.parametrize('debut', MODES.values(), ids=list(MODES))
def test_le_programme_vide_n_a_aucun_effet_d_offre_de_recherche_avec_la_loi(debut):
    """Budget voté (programme vide) avec la loi dans la dépense : la composante votée porte bien la loi, et le canal
    recherche ne reçoit rien, aucune année (écart du curseur nul, stock ajouté nul, aucune simulation de
    référence)."""
    _loi()
    sim = _derouler(debut, {})
    assert sim._composantes_votees['investissements'] > 1.0, sim._composantes_votees
    assert set(sim._supply_flux.get('recherche_publique', [])) <= {0.0}
    assert sim._supply_stock.get('recherche_publique', 0.0) == 0.0
    assert sim._contributions_recherche and set(sim._contributions_recherche) == {0.0}
    assert _Releve.references == 0


@pytest.mark.parametrize('debut', MODES.values(), ids=list(MODES))
def test_le_programme_vide_n_a_aucun_effet_d_offre_de_recherche_sans_la_loi(sans_la_loi, debut):
    sim = _derouler(debut, {})
    assert sim._composantes_votees['investissements'] == 0.0
    assert set(sim._supply_flux.get('recherche_publique', [])) <= {0.0}
    assert sim._supply_stock.get('recherche_publique', 0.0) == 0.0
    assert sim._contributions_recherche and set(sim._contributions_recherche) == {0.0}
    assert _Releve.references == 0


@pytest.mark.parametrize('debut', MODES.values(), ids=list(MODES))
def test_le_curseur_se_lit_en_ecart_au_vote(monkeypatch, debut):
    """Curseur à 37 : l'écart qui entre au canal (27 Md€ par an dès le début du programme) et le stock ajouté sont
    identiques au bit avec et sans la loi ; seule la dépense de base porte la loi."""
    _loi()
    avec = _derouler(debut, {'recherche_publique': {'budget': 37}})
    table = tuple(t for t in T.trajectoires_en_vigueur() if t.id != ID)
    monkeypatch.setattr(SIM, 'trajectoires_en_vigueur', lambda: table)
    sans = _derouler(debut, {'recherche_publique': {'budget': 37}})
    flux = avec._supply_flux['recherche_publique']
    assert flux == sans._supply_flux['recherche_publique']
    assert set(flux) == ({27.0} if debut is None else {0.0, 27.0}), flux
    assert avec._supply_stock['recherche_publique'] == sans._supply_stock['recherche_publique']
    assert avec._composantes_votees['investissements'] > 1.0
    assert sans._composantes_votees['investissements'] == 0.0


# Tolérance du test de l'atterrissage, Md€ : neuf fois sous la plus proche des autres lectures de 2026 (lecture haute
# du § 17 : +0,469 Md€ ; cible de la loi : +0,688), et assez large pour une révision de 0,47 point de l'indice des
# prix des dépenses de 2026 de l'atterrissage (0,05 / 10,69 Md€ de 2025). Mesuré le 23/11/2026 : −0,0007 Md€.
TOLERANCE_ATTERRISSAGE_MD = 0.05


def _residuel_2026(monkeypatch, table):
    monkeypatch.setattr(SIM, 'trajectoires_en_vigueur', lambda: table)
    sim = BudgetSimulatorV45(periods=10, mesures={}, annee_debut=2028)
    sim.simulate()
    return sim._journal_atterrissage[2026]['deficit']['residuel_md_eur']


def test_la_valeur_de_2026_ne_cree_aucune_recette_persistante_a_l_atterrissage(monkeypatch):
    """Mode cadre (contrat du site), budget voté : l'écart résiduel de 2026 au solde observé entre dans le niveau des
    recettes pour toujours (engine/orchestrator.py, atterrissage). Avec 2026 au voté, la loi n'y ajoute rien : le
    résiduel avec la loi est celui sans la loi, à la tolérance près (le voté de 2026 vaut à peu près le voté de 2025
    × l'indice des prix). La cible de la loi en 2026 y ajouterait 0,69 Md€ de recettes, chaque année."""
    _loi()
    livree = T.trajectoires_en_vigueur()
    avec = _residuel_2026(monkeypatch, livree)
    sans = _residuel_2026(monkeypatch, tuple(t for t in livree if t.id != ID))
    assert avec is not None and sans is not None
    assert abs(avec - sans) <= TOLERANCE_ATTERRISSAGE_MD, (avec, sans)
