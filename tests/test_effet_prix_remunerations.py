"""Effet prix des rémunérations publiques sur le PIB en valeur publié (lot 5d des corrections d'équations).

Règle : le coût employeur de l'année des rémunérations publiques à effectifs constants — le canal ménages
``remunerations_publiques`` de TOUS les leviers, part « agents publics » du SMIC comprise
(``cout_employeur_des_remunerations``, source unique : le canal que lisent l'impulsion du lot 5b et le pouvoir
d'achat) — s'ajoute au PIB en valeur PUBLIÉ, en niveau, dans les deux sens. L'effet prix est une identité
comptable : l'exception du SMIC (coefficient propre) ne vaut que pour la demande. Le déflateur publié en est relevé d'autant (PIB publié = PIB
réel × déflateur publié), l'inflation publiée du déflateur est sa variation, et les ratios publiés (dette,
déficit, recettes, dépenses) sont rapportés au PIB publié. Rien n'entre dans le moteur : PIB nominal, déflateur et
inflation internes, IPC, croissance, chômage, soldes en euros, prime de taux, pouvoir d'achat, Gini restent ceux
de l'état sans effet prix.

Sources (METHODOLOGIE, encadré du lot 5d) : SEC 2010 § 10.28 (production non marchande évaluée à la somme de ses
coûts), § 10.30 et § 10.44 (une hausse de rémunération à effectifs constants est un prix) ; Mésange 2017 p. 92
(le prix de la valeur ajoutée non marchande suit le salaire moyen par tête non marchand) ; Insee Première
n° 1950, mai 2023 (le déflateur de la consommation des APU tiré par la revalorisation du point d'indice).

Contrat verrouillé ici, dans le moteur complet, à la précision machine (arrondi des sorties retiré) :

1. identité publiée : PIB = PIB réel × déflateur, avec et sans rémunération ; inflation publiée = variation du
   déflateur publié ;
2. le PIB publié porte, CHAQUE année, exactement le coût employeur de l'année (somme des canaux de tous les
   leviers, SMIC compris), ni plus (effectifs exclus) ni moins ;
3. ratios publiés = ratios internes × PIB interne / PIB publié ;
4. toute autre colonne (IPC, PIB réel, croissance, chômage, soldes et stocks en euros, recettes et dépenses en
   euros, taux, effort budgétaire, écart de production, potentiel, pouvoir d'achat, Gini, compétitivité) est
   identique au bit à l'état sans effet prix ;
5. sans rémunération, tout est identique au bit ; le SMIC seul relève le PIB publié du montant de son canal, et
   rien d'autre ;
6. symétrie de signe : une hausse et une baisse de même ampleur déplacent le PIB publié en miroir.
"""
import re
import sys
from pathlib import Path

import pytest

import budget_simulator.engine.orchestrator as orch
from budget_simulator.engine.paie_publique import facteur_cout_employeur, part_services_individuels
from budget_simulator.simulator import BudgetSimulatorV45, FiscalMultipliers

S = BudgetSimulatorV45
NETS = FiscalMultipliers.MESURES_MULTIPLICATEUR_NET
RACINE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RACINE / 'tests' / 'snapshots'))
from run_scenarios_full import PROFILS, SCENARIOS, pour_le_mode  # noqa: E402

PROGRAMMES = {
    'point_indice': {'fonction_publique': {'point_indice': 3.0}},
    'enseignants': {'education': {'salaires': 5}},
    'smic': {'smic': {'montant_brut': 2000}},
    'mixte': {'fonction_publique': {'point_indice': -2.0, 'effectifs': -40000},
              'education': {'salaires': 4, 'enseignants': 5000, 'budget': 66},
              'smic': {'montant_brut': 2000}, 'tva_rate': {'taux': 0.21}},
}
SANS_REMUNERATION = {
    'defense_et_tva': {'defense': {'budget': 60}, 'tva_rate': {'taux': 0.21}},
}
RATIOS = ('Dette/PIB %', 'Déficit/PIB %', 'Recettes/PIB %', 'Dépenses/PIB %')
INCHANGEES = {0: ('Croissance %', 'Inflation IPC %', 'Déficit', 'Dette', 'Chômage %', 'Gini', "Pouvoir d'Achat",
                  'Competitivite'),
              1: ('Recettes_Totales', 'Dépenses_Totales', 'Intérêts_Dette', 'Dépenses_Totales_Avec_Intérêts',
                  'Taux_Intérêt %', 'Effort_Budgétaire %', 'Multiplicateur', 'PIB_Réel_Base2025', 'Output_Gap %',
                  'Croissance_Potentielle %', 'Bonus_Potentiel_Supply %', 'Bonus_Offre_Travail %',
                  'Croissance_Potentielle_Totale %', 'RDB_Ménages_Md€', 'RDB_Effet_Mesures_Md€', 'Prix_Consommation')}


class _Canal(BudgetSimulatorV45):
    """Somme, année par année, du canal ``remunerations_publiques`` de tous les leviers (SMIC compris), dans les
    impacts réellement appliqués (après plafonds), au coût employeur : règle unique de la paie publique
    (17/11/2026), la part « agents publics » du SMIC, lue au brut, est portée au coût employeur
    (``facteur_cout_employeur`` : 370,0 / 247,6) ; les autres leviers émettent déjà un coût employeur."""

    def apply_measures(self, year, spending, revenues, gdp, inflation, unemployment):
        sp, rv, imp = super().apply_measures(year, spending, revenues, gdp, inflation, unemployment)
        total, postes_en_prix = 0.0, 0.0
        for m, bloc in imp.items():
            canaux = bloc.get('menages') if isinstance(bloc, dict) else None
            if isinstance(canaux, dict):
                total += facteur_cout_employeur(m) * float(canaux.get('remunerations_publiques', 0) or 0)
            # Part en prix des postes de la fonction publique (règle unique de la paie publique), déduite de leur
            # part en volume : volume × s / (1 − s).
            volume = float(bloc.get('emplois_publics', 0) or 0) if isinstance(bloc, dict) else 0.0
            if volume and m in ('fonction_publique', 'fonction_publique_reforme'):
                s = part_services_individuels(m)
                postes_en_prix += volume * s / (1.0 - s)
        self.__dict__.setdefault('_canal', {})[year] = total
        self.__dict__.setdefault('_postes_en_prix', {})[year] = postes_en_prix
        return sp, rv, imp


def _run(mesures, annee_debut, sans_effet_prix=False):
    mp = pytest.MonkeyPatch()
    try:
        mp.setattr(orch, 'round', lambda x, n=None: float(x), raising=False)
        if sans_effet_prix:
            mp.setattr(S, '_cout_remunerations_annee', lambda self, impacts: 0.0)
        sim = _Canal(periods=10, mesures=mesures, annee_debut=annee_debut)
        df, detail, _ = sim.simulate()
        df, detail = df.set_index('Année'), detail.set_index('Année')
        canal = sim.__dict__.get('_canal', {})
        _POSTES_EN_PRIX[(repr(mesures), annee_debut, sans_effet_prix)] = sim.__dict__.get('_postes_en_prix', {})
        return df, detail, canal
    finally:
        mp.undo()


CAS = [(nom, debut) for nom in list(PROGRAMMES) + list(SANS_REMUNERATION) for debut in (None, 2028)]


_POSTES_EN_PRIX = {}


def _mesures(nom):
    return PROGRAMMES.get(nom) or SANS_REMUNERATION[nom]


@pytest.fixture(scope='module')
def runs():
    cache = {}

    def run(nom, debut, sans_effet_prix=False):
        cle = (nom, debut, sans_effet_prix)
        if cle not in cache:
            cache[cle] = _run(_mesures(nom), debut, sans_effet_prix)
        return cache[cle]
    return run


@pytest.mark.parametrize('nom, debut', CAS)
def test_identite_publiee_pib_egal_pib_reel_fois_deflateur(runs, nom, debut):
    """PIB publié = PIB réel × déflateur publié, chaque année ; inflation publiée = variation du déflateur
    publié. Rompue si le PIB publié est relevé sans le déflateur."""
    df, detail, _ = runs(nom, debut)
    for an in df.index:
        assert df.at[an, 'PIB'] == pytest.approx(detail.at[an, 'PIB_Réel_Base2025'] * detail.at[an, 'Déflateur'],
                                                 rel=1e-12), (nom, debut, an)
    for an in df.index[1:]:
        assert df.at[an, 'Inflation %'] / 100 == pytest.approx(
            detail.at[an, 'Déflateur'] / detail.at[an - 1, 'Déflateur'] - 1, rel=1e-9, abs=1e-12), (nom, debut, an)


@pytest.mark.parametrize('debut', [None, 2028])
@pytest.mark.parametrize('nom', list(PROGRAMMES))
def test_le_pib_publie_porte_chaque_annee_le_cout_employeur_de_l_annee(runs, nom, debut):
    """Chaque année : PIB publié − PIB interne = somme des canaux de rémunération de tous les leviers, SMIC
    compris (coût employeur de l'année, en niveau), à la précision machine ; les postes n'y entrent que
    pour leur part rendue dans un service individuel, émise au canal (règle unique de la paie publique)."""
    avec, _, canal = runs(nom, debut)
    sans, _, _ = runs(nom, debut, sans_effet_prix=True)
    assert any(canal.values()), 'non-vacuité : le programme émet des rémunérations'
    for an in avec.index:
        assert avec.at[an, 'PIB'] - sans.at[an, 'PIB'] == pytest.approx(canal.get(an, 0.0), rel=1e-9, abs=1e-9), \
            (nom, debut, an)


@pytest.mark.parametrize('nom, debut', CAS)
def test_ratios_publies_rapportes_au_pib_publie(runs, nom, debut):
    """Ratio publié × PIB publié = ratio interne × PIB interne (dette, déficit, recettes, dépenses)."""
    avec, _, _ = runs(nom, debut)
    sans, _, _ = runs(nom, debut, sans_effet_prix=True)
    for col in RATIOS:
        for an in avec.index:
            assert avec.at[an, col] * avec.at[an, 'PIB'] == pytest.approx(sans.at[an, col] * sans.at[an, 'PIB'],
                                                                          rel=1e-12), (nom, debut, col, an)


@pytest.mark.parametrize('nom, debut', CAS)
def test_tout_le_reste_est_identique_au_bit(runs, nom, debut):
    """IPC, PIB réel, croissance, chômage, soldes et stocks en euros, taux, effort, écart de production,
    potentiel, pouvoir d'achat, Gini, compétitivité : identiques au bit à l'état sans effet prix. L'effet prix
    n'entre ni dans le PIB nominal interne ni dans l'IPC."""
    avec = runs(nom, debut)
    sans = runs(nom, debut, sans_effet_prix=True)
    for table, colonnes in INCHANGEES.items():
        for col in colonnes:
            assert list(avec[table][col]) == list(sans[table][col]), (nom, debut, col)


@pytest.mark.parametrize('nom, debut', [(n, d) for n in SANS_REMUNERATION for d in (None, 2028)])
def test_sans_remuneration_tout_est_identique_au_bit(runs, nom, debut):
    """Sans rémunération publique, le coût est nul et toutes les colonnes publiées sont celles de l'état
    sans effet prix, au bit. Règle unique de la paie publique (17/11/2026) : en mode cadre, le droit en vigueur
    porte une part de ses postes au canal (un prix) ; le programme n'en ajoute aucune (le canal est, chaque
    année, la seule part en prix de ces postes), et l'écart à l'état sans effet prix est alors exactement celui
    du lot 5d ; sans aucun canal, l'identité au bit tient sur toutes les colonnes."""
    avec, d_avec, canal = runs(nom, debut)
    sans, d_sans, _ = runs(nom, debut, sans_effet_prix=True)
    prix_postes = _POSTES_EN_PRIX[(repr(_mesures(nom)), debut, False)]
    for an, montant in canal.items():
        assert montant == pytest.approx(prix_postes.get(an, 0.0), rel=1e-12, abs=1e-12), (nom, an)
    if not any(canal.values()):
        assert avec.equals(sans) and d_avec.equals(d_sans), nom
    else:
        assert debut is not None, 'en mode historique, aucun droit en vigueur ne porte de canal'
        for an in avec.index:
            assert avec.at[an, 'PIB'] - sans.at[an, 'PIB'] == pytest.approx(canal.get(an, 0.0), rel=1e-9, abs=1e-9)


@pytest.mark.parametrize('debut', [None, 2028])
def test_hausse_et_baisse_en_miroir_sur_le_pib_publie(debut):
    """Point d'indice ±2 % : une hausse relève le PIB publié, une baisse l'abaisse, chaque année, de
    montants en miroir à 1 % près. Le miroir n'est pas exact au bit : le coût de l'année suit la masse
    salariale, indexée sur les prix, un peu différents après une hausse et après une baisse (mesuré :
    0,015 % la première année, 0,34 % la dixième) ; l'égalité exacte porte sur « écart = coût de
    l'année » (test précédent)."""
    ecarts = {}
    for signe in (+1, -1):
        mesures = {'fonction_publique': {'point_indice': 2.0 * signe}}
        avec, _, _ = _run(mesures, debut)
        sans, _, _ = _run(mesures, debut, sans_effet_prix=True)
        # Règle unique de la paie publique : en mode cadre, la part en prix des postes du droit en vigueur (même
        # signe dans les deux programmes) est retirée ; le miroir porte sur le point d'indice.
        prix_postes = _POSTES_EN_PRIX[(repr(mesures), debut, False)]
        ecarts[signe] = (avec['PIB'] - sans['PIB']).values - [prix_postes.get(an, 0.0) for an in avec.index]
    assert any(ecarts[+1])
    for h, b in zip(ecarts[+1], ecarts[-1]):
        if abs(h) > 1e-9 or abs(b) > 1e-9:   # au-dessous : arrondi du retrait des postes du droit en vigueur
            assert h > 0 > b, (h, b)
            assert abs(h / -b - 1) < 1e-2, (h, b)


@pytest.mark.parametrize('debut', [None, 2028])
def test_le_smic_seul_releve_le_pib_publie_de_sa_part_agents_publics(runs, debut):
    """La part « agents publics » de la hausse du SMIC est une hausse de rémunération à effectifs constants :
    elle reçoit l'effet prix comme les autres (identité comptable). Règle unique de la paie publique : ce
    montant est lu au brut, et le PIB publié est relevé de son coût employeur (brut × 370,0 / 247,6),
    chaque année ; toutes les colonnes internes restent identiques au bit."""
    avec, d_avec, canal = runs('smic', debut)
    sans, d_sans, _ = runs('smic', debut, sans_effet_prix=True)
    assert any(canal.values()), 'non-vacuité : le SMIC émet une part « agents publics »'
    for an in avec.index:
        assert avec.at[an, 'PIB'] - sans.at[an, 'PIB'] == pytest.approx(canal.get(an, 0.0), rel=1e-9, abs=1e-9), an
    for table, colonnes in INCHANGEES.items():
        for col in colonnes:
            assert list((avec, d_avec)[table][col]) == list((sans, d_sans)[table][col]), col


# --- Réfutation B du lot 5d : chiffres de « Ce qui bouge » liés à la mesure -----------------------------------

NOMBRES_EXPLICATION = {1: 'un', 2: 'deux', 3: 'trois', 4: 'quatre'}

def _fr(x, decimales, signe=False):
    t = f'{x:+.{decimales}f}' if signe else f'{x:.{decimales}f}'
    return t.replace('-', '−').replace('.', ',')


def _de_a(valeurs, decimales=3, signe=True):
    """« x à y », du plus petit au plus grand écart en valeur absolue ; « x » seul si les deux bornes s'écrivent
    pareil à cette précision. Écarts de signes contraires (relecture du 11/12/2026 : le tri par valeur absolue taisait
    un écart positif au milieu d'écarts négatifs) : bornes signées, de la plus basse à la plus haute, quel que soit
    ``signe``."""
    valeurs = list(valeurs)
    if min(valeurs) < 0 < max(valeurs):
        tri, signe = sorted(valeurs), True
    else:
        tri = sorted(valeurs, key=abs)
    bas, haut = _fr(tri[0], decimales, signe), _fr(tri[-1], decimales, signe)
    return bas if bas == haut else f"{bas} à {haut}"


def _sans_signe(valeurs, decimales=3):
    """« x à y » en valeur absolue, pour une phrase qui dit le sens en mots (« abaisse », « baisse ») : refuse des
    écarts de signes contraires, qu'elle tairait."""
    valeurs = list(valeurs)
    assert not (min(valeurs) < 0 < max(valeurs)), ('signes contraires', valeurs)
    return _de_a(valeurs, decimales, signe=False).replace('−', '')


def _rangs(resultats, cle, decimales=None, sens=1):
    """{nom: (rang, ex aequo)} des dix scénarios publiés sur ``cle`` 2032 (dette : 1 = la plus basse ; déficit, valeurs
    négatives, ``sens`` = −1 : 1 = le plus faible), en pleine précision ou arrondi à ``decimales`` (demi supérieur)."""
    from decimal import Decimal, ROUND_HALF_UP
    noms = [n for n in resultats if n is not None]
    v = {n: sens * (resultats[n][cle] if decimales is None else
                    float(Decimal(repr(resultats[n][cle])).quantize(Decimal(1).scaleb(-decimales), ROUND_HALF_UP)))
         for n in noms}
    return {n: (1 + sum(1 for m in noms if v[m] < v[n]), sum(1 for m in noms if v[m] == v[n]) > 1) for n in noms}


def _changements(avant, apres, cle, decimales=None, sens=1):
    """Rangs qui changent avec l'effet prix, sans nom de scénario : [((rang, ex aequo) avant, après)], triés."""
    ra, rp = _rangs(avant, cle, decimales, sens), _rangs(apres, cle, decimales, sens)
    return sorted((ra[n], rp[n]) for n in ra if ra[n] != rp[n])


def _publie_cadre(nom, leviers='tous'):
    """Scénario publié ``nom`` (None : référence), mode cadre 2028 comme le précalcul, pleine précision. ``leviers`` :
    'tous' (le lot), None (effet prix retiré : l'état du lot 5b) ou l'ensemble des leviers dont le coût compte."""
    from budget_simulator.engine.growth import cout_employeur_des_remunerations
    mp = pytest.MonkeyPatch()
    try:
        mp.setattr(orch, 'round', lambda x, n=None: float(x), raising=False)
        # Lot 5c (postérieur) neutralisé — part investie de la dotation nulle : les chiffres de l'encadré du lot 5d
        # sont ceux de son état (par rapport au lot 5b), pas ceux de la pile qui le suit.
        mp.setattr(S, 'PARTS_INVESTIES', {'collectivites': {'dotation': 0.0}})
        if leviers is None:
            mp.setattr(S, '_cout_remunerations_annee', lambda self, impacts: 0.0)
        elif leviers != 'tous':
            mp.setattr(S, '_cout_remunerations_annee', lambda self, impacts: cout_employeur_des_remunerations(
                {m: v for m, v in impacts.items() if m in leviers}))
        mesures = pour_le_mode(SCENARIOS[nom], 2028) if nom else {}
        df, _, rapport = S(periods=10, mesures=mesures, annee_debut=2028,
                           profils=(PROFILS.get(nom) or None) if nom else None).simulate()
        df = df.set_index('Année')
        emetteurs = {m for an in rapport['measure_impacts_by_year'] for m, v in an.items()
                     if m != 'Année' and isinstance(v, dict) and isinstance(v.get('menages'), dict)
                     and v['menages'].get('remunerations_publiques')}
        return {'dette': float(df.at[2032, 'Dette/PIB %']), 'deficit': float(df.at[2032, 'Déficit/PIB %']),
                'pib': float(df.at[2032, 'PIB']), 'inflation': [float(df.at[a, 'Inflation %']) for a in range(2028, 2033)],
                'euros_et_reel': [list(df[c]) for c in ('Dette', 'Déficit', 'Croissance %', 'Chômage %', 'Gini',
                                                        "Pouvoir d'Achat", 'Inflation IPC %')],
                'emetteurs': emetteurs}
    finally:
        mp.undo()


def _leviers_de_paie_propres(nom):
    """Leviers de la paie publique que le programme ``nom`` (None : référence) RELÈVE au-dessus du droit en vigueur
    du mode cadre 2028, lus dans ses PARAMÈTRES (mesures et profils), pas dans ses impacts :
    - ``fonction_publique`` si ``point_indice`` dépasse le droit (les effectifs n'en font pas partie : ils changent le
      nombre d'agents, pas leur rémunération unitaire) ;
    - ``education`` si ``salaires`` ou ``enseignants`` dépassent le droit (revalorisation, postes en plus) ;
    - ``smic`` si ``montant_brut`` dépasse le droit (part « agents publics » du SMIC).
    Re-déclaré le 24/11/2026 : depuis la règle unique de la paie publique (vague du moteur, décision du 17/11/2026),
    le droit en vigueur verse lui-même des rémunérations (point d'indice, part de ses postes rendue en service
    individuel) : TOUS les programmes, référence comprise, en émettent, et les impacts ne séparent plus les groupes
    ([11, 0, 0, 0] mesuré)."""
    if nom is None:
        return set()
    from budget_simulator.engine.cadre import CadreTemporel
    droit = CadreTemporel.preparer({}, 2028).etat.mesures_droit
    mesures, profils = pour_le_mode(SCENARIOS[nom], 2028), PROFILS.get(nom) or {}

    def releve(levier, param):
        defaut = float((droit.get(levier) or {}).get(param, 0) or 0)
        valeurs = [(mesures.get(levier) or {}).get(param)]
        valeurs += list(((profils.get(f'{levier}.{param}') or {}).get('valeurs') or {}).values())
        return any(isinstance(v, (int, float)) and float(v) > defaut for v in valeurs)
    propres = set()
    if releve('fonction_publique', 'point_indice'):
        propres.add('fonction_publique')
    if releve('education', 'salaires') or releve('education', 'enseignants'):
        propres.add('education')
    if releve('smic', 'montant_brut'):
        propres.add('smic')
    return propres


@pytest.mark.skipif(not SCENARIOS, reason="scenarios.json absent (fork moteur seul)")
def test_ce_qui_bouge_lie_a_la_mesure():
    """Réfutation B du lot 5d : le paragraphe « Ce qui bouge » de l'encadré (METHODOLOGIE) et la note d'EXPLICATION
    sont recalculés en PLEINE PRÉCISION et cherchés tels quels : dette et déficit 2032 rapportés au PIB, PIB publié
    2032, inflation du déflateur, décomposition par levier (chaque levier seul, et la part du SMIC retirée de
    l'ensemble). Les groupes de programmes sont lus dans les impacts (leviers qui versent une rémunération), sans
    nom de scénario. Vérifié aussi : la dette et le déficit en euros, la croissance, le chômage, le Gini, le pouvoir
    d'achat et l'indice des prix à la consommation sont identiques au bit, et les scénarios sans rémunération en
    tout. Rangs liés depuis la relecture du 11/12/2026 (la phrase « deux programmes échangent les 9ᵉ et 10ᵉ rangs »
    était fausse) : changements de rang de dette et de déficit 2032, sans nom de scénario, en pleine précision et aux
    deux arrondis, chacun cherché tel quel.

    Re-déclaré le 24/11/2026 (décision de la session, mandat de nuit du mainteneur) : les groupes sont lus dans les
    PARAMÈTRES des programmes (``_leviers_de_paie_propres``), les quatre catégories d'origine gardent leur sens :
    « point » (relève le point d'indice), « enseignants et SMIC », « enseignants », « aucun » (aucun levier de paie
    relevé, référence comprise). Répartition mesurée : [2, 1, 4, 4], celle d'avant la règle unique. « Aucun » ne
    veut plus dire « identique au bit » : le droit en vigueur verse lui-même des rémunérations, son effet prix est
    dans la référence (+0,003 point de dette 2032) ; un programme « aucun » a exactement les émetteurs de la
    référence et son effet prix à 0,001 point près. Les décompositions « seul » portent sur les programmes qui
    relèvent le levier. Les phrases de METHODOLOGIE et d'EXPLICATION sont à réécrire par le lot Documentation."""
    noms = list(SCENARIOS) + [None]
    avant = {n: _publie_cadre(n, None) for n in noms}
    apres = {n: _publie_cadre(n) for n in noms}
    groupes = {'point': [], 'enseignants_et_smic': [], 'enseignants': [], 'aucun': []}
    propres = {n: _leviers_de_paie_propres(n) for n in noms}
    d = {n: apres[n]['dette'] - avant[n]['dette'] for n in noms}
    for n in noms:
        em = propres[n]
        cle = ('point' if 'fonction_publique' in em else 'enseignants_et_smic' if 'smic' in em
               else 'enseignants' if em else 'aucun')
        groupes[cle].append(n)
        assert apres[n]['euros_et_reel'] == avant[n]['euros_et_reel'], n
        if cle == 'aucun':
            assert apres[n]['emetteurs'] == apres[None]['emetteurs'], n
            assert abs(d[n] - d[None]) < 0.001, (n, d[n], d[None])
    assert sum(1 for g in groupes.values() if g) >= 2, groupes                # non-vacuité
    assert [len(g) for g in groupes.values()] == [2, 1, 4, 4], groupes   # la référence est dans « aucun »
    point = sorted(groupes['point'], key=lambda n: d[n])
    pib = {n: (apres[n]['pib'] / avant[n]['pib'] - 1) * 100 for n in noms}
    remuneres = groupes['point'] + groupes['enseignants_et_smic'] + groupes['enseignants']
    inflation = {n: [x - y for x, y in zip(apres[n]['inflation'], avant[n]['inflation'])] for n in remuneres}
    seul = {lev: {n: _publie_cadre(n, {lev})['dette'] - avant[n]['dette'] for n in remuneres
                  if lev in propres[n]} for lev in ('fonction_publique', 'education', 'smic')}
    smic_retire = [d[n] - (_publie_cadre(n, apres[n]['emetteurs'] - {'smic'})['dette'] - avant[n]['dette'])
                   for n in seul['smic']]
    (ens_smic,) = groupes['enseignants_et_smic']
    methodologie = ' '.join(re.sub(r'\n>\s?', ' ', (RACINE / 'docs' / 'METHODOLOGIE.md')
                                   .read_text(encoding='utf-8')).split())
    for attendu in (
            f"Dette rapportée au PIB en 2032 : {_fr(d[point[0]], 3, True)} et {_fr(d[point[1]], 3, True)} point pour "
            f"les deux qui relèvent le point d'indice (PIB publié 2032 plus haut de {_fr(pib[point[0]], 2)} et "
            f"{_fr(pib[point[1]], 2)} %), {_fr(d[ens_smic], 3, True)} point pour un programme qui revalorise les "
            f"enseignants et relève le SMIC, de {_de_a([d[n] for n in groupes['enseignants']])} point pour les "
            f"quatre autres ; écart de déficit 2032 rapporté au PIB de "
            f"{_de_a([apres[n]['deficit'] - avant[n]['deficit'] for n in remuneres])} point (positif : déficit plus "
            f"faible)",
            f"écart d'inflation du déflateur publiée de "
            f"{_de_a([sum(v) / len(v) for v in inflation.values()])} point par an en moyenne sur "
            f"2028-2032 (jusqu'à {_fr(max(max(v) for v in inflation.values()), 2)} point l'année d'une forte hausse)",
            f"le point d'indice seul abaisse la dette rapportée au PIB de 2032 de "
            f"{' et '.join(_fr(-x, 3) for x in sorted(seul['fonction_publique'].values()))} point ; la "
            f"revalorisation des enseignants seule de {_sans_signe(seul['education'].values())}"
            f" point ; la part « agents publics » du SMIC seule de "
            f"{_sans_signe(seul['smic'].values())} point",
            f"mesurée en retirant la seule part du SMIC de l'ensemble, elle vaut "
            f"{_sans_signe(smic_retire)} point"):
        assert attendu in methodologie, attendu
    # Rangs (pleine précision ; sorties du moteur, deux décimales ; site, une décimale), sans nom de scénario.
    assert _changements(avant, apres, 'deficit', None, -1) == _changements(avant, apres, 'deficit', 2, -1) \
        == _changements(avant, apres, 'deficit', 1, -1) == []
    assert _changements(avant, apres, 'dette') == [((2, False), (3, False)), ((3, False), (2, False)),
                                                   ((6, False), (7, False)), ((7, False), (8, False)),
                                                   ((8, False), (9, False)), ((9, False), (6, False))]
    assert _changements(avant, apres, 'dette', 2) == [((1, True), (1, False)), ((1, True), (3, False)),
                                                      ((3, False), (2, False)), ((6, False), (6, True)),
                                                      ((7, False), (8, False)), ((8, False), (9, False)),
                                                      ((9, False), (6, True))]
    assert _changements(avant, apres, 'dette', 1) == [((1, True), (1, False)), ((1, True), (3, False)),
                                                      ((3, False), (2, False)), ((6, False), (6, True)),
                                                      ((7, False), (8, True)), ((8, False), (8, True)),
                                                      ((9, False), (6, True))]
    for attendu in (
            "en dette 2032 rapportée au PIB, six programmes changent de rang : l'un passe du 9ᵉ au 6ᵉ, trois reculent "
            "d'un rang (du 6ᵉ au 7ᵉ, du 7ᵉ au 8ᵉ, du 8ᵉ au 9ᵉ), deux échangent les 2ᵉ et 3ᵉ rangs ; déficit, "
            "croissance, chômage, pouvoir d'achat, compétitivité et Gini : aucun rang ne change",
            "Aux sorties du moteur (deux décimales), deux programmes ex æquo au 1ᵉʳ rang se départagent (1ᵉʳ et 3ᵉ), et "
            "celui qui passait du 9ᵉ au 6ᵉ y devient ex æquo avec celui qui était 6ᵉ ; aux valeurs affichées par le "
            "site (une décimale), s'y ajoute un ex æquo au 8ᵉ rang, entre ceux qui passaient du 7ᵉ au 8ᵉ et du 8ᵉ au "
            "9ᵉ ; en déficit, aucun rang ne change à aucune des deux précisions"):
        assert attendu in methodologie, attendu
    # « dont les postes supprimés pèsent plus que la revalorisation » : pour un programme du groupe « enseignants » dont
    # la dette monte, le levier des postes (fonction publique, part rendue dans un service individuel), compté seul,
    # la relève de plus que la revalorisation seule ne l'abaisse.
    for n in groupes['enseignants']:
        if d[n] > 0:
            assert 'fonction_publique' in apres[n]['emetteurs'], n
            postes = _publie_cadre(n, {'fonction_publique'})['dette'] - avant[n]['dette']
            assert postes > -seul['education'][n] > 0, (n, postes, seul['education'][n])
    explication = ' '.join((RACINE / 'docs' / 'EXPLICATION_MODELE_ECONOMIQUE.md').read_text(encoding='utf-8').split())
    for attendu in (
            f"baisse donc d'environ {_sans_signe([d[n] for n in point], 1)} point pour les deux "
            f"programmes qui relèvent fortement le point d'indice, de "
            f"{_sans_signe([d[n] for n in groupes['enseignants'] if d[n] < 0], 1)} point pour "
            f"{NOMBRES_EXPLICATION[sum(1 for n in groupes['enseignants'] if d[n] < 0)]} des "
            f"{NOMBRES_EXPLICATION[len(groupes['enseignants'])]} qui revalorisent les enseignants ; elle monte de "
            f"{_sans_signe([d[n] for n in groupes['enseignants'] if d[n] > 0], 1)} point pour "
            f"{'le dernier' if sum(1 for n in groupes['enseignants'] if d[n] > 0) == 1 else 'les autres'}, dont les "
            f"postes supprimés pèsent plus que la revalorisation",
            f"(jusqu'à {_fr(max(abs(x) for x in seul['smic'].values()), 1)} point pour un programme)"):
        assert attendu in explication, attendu

