"""Suppléments votés DANS la chaîne des lignes de dépense (``budget_simulator/depense/trajectoires.py``).

Chaque ligne porte un facteur de volume organique ``f`` (son rythme) et une
composante votée ``S`` (volume, Md€ de 2025), recalculée chaque année depuis les
euros votés et l'indice de prix des dépenses de l'année ``I`` (calculé AVANT
les composantes). Volume de la ligne : base × f + S ; masse de la ligne :
(base × f + S) × I ; la récurrence chaînée de la dépense reste la seule.

Le fichier livré (``budget_simulator/data/trajectoires_votees.json``) peut être
vide : ces tests chargent leurs trajectoires depuis un fichier TEMPORAIRE, avec
les deux formules qu'il doit savoir porter sans code nouveau :
- défense (ligne ``defense_equipement``, « hausses en euros sur 2025 ») :
  S_t = LPM_t / I_t − LPM_2025 jusqu'en 2030, puis S_2030 (volume stable) ;
  LPM : loi n° 2026-791, art. 3 ;
- contribution à l'Union européenne (sous-masse de ``autres``) :
  S_t = cible_t / I_t − 22,983 × f_autres,t ; cible 28,44 (2026, loi
  n° 2026-103, art. 143), 30,9 (2027, annexe « Relations financières avec
  l'Union européenne » du projet de loi de finances pour 2027), puis
  cible_t = 30,9 × I_t / I_2027.
Identité avec un calcul hors chaîne (supplément ajouté au retour, sans toucher
l'état chaîné) : à entrées macroéconomiques égales, niveau chaîné = dépense
organique + Σ S × I, facteurs organiques identiques au bit.
"""
import json
import math

import pytest

from budget_simulator.constants import CONTRIBUTION_UE_2025_MD, INDEXATION_DEPENSES_INFLATION_PASSEE
from budget_simulator.depense import trajectoires as T
from budget_simulator.depense.lignes import BASES_LIGNES_2025, SOUS_MASSES_2025
from budget_simulator.simulator import BudgetSimulatorV45

LPM = {2025: 50.5, 2026: 57.1, 2027: 63.3, 2028: 69.5, 2029: 72.6, 2030: 75.7}
UE = {2026: 28.44, 2027: 30.9}

DEFENSE = {
    'id': 'defense_essai', 'ligne': 'defense_equipement', 'mode': 'hausses_sur_2025',
    'montants_md_eur_courants': {str(a): v for a, v in LPM.items()}, 'apres': 'volume_stable',
    'source': 'essai : loi n° 2026-791, art. 3',
}
CONTRIBUTION_UE = {
    'id': 'ue_essai', 'ligne': 'autres', 'mode': 'niveau_sous_masse', 'sous_masse': 'contribution_ue',
    'montants_md_eur_courants': {str(a): v for a, v in UE.items()}, 'apres': 'prix',
    'source': 'essai : loi n° 2026-103, art. 143 ; annexe du projet de loi de finances pour 2027',
}

# Entrées macroéconomiques fixes, les mêmes pour chaque déroulé (PIB, inflation, inflation passée, chômage, écart).
ENTREES = [(3000.0 * 1.03 ** t, 0.012 + 0.001 * t, 0.011 + 0.001 * t, 0.075 + 0.001 * (t % 3), 0.0)
           for t in range(1, 11)]


def _fichier(tmp_path, entrees, nom='trajectoires.json'):
    chemin = tmp_path / nom
    chemin.write_text(json.dumps({'description': 'essai', 'remplacement': 'essai', 'trajectoires': entrees},
                                 ensure_ascii=False), encoding='utf-8')
    return chemin


def _derouler(trajectoires):
    """Dix appels de calculate_expenditures aux entrées fixes ; relevé de chaque année."""
    sim = BudgetSimulatorV45(periods=10)
    sim._trajectoires_votees = trajectoires
    sim._reset_state()
    releve = []
    for year, (gdp, pi, pi_prev, u, gap) in enumerate(ENTREES, start=1):
        entree = sim.depenses_primaires_precedentes
        pi_idx = INDEXATION_DEPENSES_INFLATION_PASSEE * pi_prev + (1 - INDEXATION_DEPENSES_INFLATION_PASSEE) * pi
        indice_tete = sim.indice_prix_depenses() * (1 + pi_idx)
        sortie = sim.calculate_expenditures(gdp, pi, pi_prev, u, year, gap)
        releve.append({
            'annee': 2025 + year, 'entree': entree, 'sortie': sortie, 'D': sim.depenses_primaires_precedentes,
            'I_tete': indice_tete, 'I': sim.indice_prix_depenses(), 'f': dict(sim._spending_factors),
            'S': dict(sim._composantes_votees),
            'masses': {c: sim.masse_categorie_nominale(c) for c in sim.spending_categories_base}})
    return sim, releve


@pytest.fixture(scope='module')
def deux_lois(tmp_path_factory):
    return T.lire_trajectoires(_fichier(tmp_path_factory.mktemp('traj'), [DEFENSE, CONTRIBUTION_UE]))


def test_le_fichier_livre_se_lit():
    assert isinstance(T.trajectoires_en_vigueur(), tuple)
    assert T.lire_trajectoires(T.TRAJECTOIRES_VOTEES_PATH) == T.trajectoires_en_vigueur()


def test_le_format_porte_la_formule_de_la_defense(deux_lois):
    _sim, rel = _derouler(deux_lois)
    s2030 = None
    for r in rel:
        a, I = r['annee'], r['I_tete']
        attendu = LPM[a] / I - LPM[2025] if a <= 2030 else s2030
        if a == 2030:
            s2030 = attendu
        assert abs(r['S']['defense_equipement'] - attendu) <= 1e-12, a
        # en euros de l'année : base × f × I + LPM_t − LPM_2025 × I (jusqu'en 2030)
        if a <= 2030:
            euros = BASES_LIGNES_2025['defense_equipement'] * r['f']['defense_equipement'] * I + LPM[a] - LPM[2025] * I
            assert abs(r['masses']['defense_equipement'] - euros) <= 1e-9, a


def test_le_format_porte_la_formule_de_la_contribution_ue(deux_lois):
    _sim, rel = _derouler(deux_lois)
    i2027 = next(r['I_tete'] for r in rel if r['annee'] == 2027)
    for r in rel:
        a, I = r['annee'], r['I_tete']
        cible = UE[a] if a in UE else 30.9 * I / i2027
        porte = CONTRIBUTION_UE_2025_MD * r['f']['autres'] * I          # part que la ligne porte déjà
        assert abs((porte + r['S']['autres'] * I) - cible) <= 1e-9, a   # la sous-masse vaut la cible votée
        assert abs(r['S']['autres'] - (cible / I - CONTRIBUTION_UE_2025_MD * r['f']['autres'])) <= 1e-12, a


def test_masse_de_ligne_somme_et_indice(deux_lois):
    """masse = (base × f + S) × I ; Σ masses = niveau chaîné ; l'indice relu après
    l'appel est celui de la tête (I_t−1 × (1 + π_idx)), à l'arrondi près."""
    _sim, rel = _derouler(deux_lois)
    for r in rel:
        for c, m in r['masses'].items():
            assert abs(m - (BASES_LIGNES_2025[c] * r['f'][c] + r['S'][c]) * r['I']) <= 1e-9, (r['annee'], c)
        assert abs(sum(r['masses'].values()) - r['D']) <= 1e-9 * r['D'], r['annee']
        assert abs(r['I'] - r['I_tete']) <= 1e-12 * r['I_tete'], r['annee']


def test_identite_avec_le_supplement_hors_chaine(deux_lois):
    """Niveau chaîné = dépense organique (table vide) + Σ S × I, à entrées égales ;
    facteurs organiques identiques au bit (la vue « facteur organique » ne voit
    pas la loi) ; indice identique à l'arrondi près."""
    _a, avec = _derouler(deux_lois)
    _b, sans = _derouler(())
    for x, y in zip(avec, sans):
        assert x['f'] == y['f'], x['annee']
        assert all(v == 0.0 for v in y['S'].values())
        assert abs(x['I_tete'] - y['I_tete']) <= 1e-12 * y['I_tete'], x['annee']
        supplement = sum(x['S'].values()) * x['I_tete']
        assert abs(x['D'] - (y['D'] + supplement)) <= 1e-9 * y['D'], x['annee']


def test_la_chaine_reste_le_retour_de_l_annee(deux_lois):
    _sim, rel = _derouler(deux_lois)
    for avant, apres in zip(rel, rel[1:]):
        assert apres['entree'] == avant['sortie'] == avant['D'], apres['annee']


@pytest.mark.parametrize('annee_debut', [None, 2028])
def test_f_etat_chaine_avec_trajectoires(deux_lois, annee_debut):
    """test_f (tests/test_baseline_properties.py) sous trajectoires non vides, en
    simulation complète : entrée de l'appel N+1 = retour de l'appel N ; l'appel
    hors effet propre part du même état chaîné ET des mêmes composantes que
    l'appel définitif de son année (il ne les écrit pas)."""
    definitifs, hors, entrees_hors = [], [], []

    class Spy(BudgetSimulatorV45):
        def _niveaux_hors_effet_propre(self, *args):
            hors.append(True)
            try:
                return super()._niveaux_hors_effet_propre(*args)
            finally:
                hors.pop()

        def calculate_expenditures(self, *args, **kwargs):
            etat = (self.depenses_primaires_precedentes, dict(self._composantes_votees),
                    json.dumps(self._etat_trajectoires, sort_keys=True))
            out = super().calculate_expenditures(*args, **kwargs)
            (entrees_hors if hors else definitifs).append((etat, out))
            return out

    sim = Spy(periods=10, mesures={'defense': {'budget': 65}}, annee_debut=annee_debut)
    sim._trajectoires_votees = deux_lois
    sim.simulate()
    assert len(definitifs) == 10
    assert [e for e, _ in entrees_hors] == [e for e, _ in definitifs]
    for (avant, sortie), (apres, _o) in zip(definitifs, definitifs[1:]):
        assert apres[0] == sortie
    assert any(v != 0.0 for v in definitifs[-1][0][1].values())


def test_deux_trajectoires_sur_une_ligne_s_ajoutent(tmp_path):
    autre = dict(DEFENSE, id='defense_bis', montants_md_eur_courants={'2025': 1.0, '2026': 3.0},
                 source='essai')
    _s1, un = _derouler(T.lire_trajectoires(_fichier(tmp_path, [DEFENSE], 'a.json')))
    _s2, deux = _derouler(T.lire_trajectoires(_fichier(tmp_path, [DEFENSE, autre], 'b.json')))
    bis_2026 = 3.0 / deux[0]['I_tete'] - 1.0                     # puis volume stable
    for x, y in zip(un, deux):
        assert abs(y['S']['defense_equipement'] - (x['S']['defense_equipement'] + bis_2026)) <= 1e-9, x['annee']


def test_la_sous_masse_de_l_ue_reste_dans_sa_ligne():
    ligne, montant = SOUS_MASSES_2025['contribution_ue']
    assert ligne == 'autres' and montant == CONTRIBUTION_UE_2025_MD
    for nom, (ligne, montant) in SOUS_MASSES_2025.items():
        assert 0 < montant <= BASES_LIGNES_2025[ligne], nom


DEFAUTS = {
    'cle-inconnue': lambda e: dict(e, rythme=0.01),
    'cle-absente': lambda e: {k: v for k, v in e.items() if k != 'source'},
    'ligne-inconnue': lambda e: dict(e, ligne='armement'),
    'mode-inconnu': lambda e: dict(e, mode='niveau'),
    'apres-inconnu': lambda e: dict(e, apres='rythme'),
    'source-vide': lambda e: dict(e, source=' '),
    'annees-non-consecutives': lambda e: dict(e, montants_md_eur_courants={'2025': 50.5, '2027': 63.3}),
    'sans-2025': lambda e: dict(e, montants_md_eur_courants={'2026': 57.1, '2027': 63.3}),
    'seulement-2025': lambda e: dict(e, montants_md_eur_courants={'2025': 50.5}),
    'montant-non-fini': lambda e: dict(e, montants_md_eur_courants={'2025': 50.5, '2026': float('inf')}),
    'montant-booleen': lambda e: dict(e, montants_md_eur_courants={'2025': 50.5, '2026': True}),
    'annee-mal-ecrite': lambda e: dict(e, montants_md_eur_courants={'2025': 50.5, '26': 57.1}),
    'sous-masse-hors-mode': lambda e: dict(e, sous_masse='contribution_ue'),
}
DEFAUTS_UE = {
    'sous-masse-inconnue': lambda e: dict(e, sous_masse='rien'),
    'sous-masse-d-une-autre-ligne': lambda e: dict(e, ligne='sante'),
    'sous-masse-absente': lambda e: {k: v for k, v in e.items() if k != 'sous_masse'},
    'sous-masse-des-2025': lambda e: dict(e, montants_md_eur_courants={'2025': 22.983, '2026': 28.44}),
}


@pytest.mark.parametrize('nom', list(DEFAUTS) + list(DEFAUTS_UE))
def test_une_entree_mal_formee_est_refusee(tmp_path, nom):
    entree = DEFAUTS[nom](DEFENSE) if nom in DEFAUTS else DEFAUTS_UE[nom](CONTRIBUTION_UE)
    with pytest.raises(RuntimeError):
        T.lire_trajectoires(_fichier(tmp_path, [entree]))


def test_un_fichier_mal_forme_est_refuse(tmp_path):
    with pytest.raises(RuntimeError):
        T.lire_trajectoires(tmp_path / 'absent.json')
    with pytest.raises(RuntimeError):
        T.lire_trajectoires(_fichier(tmp_path, [DEFENSE, dict(DEFENSE)]))   # identifiant en double
    chemin = tmp_path / 'sans_description.json'
    chemin.write_text(json.dumps({'trajectoires': []}), encoding='utf-8')
    with pytest.raises(RuntimeError):
        T.lire_trajectoires(chemin)
    chemin.write_text('{', encoding='utf-8')
    with pytest.raises(RuntimeError):
        T.lire_trajectoires(chemin)


def test_apres_la_derniere_annee_sans_etat_est_une_erreur(deux_lois):
    """Une année au-delà de la dernière année votée sans passage par celle-ci
    (état absent) lève, plutôt que de rendre une composante nulle en silence."""
    sim = BudgetSimulatorV45(periods=10)
    sim._trajectoires_votees = deux_lois
    sim._reset_state()
    with pytest.raises(RuntimeError):
        sim.calculate_expenditures(*ENTREES[0][:4], 8, 0.0)


def test_valeurs_finies(deux_lois):
    _sim, rel = _derouler(deux_lois)
    assert all(math.isfinite(v) for r in rel for v in r['S'].values())


@pytest.mark.parametrize('annee_debut', [None, 2028])
def test_deux_simulations_de_la_meme_instance_sont_identiques(deux_lois, annee_debut):
    """Re-simulation d'une instance sous une table non vide : identique au bit.
    ``_reset_state`` remet les composantes votées à zéro et vide la mémoire des
    trajectoires ; sans cette remise, la seconde simulation partirait des
    composantes de 2035 (mutation M14 de la réfutation du 23/11/2026, qu'aucun
    test ne voyait)."""
    sim = BudgetSimulatorV45(periods=10, mesures={'defense': {'budget': 65}}, annee_debut=annee_debut)
    sim._trajectoires_votees = deux_lois
    premiere, details_1, _ = sim.simulate()
    assert any(v != 0.0 for v in sim._composantes_votees.values()) and sim._etat_trajectoires
    seconde, details_2, _ = sim.simulate()
    assert premiere.equals(seconde) and details_1.equals(details_2)
    sim._reset_state()
    assert all(v == 0.0 for v in sim._composantes_votees.values())
    assert sim._etat_trajectoires == {}


# --- Formats acceptés en silence jusqu'au 23/11/2026 (réfutation) : désormais refusés bruyamment ---

def test_deux_niveaux_pour_une_meme_sous_masse_sont_refuses(tmp_path):
    """Deux trajectoires de niveau pour la même sous-masse fixeraient deux fois son
    niveau (leurs composantes s'ajouteraient) : refusé au chargement."""
    bis = dict(CONTRIBUTION_UE, id='ue_bis', source='essai')
    with pytest.raises(RuntimeError, match='contribution_ue'):
        T.lire_trajectoires(_fichier(tmp_path, [CONTRIBUTION_UE, bis]))


@pytest.mark.parametrize('texte', [
    '{"description": "a", "description": "b", "remplacement": "r", "trajectoires": []}',
    ('{"description": "d", "remplacement": "r", "trajectoires": [{"id": "x", "ligne": "defense_equipement", '
     '"mode": "hausses_sur_2025", "montants_md_eur_courants": {"2025": 50.5, "2026": 57.1, "2026": 60.0}, '
     '"apres": "volume_stable", "source": "s"}]}'),
    ('{"description": "d", "remplacement": "r", "trajectoires": [{"id": "x", "ligne": "defense_equipement", '
     '"mode": "hausses_sur_2025", "montants_md_eur_courants": {"2025": 50.5, "2026": 57.1}, '
     '"apres": "volume_stable", "apres": "prix", "source": "s"}]}'),
], ids=['racine', 'montants', 'entree'])
def test_une_cle_json_en_double_est_refusee(tmp_path, texte):
    """Une clé JSON répétée (la dernière gagnait en silence) est refusée au chargement."""
    chemin = tmp_path / 'double.json'
    chemin.write_text(texte, encoding='utf-8')
    with pytest.raises(RuntimeError, match='en double'):
        T.lire_trajectoires(chemin)


def test_un_volume_de_ligne_negatif_leve(tmp_path):
    """Une loi qui ferait passer le volume d'une ligne sous zéro (base × f + S < 0)
    lève au calcul, avec la ligne et l'année, au lieu de produire une dépense
    négative en silence."""
    baisse = dict(DEFENSE, id='baisse', ligne='education_fonct',
                  montants_md_eur_courants={'2025': 100.0, '2026': 40.0}, source='essai')
    sim = BudgetSimulatorV45(periods=1)
    sim._trajectoires_votees = T.lire_trajectoires(_fichier(tmp_path, [baisse]))
    sim._reset_state()
    with pytest.raises(RuntimeError, match='education_fonct.*2026'):
        sim.calculate_expenditures(*ENTREES[0][:4], 1, 0.0)


def test_un_montant_de_2025_superieur_a_la_base_de_la_ligne_est_accepte(tmp_path):
    """Une loi dont le montant de 2025 dépasse la base de sa ligne d'accueil est
    acceptée (la base n'est pas comparée à M_2025 : elle peut n'en porter qu'une
    partie) ; la composante ne compte que la hausse votée au-delà du montant de 2025
    (masse = base × f × I + M_t − M_2025 × I).

    Re-déclaré le 23/11/2026 (vague du moteur, lot L11) sur des montants
    SYNTHÉTIQUES : le cas réel qui le motivait (loi militaire 50,5 Md€ en 2025, ligne
    defense_equipement 25) n'existe plus depuis le découpage des lignes (la ligne vaut
    55,3). Montants d'essai : ceux de la loi militaire augmentés de la base de la
    ligne, de sorte que M_2025 dépasse la base quelle qu'elle soit ; la masse de la
    ligne est vérifiée chaque année jusqu'en 2030, comme pour la défense réelle."""
    base = BASES_LIGNES_2025['defense_equipement']
    montants = {a: v + base for a, v in LPM.items()}
    au_dela = dict(DEFENSE, id='au_dela_de_la_base',
                   montants_md_eur_courants={str(a): v for a, v in montants.items()}, source='essai')
    assert montants[2025] > base
    trajectoires = T.lire_trajectoires(_fichier(tmp_path, [au_dela]))
    assert trajectoires
    _sim, rel = _derouler(trajectoires)
    for r in rel:
        a, I = r['annee'], r['I_tete']
        if a <= 2030:
            euros = base * r['f']['defense_equipement'] * I + montants[a] - montants[2025] * I
            assert abs(r['masses']['defense_equipement'] - euros) <= 1e-9, a
