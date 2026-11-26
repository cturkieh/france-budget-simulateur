"""La documentation du contrat d'entrée et de sortie suit le code (contre-vérification D du 26/11/2026, m2 et m3).

Constats : la METHODOLOGIE écrivait « Trois leviers ont des modes exclusifs » quand le module généré en compte huit,
et sa liste des clés admises de la requête oubliait `profils` ; la description de `/simulate` (texte de l'API) ne
citait ni la clé d'âge `age_suit_la_loi`, ni `par_levier`, ni `Part_TVA_Prix_PIB`, et ne disait pas qu'une requête
vide fige l'âge à 62 ans et 9 mois ; celle de `/scenarios` ne disait pas que son `status_quo` n'est pas le budget voté.
Chaque nom est dérivé du code (module généré, modèle de la requête, constantes de publication), jamais recopié ici.
"""
import importlib.util
import re
from pathlib import Path

import pytest

from budget_simulator.constants import PARAM_PRESENCES
from budget_simulator.engine import par_levier
from budget_simulator.engine._noms_parametres import MODES_EXCLUSIFS
from budget_simulator.engine.orchestrator import CLE_RETOUR_DIRECT

RACINE = Path(__file__).resolve().parent.parent
METHODOLOGIE = (RACINE / 'docs' / 'METHODOLOGIE.md').read_text(encoding='utf-8')
NOMBRES = {2: 'Deux', 3: 'Trois', 4: 'Quatre', 5: 'Cinq', 6: 'Six', 7: 'Sept', 8: 'Huit', 9: 'Neuf', 10: 'Dix',
           11: 'Onze', 12: 'Douze'}


@pytest.fixture(scope='module')
def api():
    spec = importlib.util.spec_from_file_location('api_doc_contrat', RACINE / 'api.py')
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _paragraphe(texte, debut):
    i = texte.index(debut)
    fin = texte.find('\n\n', i)
    return texte[i:fin if fin >= 0 else None]


def test_la_methodologie_compte_et_nomme_les_modes_exclusifs():
    m = re.search(r"(\w+) leviers ont des modes exclusifs", METHODOLOGIE)
    assert m, "phrase des modes exclusifs introuvable"
    assert m.group(1) == NOMBRES[len(MODES_EXCLUSIFS)], (m.group(1), len(MODES_EXCLUSIFS))
    paragraphe = _paragraphe(METHODOLOGIE, m.group(0))
    for levier, modes in MODES_EXCLUSIFS.items():
        assert f"{levier}" in paragraphe, levier
        for cle in modes:
            assert cle in paragraphe, (levier, cle)


def test_la_methodologie_liste_toutes_les_cles_de_la_requete(api):
    paragraphe = _paragraphe(METHODOLOGIE, "**Requête (v0.7.2).**")
    champs = set(api.SimulationRequest.model_fields)
    assert champs >= {'mesures', 'periods', 'annee_debut', 'rampe', 'profils'}, champs
    for champ in champs:
        assert f"`{champ}`" in paragraphe, champ


def test_la_description_de_simulate_cite_les_cles_d_entree_et_de_sortie(api):
    texte = api.simulate.__doc__
    for levier, cles in PARAM_PRESENCES.items():
        for cle in cles:
            assert f"{levier}.{cle}" in texte, (levier, cle)
    for cle in (par_levier.CLE, CLE_RETOUR_DIRECT, 'Part_TVA_Prix_PIB'):
        assert f"`{cle}`" in texte, cle
    for levier in MODES_EXCLUSIFS:
        assert levier in texte, levier
    assert '62 ans et 9 mois' in texte
    assert "`{}` fige donc l'âge à 62 ans et 9 mois" in texte


def test_la_description_de_scenarios_dit_que_le_statu_quo_n_est_pas_le_budget_vote(api):
    texte = api.get_scenarios.__doc__
    assert 'pas le budget voté' in texte and '62 ans et 9 mois' in texte and 'age_suit_la_loi' in texte, texte
