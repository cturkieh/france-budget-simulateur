"""Rythmes hors prix des lignes de dépense, avec ruptures datées : source unique.

Chaque ligne déclare une suite de ruptures ``(première année civile, rythme,
source)`` : le rythme réel annuel de la ligne vaut celui de la dernière rupture
dont la première année est atteinte. Un rythme qui change en 2031 s'écrit donc
``((2026, 0.016, source), (2031, 0.009, source))``, sans code.

``calculate_expenditures`` (``engine/expenditures.py``) lit le rythme de
l'année CIVILE simulée (année des bases + indice d'année). Le dictionnaire de
scalaires ``spending_growth_rates`` du simulateur en est DÉRIVÉ (rythme de la
première rupture), pour ses lecteurs existants ; il n'est pas lu par le calcul
de la dépense de base.

La ligne ``chomage`` n'a pas de rythme : son facteur de volume suit le taux de
chômage (rapport au taux de base). Le rythme de −0,3 % de la version 0.9.1,
jamais lu, est retiré (arbitrage du mainteneur du 23/11/2026, sans effet sur
les calculs).

Valeurs de la version 0.9.1, déplacées sans changement depuis ``simulator.py``
avec leurs justifications d'origine (aucune source primaire relue pour ce
déplacement), dans l'ordre de la version 0.9.1. Exceptions, chacune avec sa
source sur sa rupture : retraites, santé, dépendance, masse salariale,
éducation hors salaires, défense, investissements, transition écologique,
« autres » et handicap (arbitrages du mainteneur de novembre 2026).

Règle des enveloppes (arbitrage du mainteneur du 22/11/2026) : une dépense
votée chaque année en valeur, sans texte qui fixe ses montants au-delà de
l'année, suit les prix seuls (rythme hors prix nul) ; un programme l'augmente
ou la réduit par ses leviers.
"""
import math
from types import MappingProxyType

from .lignes import ANNEE_DES_BASES, BASES_LIGNES_2025

# Première année simulée : la première rupture de chaque ligne commence là.
PREMIERE_ANNEE_SIMULEE = ANNEE_DES_BASES + 1

RYTHMES_HORS_PRIX = MappingProxyType({
    'retraites': ((PREMIERE_ANNEE_SIMULEE, 0.016,
                   "v0.6.0 : mission IGF 07/2026, Tableau — dépenses retraites 354→401 Md€ 2026-2030 "
                   "(+13 % nominal ≈ +1,6 %/an réel, hyp. COR : retraités +0,5 %/an, pension moyenne "
                   "+0,5 %/an réel)"),
                  (2031, 0.009,
                   "Arbitrage du mainteneur du 19/11/2026 : COR, rapport annuel de juin 2026, Tableau 2.1 "
                   "p. 70 — dépenses de retraite +0,9 %/an en euros constants sur 2030-2045 (scénario de "
                   "référence) ; moyenne de la sous-période, pas un rythme propre à 2031-2035")),
    'sante': ((PREMIERE_ANNEE_SIMULEE, 0.019,
               "Arbitrage du mainteneur du 20/11/2026, calcul de France Budget (écrit nulle part) : mission "
               "sur la transparence des finances publiques (07/2026), Tableau 4 p. 13, Ondam 273 → 313 Md€ "
               "de 2026 à 2030, soit ≈ 3,5 %/an prix compris, moins ≈ 1,58 %/an de prix (hypothèses de la "
               "mission : 2,7 %/an en valeur, croissance potentielle 1,2 / 1,2 / 1,0 / 1,0 %) = 1,87 %, "
               "arrondi à 1,9 % ; aucune source ne décrit de rupture après 2030"),),
    'dependance': ((PREMIERE_ANNEE_SIMULEE, 0.021,
                    "Arbitrage du mainteneur du 21/11/2026, calcul de France Budget : HCSP, « Finances "
                    "publiques à l'horizon 2050 », document de travail n° 2026-01 (09/2026), p. 48 — aide à "
                    "l'autonomie des personnes âgées 32,1 Md€ (2025) → 54,2 Md€ de 2025 (2050), « augmentation "
                    "de 69 %, hors inflation » ; (54,2 / 32,1)^(1/25) − 1 ≈ 2,1 %/an. Limites : moyenne "
                    "2025-2050 ; périmètre personnes âgées seulement (ligne « dépendance » du moteur ; "
                    "l'AAH est dans la ligne « handicap »)"),),
    'minima_sociaux': ((PREMIERE_ANNEE_SIMULEE, 0.007,
                        "Valeur héritée de la v0.9.1 (« Indexation inflation pleine + montée prime "
                        "activité », ex-0.005), gardée par l'arbitrage du mainteneur du 23/11/2026 ; "
                        "rapprochement avec la mission de juillet 2026 et limite : METHODOLOGIE, tableau "
                        "des rythmes"),),
    'masse_salariale': ((PREMIERE_ANNEE_SIMULEE, 0.003,
                         "Arbitrage du mainteneur du 22/11/2026, calcul de France Budget : hypothèse de la "
                         "direction du budget reprise par le COR, rapport annuel de juin 2026 (le salaire moyen "
                         "par tête des fonctionnaires « évolue comme l'inflation » en 2026 et 2027, puis converge "
                         "vers celui de l'ensemble de l'économie de 2028 à 2032 ; effectifs de titulaires "
                         "« quasiment stables jusqu'en 2037 ») ; tableur des hypothèses du COR "
                         "(hypo_Salaires_Prix_PIB_2026, onglet SMPT_FPE, scénario Sc_0,7 %) : 0,00 / 0,00 / 0,05 / "
                         "0,23 / 0,41 / 0,60 / 0,78 % hors prix de 2026 à 2032, moyenne 0,30 %. Rythme constant, "
                         "pas le profil année par année ; aucune embauche nouvelle supposée"),),
    'education_fonct': ((PREMIERE_ANNEE_SIMULEE, 0.0,
                         "Aucun texte voté au-delà de l'année : les prix seuls (crédits votés chaque année en "
                         "valeur, aucune loi de programmation de l'enseignement en vigueur) ; arbitrage du "
                         "mainteneur du 22/11/2026. L'ancien rythme (0,5 %, « Rénovation, numérique ») n'avait "
                         "pas de source"),),
    'defense_equipement': ((PREMIERE_ANNEE_SIMULEE, 0.0,
                            "Rythme hors prix nul : la ligne suit la loi n° 2026-791 actualisant la "
                            "programmation militaire (trajectoire votée, data/trajectoires_votees.json, "
                            "volume stable après 2030) ; arbitrage du mainteneur du 22/11/2026"),),
    'collectivites': ((PREMIERE_ANNEE_SIMULEE, 0.008,
                       "Cour des comptes : dépense locale dynamique (ex-0.005)"),),
    'investissements': ((PREMIERE_ANNEE_SIMULEE, 0.0,
                         "Aucun texte voté au-delà de l'année : les prix seuls (règle des enveloppes) ; "
                         "arbitrage du mainteneur du 22/11/2026. L'ancien motif (1 %, « France 2030, rythme "
                         "stabilisé ») est contredit par la mission sur la transparence des finances publiques "
                         "(07/2026), p. 8 : les dépenses de France 2030 sont « supposées s'éteindre "
                         "progressivement », sans « reconduction tacite »"),),
    'aides_entreprises': ((PREMIERE_ANNEE_SIMULEE, 0.000,
                           "CIR/CICE stables, pas de baisse programmée"),),
    'transition_eco': ((PREMIERE_ANNEE_SIMULEE, 0.0,
                        "Aucun texte voté au-delà de l'année : les prix seuls (crédits votés chaque année en "
                        "valeur, aucune loi de programmation de cette dépense) ; arbitrage du mainteneur du "
                        "22/11/2026. L'ancien rythme (2,5 %, « MaPrimeRénov, croissance modérée post-montée "
                        "en charge ») n'avait pas de source"),),
    'autres': ((PREMIERE_ANNEE_SIMULEE, 0.0,
                "« Autres » hors contribution à l'Union européenne : aucun texte voté au-delà de l'année, "
                "les prix seuls (règle des enveloppes du 22/11/2026, appliquée à cette ligne par arbitrage du "
                "mainteneur du 23/11/2026). La contribution à l'UE, sous-masse de la ligne, suit sa "
                "trajectoire votée (data/trajectoires_votees.json, niveau de la sous-masse), que ce rythme "
                "ne change pas. L'ancien rythme (0,5 %, « Résiduelle alignée tendanciel ») n'avait pas de "
                "source"),),
    # Ligne nouvelle du découpage du 23/11/2026 (depense/lignes.py).
    'handicap': ((PREMIERE_ANNEE_SIMULEE, 0.019,
                  "Au rythme de la santé (1,9 %, ligne 'sante' ci-dessus : arbitrage du mainteneur du "
                  "20/11/2026, calcul de France Budget sur la mission sur la transparence des finances "
                  "publiques (07/2026), Tableau 4 p. 13, Ondam 273 → 313 Md€ de 2026 à 2030, moins les prix "
                  "de la mission). Limite : ce bloc (handicap, invalidité, arrêts maladie) relève de "
                  "l'assurance maladie ; il suit le rythme de la santé par arbitrage du mainteneur du "
                  "23/11/2026 ; aucune source ne donne un rythme propre au bloc"),),
})


def _verifier(rythmes) -> None:
    """Un rythme par ligne de ``depense/lignes.py`` (la ligne ``chomage`` peut
    s'en passer), aucun rythme d'une ligne inconnue ; ruptures bien formées :
    non vides, années entières strictement croissantes, première rupture à la
    première année simulée, rythme réel fini, source non vide. ``ValueError``
    au premier défaut (jamais de rythme par défaut)."""
    inconnues = set(rythmes) - set(BASES_LIGNES_2025)
    sans_rythme = set(BASES_LIGNES_2025) - set(rythmes) - {'chomage'}
    if inconnues or sans_rythme:
        raise ValueError(f"rythmes : lignes inconnues {sorted(inconnues)}, lignes sans rythme {sorted(sans_rythme)}")
    for ligne, ruptures in rythmes.items():
        if not ruptures:
            raise ValueError(f"rythme de {ligne!r} : aucune rupture")
        annees = [r[0] for r in ruptures]
        if annees[0] != PREMIERE_ANNEE_SIMULEE:
            raise ValueError(f"rythme de {ligne!r} : première rupture en {annees[0]}, "
                             f"{PREMIERE_ANNEE_SIMULEE} attendu")
        for debut, taux, source in ruptures:
            if (type(debut) is not int or isinstance(taux, bool) or not isinstance(taux, (int, float))
                    or not math.isfinite(taux) or not (isinstance(source, str) and source.strip())):
                raise ValueError(f"rythme de {ligne!r} : rupture mal formée {(debut, taux, source)!r}")
        if any(b <= a for a, b in zip(annees, annees[1:])):
            raise ValueError(f"rythme de {ligne!r} : années non strictement croissantes {annees}")


_verifier(RYTHMES_HORS_PRIX)


def copie_des_rythmes() -> dict:
    """Rythmes du moteur, en dictionnaire propre à une instance du simulateur."""
    return dict(RYTHMES_HORS_PRIX)


def rythme_de_l_annee(ruptures, annee: int) -> float:
    """Rythme réel en vigueur l'année civile ``annee`` : celui de la dernière
    rupture dont la première année est ≤ ``annee``. ``ValueError`` avant la
    première rupture (aucun rythme par défaut)."""
    taux = None
    for debut, rythme, _source in ruptures:
        if debut > annee:
            break
        taux = rythme
    if taux is None:
        raise ValueError(f"aucun rythme en vigueur en {annee} (première rupture en {ruptures[0][0]})")
    return taux


def rythmes_premiere_periode(rythmes) -> dict:
    """Scalaires ``{ligne: rythme de la première rupture}`` (``spending_growth_rates``)."""
    return {ligne: ruptures[0][1] for ligne, ruptures in rythmes.items()}
