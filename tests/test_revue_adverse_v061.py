"""Clôture de la revue adverse v0.6.1 — la sémantique de l'âge propagée partout.

La référence d'âge est le calendrier légal (62,75 ans en 2026-2027, 64,0 ans
dès 2033), qui est dans la dépense de base. Sans âge posé, le moteur applique
62 ans et 9 mois DEMANDÉS CHAQUE ANNÉE, atteints en 2032 (décision du mainteneur du 23/11/2026,
``constants.RETRAITES_AGE_STATU_QUO_ANS``) : le maintien de l'âge d'aujourd'hui
au-delà de 2027, chiffré contre la loi, jusqu'à 6,78 Md€/an de pensions dès 2033.
Appliquer la loi est la clé ``age_suit_la_loi`` ; elle seule est neutre.

Ce fichier porte les gardes permanentes de cette sémantique et de l'horloge
unique des quatre canaux. Chaque test nomme la surface qu'il protège : ce sont
toutes des surfaces PUBLIÉES.
"""
import json
import os
import pathlib
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import pytest

from budget_simulator._seniors import (
    retraites_annee_debut_ecart_age,
    retraites_ecart_age_ans,
)
from budget_simulator.config import load_default_values
from budget_simulator.constants import (
    POLICY_START_YEAR,
    RETRAITES_AGE_STATU_QUO_ANS,
    RETRAITES_REF_AGE_ANS,
    retraites_ref_age_ans,
)
from budget_simulator.simulator import BudgetSimulatorV45

# Fenêtre de vérification : l'horizon publié (10 ans) plus une décennie, pour
# couvrir le plateau du calendrier légal (2033) et au-delà.
_MILLESIMES = tuple(range(POLICY_START_YEAR, POLICY_START_YEAR + 20))

_RACINE = pathlib.Path(__file__).resolve().parent.parent
_SCENARIOS_JSON = _RACINE / '..' / '..' / 'frontend-react' / 'src' / 'data' / 'scenarios.json'


def _scenarios_publies():
    """Scénarios réellement publiés, lus SANS aménagement (même résolution que
    le corridor de calibration : l'env var d'abord, le chemin résolu ensuite)."""
    candidats = []
    env = (os.environ.get('BUDGETLAB_SCENARIOS_JSON') or '').strip()
    if env:
        candidats.append(pathlib.Path(env))
    candidats.append(_SCENARIOS_JSON)
    for chemin in candidats:
        if chemin.exists():
            return json.loads(chemin.read_text(encoding='utf-8'))
    pytest.skip("scenarios.json introuvable (fork moteur public seul)")


# ---------------------------------------------------------------------------
# 1. Le défaut du moteur — « statu quo » de `/scenarios` et du simulateur
# ---------------------------------------------------------------------------


@pytest.mark.parametrize('year', _MILLESIMES)
def test_le_defaut_du_moteur_vaut_62_ans_et_9_mois_sur_tous_les_millesimes(year):
    """Le défaut livré (aucun âge) vaut 62,75 demandés chaque année, atteints en 2032 : son écart à la loi
    est EXACTEMENT 62,75 − âge légal de l'année, nul en 2026-2027, −1,25 dès 2033.

    Re-déclaré le 23/11/2026 (décision du mainteneur : le point de départ est
    l'âge d'aujourd'hui) : ce test exigeait un écart nul chaque année, propriété
    que porte désormais la seule clé « la loi » (test suivant)."""
    attendu = RETRAITES_AGE_STATU_QUO_ANS - retraites_ref_age_ans(year)
    assert retraites_ecart_age_ans(load_default_values()['retraites'], year) == attendu


@pytest.mark.parametrize('year', _MILLESIMES)
def test_la_cle_loi_est_neutre_sur_tous_les_millesimes(year):
    """Le bloc par défaut AVEC la clé « la loi » a un écart RIGOUREUSEMENT nul
    chaque année : c'est l'encodage du budget voté."""
    bloc = {**load_default_values()['retraites'], 'age_suit_la_loi': 1}
    assert retraites_ecart_age_ans(bloc, year) == 0.0


def test_le_defaut_du_moteur_ne_change_pas_la_trajectoire():
    """Vu de la trajectoire publiée : le bloc `retraites` par défaut ne pose
    aucun âge, il rend donc exactement la même dette que ce bloc privé de tout
    âge (62 ans et 9 mois demandés chaque année, atteints en 2032, dans les deux cas). Un âge écrit dans le
    défaut chiffrerait une réforme que personne n'a demandée.
    """
    defauts = load_default_values()['retraites']
    sans_age = {k: v for k, v in defauts.items() if k != 'age_depart'}
    avec = BudgetSimulatorV45(periods=10, mesures={'retraites': defauts}).simulate()[0]
    sans = BudgetSimulatorV45(periods=10, mesures={'retraites': sans_age}).simulate()[0]
    assert avec['Dette/PIB %'].iloc[-1] == pytest.approx(sans['Dette/PIB %'].iloc[-1], abs=1e-9)


# ---------------------------------------------------------------------------
# 2. Les scénarios publiés — traitement identique du référentiel et des partis
# ---------------------------------------------------------------------------


def test_aucun_scenario_publie_nencode_le_gel_comme_statu_quo():
    """Garde d'ENCODAGE UNIQUE, sur TOUS les scénarios.

    62,75 posé et l'âge absent chiffrent la même chose (62 ans et 9 mois pour
    toujours, contre la loi). Un programme qui n'écrit aucun âge n'en porte
    aucun dans `scenarios.json` : la valeur 62,75 écrite à la main ferait croire
    à un choix du programme, et dériverait si la règle du statu quo changeait.
    Un programme qui applique la loi porte la clé `age_suit_la_loi`.
    """
    fautifs = {
        nom: bloc['apiMeasures']['retraites']['age_depart']
        for nom, bloc in _scenarios_publies().items()
        if (bloc.get('apiMeasures', {}).get('retraites', {}).get('age_depart')
            == RETRAITES_REF_AGE_ANS)
    }
    assert not fautifs, (
        f"scénario(s) encodant l'âge gelé {RETRAITES_REF_AGE_ANS} à la main : "
        f"{sorted(fautifs)} — un programme sans âge n'en écrit aucun (même chiffrage, "
        "un seul encodage)"
    )


# ---------------------------------------------------------------------------
# 3. Une seule horloge pour une seule montée en charge par cohortes
# ---------------------------------------------------------------------------


_GDP, _INFLATION, _UNEMP = 3000.0, 0.015, 0.075


def _ligne_pension(age, year):
    """Impact dépenses du handler retraites, âge seul (Md€, négatif = économie)."""
    sim = BudgetSimulatorV45(mesures={})
    delta, _, _ = sim._apply_retraites(
        {}, {'age_depart': age}, year, _GDP, _INFLATION, _UNEMP)
    return delta


@pytest.mark.parametrize('age', [60.0, 61.5, 62.0, 62.75, 63.0, 64.0, 65.0, 67.0])
def test_le_handler_date_le_choc_comme_les_canaux_macro(age):
    """Le canal budgétaire et les canaux macro doivent dater le choc PAREIL.

    Les quatre canaux d'une mesure d'âge lisent la MÊME montée en charge par
    cohortes : `PHASING_RETRAITES_5ANS` côté handler, et le même facteur inclus
    multiplicativement dans `PHASING_OFFRE_SENIORS` /
    `PHASING_CHOMAGE_SENIORS` côté moteur. La clôture du lot 3 a ré-ancré les
    seuls profils macro sur le début de l'écart et laissé le handler indexé sur
    `year - POLICY_START_YEAR`.

    Conséquence pour un programme dont l'écart s'ouvre en 2028 (âge 62,75) :
    les mêmes générations étaient réputées entrées à 100 % pour les moindres
    pensions et à 60 % pour l'offre de travail, la même année — soit ≈4,3 Md€
    cumulés imputés en avance de phase sur 2028-2031.

    Le test reconstruit la ligne de pension attendue à partir des constantes,
    avec l'horloge du CHOC. Il ne fige aucun littéral : il suit un recalibrage
    du barème, de la fuite ou du calendrier légal.
    """
    from budget_simulator.constants import (
        FUITE_SOCIALE_RESIDUELLE,
        PHASING_RETRAITES_5ANS,
        RETRAITES_COEFF_AGE_MD_EUR,
    )
    from budget_simulator.handlers._phasing import _year_phasing

    mesures = {'retraites': {'age_depart': age}}
    debut = retraites_annee_debut_ecart_age(mesures)
    for year in range(POLICY_START_YEAR, POLICY_START_YEAR + 10):
        ecart = retraites_ecart_age_ans({'age_depart': age}, year)
        attendu = -(RETRAITES_COEFF_AGE_MD_EUR * ecart
                    * _year_phasing(year - debut, PHASING_RETRAITES_5ANS)
                    * (1 - FUITE_SOCIALE_RESIDUELLE))
        assert _ligne_pension(age, year) == pytest.approx(attendu, abs=1e-9), (
            f"âge {age}, année {year} : le handler n'utilise pas l'horloge du "
            f"choc (écart ouvert en {debut})")


# ---------------------------------------------------------------------------
# 4. Le tooltip public du levier d'âge — verrou CODE → DOC sur leverMeta.js
# ---------------------------------------------------------------------------


_LEVER_META_JS = _RACINE / '..' / '..' / 'frontend-react' / 'src' / 'data' / 'leverMeta.js'


def _bloc_lever_meta(nom):
    texte = _LEVER_META_JS.read_text(encoding='utf-8')
    bloc = re.search(rf"\n    {nom}: \{{(.*?)\n    \}}", texte, re.S)
    assert bloc, f"bloc `{nom}` introuvable dans leverMeta.js"
    return bloc.group(1)


@pytest.mark.skipif(not _LEVER_META_JS.exists(),
                    reason="frontend-react/ hors périmètre fork moteur seul")
def test_le_tooltip_public_du_levier_dage_suit_les_constantes():
    """Verrou CODE → DOC sur le fichier que le CURSEUR consomme.

    Le tooltip du levier le plus regardé du site publiait encore le
    coefficient de la v0.5.1 (« ±16 Md€/an par année d'âge »), soit 2,7 fois
    le barème que le lot 1 a établi, une « référence 2025 : 62,75 ans » que
    l'item I3 rend fausse, et une attribution « COR 2024 » là où la valeur est
    portée par la DG Trésor et la Cour des comptes. La cascade de tooltips
    avait été faite pour la prévention, l'ASU et la fraude sociale — pas pour
    le seul levier dont la branche corrige le coefficient d'un facteur 2,4.

    L'attendu est CONSTRUIT à partir des constantes : un recalibrage du barème
    ou de la fuite fait rougir ce test, il ne le contourne pas.
    """
    from budget_simulator.constants import (
        FUITE_SOCIALE_RESIDUELLE,
        RETRAITES_COEFF_AGE_MD_EUR,
        RETRAITES_REF_AGE_ANNEE_CIBLE,
        RETRAITES_REF_AGE_CIBLE_ANS,
    )

    corps = _bloc_lever_meta('retraites_age')
    brut = f"{RETRAITES_COEFF_AGE_MD_EUR:.1f}".replace('.', ',')
    net = f"{RETRAITES_COEFF_AGE_MD_EUR * (1 - FUITE_SOCIALE_RESIDUELLE):.1f}".replace('.', ',')
    cible = f"{RETRAITES_REF_AGE_CIBLE_ANS:g}".replace('.', ',')

    assert f"±{brut} Md€/an" in corps, (
        f"le tooltip ne publie pas le barème brut {brut} Md€/an : {corps[-400:]}")
    assert f"{net} Md€/an" in corps, (
        f"le tooltip ne publie pas le barème net de la fuite sociale ({net}) : {corps[-400:]}")
    # Année lue dans le moteur (64 ans atteints en 2033, génération 1969) : un
    # texte qui écrit encore « en 2032 » rougit ici.
    assert f"{cible} ans en {RETRAITES_REF_AGE_ANNEE_CIBLE}" in corps, (
        "le tooltip ne publie pas la cible du calendrier légal et son année")
    # Sources primaires du barème (dossier §A) — jamais « COR 2024 », qui ne
    # porte pas cette valeur.
    assert 'DG Trésor' in corps and 'Cour des comptes' in corps, \
        "le tooltip n'attribue pas le barème à ses deux sources primaires"
    for perime in ('±16 Md€', 'référence 2025', 'Source : COR 2024'):
        assert perime not in corps, f"formulation périmée encore publiée : « {perime} »"


# ---------------------------------------------------------------------------
# 5. L'asymétrie durée ↔ âge : non corrigée, mais DITE
# ---------------------------------------------------------------------------


_METHODO = _RACINE / 'docs' / 'METHODOLOGIE.md'


@pytest.mark.parametrize('year', _MILLESIMES[:10])
def test_le_canal_emploi_seniors_ignore_la_duree_de_cotisation(year):
    """Le canal emploi n'est câblé que sur `age_depart` — verrouillé EXPLICITE.

    Ce n'est pas un test de non-régression décoratif : le levier
    `duree_cotisation` déplace le MÊME âge effectif de départ (40 annuités au
    lieu de 42,5, c'est partir plus tôt) et n'ouvre pourtant ni offre de
    travail → PIB, ni bosse de chômage, ni fuite sociale. Deux leviers de la
    même réforme, décrivant le même choc d'offre, sont chiffrés selon deux
    physiques différentes.

    Le calibrage du levier de durée est un chantier distinct (dossier §A.1
    rang 4, items 19-20) : on ne le corrige pas ici. Mais §C.4 exige que les
    asymétries silencieuses soient supprimées ou DÉCLARÉES — ce test rend
    celle-ci visible en CI, et le test suivant la rend visible au lecteur.
    """
    from budget_simulator._seniors import chomage_seniors_ecart, offre_seniors_niveau_pib
    # Clé « la loi » posée : l'âge ne porte aucun écart, la durée seule n'ouvre
    # aucun canal (re-déclaré le 23/11/2026 : sans âge, le bloc porte le gel de
    # 62,75, qui a ses propres canaux).
    mesures = {'retraites': {'duree_cotisation': 40.0, 'age_suit_la_loi': 1}}
    assert offre_seniors_niveau_pib(mesures, year) == 0.0
    assert chomage_seniors_ecart(mesures, year) == 0.0
    # Sans âge : la durée ne change rien au canal du gel.
    sans_duree = {'retraites': {}}
    avec_duree = {'retraites': {'duree_cotisation': 40.0}}
    assert offre_seniors_niveau_pib(avec_duree, year) == offre_seniors_niveau_pib(sans_duree, year)
    assert chomage_seniors_ecart(avec_duree, year) == chomage_seniors_ecart(sans_duree, year)


def test_lasymetrie_duree_vs_age_est_declaree_dans_la_methodologie():
    """…et elle est écrite là où un lecteur la cherchera.

    Le tableau « Ce qui n'est délibérément PAS modélisé » listait quatre
    tentations écartées (éviction des jeunes, productivité, épargne,
    élasticité OFCE) et pas ce trou-là, qui est pourtant le seul à créer un
    écart de traitement entre deux leviers du même levier de réforme.
    """
    texte = _METHODO.read_text(encoding='utf-8')
    assert 'duree de cotisation' in texte and 'Canal emploi' in texte, \
        "METHODOLOGIE.md ne declare pas l'asymetrie duree <-> age du canal emploi"


# ---------------------------------------------------------------------------
# 6. Le sens AGRÉGÉ de la version — déclaré, et vérifié contre les précalculs
# ---------------------------------------------------------------------------


_PRECALCULS = _RACINE / '..' / '..' / 'frontend-react' / 'src' / 'data' / 'scenariosResults.json'


# L'app note chaque programme sur la fin du mandat 2027-2032 (dette 2032), pas
# sur la dernière année simulée (cf. METHODOLOGIE.md § « Cadre temporel
# 2027-2032 (v0.7.0) »). Le tableau agrégé suit l'objet mesuré par l'app.
ANNEE_NOTATION_APP = 2032
# Les `years` du précalcul sont des INDICES, 0 = 2025 (ENGINE_BASE_YEAR de
# l'app, frontend-react/src/data/simulationHorizon.js), jamais des millésimes.
_ANNEE_INDICE_0_PRECALCUL = 2025


def _ecarts_publies_au_referentiel():
    """Écart de dette ANNEE_NOTATION_APP de chaque programme au scénario de
    référence, LU dans les précalculs réellement servis aux visiteurs."""
    res = json.loads(_PRECALCULS.read_text(encoding='utf-8'))
    cible = ANNEE_NOTATION_APP - _ANNEE_INDICE_0_PRECALCUL
    dette = {}
    for k, v in res.items():
        assert cible in v['years'], (
            f"{k} : le précalcul ne porte pas l'année {ANNEE_NOTATION_APP} "
            f"(indice {cible}) — horizon de notation de l'app introuvable")
        dette[k] = v['data']['Dette/PIB %'][v['years'].index(cible)]
    ref = dette.pop('plf_2026')
    return {k: v - ref for k, v in dette.items()}


@pytest.mark.skipif(not _PRECALCULS.exists(),
                    reason="frontend-react/ hors périmètre fork moteur seul")
def test_le_sens_agrege_de_la_version_est_publie_et_a_jour():
    """La méthodologie doit publier le sens AGRÉGÉ, avec les bons chiffres.

    Chaque commit de la branche déclare consciencieusement le sens de SON lot,
    comme la règle du projet l'exige. Aucun artefact ne disait ce que la SOMME
    produit : le scénario de référence est le seul à s'améliorer, et les huit
    programmes se dégradent tous par rapport à lui, gauche comme droite. Sur un
    outil dont la neutralité est le contrat, ce constat ne peut pas rester
    seulement dans la tête de celui qui a lu les huit trajectoires.

    Ce test verrouille DEUX choses :
    1. le tableau publié est celui des précalculs servis (pas une table figée
       qui dérive au premier recalibrage) ;
    2. le sens du lot 9 — le sourcing du scénario de référence — reste publié
       MESURE PAR MESURE. Cette seconde clause a changé d'objet au lot 9 : elle
       exigeait auparavant que la moitié manquante reste ANNONCÉE tant qu'elle
       n'était pas livrée ; elle l'est, et ce qu'elle a produit n'est pas
       uniforme. Trois des quatre mesures d'écart (déficit 2030, dette 2030,
       déficit 2035) bougent en faveur des programmes de parti, la quatrième —
       la dette 2035, précisément celle que le tableau ci-dessus publie —
       bouge de +0,57 pt DANS L'AUTRE SENS, par effet de dénominateur.
       Publier le tableau sans cette ventilation le rendrait trompeur : le
       lecteur y lirait que corriger le comparateur a pénalisé les programmes.

    v0.7.0 : le tableau suit l'objet mesuré par l'app. L'app précalcule en
    mode cadre (programmes appliqués de 2028 à 2032 par-dessus le droit en
    vigueur) et note sur la dette 2032 ; comparer sa dernière colonne à la
    dette 2035 mélangerait deux objets. Le helper lit donc l'indice de
    ANNEE_NOTATION_APP dans `years`, et la dernière colonne du tableau est
    l'écart de dette 2032 (colonne « Ecart moteur v0.7.0 »).
    """
    texte = _METHODO.read_text(encoding='utf-8')
    assert 'EN AGREGE' in texte, "la methodologie ne publie pas le sens agrege de la version"
    # Lignes de la section « EN AGREGE » seulement : d'autres tableaux de la
    # méthodologie commencent aussi par l'identifiant d'un scénario.
    lignes = texte.splitlines()
    debut = next(i for i, l in enumerate(lignes) if l.startswith('#') and 'EN AGREGE' in l)
    fin = next((i for i in range(debut + 1, len(lignes)) if lignes[i].startswith('## ')), len(lignes))
    section = lignes[debut:fin]
    for scenario, ecart in _ecarts_publies_au_referentiel().items():
        attendu = f"| `{scenario}` |"
        candidates = [l for l in section if l.startswith(attendu)]
        assert len(candidates) <= 1, f"{scenario} : plusieurs lignes dans la section du tableau agrégé"
        ligne = candidates[0] if candidates else None
        assert ligne, f"{scenario} absent du tableau agrégé de METHODOLOGIE.md"
        publie = ligne.rstrip('| ').rsplit('|', 1)[-1].strip().replace(',', '.')
        # Tolérance = un demi-dixième (le tableau publie au dixième) plus la
        # marge d'arrondi au pair de la mise en forme.
        assert float(publie) == pytest.approx(ecart, abs=0.06), (
            f"{scenario} : la methodologie publie {publie}, les precalculs "
            f"donnent {ecart:+.1f} (ecart de dette {ANNEE_NOTATION_APP} au "
            f"plf_2026) — tableau agrege perime")
    # Le tableau ci-dessus ne publie QUE la dette 2035 — la seule des quatre
    # mesures d'écart que le lot 9 déplace en faveur du scénario de référence.
    # Sans la ventilation par mesure ni son motif (un dénominateur, comme au
    # lot 8), le tableau seul induit le lecteur en erreur.
    for exige in ('Deficit 2030', 'Dette 2030', 'denominateur'):
        assert exige in texte, (
            f"« {exige} » manque a la ventilation du sens du lot 9 : le tableau "
            f"de dette 2035 publie la SEULE mesure qui bouge en faveur du "
            f"scenario de reference")
