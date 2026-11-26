"""Paramètres LIÉS : ceux que la porte ne lit qu'avec un autre paramètre du même levier (règles croisées).

Module importé par les balayages du registre (« chaque paramètre seul, à chaque borne de son domaine ») :
``tests/test_symetrie_depense_courante.py``, ``tests/test_remunerations_publiques_transferts.py``,
``tests/test_paie_publique_regle_unique.py`` (amplitudes) et ``tests/test_prestations_hors_transferts.py``. Aucun test
ici.

Rythme de l'âge écrit par un programme (26/11/2026, ``_seniors.regles_du_rythme_age``) : la part de l'âge appliquée
tout de suite (``retraites.age_immediat``) et la durée de la montée de l'âge (``retraites.age_annees_montee``)
qualifient un âge posé ; sans lui, la porte les refuse en mode strict. La part tout de suite est au moins l'âge posé et
au plus la loi de l'année de début : la borne haute de son domaine (63,75 ans) n'est la loi que d'un début en 2031 ou
2032. Tout autre paramètre se pose seul, à l'année de début du balayage, comme avant.
"""
from budget_simulator.engine.cadre import ANNEE_DEBUT_MAX


def bloc_pour_balayage(levier, param, valeur, annee_debut):
    """(bloc du levier, année de début) qui pose ``levier.param`` à ``valeur`` dans un balayage du registre."""
    if (levier, param) == ('retraites', 'age_immediat'):
        # L'âge posé est la part elle-même (tout l'écart tout de suite), au début où toute valeur du domaine est admise.
        return {'age_depart': valeur, param: valeur}, ANNEE_DEBUT_MAX
    if (levier, param) == ('retraites', 'age_annees_montee'):
        return {'age_depart': 64.0, param: valeur}, annee_debut
    return {param: valeur}, annee_debut
