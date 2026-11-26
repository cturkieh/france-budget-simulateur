"""Version du moteur publiée par GET /health (champ ``moteur_version``).

Deux versions successives du moteur peuvent servir le même contrat /simulate (une release de
paramètres ne change pas la signature des réponses) : un déploiement qui doit attendre une version
précise ne peut pas la reconnaître à la forme des réponses. ``/health`` publie donc la version, lue
dans une source unique : ``budget_simulator.__version__``. Aucun autre fichier du moteur ne recopie
ce numéro ; le CHANGELOG, qui décrit chaque version, doit commencer par la même.
"""
import importlib.util
import os
import re
from pathlib import Path

import pytest

RACINE = Path(__file__).resolve().parent.parent
API_FILE = RACINE / "api.py"
CHANGELOG = RACINE / "CHANGELOG.md"
FORME = re.compile(r"\d+\.\d+\.\d+")


@pytest.fixture(scope="module")
def client():
    from fastapi.testclient import TestClient
    spec = importlib.util.spec_from_file_location("api_version_publiee", API_FILE)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return TestClient(module.app)


def test_version_source_unique_au_bon_format():
    import budget_simulator
    version = getattr(budget_simulator, "__version__", None)
    assert isinstance(version, str) and FORME.fullmatch(version), version


def test_health_publie_la_version_du_moteur(client):
    import budget_simulator
    r = client.get("/health")
    assert r.status_code == 200
    assert r.json().get("moteur_version") == f"v{budget_simulator.__version__}"


def test_changelog_commence_par_la_version_publiee():
    """La première entrée du CHANGELOG est la version que le code publie (pas de numéro oublié)."""
    import budget_simulator
    premiere = re.search(r"^## \[v(\d+\.\d+\.\d+)\]", CHANGELOG.read_text(encoding="utf-8"), re.M)
    assert premiere, "aucune entrée « ## [vX.Y.Z] » dans le CHANGELOG"
    assert premiere.group(1) == budget_simulator.__version__


@pytest.mark.integration
@pytest.mark.skipif((os.environ.get('BUDGETLAB_RELEASE_E_PRET') or '').strip() != '1',
                    reason="garde avant étiquette : ne s'exécute qu'avec BUDGETLAB_RELEASE_E_PRET=1, "
                           "posée avant tout tag")
def test_avant_l_etiquette_la_premiere_entree_du_changelog_est_la_version():
    """Avant tout tag (même garde que test_release_e_socle::test_aucun_levier_non_livre_avant_le_tag) : la PREMIÈRE
    entrée « ## [...] » du CHANGELOG est « ## [v{__version__}] ».

    Le test précédent cherche la première entrée NUMÉROTÉE : il saute une section « ## [Non publiée] » et compare
    alors l'ancien numéro à lui-même, si bien que publier sans relever le numéro, ni nommer la section, le laisse
    vert (contre-vérification D du 26/11/2026, m10). Ignoré pendant l'assemblage, où la section « Non publiée »
    est légitime ; posé à 1 pour la suite complète avant l'étiquette, il rougit tant que la section n'est pas
    numérotée au numéro de ``__version__``."""
    import budget_simulator
    premiere = re.search(r"^## \[([^\]]+)\]", CHANGELOG.read_text(encoding="utf-8"), re.M)
    assert premiere, "aucune entrée « ## [...] » dans le CHANGELOG"
    assert premiere.group(1) == f"v{budget_simulator.__version__}", (
        f"première entrée du CHANGELOG « {premiere.group(1)} », version publiée v{budget_simulator.__version__} : "
        "numéroter la section et relever __version__ avant l'étiquette")


def test_numero_jamais_recopie_dans_le_code():
    """Le numéro n'apparaît qu'une fois dans le code Python du moteur (sa source unique)."""
    import budget_simulator
    v = re.escape(budget_simulator.__version__)
    occurrences = [
        str(p.relative_to(RACINE))
        for p in [API_FILE, *sorted((RACINE / "budget_simulator").rglob("*.py"))]
        if re.search(rf"[\"']v?{v}[\"']", p.read_text(encoding="utf-8"))
    ]
    assert occurrences == ["budget_simulator/__init__.py"], occurrences
