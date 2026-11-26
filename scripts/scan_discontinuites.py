#!/usr/bin/env python3
"""
Scanner de DISCONTINUITÉS du moteur (v0.6.7, lot 3b).

Propriété visée : une variation infinitésimale d'un paramètre ne déplace jamais
la dette 2035 de plus de ε. Chaque paramètre de ``PARAM_DOMAINS`` est balayé sur
tout son domaine (N points) dans chaque scénario publié ; tout intervalle dont
l'écart de dette 2035 détonne par rapport à ses voisins est réduit par
bissection jusqu'à une largeur de 1e-9 × plage. Un saut qui SURVIT à la
bissection est une discontinuité ; une pente raide s'évanouit.

Heuristique de repérage, pas une preuve : un saut noyé dans une variation
régulière plus forte que lui sur le même intervalle peut échapper au repérage.
Les sauts réels trouvés sont figés en tests (tests/test_continuite_regimes_v067.py).
Les interrupteurs 0/1 (``DRAPEAUX``) sont exclus : leur saut est le levier lui-même.
Un paramètre ENTIER (nombre d'années de montée) est balayé sur ses entiers, sans
bissection (``parametre_entier``).
Un paramètre MASQUÉ dans le scénario par un mode exclusif (v0.6.10 :
``chomage_alloc.montant`` quand ``taux_remplacement`` est fourni) n'est pas
balayé : le handler ne le lit pas, le balayer ne testait rien (courbe plate) et
la porte des modes exclusifs le rejette désormais en strict. Le canal reste
balayé par la clé qui le masque ; le nombre de balayages écartés est affiché.
Un paramètre LIÉ (rythme de l'âge, 26/11/2026 : la part tout de suite et la
durée de la montée de l'âge qualifient un âge posé, et la part tout de suite
est comprise entre l'âge posé et la loi de l'année de début) n'est balayé que
là où la porte l'admet dans le scénario (``domaine_du_balayage``) : hors de là,
la valeur est corrigée (tolérant, correction continue) ou refusée (strict). Et
l'âge posé qu'il qualifie est balayé sans lui (``_avec``), comme le site l'envoie.

Usage :
  python3 scripts/scan_discontinuites.py [--points N] [--scenarios a,b] [--json sortie.json]
                                         [--colonne "Pouvoir d'Achat"]
``--colonne`` (v0.6.8) : indicateur 2035 balayé, la dette par défaut ; l'indice
de pouvoir d'achat RDB-moteur se scanne de même (même seuil, en points).
Scénarios : ``BUDGETLAB_SCENARIOS_JSON`` ou frontend-react/src/data/scenarios.json.
Sortie : un saut par ligne (scénario, levier.paramètre, position, saut de dette
2035, première année où l'état macro diverge) ; code retour 1 si un saut
dépasse ``--seuil`` (0,001 pt par défaut).
"""

import argparse
import json
import logging
import math
import os
import sys
from multiprocessing import Pool
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO_ROOT))

from budget_simulator.constants import PARAM_PRESENCES  # noqa: E402

# Clés de PRÉSENCE (``type: presence`` du registre, 24/11/2026 : `retraites.
# age_suit_la_loi`) : 0 vaut la clé absente, 1 l'autre mode du levier ; leur saut
# est le choix de mode lui-même, comme celui d'un interrupteur. Lues dans le
# registre, jamais ajoutées ici à la main.
DRAPEAUX = {'progressive', 'reforme_active', 'exclure_defense', 'exclure_ue',
            'asu_activation', 'degressivite'} | {p for ps in PARAM_PRESENCES.values() for p in ps}


def _scenarios():
    env = (os.environ.get('BUDGETLAB_SCENARIOS_JSON') or '').strip()
    chemin = Path(env) if env else REPO_ROOT / 'frontend-react' / 'src' / 'data' / 'scenarios.json'
    if not chemin.exists():
        sys.exit(f'scenarios.json introuvable ({chemin}) : poser BUDGETLAB_SCENARIOS_JSON')
    return {k: v['apiMeasures'] for k, v in json.loads(chemin.read_text(encoding='utf-8')).items()}


def _simuler(mesures, annee_debut=None):
    from budget_simulator.simulator import BudgetSimulatorV45
    df, d2, _ = BudgetSimulatorV45(periods=10, mesures=mesures, annee_debut=annee_debut).simulate()
    return df, d2


def annee_debut_du_balayage(levier):
    """Mode du balayage d'un levier : historique (None), sauf pour un levier
    refusé en mode historique (release E : recette exceptionnelle, une seule
    année, calendrier obligatoire), balayé en mode cadre à la première année
    budgétaire du mandat."""
    from budget_simulator.constants import ANNEE_PREMIER_BUDGET_MANDAT
    from budget_simulator.engine.cadre import LEVIERS_REFUSES_EN_MODE_HISTORIQUE
    return ANNEE_PREMIER_BUDGET_MANDAT if levier in LEVIERS_REFUSES_EN_MODE_HISTORIQUE else None


def parametre_masque(mesures, levier, param):
    """Vrai si ``param`` est ignoré par le levier dans ``mesures`` parce qu'une
    clé dominante y est fournie (``MODES_EXCLUSIFS``, module généré)."""
    from budget_simulator.engine._noms_parametres import MODES_EXCLUSIFS
    bloc = mesures.get(levier) or {}
    return any(bloc.get(dominante) is not None and param in masques
               for dominante, masques in MODES_EXCLUSIFS.get(levier, {}).items())


def domaine_du_balayage(mesures, levier, param, lo, hi, annee_debut=None):
    """Bornes du balayage de ``levier.param`` dans ``mesures`` : son domaine
    [lo ; hi], sauf pour un paramètre LIÉ (règles croisées de la porte,
    ``_seniors.regles_du_rythme_age``) : la durée de la montée de l'âge et la part
    tout de suite ne se lisent qu'avec un âge posé (sinon ``None`` : non balayé,
    la clé n'est lue par personne) ; la part tout de suite, en plus, seulement
    entre l'âge posé et la loi de l'année de début
    (``_seniors.intervalle_part_tout_de_suite``, la règle même de la porte ;
    ``None`` si cet intervalle est vide ou réduit à un point). Pour un début
    après ``_seniors.annee_debut_max_du_rythme_de_l_age()`` (2028), la porte
    ignore tout rythme écrit : aucune des deux clés n'est balayée."""
    if levier != 'retraites' or param not in ('age_immediat', 'age_annees_montee'):
        return lo, hi
    age = (mesures.get('retraites') or {}).get('age_depart')
    if age is None:
        return None
    from budget_simulator.constants import POLICY_START_YEAR
    from budget_simulator._seniors import annee_debut_max_du_rythme_de_l_age, intervalle_part_tout_de_suite
    origine = annee_debut or POLICY_START_YEAR
    limite = annee_debut_max_du_rythme_de_l_age()
    if limite is not None and origine > limite:
        return None
    if param == 'age_annees_montee':
        return lo, hi
    intervalle = intervalle_part_tout_de_suite(age, origine)
    if intervalle is None:
        return None
    bas, haut = max(lo, intervalle[0]), min(hi, intervalle[1])
    return (bas, haut) if bas < haut else None


def cles_liees_a(levier, param):
    """Clés qui QUALIFIENT ``levier.param`` (règles croisées de la porte) : la part
    tout de suite et la durée de la montée de l'âge qualifient l'âge posé
    (``_seniors.CLES_DU_RYTHME_DE_L_AGE``). Vide pour tout autre paramètre."""
    from budget_simulator._seniors import CLES_DU_RYTHME_DE_L_AGE
    return CLES_DU_RYTHME_DE_L_AGE if (levier, param) == ('retraites', 'age_depart') else ()


def _avec(mesures, levier, param, x):
    """``mesures`` où ``levier.param`` vaut ``x``. Balayer la clé dominante d'un
    mode exclusif (``rendement_*``) retire les paramètres qu'elle masque, comme
    le fait l'appelant (un seul des deux modes est envoyé) : depuis la release
    de paramètres P, la référence inscrit les taux de ces leviers, et les garder
    à côté du rendement ferait refuser la requête en strict.

    Même règle pour une clé QUALIFIÉE (26/11/2026, reprise après la
    contre-vérification, constat A1) : balayer l'âge posé retire la part tout de
    suite et la durée de la montée de l'âge (``cles_liees_a``), comme le site les
    retire dès que le visiteur bouge l'âge. Gardée, la part tout de suite ferait
    refuser en strict tout âge balayé au-dessus d'elle (elle est au moins l'âge
    posé) ; bornée au domaine admis, le balayage de l'âge perdrait, dans ce
    scénario, le haut de son domaine. Ainsi l'âge reste balayé sur tout son
    domaine ; la continuité de la réponse avec un rythme écrit est balayée par
    les clés du rythme elles-mêmes (``domaine_du_balayage``)."""
    from budget_simulator.engine._noms_parametres import MODES_EXCLUSIFS
    bloc = dict(mesures.get(levier) or {})
    for masque in (*MODES_EXCLUSIFS.get(levier, {}).get(param, ()), *cles_liees_a(levier, param)):
        bloc.pop(masque, None)
    bloc[param] = x
    return {**mesures, levier: bloc}


def _dette(mesures, colonne='Dette/PIB %', annee_debut=None):
    return float(_simuler(mesures, annee_debut)[0][colonne].iloc[-1])


def pleine_precision():
    """Sorties pleine précision : l'arrondi d'affichage de l'orchestrateur créerait
    de faux sauts de 0,01 pt. Effet global : à n'appeler que dans un processus de
    balayage (le test, lui, passe par monkeypatch)."""
    import budget_simulator.engine.orchestrator as orch
    orch.round = lambda x, nd=None: float(x)


def _balayer(args):
    logging.disable(logging.WARNING)
    pleine_precision()
    return balayer(*args)


def parametre_entier(levier, param):
    """Vrai pour un paramètre qui ne prend que des valeurs ENTIÈRES (nombre
    d'années de montée écrit par un programme, ``_seniors.CLES_ANNEES_DE_MONTEE`` :
    la porte refuse en strict, arrondit sinon, toute autre valeur)."""
    from budget_simulator._seniors import CLES_ANNEES_DE_MONTEE
    return levier == 'retraites' and param in CLES_ANNEES_DE_MONTEE


def balayer(mesures, sid, levier, param, lo, hi, n, colonne='Dette/PIB %'):
    """Balaye un paramètre sur [lo ; hi] en n points ; renvoie les sauts survivant à
    la bissection (tous, sans seuil). Suppose les sorties en pleine précision.
    Mode de simulation : ``annee_debut_du_balayage(levier)``. Un paramètre entier
    (``parametre_entier``) est balayé sur chaque entier de son domaine, sans
    bissection (aucune valeur admise entre deux entiers) : un pas qui détonne par
    rapport à ses voisins est rapporté tel quel."""
    annee_debut = annee_debut_du_balayage(levier)
    entier = parametre_entier(levier, param)
    # Grille bornée au domaine : ``lo + (hi − lo) × i / (n − 1)`` peut dépasser
    # une borne d'un ulp (domaine [−21,2 ; 20] de ``droits_succession``, release
    # E : dernier point 20,000000000000004), valeur que la porte stricte refuse
    # à juste titre (ValeurInvalide). Le bornage ne change aucun point déjà
    # dans le domaine.
    if entier:
        xs = [float(v) for v in range(math.ceil(lo), math.floor(hi) + 1)]
    else:
        xs = [min(hi, max(lo, lo + (hi - lo) * i / (n - 1))) for i in range(n)]
    ds = [_dette(_avec(mesures, levier, param, x), colonne, annee_debut) for x in xs]
    deltas = [b - a for a, b in zip(ds, ds[1:])]
    mediane = sorted(abs(d) for d in deltas)[len(deltas) // 2]
    sauts = []
    for i, d in enumerate(deltas):
        voisins = [abs(deltas[j]) for j in (i - 1, i + 1) if 0 <= j < len(deltas)]
        if not (abs(d) > 4 * mediane + 0.005 and abs(d) > 2.5 * max(voisins + [0.0])):
            continue
        a, b, da, db = xs[i], xs[i + 1], ds[i], ds[i + 1]
        while not entier and b - a > 1e-9 * max(1.0, hi - lo):
            c = (a + b) / 2
            dc = _dette(_avec(mesures, levier, param, c), colonne, annee_debut)
            if abs(dc - da) >= abs(db - dc):
                b, db = c, dc
            else:
                a, da = c, dc
        dfa, d2a = _simuler(_avec(mesures, levier, param, a), annee_debut)
        dfb, d2b = _simuler(_avec(mesures, levier, param, b), annee_debut)
        divergence = None
        for k in range(1, len(dfa)):
            etat_a = (d2a['Output_Gap %'].iloc[k], dfa['Croissance %'].iloc[k], dfa['Inflation %'].iloc[k], dfa['Chômage %'].iloc[k])
            etat_b = (d2b['Output_Gap %'].iloc[k], dfb['Croissance %'].iloc[k], dfb['Inflation %'].iloc[k], dfb['Chômage %'].iloc[k])
            if any(abs(u - v) > 1e-7 for u, v in zip(etat_a, etat_b)):
                divergence = (int(dfa['Année'].iloc[k]), [round(float(u), 4) for u in etat_a],
                              [round(float(v), 4) for v in etat_b])
                break
        sauts.append({'scenario': sid, 'parametre': f'{levier}.{param}', 'x': (a + b) / 2,
                      'plage': (lo, hi), 'saut_dette_2035': db - da, 'divergence': divergence})
    return sauts


def main():
    ap = argparse.ArgumentParser(description=__doc__.split('\n\n')[0])
    ap.add_argument('--points', type=int, default=41)
    ap.add_argument('--scenarios', default='')
    ap.add_argument('--json', default='')
    ap.add_argument('--seuil', type=float, default=1e-3)
    ap.add_argument('--colonne', default='Dette/PIB %')
    opts = ap.parse_args()
    from budget_simulator.constants import LEVIERS_NON_LIVRES
    from budget_simulator.engine._param_domain import PARAM_DOMAINS
    scen = _scenarios()
    if opts.scenarios:
        scen = {k: scen[k] for k in opts.scenarios.split(',')}
    candidats = [(m, sid, levier, param, float(lo), float(hi), opts.points, opts.colonne)
                 for sid, m in scen.items() for levier, dom in PARAM_DOMAINS.items()
                 if levier not in LEVIERS_NON_LIVRES
                 for param, (lo, hi) in dom.items() if param not in DRAPEAUX]
    # Paramètres liés : bornés au domaine que la porte admet dans le scénario, ou écartés.
    lies = len(candidats)
    candidats = [(m, sid, levier, param, *bornes, n, col)
                 for m, sid, levier, param, lo, hi, n, col in candidats
                 for bornes in [domaine_du_balayage(m, levier, param, lo, hi, annee_debut_du_balayage(levier))]
                 if bornes is not None]
    if len(candidats) < lies:
        print(f'{lies - len(candidats)} balayage(s) écarté(s) : paramètre lié non lu dans le scénario '
              f'(rythme de l\'âge sans âge posé, ou part tout de suite sans intervalle admis)')
    if LEVIERS_NON_LIVRES:
        print(f'{len(LEVIERS_NON_LIVRES)} levier(s) non livré(s) écarté(s) (squelettes de la '
              f'release E, refusent toute valeur non neutre) : {", ".join(sorted(LEVIERS_NON_LIVRES))}')
    travaux = [t for t in candidats if not parametre_masque(t[0], t[2], t[3])]
    if len(travaux) < len(candidats):
        print(f'{len(candidats) - len(travaux)} balayage(s) écarté(s) : paramètre masqué '
              f'par un mode exclusif dans le scénario (non lu par le handler)')
    with Pool() as pool:
        sauts = [s for lot in pool.map(_balayer, travaux, chunksize=4) for s in lot]
    sauts = [s for s in sauts if abs(s['saut_dette_2035']) > opts.seuil]
    for s in sorted(sauts, key=lambda s: -abs(s['saut_dette_2035'])):
        print(f"{s['scenario']:<22} {s['parametre']:<42} @ {s['x']:<12.6g} "
              f"{s['saut_dette_2035']:+.4f} pt   1re divergence (année, gap, g, π, u) : {s['divergence']}")
    print(f'{opts.colonne} 2035 — {len(travaux)} balayages × {opts.points} points : '
          f'{len(sauts)} saut(s) > {opts.seuil} pt')
    if opts.json:
        Path(opts.json).write_text(json.dumps(sauts, indent=1, ensure_ascii=False), encoding='utf-8')
    return 1 if sauts else 0


if __name__ == '__main__':
    sys.exit(main())
