"""Règle unique de la paie publique : contrat verrouillé (arbitrages du mainteneur du 17/11/2026).

Toute variation de paie publique (hausse ou baisse de rémunération des agents en place, postes créés ou
supprimés) est comptée au coût employeur dans la dépense, et suivie de la même façon :

1. **retour direct** : la part τ du coût qui revient aux administrations l'année même (cotisations des
   employeurs publics, retenues des agents), τ = 1 − ``PART_NETTE_REMUNERATIONS_APU`` ; un seul taux par
   levier (l'éducation a le sien, le même pour ses hausses et ses postes) ;
2. **demande des ménages sur le salaire net** : (1 − τ) × le coût, au traitement des transferts ;
3. **un poste se range selon le service qu'il rend** : en service individuel (éducation, santé : méthode
   « output » des comptes nationaux, SEC 2010 § 10.29), il compte comme un prix, exactement comme une hausse
   de salaire ; en service collectif (méthode des intrants, § 10.30), il compte en volume, au coefficient 1
   l'année du changement (clé d'impact ``emplois_publics``, flux ``va_publique``), puis l'activité privée
   est évincée par le rappel du moteur ; une seule part de services individuels pour la fonction publique,
   lue dans une seule constante ;
4. **recettes organiques corrigées** de ρ × le coût des postes en volume (l'élasticité des recettes au PIB
   ne prélève pas sur une production non marchande) ;
5. **SMIC lu au brut** : les 260 M€ par point du tableau 9 du Trésor sont des salaires bruts ; retour nul
   (le tableau consolide déjà), demande sur le net du brut, coût employeur au PIB publié ;
6. chômage des postes : la loi d'Okun seule (limite déclarée dans la METHODOLOGIE) ; la coupe générale du
   rabot uniforme reste de la dépense courante.

Ce fichier garde aussi la famille « paie publique » : un levier dont la dépense est entièrement de la paie
(il ne stocke plus de flux de dépense courante) quitte les miroirs de ``test_symetrie_depense_courante.py``.
Ses cas de miroir y sont rétablis sous une forme équivalente (même banc, mêmes états, mêmes horizons, un
choc qui suit la règle), et une méta-garde de collecte empêche qu'un cas disparaisse en silence.

Propriétés (numérotées comme le plan de mise en œuvre) :
1. famille « paie publique » dérivée du registre, gardée par des miroirs hausse / baisse (PIB réel à 1 %
   près, six années d'effet, cinq états ; première année hors domaine et gros chocs) ;
2. méta-garde : liste attendue des leviers de chaque famille, écrite en clair ; plancher du nombre de cas ;
3. parité exacte : un poste en service individuel et une hausse de salaire du même coût donnent la même
   trajectoire, au bit (hors compétitivité, propre au levier de l'éducation) ;
4. une seule part de services individuels pour la fonction publique, lue dans une seule constante ;
5. un taux de retour par levier, le même pour un euro de hausse et un euro de poste ;
6. SMIC cohérent : retour, demande et PIB publié lisent la même assiette (brut) ;
7. l'évaluation hors effet propre ne laisse aucune trace sur l'instance, la règle comprise ;
plus, repris de la première version de la conception : neutralité (sans paie publique, la règle
n'intervient pas), absence de double compte des recettes, valeur ajoutée des postes collectifs au
coefficient 1, et plafond de 10 % du PIB. Aucune donnée du dépôt parent n'est lue.
"""
from functools import lru_cache

import pytest

import budget_simulator.constants as C
from budget_simulator.engine import growth as growth_mod
from budget_simulator.handlers._types import canaux_menages
from budget_simulator.simulator import BudgetSimulatorV45, FiscalMultipliers
import tests.test_symetrie_depense_courante as SYM
from parametres_lies import bloc_pour_balayage

try:   # absent avant la règle : chaque test qui en dépend échoue avec un message explicite
    from budget_simulator.engine import paie_publique as PP
except ImportError:   # pragma: no cover - garde du rouge avant la mise en œuvre
    PP = None

S = BudgetSimulatorV45
NETS = FiscalMultipliers.MESURES_MULTIPLICATEUR_NET
FLUX_DE_PAIE = ('remunerations', 'va_publique')
SYNTHETIQUE = 'paie_publique_synthetique'   # levier absent de toute liste : taux et part communs


def _regle():
    if PP is None:
        pytest.fail("règle unique de la paie publique absente (budget_simulator.engine.paie_publique)")
    return PP


def _remuneration(impact):
    canaux = impact.get('menages') if isinstance(impact, dict) else None
    return float((canaux or {}).get('remunerations_publiques', 0) or 0)


def _emplois(impact):
    return float(impact.get('emplois_publics', 0) or 0) if isinstance(impact, dict) else 0.0


class _Capture(BudgetSimulatorV45):
    """Garde les impacts que le moteur utilise réellement, année par année (après plafonds)."""

    def apply_measures(self, year, spending, revenues, gdp, inflation, unemployment):
        sp, rv, imp = super().apply_measures(year, spending, revenues, gdp, inflation, unemployment)
        self.__dict__.setdefault('_impacts_vus', []).append((year, imp))
        return sp, rv, imp


# --- 1. Famille « paie publique » dérivée du registre --------------------------------------------

@lru_cache(maxsize=1)
def leviers_de_paie():
    """Leviers qui stockent à leur nom un flux de paie (rémunérations ou valeur ajoutée des postes)
    quand l'un de leurs paramètres est porté seul à une borne de son domaine (balayage du registre de
    ``test_symetrie_depense_courante.py``, le même pour les deux fichiers)."""
    return frozenset(levier for levier, vus in SYM.balayage().items()
                     if any(flux in FLUX_DE_PAIE for flux, _ in vus))


def paie_seule():
    """Leviers de paie dont la dépense n'est plus que de la paie : ils ne stockent aucun flux de dépense,
    et sortent donc des miroirs de la dépense courante (définition unique, celle de la famille
    « paie publique » de ``test_symetrie_depense_courante.py``)."""
    return SYM.paie_seule() if hasattr(SYM, 'paie_seule') else frozenset(
        levier for levier in leviers_de_paie()
        if not any(flux in ('depenses', 'investissement') for flux, _ in SYM.balayage()[levier]))


# Natures de choc injectées, par levier de la famille : « postes » (rangés selon la part de services
# individuels du levier) et « remuneration » (agents en place). Le SMIC n'a pas de postes ; la réforme
# de l'État n'a que des postes non remplacés.
NATURES = {
    'education': ('postes', 'remuneration'),
    'fonction_publique': ('postes', 'remuneration'),
    'fonction_publique_reforme': ('postes',),
    'smic': ('remuneration',),
    SYNTHETIQUE: ('postes', 'remuneration'),
}
CAS_DE_PAIE = tuple((levier, nature) for levier, natures in sorted(NATURES.items()) for nature in natures)
IDS_CAS = [f'{levier}-{nature}' for levier, nature in CAS_DE_PAIE]


def _a_une_part_en_volume(levier, nature):
    """Le choc a-t-il une part en volume (postes d'un levier dont la part de services individuels est
    sous 1) ? Avant la règle : non (aucune part n'est connue)."""
    return nature == 'postes' and PP is not None and PP.part_services_individuels(levier) < 1.0


# Miroir sur six années d'effet : les chocs sans part en volume (rémunérations, postes en prix) ; ceux
# qui en ont une, sur les deux premières années d'effet (coefficients), et sur six ans par comparaison
# à une dépense courante de même effet (test suivant).
CAS_SIX_ANS = tuple((levier, nature, horizon) for levier, nature in CAS_DE_PAIE for horizon in SYM.HORIZONS
                    if horizon <= 1 or not _a_une_part_en_volume(levier, nature))
CAS_EN_VOLUME = tuple(cas for cas in CAS_DE_PAIE if _a_une_part_en_volume(*cas))


def _repartition(levier, x):
    """(part au canal des rémunérations, part en volume) d'un coût de postes x du levier, selon la
    règle ; avant la règle, tout reste de la dépense (aucune part au canal, clé ignorée)."""
    if PP is None:
        return 0.0, x
    return PP.repartir_postes(levier, x)


def _simulateur_paie(etat, levier=None, nature=None, x0=0.0):
    """Banc de ``test_symetrie_depense_courante.py`` (mêmes états), le choc suivant la règle : x0 × PIB
    de dépense du levier, dont la part « rémunération » est émise au canal ménages et la part « postes en
    volume » à la clé ``emplois_publics`` (nature « postes » : selon la part de services individuels du
    levier ; « remuneration » : tout au canal ; « volume » : tout en volume)."""
    e = SYM.ETATS[etat]

    class _Banc(BudgetSimulatorV45):
        def _reset_state(self):
            super()._reset_state()
            if 'ecart' in e:
                self.output_gap_courant = e['ecart']

        def apply_measures(self, year, spending, revenues, gdp, inflation, unemployment):
            sp, rv, imp = super().apply_measures(year, spending, revenues, gdp, inflation, unemployment)
            if levier and x0 and year >= e['debut']:
                x = x0 * gdp
                imp = dict(imp)
                bloc = dict(imp.get(levier) or {})
                bloc['depenses'] = float(bloc.get('depenses', 0) or 0) + x
                bloc['recettes'] = float(bloc.get('recettes', 0) or 0)
                canaux = dict(bloc.get('menages') or canaux_menages())
                prix, volume = {'remuneration': (x, 0.0), 'volume': (0.0, x)}.get(nature) or _repartition(levier, x)
                canaux['remunerations_publiques'] = canaux.get('remunerations_publiques', 0.0) + prix
                bloc['menages'] = canaux
                if volume:
                    bloc['emplois_publics'] = _emplois(bloc) + volume
                imp[levier] = bloc
                sp += x
            return sp, rv, imp

    sim = _Banc(periods=SYM.PERIODES, mesures={}, annee_debut=e['annee_debut'])
    if 'dette' in e:
        sim.base_params['dette_ratio'] = e['dette']
    return sim


@pytest.fixture(scope='module')
def pleine_precision():
    import budget_simulator.engine.orchestrator as orch
    mp = pytest.MonkeyPatch()
    mp.setattr(orch, 'round', lambda x, n=None: float(x), raising=False)
    yield
    mp.undo()


@pytest.fixture(scope='module')
def trajectoires_paie(pleine_precision):
    """(PIB réel, chômage), calculés une fois par (état, levier, nature, choc) ; l'amplitude du plus grand flux
    stocké au nom du levier (part du PIB) est gardée pour ``_choc_reel``."""
    cache = {}

    def run(etat, levier=None, nature=None, x0=0.0):
        cle = (etat, levier, nature, x0)
        if cle not in cache:
            sim = _simulateur_paie(etat, levier, nature, x0)
            sortie = sim.simulate()
            amplitude = max([abs(d) for (_a, m, _f, _s), (d, _k, _p) in sim._fiscal_impulses.items()
                             if m == levier] or [0.0])
            cache[cle] = (sortie[1]['PIB_Réel_Base2025'].values, sortie[0]['Chômage %'].values)
            _AMPLITUDES[cle] = amplitude
        return cache[cle]
    return run


_AMPLITUDES = {}
# Part du choc que le plus grand flux stocké au nom du levier doit atteindre : 40 % (la part versée aux agents d'une
# rémunération vaut au moins 1 − 0,533 ; la part en volume d'un poste, 1 − la part des services individuels).
PART_MINIMALE_DU_CHOC = 0.4


def _choc_reel(trajectoires_paie, etat, levier, nature, x0):
    """Le cas teste un vrai flux : le choc injecté est stocké au nom du levier à au moins
    ``PART_MINIMALE_DU_CHOC`` de son montant (piège relevé par la contre-vérification : un cas collecté peut tester
    une impulsion vide, de l'ordre de 1e-19 du PIB)."""
    trajectoires_paie(etat, levier, nature, x0)
    amplitude = _AMPLITUDES[(etat, levier, nature, x0)]
    assert amplitude >= PART_MINIMALE_DU_CHOC * abs(x0), (levier, nature, etat, x0, amplitude)


def _ecarts(trajectoires_paie, etat, levier, nature, x0, horizon):
    i = SYM._indice(etat, horizon)
    (y, u), (y0, u0) = trajectoires_paie(etat, levier, nature, x0), trajectoires_paie(etat)
    return (y[i] / y0[i] - 1) * 100, u[i] - u0[i]


def test_inventaire_de_la_famille_paie_publique():
    """Le balayage du registre retrouve exactement les leviers de paie attendus, écrits en clair : le
    point d'indice et les postes de la fonction publique, les postes non remplacés de la réforme de
    l'État, la revalorisation et les postes d'enseignants, la part « agents publics » du SMIC. Un levier
    qui entre dans la famille ou en sort rougit ce test tant que la liste n'est pas mise à jour, ainsi que
    ``NATURES`` (chaque levier de la famille y a ses chocs). Rouge avant la règle : la réforme de l'État
    ne stockait aucun flux de paie, et la fonction publique gardait un flux de dépense courante."""
    assert leviers_de_paie() == {'education', 'fonction_publique', 'fonction_publique_reforme', 'smic'}, (
        sorted(leviers_de_paie()))
    assert paie_seule() == {'fonction_publique'}, sorted(paie_seule())
    assert set(NATURES) - {SYNTHETIQUE} == leviers_de_paie()
    # Chocs de postes avec une part en volume (comparés à une dépense courante de même effet) : non vide tant que la
    # part des services individuels de la fonction publique est sous 1.
    assert set(CAS_EN_VOLUME) == {('fonction_publique', 'postes'), ('fonction_publique_reforme', 'postes'),
                                  (SYNTHETIQUE, 'postes')}, CAS_EN_VOLUME


@pytest.mark.parametrize('etat', SYM.ETATS_MIROIR)
@pytest.mark.parametrize('levier, nature, horizon', CAS_SIX_ANS,
                         ids=[f'{levier}-{nature}-{horizon}' for levier, nature, horizon in CAS_SIX_ANS])
def test_hausse_et_baisse_de_paie_publique_en_miroir(trajectoires_paie, levier, nature, etat, horizon):
    """±1 point de PIB permanent de paie publique, selon la règle : la hausse rapporte ce que la baisse
    coûte, à 1 % près, sur le PIB réel, dans les cinq états du banc de la dépense courante (forme
    équivalente des miroirs que la fonction publique y avait jusqu'à la règle), chacune des six premières
    années d'effet pour un choc sans part en volume, les deux premières pour un choc de postes en volume
    (au-delà, voir le test suivant) ; le chômage bouge en sens inverse du PIB. Le chômage n'est pas vérifié en miroir : son
    hystérèse (``engine/unemployment.py``, +0,2 point sous un seuil d'écart de croissance, −0,1 au-dessus
    d'un autre) est asymétrique par construction, pour toute dépense (mesuré en v0.9.1, mode cadre 2028 :
    rapport baisse / hausse de 0,86 dès la première année, pour une dépense courante comme pour la paie)."""
    for signe in (+1, -1):
        _choc_reel(trajectoires_paie, etat, levier, nature, signe * 0.01)
    (y_h, u_h), (y_b, u_b) = (_ecarts(trajectoires_paie, etat, levier, nature, signe * 0.01, horizon)
                              for signe in (+1, -1))
    assert y_h > 0 > y_b and u_h < 0 < u_b, (levier, nature, etat, horizon, y_h, y_b, u_h, u_b)
    assert abs(abs(y_b) / y_h - 1) < 0.01, (levier, nature, etat, horizon, y_h, y_b)


@pytest.mark.parametrize('etat', SYM.ETATS_MIROIR)
@pytest.mark.parametrize('levier, nature', CAS_EN_VOLUME, ids=[f'{l}-{n}' for l, n in CAS_EN_VOLUME])
def test_postes_en_volume_pas_plus_asymetriques_qu_une_depense_courante_de_meme_effet(
        trajectoires_paie, levier, nature, etat):
    """Postes avec une part en volume, ±1 point de PIB : sur les six premières années d'effet, le plus
    grand écart au miroir (hausse + baisse, en points de PIB réel) ne dépasse pas celui d'une dépense
    courante dont l'effet de la première année est le même (levier synthétique du banc de la dépense
    courante, choc mis à l'échelle). La règle n'ajoute donc aucune asymétrie à celles du moteur, communes
    à toute dépense (effets de second ordre : composition des taux de croissance, écart de production,
    dette) ; leur part relative grandit pour les postes parce que le rappel vers le potentiel en évince le
    niveau plus vite (1,34 point la première année, 0,63 la sixième au banc historique), d'où la
    comparaison en points et non le rapport des niveaux. Mesuré à la mise en œuvre (part 0) : de 0,0104 à
    0,0194 point pour les postes, de 0,0146 à 0,0219 pour la dépense courante de même effet ; rapport des
    niveaux la sixième année, de 1,010 à 1,030."""
    i0 = SYM._indice(etat, 0)
    for signe in (+1, -1):
        _choc_reel(trajectoires_paie, etat, levier, nature, signe * 0.01)
    (y, _), (y0, _) = trajectoires_paie(etat, levier, nature, 0.01), trajectoires_paie(etat)
    impact = (y[i0] / y0[i0] - 1) * 100
    dc1 = (SYM._pib_reel(SYM._simulateur(etat, 'depense_courante_synthetique', 0.01))[i0] / y0[i0] - 1) * 100
    taille = 0.01 * impact / dc1
    ref_dc = SYM._pib_reel(SYM._simulateur(etat))
    dc_h = SYM._pib_reel(SYM._simulateur(etat, 'depense_courante_synthetique', +taille))
    dc_b = SYM._pib_reel(SYM._simulateur(etat, 'depense_courante_synthetique', -taille))
    ecart_postes, ecart_dc = 0.0, 0.0
    for horizon in SYM.HORIZONS:
        i = SYM._indice(etat, horizon)
        y_h, _ = _ecarts(trajectoires_paie, etat, levier, nature, +0.01, horizon)
        y_b, _ = _ecarts(trajectoires_paie, etat, levier, nature, -0.01, horizon)
        assert y_h > 0 > y_b, (levier, nature, etat, horizon)
        ecart_postes = max(ecart_postes, abs(y_h + y_b))
        ecart_dc = max(ecart_dc, abs((dc_h[i] / ref_dc[i] - 1) * 100 + (dc_b[i] / ref_dc[i] - 1) * 100))
    assert ecart_postes <= ecart_dc, (levier, nature, etat, ecart_postes, ecart_dc)


@pytest.mark.parametrize('etat, taille', [('dette_tres_haute', 0.01), ('dette_basse', 0.01),
                                           ('banc_historique', 0.015), ('cadre_2028', 0.015)])
@pytest.mark.parametrize('levier, nature', CAS_DE_PAIE, ids=IDS_CAS)
def test_miroir_de_paie_la_premiere_annee_hors_du_domaine_et_pour_un_gros_choc(
        trajectoires_paie, levier, nature, etat, taille):
    """La première année d'effet, hausse et baisse de paie sont en miroir à 0,1 % près sur le PIB réel,
    aussi pour une dette hors du domaine publié et pour un choc de 1,5 point de PIB."""
    for signe in (+1, -1):
        _choc_reel(trajectoires_paie, etat, levier, nature, signe * taille)
    y_h, _ = _ecarts(trajectoires_paie, etat, levier, nature, +taille, 0)
    y_b, _ = _ecarts(trajectoires_paie, etat, levier, nature, -taille, 0)
    assert y_h > 0 > y_b
    assert abs(abs(y_b) / y_h - 1) < 0.001, (levier, nature, etat, taille, y_h, y_b)


@pytest.mark.parametrize('etat', ['banc_historique', 'cadre_2028'])
@pytest.mark.parametrize('levier, nature', CAS_DE_PAIE, ids=IDS_CAS)
def test_gros_choc_de_paie_en_miroir_sans_ecretage(pleine_precision, levier, nature, etat):
    """À 2 points de PIB : la trajectoire est la même, bornes du domaine de la croissance levées ou non
    (elles ne font plus qu'un avis), et hausse et baisse sont en miroir à 0,1 % près la première année."""
    import budget_simulator.engine.growth as growth
    i = SYM._indice(etat, 0)
    niveaux = {}
    for signe, filet_leve in ((+1, False), (-1, False), (+1, True)):
        with pytest.MonkeyPatch.context() as mp:
            if filet_leve:
                mp.setattr(growth, 'CROISSANCE_FILET_MAX', 1.0)
            ref = _simulateur_paie(etat).simulate()[1]['PIB_Réel_Base2025'].values
            sim = _simulateur_paie(etat, levier, nature, signe * SYM.GROS_CHOC)
            y = sim.simulate()[1]['PIB_Réel_Base2025'].values
            amplitude = max([abs(d) for (_a, m, _f, _s), (d, _k, _p) in sim._fiscal_impulses.items()
                             if m == levier] or [0.0])
            assert amplitude >= PART_MINIMALE_DU_CHOC * SYM.GROS_CHOC, (levier, nature, etat, amplitude)
        assert y[i - 1] == ref[i - 1]
        niveaux[(signe, filet_leve)] = (y[i] / ref[i] - 1) * 100
    hausse, baisse = niveaux[(+1, False)], niveaux[(-1, False)]
    assert hausse == niveaux[(+1, True)], (levier, nature, etat)
    assert hausse > 0 > baisse
    assert abs(abs(baisse) / hausse - 1) < 0.001, (levier, nature, etat, hausse, baisse)


@pytest.mark.parametrize('levier', sorted(NATURES))
def test_coefficients_de_la_paie_egaux_en_hausse_et_en_baisse(levier):
    """Au niveau de la table : le flux de rémunération prend le coefficient des transferts, le même dans
    les deux sens, dans les régimes normal, de récession, d'expansion et de dette basse ; la valeur
    ajoutée des postes en volume a le coefficient 1 dans les deux sens (identité comptable)."""
    regle = _regle()
    compo = {'depenses': 1.0, 'recettes': 0.0, 'investissement': 0.0, 'transferts': 1.0}
    for etat in ({'output_gap': 0.0, 'unemployment_gap': 0.0, 'debt_ratio': 1.15},
                 {'output_gap': -0.03, 'unemployment_gap': 0.02, 'debt_ratio': 1.15},
                 {'output_gap': 0.03, 'unemployment_gap': -0.02, 'debt_ratio': 1.15},
                 {'output_gap': -0.015, 'unemployment_gap': 0.0, 'debt_ratio': 0.9}):
        etat = dict(etat, interest_rate=0.023)
        hausse = FiscalMultipliers().get_multiplier('expansion', compo, etat, 3, levier)
        coupe = FiscalMultipliers().get_multiplier('consolidation', compo, etat, 3, levier)
        assert hausse == pytest.approx(-coupe, abs=1e-12), (levier, etat)
    assert regle.COEFFICIENT_VA_PUBLIQUE == 1.0 and regle.PROFIL_VA_PUBLIQUE == (1.0,)


# --- 2. Méta-garde de collecte -----------------------------------------------------------------

# Familles des leviers de dépense du registre, écrites en clair (le balayage est la source ; cette liste
# en est le témoin). La fonction publique a quitté la dépense courante pour la paie publique.
DEPENSE_COURANTE_ATTENDUE = {'collectivites', 'defense', 'depenses_publiques', 'fonction_publique_reforme',
                             'immigration', 'sante', 'subventions_tge'}
# Nombre de cas générés par les tests de miroir avant la règle (v0.9.1, collecte du 17/11/2026) : les
# miroirs de la dépense courante et de la paie publique, ensemble, n'en comptent jamais moins.
CAS_AVANT_LA_REGLE = {
    'miroir': 270,                 # test_hausse_et_baisse_de_depense_courante_en_miroir
    'premiere_annee': 36,          # test_miroir_la_premiere_annee_hors_du_domaine_et_pour_un_gros_choc
    'gros_choc': 18,               # test_gros_choc_hausse_et_baisse_en_miroir_sans_ecretage
    'coefficients': 12,            # test_coefficient_de_la_hausse_egal_a_celui_de_la_coupe
}


def _cas_generes():
    """Cas générés par chaque test paramétré des deux familles, lus dans leurs listes de paramètres
    (pas dans une collecte partielle : le compte ne dépend pas des fichiers lancés)."""
    etats, horizons = len(SYM.ETATS_MIROIR), len(SYM.HORIZONS)
    courante = len(SYM.LEVIERS)
    paie = len(CAS_DE_PAIE)
    return {
        'miroir': (courante * etats * horizons, (len(CAS_SIX_ANS) + len(CAS_EN_VOLUME)) * etats),
        'premiere_annee': (courante * 4, paie * 4),
        'gros_choc': (courante * 2, paie * 2),
        'coefficients': (len(SYM.COURANTS_DU_REGISTRE) + 1, len(NATURES)),
    }


def test_familles_attendues_ecrites_en_clair():
    """Les leviers qui stockent une hausse de dépense courante sont exactement ceux de la liste écrite
    ici, plus aucun levier de paie seule ; chaque levier de paie seule est sondé par les miroirs de la
    paie publique. Rouge avant la règle : la fonction publique était encore une hausse de dépense
    courante, et n'était pas un levier de paie seule."""
    assert set(SYM.HAUSSES_COURANTES) == DEPENSE_COURANTE_ATTENDUE, sorted(SYM.HAUSSES_COURANTES)
    assert not set(SYM.HAUSSES_COURANTES) & paie_seule()
    assert paie_seule() and paie_seule() <= {levier for levier, _ in CAS_DE_PAIE}


# Seuil d'un VRAI flux, en part du PIB : 1e-5 (0,001 point de PIB, environ 0,03 Md€). Piège relevé par la
# contre-vérification : compter les cas ne suffit pas, un cas peut être collecté en testant une impulsion vide
# (9,8e-19 du PIB, un résidu d'arrondi). Mesuré à la mise en œuvre : le plus petit flux qui range un levier dans sa
# famille vaut 4,6e-4 du PIB (hausse de dépense courante de la réforme de l'État) ; un résidu, de 1e-16 à 1e-19.
SEUIL_FLUX_REEL = 1e-5


@lru_cache(maxsize=1)
def amplitudes():
    """{levier: {(flux, sens): plus grande |impulsion| stockée à son nom}} sur le balayage du registre (mêmes
    simulations que ``test_symetrie_depense_courante.balayage``, qui ne garde que la présence)."""
    from budget_simulator.engine.cadre import LEVIERS_REFUSES_EN_MODE_HISTORIQUE
    out = {}
    for levier, params in sorted(SYM._domaines().items()):
        debut = 2028 if levier in LEVIERS_REFUSES_EN_MODE_HISTORIQUE else None
        vus = out.setdefault(levier, {})
        for param, bornes in params.items():
            for valeur in bornes:
                # Paramètre lié (règle croisée de la porte) : posé avec celui qu'il qualifie, comme au balayage.
                bloc, debut_du_bloc = bloc_pour_balayage(levier, param, valeur, debut)
                sim = BudgetSimulatorV45(periods=10, mesures={levier: bloc}, annee_debut=debut_du_bloc)
                sim.simulate()
                for (_a, m, flux, sens), (delta, _k, _p) in sim._fiscal_impulses.items():
                    if m == levier:
                        vus[(flux, sens)] = max(vus.get((flux, sens), 0.0), abs(delta))
    return out


def test_chaque_levier_collecte_porte_un_vrai_flux():
    """Tout levier qui entre dans une famille de miroirs y entre par un VRAI flux (``SEUIL_FLUX_REEL``), jamais
    par un résidu d'arrondi : hausses de dépense courante (miroirs de ``test_symetrie_depense_courante.py``),
    dépenses courantes du registre (égalité des coefficients), leviers de paie ; un levier de paie seule ne stocke
    AUCUN flux de dépense, même résiduel (c'est le résidu remis à 0 par ``flux_par_levier``)."""
    a = amplitudes()
    for levier in SYM.HAUSSES_COURANTES:
        assert a[levier].get(('depenses', 'expansion'), 0.0) >= SEUIL_FLUX_REEL, (levier, a[levier])
    for levier in SYM.COURANTS_DU_REGISTRE:
        assert max(v for (f, _s), v in a[levier].items() if f == 'depenses') >= SEUIL_FLUX_REEL, (levier, a[levier])
    for levier in leviers_de_paie():
        assert max(v for (f, _s), v in a[levier].items() if f in FLUX_DE_PAIE) >= SEUIL_FLUX_REEL, (levier, a[levier])
    for levier in paie_seule():
        assert not [cle for cle in a[levier] if cle[0] in ('depenses', 'investissement')], (levier, a[levier])
    assert paie_seule(), 'non-vacuité : au moins un levier de paie seule'


def test_aucun_cas_de_miroir_ne_disparait_en_silence():
    """Pour chaque test de miroir, les cas de la dépense courante et ceux de la paie publique, ensemble,
    sont au moins aussi nombreux qu'avant la règle ; chaque famille garde au moins un cas par état et par
    horizon (non-vacuité)."""
    for nom, (courante, paie) in _cas_generes().items():
        assert courante + paie >= CAS_AVANT_LA_REGLE[nom], (nom, courante, paie, CAS_AVANT_LA_REGLE[nom])
        assert courante > 0 and paie > 0, (nom, courante, paie)


# --- 3. Parité exacte : un poste en service individuel = une hausse de salaire du même coût ------------

def _sortie_education(param, valeur):
    import budget_simulator.engine.orchestrator as orch
    with pytest.MonkeyPatch.context() as mp:
        mp.setattr(orch, 'round', lambda x, n=None: float(x), raising=False)
        return BudgetSimulatorV45(periods=10, mesures={'education': {param: valeur}}).simulate()


def test_un_poste_d_enseignant_vaut_une_hausse_de_salaire_du_meme_cout():
    """Mode historique (postes et salaires au même coût chaque année, sans rampe) : 50 000 postes
    d'enseignants et la revalorisation des enseignants en place qui coûte la même chose donnent la même
    trajectoire, à 1e-12 près (les deux coûts ne diffèrent que d'un arrondi de la conversion en points
    de salaire), sur toutes les colonnes des deux tables, sauf la compétitivité (coefficients propres au
    levier de l'éducation, antérieurs à la règle). Rouge avant la règle : les postes étaient de
    l'investissement productif, en volume."""
    assert C.PART_SERVICES_INDIVIDUELS_ENSEIGNANTS == 1.0
    postes = 50000
    cout = postes * C.COUT_POSTE_ENSEIGNANT_EUR / 1e9
    salaires = cout / (0.01 * C.BASE_REMUNERATIONS_ENSEIGNANTS_MD_EUR)
    a = _sortie_education('enseignants', postes)
    b = _sortie_education('salaires', salaires)
    for table in (0, 1):
        colonnes = [c for c in a[table].columns if 'ompetitiv' not in c]
        assert colonnes
        for col in colonnes:
            for i, (u, v) in enumerate(zip(a[table][col].values, b[table][col].values)):
                assert u == pytest.approx(v, rel=1e-12, abs=1e-12), (table, col, i, u, v)


# --- 4. Une seule part de services individuels -------------------------------------------------

def _impacts_annuels(mesures, annee_debut=None, periods=8):
    sim = _Capture(periods=periods, mesures=mesures, annee_debut=annee_debut)
    sim.simulate()
    return sim._impacts_vus


def _parts_des_postes(levier, mesures):
    """Pour chaque année où le levier crée ou supprime des postes : (part au canal, part en volume) du
    coût des postes, le point d'indice ou la revalorisation retirés du canal."""
    parts = []
    for _annee, impacts in _impacts_annuels(mesures):
        imp = impacts.get(levier)
        if not isinstance(imp, dict):
            continue
        volume = _emplois(imp)
        prix = _remuneration(imp)
        if volume or prix:
            parts.append((prix, volume))
    return parts


@pytest.mark.parametrize('part', [None, 0.25])
def test_une_seule_part_pour_les_postes_de_la_fonction_publique(monkeypatch, part):
    """Les postes du curseur des effectifs (créations) et les postes non remplacés de la réforme de
    l'État se rangent avec la même part de services individuels, celle de la constante
    ``PART_SERVICES_INDIVIDUELS_FP`` : avec sa valeur, et avec une autre valeur posée sur la seule
    constante (preuve qu'aucun handler n'en a une copie)."""
    _regle()
    if part is not None:
        monkeypatch.setattr(C, 'PART_SERVICES_INDIVIDUELS_FP', part)
    s = C.PART_SERVICES_INDIVIDUELS_FP
    assert 0.0 <= s <= 1.0
    vus = 0
    for levier, mesures in (('fonction_publique', {'fonction_publique': {'effectifs': 60000}}),
                            ('fonction_publique_reforme', {'fonction_publique_reforme': {'digitalisation': 80}})):
        for prix, volume in _parts_des_postes(levier, mesures):
            total = prix + volume
            assert total and prix == pytest.approx(s * total, rel=1e-12, abs=1e-12), (levier, prix, volume, s)
            assert volume == pytest.approx((1 - s) * total, rel=1e-12, abs=1e-12), (levier, prix, volume, s)
            vus += 1
    assert vus >= 8


def test_les_postes_d_enseignants_sont_des_services_individuels():
    """Postes d'enseignants : toute la part au canal des rémunérations (méthode « output » de l'Insee
    pour l'éducation), aucune part en volume."""
    _regle()
    parts = _parts_des_postes('education', {'education': {'enseignants': 20000}})
    assert parts and all(volume == 0.0 and prix > 0 for prix, volume in parts), parts


# Part des services individuels de la fonction publique, FIGÉE (réfutation de la mise en œuvre, mineur m2 :
# une part de 0,518 ou de 0,5 laissait toute la suite verte, le test précédent lisant la constante). Effectifs
# physiques au 31/12/2023, DGAFP, Rapport annuel sur l'état de la fonction publique, édition 2025 :
# (1 105,1 + 1 110,2) / 5 803,9 milliers ≈ 0,38169 (lecture stricte ; 0,518 = borne haute déclarée).
PART_SERVICES_INDIVIDUELS_FP_ATTENDUE = 0.38169


def test_la_part_des_services_individuels_de_la_fonction_publique_est_figee():
    """La constante vaut 0,382 (lecture stricte de la DGAFP), et c'est elle que suivent, au bit, les postes
    du curseur des effectifs et les postes non remplacés de la réforme de l'État."""
    _regle()
    assert C.PART_SERVICES_INDIVIDUELS_FP == pytest.approx(PART_SERVICES_INDIVIDUELS_FP_ATTENDUE, abs=1e-5)
    vus = 0
    for levier, mesures in (('fonction_publique', {'fonction_publique': {'effectifs': 60000}}),
                            ('fonction_publique_reforme', {'fonction_publique_reforme': {'digitalisation': 80}})):
        for prix, volume in _parts_des_postes(levier, mesures):
            assert prix / (prix + volume) == pytest.approx(PART_SERVICES_INDIVIDUELS_FP_ATTENDUE, abs=1e-5), (
                levier, prix, volume)
            vus += 1
    assert vus >= 8


# --- 5. Un taux de retour par levier ------------------------------------------------------------

@pytest.mark.parametrize('levier', sorted(NATURES))
def test_un_taux_de_retour_par_levier(levier):
    """Un euro de hausse et un euro de poste en volume du même levier rendent la même part l'année même,
    et la demande des ménages porte sur le même complément (hors SMIC, lu au brut, et sans postes) ;
    l'éducation a son propre taux, le même pour ses hausses et ses postes, les autres leviers celui de
    la paie publique."""
    regle = _regle()
    x = 10.0
    hausse = {levier: {'depenses': x, 'menages': canaux_menages(remunerations_publiques=x)}}
    poste = {levier: {'depenses': x, 'menages': canaux_menages(), 'emplois_publics': x}}
    attendu = {'education': C.TAUX_RETOUR_PAIE_ENSEIGNANTS, 'smic': 0.0}.get(levier, C.TAUX_RETOUR_PAIE_PUBLIQUE)
    retour_hausse, volume_hausse = regle.retour_direct(hausse)
    assert volume_hausse == 0.0
    assert retour_hausse == pytest.approx(attendu * x, rel=1e-15), (levier, retour_hausse)
    if levier == 'smic':
        return
    retour_poste, volume_poste = regle.retour_direct(poste)
    assert volume_poste == x and retour_poste == pytest.approx(retour_hausse, rel=1e-15), levier
    flux_h = growth_mod.flux_par_levier(hausse, NETS, leviers_de_transfert=S.TRANSFER_MEASURES,
                                        prestations_non_reclassees=S.PRESTATIONS_NON_RECLASSEES)
    flux_p = growth_mod.flux_par_levier(poste, NETS, leviers_de_transfert=S.TRANSFER_MEASURES,
                                        prestations_non_reclassees=S.PRESTATIONS_NON_RECLASSEES)
    assert flux_h[(levier, 'remunerations')] == pytest.approx(-(1 - attendu) * x, rel=1e-15)
    assert flux_p[(levier, 'remunerations')] == pytest.approx(flux_h[(levier, 'remunerations')], rel=1e-15)
    assert flux_p[(levier, 'va_publique')] == -x and flux_p.get((levier, 'depenses'), 0.0) == 0.0


def test_taux_de_retour_de_la_paie_publique_sans_nouvelle_valeur():
    """Le taux commun est le complément de la part nette déjà en place (aucune nouvelle valeur)."""
    assert C.TAUX_RETOUR_PAIE_PUBLIQUE == 1.0 - C.PART_NETTE_REMUNERATIONS_APU
    assert 0.0 < C.TAUX_RETOUR_PAIE_ENSEIGNANTS < 1.0


def test_aucun_levier_a_coefficient_propre_n_emet_de_paie_publique():
    """Piège latent (réfutation de la mise en œuvre, mineur m8) : ``retour_direct`` compte le retour de tout
    levier qui émet de la paie publique, alors que ``flux_par_levier`` garde tout le solde d'un levier à
    coefficient propre (``MESURES_MULTIPLICATEUR_NET``) sans en séparer la paie. Un tel levier qui en
    émettrait verrait sa paie comptée deux fois (retour aux recettes, coût employeur entier dans son solde).
    Aujourd'hui inatteignable ; la garde le maintient : chaque levier à coefficient propre, chacun de ses
    paramètres porté seul à chaque borne de son domaine, n'émet ni rémunération publique ni poste en
    volume, l'année où il agit."""
    from budget_simulator.engine.cadre import LEVIERS_REFUSES_EN_MODE_HISTORIQUE
    domaines = SYM._domaines()
    assert NETS, 'non-vacuité : au moins un levier à coefficient propre'
    for levier in sorted(NETS):
        assert levier in domaines, f'{levier} : aucun domaine au registre, garde vide'
        debut = 2028 if levier in LEVIERS_REFUSES_EN_MODE_HISTORIQUE else None
        actifs = 0
        for param, bornes in domaines[levier].items():
            for valeur in bornes:
                for annee, impacts in _impacts_annuels({levier: {param: valeur}}, annee_debut=debut, periods=10):
                    imp = impacts.get(levier)
                    if not isinstance(imp, dict) or not (imp.get('depenses') or imp.get('recettes')):
                        continue
                    actifs += 1
                    assert _remuneration(imp) == 0.0 and _emplois(imp) == 0.0, (levier, param, valeur, annee, imp)
        assert actifs, f'{levier} : aucun impact réel sur le balayage, garde vide'


# --- 6. SMIC lu au brut ----------------------------------------------------------------------------

def test_smic_retour_demande_et_pib_publie_lisent_le_brut():
    """Les 260 M€ par point du tableau 9 du Trésor sont des salaires bruts : (a) retour direct nul, le
    tableau consolide déjà ; (b) la demande des ménages porte sur le net du brut
    (``PART_NETTE_DU_BRUT_AGENTS_PUBLICS``) ; (c) le PIB publié reçoit le coût employeur, brut × 370,0 /
    247,6 (lot 5d) ; dans une vraie simulation, chaque année où la hausse touche la paie publique."""
    regle = _regle()
    vus = 0
    for _annee, impacts in _impacts_annuels({'smic': {'montant_brut': 2100}}):
        imp = impacts.get('smic')
        r = _remuneration(imp)
        if not r:
            continue
        vus += 1
        seul = {'smic': imp}
        assert regle.retour_direct(seul) == (0.0, 0.0)
        flux = growth_mod.flux_par_levier(seul, NETS, leviers_de_transfert=S.TRANSFER_MEASURES,
                                          prestations_non_reclassees=S.PRESTATIONS_NON_RECLASSEES)
        assert flux[('smic', 'remunerations')] == pytest.approx(-C.PART_NETTE_DU_BRUT_AGENTS_PUBLICS * r,
                                                                rel=1e-15)
        assert growth_mod.cout_employeur_des_remunerations(seul) == pytest.approx(
            r * C.REMUNERATIONS_APU_2025_MD_EUR / C.REMUNERATIONS_APU_BRUT_2025_MD_EUR, rel=1e-15)
    assert vus >= 5


# --- 7. Aucune trace sur l'instance ------------------------------------------------------------

PROGRAMME_DE_PAIE = {'fonction_publique': {'effectifs': 80000, 'point_indice': 3},
                     'fonction_publique_reforme': {'digitalisation': 60},
                     'education': {'enseignants': 15000, 'salaires': 4}, 'smic': {'montant_brut': 2100}}


@pytest.mark.parametrize('annee_debut', [None, 2028])
def test_l_evaluation_hors_effet_propre_ne_laisse_aucune_trace_de_la_paie(annee_debut):
    """Un programme qui touche tous les leviers de paie : chaque évaluation hors effet propre rend les
    niveaux du budget sans rien écrire sur l'instance (mêmes attributs avant et après), et la simulation
    ne crée aucun attribut de plus qu'un programme sans paie publique (la règle ne garde aucun état)."""
    traces = []

    class _Espion(BudgetSimulatorV45):
        def _niveaux_hors_effet_propre(self, *args):
            avant = set(vars(self))
            niveaux = super()._niveaux_hors_effet_propre(*args)
            traces.append(set(vars(self)) ^ avant)
            return niveaux
    avec = _Espion(periods=10, mesures=PROGRAMME_DE_PAIE, annee_debut=annee_debut)
    avec.simulate()
    sans = BudgetSimulatorV45(periods=10, mesures={'defense': {'budget': 55}}, annee_debut=annee_debut)
    sans.simulate()
    assert len(traces) == 10 and not any(traces), traces
    assert set(vars(avec)) <= set(vars(sans)) | {'_impacts_vus'}, sorted(set(vars(avec)) - set(vars(sans)))


# --- Repris de la première version : neutralité, double compte, volume, plafond ----------------

def test_sans_paie_publique_la_regle_n_intervient_pas(monkeypatch):
    """Programme sans aucun levier de paie (transferts, impôts, investissement, défense ; mode historique, le
    droit en vigueur du mode cadre portant des postes) : chaque année,
    retour direct et coût des postes en volume nuls, aucun flux de paie, aucune clé ``emplois_publics``.

    Deux sortes d'appels (re-déclaré le 26/11/2026, lot de corrections, partie 3) : la trajectoire appelle la règle
    une fois par année sur tout le budget ; le rapport l'appelle une fois par groupe publié et par année, sur ce seul
    groupe, pour la clé ``retour_direct`` de ``measure_impacts`` (``engine/orchestrator.py``,
    ``retour_direct_du_levier``). Les deux décomptes sont exacts, et chaque appel rend (0, 0)."""
    regle = _regle()
    rendus = []
    origine = regle.retour_direct

    def espion(impacts):
        r = origine(impacts)
        rendus.append((len(impacts), r))
        return r
    monkeypatch.setattr(regle, 'retour_direct', espion)
    mesures = {'retraites': {'indexation': 1.1}, 'tva_rate': {'taux': 0.21}, 'education': {'budget': 80},
               'defense': {'budget': 60}}
    sim = _Capture(periods=10, mesures=mesures)   # mode historique : aucun droit en vigueur ajouté
    _, _, rapport = sim.simulate()
    trajectoire = [r for n, r in rendus if n > 1]
    groupes = [r for n, r in rendus if n == 1]
    publies = sum(1 for e in rapport['measure_impacts_by_year'] for v in e.values() if isinstance(v, dict))
    assert len(trajectoire) == 10 and all(r == (0.0, 0.0) for r in trajectoire), rendus
    assert publies > 0 and len(groupes) == publies and all(r == (0.0, 0.0) for r in groupes), (publies, rendus)
    assert len(rendus) == 10 + publies, rendus
    assert not any(flux in FLUX_DE_PAIE for (_a, _m, flux, _s) in sim._fiscal_impulses)
    assert not any(_emplois(imp) for _a, impacts in sim._impacts_vus for imp in impacts.values())


def test_recettes_organiques_sans_double_compte_des_postes_en_volume(pleine_precision):
    """Postes en volume injectés (1 point de PIB, levier synthétique) : chaque année, les recettes totales
    valent ρ × (PIB du moteur − coût des postes) + τ × coût des postes, ρ étant le ratio des recettes au
    PIB de la référence la même année (élasticité 1) : l'élasticité ne prélève rien sur la production des
    postes, et le retour direct est exactement τ. Rouge avant la règle : ni correction ni retour."""
    _regle()
    etat = 'banc_historique'
    ref = _simulateur_paie(etat).simulate()
    sim = _simulateur_paie(etat, SYNTHETIQUE, 'volume', 0.01)

    couts = {}
    origine = sim.apply_measures

    def espion(year, spending, revenues, gdp, inflation, unemployment):
        sp, rv, imp = origine(year, spending, revenues, gdp, inflation, unemployment)
        couts[year] = _emplois(imp.get(SYNTHETIQUE))
        return sp, rv, imp
    sim.apply_measures = espion
    out = sim.simulate()
    debut = SYM.ETATS[etat]['debut']
    annees = list(out[1]['Année'].values) if 'Année' in out[1] else None
    vus = 0
    for i in range(len(out[1])):
        annee = int(annees[i]) if annees else 2025 + i
        if annee < debut or not couts.get(annee):
            continue
        rho = ref[1]['Recettes_Totales'].values[i] / ref[0]['PIB'].values[i]
        cv = couts[annee]
        attendu = rho * (out[0]['PIB'].values[i] - cv) + C.TAUX_RETOUR_PAIE_PUBLIQUE * cv
        assert out[1]['Recettes_Totales'].values[i] == pytest.approx(attendu, rel=1e-9), (annee, rho, cv)
        vus += 1
    assert vus >= 5


def test_valeur_ajoutee_des_postes_collectifs_au_coefficient_1():
    """Un poste en volume stocke une impulsion ``va_publique`` au coefficient 1 et au profil (1,) dans les
    deux sens, égale à la variation de son coût en part du PIB, sans multiplicateur conjoncturel."""
    regle = _regle()
    for signe in (+1, -1):
        sim = _simulateur_paie('ecart_negatif', SYNTHETIQUE, 'volume', signe * 0.01)
        sim.simulate()
        va = [(cle, v) for cle, v in sim._fiscal_impulses.items() if cle[1] == SYNTHETIQUE and cle[2] == 'va_publique']
        assert va, signe
        for (_annee, _m, _flux, sens), (delta, k, profil) in va:
            assert k == regle.COEFFICIENT_VA_PUBLIQUE == 1.0 and profil == regle.PROFIL_VA_PUBLIQUE == (1.0,)
        # L'impulsion de la première année vaut le choc (1 point de PIB) ; les suivantes ne sont que des
        # arrondis (le choc est fixe en part du PIB).
        premiere = min(va)
        (_a, _m, _f, sens), (delta, _k, _p) = premiere
        assert sens == ('expansion' if signe > 0 else 'consolidation'), (signe, sens)
        assert delta == pytest.approx(-signe * 0.01, rel=1e-9), (signe, delta)
        assert all(abs(d) < 1e-12 for cle, (d, _k, _p) in va if cle != premiere[0]), va


def test_plafond_de_10_pct_reduit_les_postes_comme_la_depense(monkeypatch):
    """Mode « reduction » du plafond de 10 % du PIB, sur un programme qui le dépasse : la part des postes
    en volume dans la dépense de la fonction publique est celle du mode sans réduction (clé
    ``emplois_publics`` réduite du même facteur que la dépense)."""
    _regle()
    import budget_simulator.engine.orchestrator as orchestrateur
    from tests.test_remunerations_publiques_transferts import PROGRAMME_AU_DELA_DU_PLAFOND
    programme = dict(PROGRAMME_AU_DELA_DU_PLAFOND, fonction_publique={'effectifs': 120000, 'point_indice': 4.0})
    vus = {}
    for mode in ('reduction', 'avertissement'):
        with monkeypatch.context() as mp:
            mp.setattr(orchestrateur, 'PLAFOND_TOTAL_MODE', mode)
            vus[mode] = _impacts_annuels(programme)
    reduites = 0
    for (annee, imp_r), (_a, imp_e) in zip(vus['reduction'], vus['avertissement']):
        fp_r, fp_e = imp_r.get('fonction_publique'), imp_e.get('fonction_publique')
        if not (isinstance(fp_r, dict) and _emplois(fp_r)):
            continue
        part_r = _emplois(fp_r) / float(fp_r['depenses'])
        part_e = _emplois(fp_e) / float(fp_e['depenses'])
        assert part_r == pytest.approx(part_e, rel=1e-12), (annee, part_r, part_e)
        reduites += abs(_emplois(fp_r)) < abs(_emplois(fp_e))
    assert reduites, 'non-vacuité : le plafond doit réduire les postes'
