"""Suppléments votés de la dépense de base : montants fixés par une loi, DANS la chaîne des lignes.

Données : ``budget_simulator/data/trajectoires_votees.json`` (remplaçable sans
code). Chaque trajectoire est rattachée à une ligne de ``depense/lignes.py`` et
y ajoute une COMPOSANTE VOTÉE ``S`` (volume, Md€ de 2025), recalculée chaque
année depuis ses euros votés et l'indice de prix des dépenses de l'année
``I_t`` (Π (1 + π_idx), 2025 = 1 ; calculé en tête de ``calculate_expenditures``,
avant les composantes). Le volume de la ligne vaut base × f + S (``f`` : facteur
organique, piloté par le rythme de la ligne) et sa masse (base × f + S) × I_t
(``engine/expenditures.py``). Le facteur organique n'est jamais touché par la
composante.

Format du fichier (objet JSON ; toute clé inconnue est refusée) :

``description``, ``remplacement`` : textes non vides ;
``trajectoires`` : liste d'entrées, chacune :
  ``id``      identifiant unique ;
  ``ligne``   ligne d'accueil (clé de ``BASES_LIGNES_2025``) ;
  ``mode``    - ``"hausses_sur_2025"`` : la loi fixe un montant total M_t en
                euros courants ; la composante ne compte que la HAUSSE votée
                au-delà du montant de 2025 : S_t = M_t / I_t − M_2025 (le
                montant de 2025 est obligatoire), d'où une masse de ligne
                base × f × I_t + M_t − M_2025 × I_t. La base de la ligne n'est
                pas comparée à M_2025 : elle peut en porter une partie seulement
                (avant le découpage des lignes, ligne defense_equipement à 25 Md€
                pour une loi militaire de 50,5 Md€ en 2025) ; elle garde son
                propre rythme (``depense/rythmes.py``) : un rythme non nul
                s'ajoute à la hausse votée (accepté ; une ligne qui doit suivre
                la seule loi déclare un rythme 0) ;
              - ``"niveau_sous_masse"`` : la loi fixe le niveau M_t, en euros
                courants, d'une sous-masse nommée de la ligne
                (``SOUS_MASSES_2025`` de ``depense/lignes.py``, base B en Md€
                de 2025) ; S_t = M_t / I_t − B × f_ligne,t (la ligne porte déjà
                B × f × I_t) ; S nulle avant la première année votée ; une
                seule trajectoire de niveau par sous-masse ;
  ``sous_masse``  nom de la sous-masse (mode ``niveau_sous_masse`` seulement) ;
  ``montants_md_eur_courants``  ``{"année": montant}``, années consécutives ;
  ``apres``   règle après la dernière année votée D :
              - ``"volume_stable"`` : S_t = S_D ;
              - ``"prix"`` : le montant suit l'indice de prix des dépenses,
                M_t = M_D × I_t / I_D, puis la formule du mode ;
  ``source``  texte de loi ou document (article, page, ligne).

Exemples (formules du plan de la vague du 23/11/2026, § 2.2) :
- loi de programmation militaire : ligne ``defense_equipement``, mode
  ``hausses_sur_2025``, montants 2025 à 2030, après ``volume_stable`` ;
- contribution à l'Union européenne : ligne ``autres``, mode
  ``niveau_sous_masse`` (``contribution_ue``), montants 2026 et 2027, après
  ``prix`` ;
- loi de programmation de la recherche (arbitrage du mainteneur du
  23/11/2026) : ligne ``investissements``, mode ``hausses_sur_2025``
  (programmes 172 et 193 et incidence sur le programme 150, additionnés),
  montants 2025 à 2030, après ``volume_stable``.
Plusieurs trajectoires d'une même ligne s'ajoutent. Toute clé JSON en double
est refusée au chargement ; un volume de ligne (base × f + S) devenu négatif
lève au calcul (``engine/expenditures.py``).
"""
import functools
import json
import math
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Dict, Optional, Tuple

from .lignes import ANNEE_DES_BASES, BASES_LIGNES_2025, SOUS_MASSES_2025

TRAJECTOIRES_VOTEES_PATH = Path(__file__).resolve().parent.parent / 'data' / 'trajectoires_votees.json'

MODES = ('hausses_sur_2025', 'niveau_sous_masse')
APRES = ('volume_stable', 'prix')
_CLES_FICHIER = frozenset({'description', 'remplacement', 'trajectoires'})
_CLES_ENTREE = frozenset({'id', 'ligne', 'mode', 'montants_md_eur_courants', 'apres', 'source'})
_ANNEE = re.compile(r'^\d{4}$')


@dataclass(frozen=True)
class TrajectoireVotee:
    """Une trajectoire votée validée (immuable, partageable entre simulations)."""
    id: str
    ligne: str
    mode: str
    montants: Tuple[Tuple[int, float], ...]
    apres: str
    source: str
    sous_masse: Optional[str] = None

    @property
    def premiere_annee(self) -> int:
        return self.montants[0][0]

    @property
    def derniere_annee(self) -> int:
        return self.montants[-1][0]

    def montant(self, annee: int) -> float:
        return dict(self.montants)[annee]


def _texte(valeur) -> bool:
    return isinstance(valeur, str) and bool(valeur.strip())


def _entree(brut, rang: int, defaut) -> TrajectoireVotee:
    if not isinstance(brut, dict):
        raise defaut(f"trajectoire n° {rang} : objet attendu")
    nom = brut.get('id')
    if not _texte(nom):
        raise defaut(f"trajectoire n° {rang} : identifiant manquant ou vide")
    attendues = _CLES_ENTREE | ({'sous_masse'} if brut.get('mode') == 'niveau_sous_masse' else set())
    if set(brut) != attendues:
        raise defaut(f"{nom} : clés {sorted(set(brut) - attendues)} en trop, "
                     f"{sorted(attendues - set(brut))} manquantes")
    ligne, mode, apres = brut['ligne'], brut['mode'], brut['apres']
    if ligne not in BASES_LIGNES_2025:
        raise defaut(f"{nom} : ligne inconnue {ligne!r}")
    if mode not in MODES:
        raise defaut(f"{nom} : mode {mode!r} inconnu ({', '.join(MODES)})")
    if apres not in APRES:
        raise defaut(f"{nom} : règle après la dernière année {apres!r} inconnue ({', '.join(APRES)})")
    if not _texte(brut['source']):
        raise defaut(f"{nom} : source manquante")
    bruts = brut['montants_md_eur_courants']
    if not isinstance(bruts, dict) or not bruts:
        raise defaut(f"{nom} : montants manquants")
    montants = []
    for annee, valeur in bruts.items():
        if not (isinstance(annee, str) and _ANNEE.match(annee)):
            raise defaut(f"{nom} : année {annee!r} mal écrite (quatre chiffres)")
        if isinstance(valeur, bool) or not isinstance(valeur, (int, float)) or not math.isfinite(valeur):
            raise defaut(f"{nom} : montant {valeur!r} de {annee} non fini")
        montants.append((int(annee), float(valeur)))
    montants.sort()
    annees = [a for a, _v in montants]
    if annees != list(range(annees[0], annees[0] + len(annees))):
        raise defaut(f"{nom} : années non consécutives {annees}")
    sous_masse = None
    if mode == 'hausses_sur_2025':
        if annees[0] != ANNEE_DES_BASES or len(annees) < 2:
            raise defaut(f"{nom} : le mode hausses_sur_2025 demande le montant de {ANNEE_DES_BASES} "
                         f"et au moins une année suivante")
    else:
        sous_masse = brut['sous_masse']
        if sous_masse not in SOUS_MASSES_2025:
            raise defaut(f"{nom} : sous-masse inconnue {sous_masse!r}")
        if SOUS_MASSES_2025[sous_masse][0] != ligne:
            raise defaut(f"{nom} : la sous-masse {sous_masse!r} est dans la ligne "
                         f"{SOUS_MASSES_2025[sous_masse][0]!r}, pas {ligne!r}")
        if annees[0] <= ANNEE_DES_BASES:
            raise defaut(f"{nom} : le niveau d'une sous-masse se vote après {ANNEE_DES_BASES} "
                         f"(sa base de {ANNEE_DES_BASES} est dans la ligne)")
    return TrajectoireVotee(id=nom, ligne=ligne, mode=mode, montants=tuple(montants), apres=apres,
                            source=brut['source'], sous_masse=sous_masse)


class _CleEnDouble(ValueError):
    """Clé répétée dans un objet JSON (``json`` garde la dernière en silence)."""


def _objet_sans_cle_en_double(paires):
    objet = {}
    for cle, valeur in paires:
        if cle in objet:
            raise _CleEnDouble(cle)
        objet[cle] = valeur
    return objet


def lire_trajectoires(chemin) -> Tuple[TrajectoireVotee, ...]:
    """Trajectoires validées d'un fichier (sans cache). ``RuntimeError`` au
    premier défaut : fichier absent ou illisible, clé JSON en double (à tout
    niveau), clé inconnue ou manquante, ligne, mode, sous-masse ou règle
    inconnus, années non consécutives, montant non fini, identifiant en double,
    deux trajectoires de niveau pour une même sous-masse."""
    chemin = Path(chemin)

    def defaut(message):
        return RuntimeError(f"{chemin.name} : {message}")

    try:
        contenu = json.loads(chemin.read_text(encoding='utf-8'), object_pairs_hook=_objet_sans_cle_en_double)
    except _CleEnDouble as e:
        raise defaut(f"clé JSON en double {e.args[0]!r} (la dernière l'emporterait en silence)") from e
    except FileNotFoundError as e:
        raise defaut("fichier introuvable") from e
    except OSError as e:
        raise defaut(f"lecture impossible ({e})") from e
    except (json.JSONDecodeError, UnicodeDecodeError) as e:
        raise defaut(f"JSON illisible : {e}") from e
    if not isinstance(contenu, dict) or set(contenu) != _CLES_FICHIER:
        raise defaut(f"objet attendu avec exactement les clés {sorted(_CLES_FICHIER)}")
    if not (_texte(contenu['description']) and _texte(contenu['remplacement'])):
        raise defaut("description ou remplacement vide")
    if not isinstance(contenu['trajectoires'], list):
        raise defaut("trajectoires : liste attendue")
    entrees = tuple(_entree(e, rang, defaut) for rang, e in enumerate(contenu['trajectoires'], start=1))
    noms = [e.id for e in entrees]
    if len(set(noms)) != len(noms):
        raise defaut(f"identifiants en double : {sorted(n for n in set(noms) if noms.count(n) > 1)}")
    niveaux = [e.sous_masse for e in entrees if e.mode == 'niveau_sous_masse']
    doubles = sorted(s for s in set(niveaux) if niveaux.count(s) > 1)
    if doubles:
        raise defaut(f"deux trajectoires de niveau pour une même sous-masse {doubles} : son niveau "
                     f"serait fixé deux fois (une seule trajectoire, années consécutives)")
    return entrees


@functools.lru_cache(maxsize=1)
def trajectoires_en_vigueur() -> Tuple[TrajectoireVotee, ...]:
    """Trajectoires du fichier livré, lues une fois par processus (immuables)."""
    return lire_trajectoires(TRAJECTOIRES_VOTEES_PATH)


def composante_de_l_annee(trajectoire: TrajectoireVotee, annee: int, indice: float,
                          facteur_ligne: float, etat: Dict) -> float:
    """Composante votée S (volume, Md€ de 2025) de l'année civile ``annee``.

    ``indice`` : indice de prix des dépenses de l'année (calculé avant les
    composantes) ; ``facteur_ligne`` : facteur organique de la ligne, à jour de
    l'année ; ``etat`` : mémoire propre à la trajectoire, écrite à la dernière
    année votée (composante, montant et indice), lue après. ``RuntimeError`` si
    une année postérieure arrive sans que la dernière année votée ait été
    calculée (jamais de composante nulle en silence)."""
    derniere = trajectoire.derniere_annee
    if annee > derniere:
        if 'composante' not in etat:
            raise RuntimeError(f"trajectoire {trajectoire.id} : {annee} sans passage par {derniere}")
        if trajectoire.apres == 'volume_stable':
            return etat['composante']
        montant = etat['montant'] * indice / etat['indice']
    elif annee < trajectoire.premiere_annee:
        return 0.0
    else:
        montant = trajectoire.montant(annee)
    if trajectoire.mode == 'hausses_sur_2025':
        composante = montant / indice - trajectoire.montant(ANNEE_DES_BASES)
    else:
        composante = montant / indice - SOUS_MASSES_2025[trajectoire.sous_masse][1] * facteur_ligne
    if annee == derniere:
        etat.update(composante=composante, montant=montant, indice=indice)
    return composante
