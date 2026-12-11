"""Pourquoi les dettes des scénarios publiés sont proches en 2032 : les chiffres que publie METHODOLOGIE
(§ « Pourquoi les dettes des programmes sont proches en 2032 », décision du mainteneur du 24/11/2026 : aucun
multiplicateur changé, l'explication écrite) sont RECALCULÉS ici et doivent figurer tels quels dans ce passage.

Convention du dépôt (tests/test_multiplicateurs_centraux_v067.py, tests/test_chiffres_publies_v061.py) : un chiffre
mesuré cité en prose est recalculé à chaque exécution et cherché tel quel, à la précision publiée. La bande est donc
celle de l'arrondi publié : un changement du moteur qui déplace un chiffre d'une unité de sa dernière décimale fait
rougir le test, et le passage est à réaligner (ou la variation à expliquer).

Ce qui est gardé :
1. la réponse du simulateur à une coupe de dépense courante de 1 point de PIB, permanente dès 2028, sur le budget
   voté en mode cadre (PIB en volume et ratio de dette, ans 1, 2, 3 et 5), sa persistance, son effet sur les prix,
   le seuil de première année (forme d'Eyraud et Weber, FMI WP/13/67, 2013, p. 5) et l'année où le ratio repasse
   durablement sous le budget voté, pour trois familles, posées d'un coup ou montées d'un cinquième par an ;
2. les quatre jeux de réglages de la sensibilité (A simulateur, B bas de fourchette OFCE, C haut de fourchette
   Mésange, D convention de la Commission) : chacun doit reproduire, dans ce moteur, le chemin de sa source (sinon
   le calage est à refaire : les profils et coefficients ci-dessous sont ceux calés le 24/11/2026) ;
3. sous ces quatre réglages, l'écart entre la plus haute et la plus basse des dettes des dix scénarios publiés
   (2032 et 2035) et le rang de chacun.

Mêmes leviers que le banc de calage des multiplicateurs : dépense courante = ``collectivites``, transferts =
``retraites``, impôts = ``tva_rate`` (recette générique, sans passage dans les prix), investissement = ``education``
(demande seule). Le choc est AJOUTÉ à l'impact du levier dans le scénario. Scénarios : ``scenarios.json`` du site
(``BUDGETLAB_SCENARIOS_JSON``), au contrat du site (dix ans, mode cadre 2028) ; sans lui (dépôt du moteur seul),
le module est sauté, comme tests/test_chiffres_publies_v061.py.
"""
import copy
import json
import os
import pathlib

import pytest

import budget_simulator.simulator as simulateur
from budget_simulator import constants
from budget_simulator.simulator import BudgetSimulatorV45

_RACINE = pathlib.Path(__file__).resolve().parent.parent
METHODO = _RACINE / 'docs' / 'METHODOLOGIE.md'
TITRE = '### Pourquoi les dettes des programmes sont proches en 2032'
DEBUT = 2028
ANNEES = list(range(DEBUT, 2036))

# famille → (levier, flux, signe de l'économie)
CHOCS = {
    'coupe': ('collectivites', 'depenses', -1),
    'transferts': ('retraites', 'depenses', -1),
    'impots': ('tva_rate', 'recettes', +1),
    'investissement': ('education', 'depenses', +1),
}

# --- Chemins publiés (LU), niveau du PIB en volume, choc permanent de 1 point de PIB, valeur absolue -------------
# OFCE, e-mod.fr : Ducoudré, Plane et Sampognaro, Policy Brief n° 17 (19/04/2017), p. 15, tableau 5, années 1 à 5.
OFCE_DEPENSE = (0.6, 0.9, 0.9, 0.7, 0.6)
# Mésange 2017 (Insee et DG Trésor, document de travail G2017/04) : dépense générique p. 105 (1, 2, 3, 5 ans) ; la
# 4e année, non publiée, est interpolée entre 3 et 5 ans (DÉDUIT). TVA p. 112, IR p. 117, CSG p. 115, investissement
# public p. 102 (5 ans).
MESANGE_DEPENSE = (0.78, 1.06, 1.03, (1.03 + 0.86) / 2, 0.86)
MESANGE_TVA_5ANS = 0.81
_IR, _CSG = (0.41, 0.83, 0.88, 0.81), (0.41, 0.84, 0.90, 0.81)
_IR_CSG = [(a + b) / 2 for a, b in zip(_IR, _CSG)]
MESANGE_TRANSFERTS = (_IR_CSG[0], _IR_CSG[1], _IR_CSG[2], (_IR_CSG[2] + _IR_CSG[3]) / 2, _IR_CSG[3])
MESANGE_INVESTISSEMENT_5ANS = 0.93
# Commission européenne, Debt Sustainability Monitor 2025 (Institutional Paper 332), encadré 2.5 et sa note (1) :
# multiplicateur 0,6 l'année de l'ajustement, écart de production refermé d'un tiers par an (chemin DÉDUIT).
COMMISSION = (0.6, 0.4, 0.2, 0.0, 0.0, 0.0)

# --- Réglages calés le 24/11/2026 (moteur d44e590), posés en mémoire : profils et coefficients k ---------------
VARIANTES = {
    'A': {},
    'B': {
        'DECAY_PROFILE_TAXES': (0.7882409593604813, 0.546352457320548, 0.2302459365439423, -0.03114211148992379,
                                0.04852987342009686, 0.05),
        'MULT_HAUSSE_IMPOTS': 0.6753940360804465, 'MULT_BAISSE_IMPOTS': 0.6753940360804465,
        'MULT_TRANSFERTS': 0.5888608334596741, 'MULT_INVESTISSEMENT': 0.9434857249323677,
    },
    'C': {
        'DECAY_PROFILE_TAXES': (1.0247132471686258, 0.5660423054881464, 0.23195129101275064, 0.15301788355649976,
                                0.13111226552584118, 0.05),
        'MULT_HAUSSE_IMPOTS': 0.7651328249120786, 'MULT_BAISSE_IMPOTS': 0.7651328249120786,
        'DECAY_PROFILE_TRANSFERS': (0.5567410013445288, 0.682878100428614, 0.29472269043982785, 0.18118620132552904,
                                    0.1709142725074891, 0.02),
    },
    'D': {
        'DECAY_PROFILE_TAXES': (0.7882409593604813, -0.10917431099111562, -0.15940428202686538,
                                -0.21072086173346122, 0.00034473215133837786, 0.0001448739091214074),
        'MULT_HAUSSE_IMPOTS': 0.811, 'MULT_BAISSE_IMPOTS': 0.811,
        'DECAY_PROFILE_TRANSFERS': (0.814481782724573, -0.11236286489581188, -0.16440483901187034,
                                    -0.21748004245690838, 0.00021801932136191043, 6.74127882801372e-05),
        'DECAY_PROFILE_INVEST': (0.488165682737036, -0.06564539111638792, -0.09733826744703815,
                                 -0.12975940792658425, 0.00039883389441280285, 0.0004150414061771159),
    },
}
# Précision d'une source = demi-unité de sa dernière décimale publiée (convention de PRECISION_DU_TABLEAU,
# tests/test_multiplicateurs_centraux_v067.py) : OFCE et chemin de la Commission à une décimale, Mésange à deux. Le
# moteur n'est pas exactement linéaire (taux, prix) : le calage par système linéaire laisse jusqu'à 0,003 point.
PRECISION_UNE_DECIMALE = 0.05
PRECISION_DEUX_DECIMALES = 0.005


def _scenarios():
    env = (os.environ.get('BUDGETLAB_SCENARIOS_JSON') or '').strip()
    for chemin in ([pathlib.Path(env)] if env else []) + [
            _RACINE / '..' / '..' / 'frontend-react' / 'src' / 'data' / 'scenarios.json']:
        if chemin.exists():
            return json.loads(chemin.read_text(encoding='utf-8'))
    return None


def _fr(x, decimales=2, signe=False):
    """Format de la doc : virgule décimale, signe moins typographique (U+2212)."""
    s = f'{x:+.{decimales}f}' if signe else f'{x:.{decimales}f}'
    return s.replace('-', '−').replace('.', ',')


def _regler(mp, reglage):
    for nom, valeur in reglage.items():
        if nom.startswith('MULT_'):
            mp.setattr(constants, nom, valeur)
            mp.setattr(simulateur, nom, valeur)
        else:
            mp.setattr(BudgetSimulatorV45, nom, tuple(valeur))


def _simuler(scenario, choc=None, forme='permanent'):
    """Le scénario au contrat du site ; en option, une économie (ou une dépense) de 1 point de PIB par an dès 2028,
    posée d'un coup ou montée d'un cinquième par an. Renvoie {année: grandeurs}."""
    levier, flux, signe = CHOCS[choc] if choc else (None, None, 0)

    class _Sim(BudgetSimulatorV45):
        def apply_measures(self, year, spending, revenues, gdp, inflation, unemployment):
            sp, rv, imp = super().apply_measures(year, spending, revenues, gdp, inflation, unemployment)
            if levier and year >= DEBUT:
                part = 1.0 if forme == 'permanent' else min(1.0, (year - DEBUT + 1) / 5.0)
                x = 0.01 * part * gdp * signe
                imp = dict(imp)
                cur = dict(imp.get(levier) or {})
                cur[flux] = float(cur.get(flux, 0) or 0) + x
                imp[levier] = cur
                if flux == 'depenses':
                    sp += x
                else:
                    rv += x
            return sp, rv, imp

    kw = dict(periods=10, mesures=copy.deepcopy(scenario['apiMeasures']), annee_debut=DEBUT)
    if scenario.get('profils'):
        kw['profils'] = copy.deepcopy(scenario['profils'])
    df, annuel, _ = _Sim(**kw).simulate()
    df = df.set_index('Année')
    annees = list(df.index)
    return {a: dict(pib=float(df.loc[a, 'PIB']), dette=float(df.loc[a, 'Dette']),
                    reel=float(annuel['PIB_Réel_Base2025'][i]), recettes=float(annuel['Recettes_Totales'][i]))
            for i, a in enumerate(annees)}


def _ratio(s, a):
    return 100 * s[a]['dette'] / s[a]['pib']


def _ecart_reel(base, cas):
    """Écart du PIB en volume au budget voté, en % (valeur absolue), 2028-2035."""
    return [abs(100 * (cas[a]['reel'] / base[a]['reel'] - 1)) for a in ANNEES]


@pytest.fixture(scope='module')
def scenarios():
    s = _scenarios()
    if s is None:
        pytest.skip('scenarios.json introuvable (fork moteur public seul)')
    return s


@pytest.fixture(scope='module')
def passage():
    texte = METHODO.read_text(encoding='utf-8')
    assert TITRE in texte, f'METHODOLOGIE ne contient plus le passage « {TITRE} »'
    debut = texte.index(TITRE)
    fin = texte.find('\n### ', debut + len(TITRE))
    return ' '.join(texte[debut:fin if fin > 0 else len(texte)].split())


@pytest.fixture(scope='module')
def precision():
    """Pleine précision des sorties, comme le banc des multiplicateurs."""
    import budget_simulator.engine.orchestrator as orch
    with pytest.MonkeyPatch.context() as mp:
        mp.setattr(orch, 'round', lambda x, n=None: float(x), raising=False)
        yield mp


@pytest.fixture(scope='module')
def choc_sur_le_budget_vote(scenarios, precision):
    vote = scenarios['plf_2026']
    base = _simuler(vote)
    cas = {(f, forme): _simuler(vote, f, forme) for f in ('coupe', 'transferts', 'impots')
           for forme in ('permanent', 'rampe')}
    return base, cas


def _absents(passage, attendus):
    return [a for a in attendus if ' '.join(a.split()) not in passage]


def test_reponse_a_une_coupe_publiee(passage, choc_sur_le_budget_vote):
    """Tableau de la réponse du simulateur (ans 1, 2, 3, 5), persistance, prix, PIB en valeur."""
    base, cas = choc_sur_le_budget_vote
    coupe = cas[('coupe', 'permanent')]
    reel = _ecart_reel(base, coupe)
    ratio = [_ratio(coupe, a) - _ratio(base, a) for a in ANNEES]
    nominal = [100 * (coupe[a]['pib'] / base[a]['pib'] - 1) for a in ANNEES]
    prix = [100 * ((1 + n / 100) / (1 - r / 100) - 1) for n, r in zip(nominal, reel)]
    ans = (0, 1, 2, 4)
    attendus = [
        '| Simulateur : PIB en volume | ' + ' | '.join(_fr(reel[i]) for i in ans) + ' |',
        ('| Simulateur : ratio de dette (écart au budget voté, en points de PIB) | '
         + ' | '.join(_fr(ratio[i], signe=True) for i in ans) + ' |'),
        (f'il culmine à {_fr(max(reel))} point la 3ᵉ année et en garde {_fr(reel[4])} la 5ᵉ '
         f'({_fr(100 * reel[4] / max(reel), 0)} % de son pic)'),
        f'le PIB en valeur est plus bas de {_fr(-nominal[4])} %',
        f'le prix du PIB de {_fr(-prix[4])} %',
    ]
    assert max(reel) == reel[2], reel   # le pic est bien la 3e année
    absents = _absents(passage, attendus)
    assert not absents, 'METHODOLOGIE ne publie plus la mesure (moteur ou doc à réaligner) :\n' + '\n'.join(absents)


def test_seuil_de_premiere_annee_publie(passage, choc_sur_le_budget_vote):
    """Seuil d'Eyraud et Weber 1 / (dette + recettes), effets de première année et ratio de première année."""
    base, cas = choc_sur_le_budget_vote
    dette = base[DEBUT - 1]['dette'] / base[DEBUT - 1]['pib']
    recettes = base[DEBUT]['recettes'] / base[DEBUT]['pib']
    # effet de première année par point de PIB d'économie (le choc vaut 1 % du PIB : l'écart en % est l'effet)
    m = {f: _ecart_reel(base, cas[(f, 'permanent')])[0] for f in ('coupe', 'transferts', 'impots')}
    d1 = {f: _ratio(cas[(f, 'permanent')], DEBUT) - _ratio(base, DEBUT) for f in m}
    predit = -1 + m['coupe'] * (dette + recettes)
    seuil = 1 / (dette + recettes)
    # le sens mesuré suit la formule : au-dessus du seuil, le ratio monte la première année
    for f in ('coupe', 'transferts'):
        assert m[f] > seuil and d1[f] > 0, (f, m[f], seuil, d1[f])
    attendus = [
        f'1 / ({_fr(dette)} + {_fr(recettes)}) ≈ {_fr(1 / (dette + recettes))}',
        (f"{_fr(m['coupe'])} pour une coupe de dépense courante, {_fr(m['transferts'])} pour une baisse "
         f"de transferts, {_fr(m['impots'])} pour une hausse d'impôts"),
        (f"la coupe fait monter le ratio de {_fr(d1['coupe'], signe=True)} point ({_fr(predit, signe=True)} "
         f"par la formule"),
        f"la baisse de transferts de {_fr(d1['transferts'], signe=True)}",
        f"la hausse d'impôts le laisse à {_fr(d1['impots'], signe=True)}",
    ]
    absents = _absents(passage, attendus)
    assert not absents, 'METHODOLOGIE ne publie plus la mesure (moteur ou doc à réaligner) :\n' + '\n'.join(absents)


def test_annee_ou_le_ratio_repasse_sous_le_budget_vote_publiee(passage, choc_sur_le_budget_vote):
    base, cas = choc_sur_le_budget_vote
    noms = {'coupe': 'Coupe de dépense courante', 'transferts': 'Baisse de transferts', 'impots': "Hausse d'impôts"}

    def sous(f, forme):
        d = [_ratio(cas[(f, forme)], a) - _ratio(base, a) for a in ANNEES]
        return next((str(ANNEES[i]) for i in range(len(d)) if all(y < 0 for y in d[i:])), 'après 2035')
    attendus = [f'| {noms[f]} | {sous(f, "permanent")} | {sous(f, "rampe")} |' for f in noms]
    absents = _absents(passage, attendus)
    assert not absents, 'METHODOLOGIE ne publie plus la mesure (moteur ou doc à réaligner) :\n' + '\n'.join(absents)


def _chemins(scenario, reglage):
    with pytest.MonkeyPatch.context() as mp:
        _regler(mp, reglage)
        base = _simuler(scenario)
        return {f: _ecart_reel(base, _simuler(scenario, f)) for f in CHOCS}


@pytest.fixture(scope='module')
def chemins(scenarios, precision):
    return {v: _chemins(scenarios['plf_2026'], VARIANTES[v]) for v in VARIANTES}


def test_chaque_variante_reproduit_sa_source(chemins):
    """Le calage du 24/11/2026 reproduit, dans CE moteur, le chemin de chaque source. Rouge : refaire le calage
    (profils et coefficients k) avant de republier la sensibilité."""
    A, B, C, D = (chemins[v] for v in 'ABCD')
    ecarts = []

    def verifier(nom, mesure, cible, precision=PRECISION_DEUX_DECIMALES):
        if abs(mesure - cible) > precision:
            ecarts.append(f'{nom} : {mesure:.4f} contre {cible:.4f}')
    for i, cible in enumerate(OFCE_DEPENSE):
        verifier(f'B dépense an {i + 1}', B['coupe'][i], cible, PRECISION_UNE_DECIMALE)
    rapport = OFCE_DEPENSE[4] / A['coupe'][4]        # DÉDUIT : impôts et transferts réduits dans ce rapport à 5 ans
    verifier('B impôts an 5', B['impots'][4], rapport * A['impots'][4])
    verifier('B transferts an 5', B['transferts'][4], rapport * A['transferts'][4])
    verifier('B investissement an 5', B['investissement'][4], MESANGE_INVESTISSEMENT_5ANS)
    for i, cible in enumerate(MESANGE_DEPENSE):
        verifier(f'C dépense an {i + 1}', C['coupe'][i], cible)
    for i, cible in enumerate(MESANGE_TRANSFERTS):
        verifier(f'C transferts an {i + 1}', C['transferts'][i], cible)
    verifier('C impôts an 5', C['impots'][4], MESANGE_TVA_5ANS)
    for f in CHOCS:
        for i, cible in enumerate(COMMISSION):
            verifier(f'D {f} an {i + 1}', D[f][i], cible, PRECISION_UNE_DECIMALE)
    pire = max(abs(D[f][i] - c) for f in CHOCS for i, c in enumerate(COMMISSION))
    assert pire < PRECISION_DEUX_DECIMALES, pire       # D est calé bien plus finement que sa précision
    assert not ecarts, ecarts
    # C garde le réglage d'investissement du moteur (déjà au-dessus de Mésange à cinq ans)
    assert not {'MULT_INVESTISSEMENT', 'DECAY_PROFILE_INVEST'} & set(VARIANTES['C'])
    assert C['investissement'][4] > MESANGE_INVESTISSEMENT_5ANS


@pytest.fixture(scope='module')
def dix(scenarios, precision):
    out = {}
    for v, reglage in VARIANTES.items():
        with pytest.MonkeyPatch.context() as mp:
            _regler(mp, reglage)
            out[v] = {sid: _simuler(sc) for sid, sc in scenarios.items()}
    return out


def test_sensibilite_des_dix_scenarios_publiee(passage, dix):
    """Écart entre la plus haute et la plus basse des dettes (2032, 2035) et rangs de chaque scénario (1 = dette
    la plus basse), sous A, B, C et D ; dettes 2032 et 2035 du simulateur (A)."""
    dettes = {v: {sid: {a: _ratio(s, a) for a in (2032, 2035)} for sid, s in dix[v].items()} for v in dix}
    rangs = {v: {a: {sid: r for r, sid in enumerate(sorted(dettes[v], key=lambda x: dettes[v][x][a]), 1)}
                 for a in (2032, 2035)} for v in dettes}
    sids = sorted(dettes['A'])
    assert len(sids) == 10, sids

    def ecart(v, a):
        return max(d[a] for d in dettes[v].values()) - min(d[a] for d in dettes[v].values())
    attendus = [f'| {a} | ' + ' | '.join(_fr(ecart(v, a), 1) for v in 'ABCD') + ' |' for a in (2032, 2035)]
    for a in (2032, 2035):
        bas, haut = (f(d[a] for d in dettes['A'].values()) for f in (min, max))
        attendus.append(f'de {_fr(bas, 1)} à {_fr(haut, 1)} % du PIB en {a}')
    for sid in sids:
        attendus.append(f'| `{sid}` | ' + ' | '.join(
            f"{_fr(dettes['A'][sid][a], 1)} | " + ' / '.join(str(rangs[v][a][sid]) for v in 'ABCD')
            for a in (2032, 2035)) + ' |')
    # Lecture publiée (robuste / pas robuste), recalculée sur les rangs
    for v in 'ABCD':
        assert ecart(v, 2035) > ecart(v, 2032), v
    mouvement_2035 = max(max(rangs[v][2035][s] for v in 'ABCD') - min(rangs[v][2035][s] for v in 'ABCD') for s in sids)
    fixes = [s for s in sids if len({rangs[v][2035][s] for v in 'ABCD'}) == 1]
    bornes_abc = {s: (min(rangs[v][2032][s] for v in 'ABC'), max(rangs[v][2032][s] for v in 'ABC')) for s in sids}
    mobiles = [s for s in sids if bornes_abc[s][1] - bornes_abc[s][0] >= 4]
    attendus += [
        f'aucun scénario ne bouge de plus de {mouvement_2035} rangs d\'un réglage à l\'autre',
        'gardent le même rang sous les quatre réglages (' + ', '.join(f'`{s}`' for s in fixes) + ')',
        'changent de quatre rangs ou plus : ' + ', '.join(
            f'`{s}` (rangs {bornes_abc[s][0]} à {bornes_abc[s][1]})' for s in mobiles),
    ]
    # Limite 52, recalculée
    plus_grand_saut = max(b - a for a, b in bornes_abc.values())
    limite = (f"l'écart entre la plus haute et la plus basse des dix dettes de 2032 va de "
              f"{_fr(min(ecart(v, 2032) for v in 'ABC'), 1)} à {_fr(max(ecart(v, 2032) for v in 'ABC'), 1)} points "
              f"et un scénario change de {plus_grand_saut} rangs ; en 2035, aucun ne bouge de plus de "
              f"{mouvement_2035} rangs sous les quatre réglages")
    texte = ' '.join(METHODO.read_text(encoding='utf-8').split())
    assert limite in texte, f'Limite 52 à réaligner : « {limite} »'
    absents = _absents(passage, attendus)
    assert not absents, 'METHODOLOGIE ne publie plus la mesure (moteur ou doc à réaligner) :\n' + '\n'.join(absents)


def test_limites_publiees(choc_sur_le_budget_vote):
    """Limites 49 à 51 de « Limites et Précautions » : chiffres du simulateur recalculés (le banc ci-dessus)."""
    base, cas = choc_sur_le_budget_vote
    coupe = _ecart_reel(base, cas[('coupe', 'permanent')])
    impots = _ecart_reel(base, cas[('impots', 'permanent')])
    transferts = _ecart_reel(base, cas[('transferts', 'permanent')])
    c = cas[('coupe', 'permanent')]
    nominal_5 = 100 * (c[DEBUT + 4]['pib'] / base[DEBUT + 4]['pib'] - 1)
    prix_5 = 100 * ((1 + nominal_5 / 100) / (1 - coupe[4] / 100) - 1)
    attendus = [
        f'plus fort la première année ({_fr(impots[0])} et {_fr(transferts[0])}',
        f'plus faible à cinq ans ({_fr(impots[4])} et {_fr(transferts[4])}',
        f'{_fr(coupe[7])} la 8ᵉ année',
        f'abaisse le prix du PIB de {_fr(-prix_5)} %',
    ]
    texte = ' '.join(METHODO.read_text(encoding='utf-8').split())
    absents = [a for a in attendus if a not in texte]
    assert not absents, 'Limites 49 à 51 à réaligner :\n' + '\n'.join(absents)


# --- Pente de la courbe des prix et rappel vers le potentiel (lot de publication du 26/11/2026) ------------------
# Les réglages A à D ne touchent que les multiplicateurs. Une contre-vérification interne du 26/11/2026 (constat M1,
# prix, croissance et taux) a montré que l'ordre de 2035 dépend aussi de la pente de la courbe des prix et du rappel
# vers le potentiel ; mesure publiée dans le même passage. Chaque réglage est posé en mémoire sur le SEUL lecteur de
# la constante (`engine.inflation.PHILLIPS_PENTE_MT`, `engine.growth.OUTPUT_GAP_RAPPEL`), le reste inchangé. Étendues :
# celles que METHODOLOGIE cite (pente ~0,065 à ~0,65, § Inflation et Courbe de Phillips ; 0 = mêmes prix pour tous ;
# 0,20 = valeur de la version 0.9.1) ; rappel 0,1 et 0,3 autour de 0,2 (limite 50).
PRIX_RAPPEL = {
    'Simulateur : pente 0,33, rappel 0,2': {},
    'Pente 0 (mêmes prix pour tous les programmes)': {'PHILLIPS_PENTE_MT': 0.0},
    "Pente 0,065 (bas de l'étendue citée)": {'PHILLIPS_PENTE_MT': 0.065},
    'Pente 0,20 (valeur de la version 0.9.1)': {'PHILLIPS_PENTE_MT': 0.20},
    "Pente 0,65 (haut de l'étendue citée)": {'PHILLIPS_PENTE_MT': 0.65},
    'Rappel 0,1': {'OUTPUT_GAP_RAPPEL': 0.1},
    'Rappel 0,3': {'OUTPUT_GAP_RAPPEL': 0.3},
}
# Les deux réglages qui ralentissent le retour des prix et de l'activité : pente au haut de l'étendue, rappel lent.
PRIX_RAPPEL_LENTS = ("Pente 0,65 (haut de l'étendue citée)", 'Rappel 0,1')


@pytest.fixture(scope='module')
def prix_rappel(scenarios, precision):
    import budget_simulator.engine.growth as croissance
    import budget_simulator.engine.inflation as inflation
    assert inflation.PHILLIPS_PENTE_MT == constants.PHILLIPS_PENTE_MT == 0.33
    assert croissance.OUTPUT_GAP_RAPPEL == constants.OUTPUT_GAP_RAPPEL == 0.2
    out = {}
    for nom, reglage in PRIX_RAPPEL.items():
        with pytest.MonkeyPatch.context() as mp:
            for cle, valeur in reglage.items():
                mp.setattr(inflation if cle == 'PHILLIPS_PENTE_MT' else croissance, cle, valeur)
            out[nom] = {sid: _simuler(sc) for sid, sc in scenarios.items()}
    return out


def test_pente_des_prix_et_rappel_publies(passage, prix_rappel, dix):
    """Écart entre la plus haute et la plus basse des dix dettes (2032, 2035) et nombre de rangs changés sur dix par
    rapport au simulateur, pour chaque réglage de la pente des prix et du rappel vers le potentiel ; lecture publiée
    (rangs de 2035 presque fixes sauf sous les deux réglages lents, où presque tous changent : au moins neuf sur dix)."""
    dettes = {n: {sid: {a: _ratio(s, a) for a in (2032, 2035)} for sid, s in r.items()} for n, r in prix_rappel.items()}
    ref = next(iter(PRIX_RAPPEL))
    # Le réglage du simulateur est celui du tableau A, au bit.
    assert dettes[ref] == {sid: {a: _ratio(s, a) for a in (2032, 2035)} for sid, s in dix['A'].items()}

    def rangs(n, a):
        return {sid: r for r, sid in enumerate(sorted(dettes[n], key=lambda x: dettes[n][x][a]), 1)}

    def ecart(n, a):
        return max(d[a] for d in dettes[n].values()) - min(d[a] for d in dettes[n].values())

    changes = {n: {a: sum(rangs(n, a)[s] != rangs(ref, a)[s] for s in dettes[n]) for a in (2032, 2035)}
               for n in PRIX_RAPPEL}
    attendus = []
    for n in PRIX_RAPPEL:
        cellule = '—' if n == ref else f'{changes[n][2032]} / {changes[n][2035]}'
        attendus.append(f'| {n} | {_fr(ecart(n, 2032), 1)} / {_fr(ecart(n, 2035), 1)} | {cellule} |')
    autres = [n for n in PRIX_RAPPEL if n != ref and n not in PRIX_RAPPEL_LENTS]
    au_plus = max(changes[n][2035] for n in autres)
    au_moins = min(changes[n][2035] for n in PRIX_RAPPEL_LENTS)
    assert au_moins >= 9, changes
    attendus += [f'au plus {au_plus} des dix rangs de 2035 changent',
                 f'au moins {au_moins} des dix rangs de 2035 changent']
    absents = _absents(passage, attendus)
    assert not absents, 'METHODOLOGIE ne publie plus la mesure (moteur ou doc à réaligner) :\n' + '\n'.join(absents)
    # La même lecture est résumée dans EXPLICATION : elle suit la mesure, elle aussi.
    explication = ' '.join((_RACINE / 'docs' / 'EXPLICATION_MODELE_ECONOMIQUE.md').read_text(encoding='utf-8').split())
    assert attendus[-1] in explication, f'EXPLICATION à réaligner : « {attendus[-1]} »'
