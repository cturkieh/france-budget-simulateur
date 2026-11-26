# api.py — point d'entrée FastAPI du moteur france-budget-simulateur
# (AGPL-3.0). Expose /simulate, /scenarios, /health et /. CORS configurable
# via la variable d'environnement CORS_ORIGINS (CSV) — par défaut, développement
# local uniquement.
#
# Le contrat de simulation (/simulate, /scenarios) vit dans `router` : c'est la
# SOURCE unique, limitation de débit de /simulate comprise (v0.6.7). Un
# déploiement qui ajoute sa propre infrastructure (monitoring, CORS de
# production) inclut ce routeur dans son app au lieu de recopier les endpoints —
# une copie diverge (constaté en v0.6.6 : un levier inconnu rendait 200 sur une
# copie, 422 ici).
#
# Limitation de débit de POST /simulate : seaux à jetons EN MÉMOIRE, PAR
# PROCESSUS (plusieurs workers = autant de seaux). Au-delà : 429 + `Retry-After`.
#   - par adresse cliente : BUDGETLAB_RATE_LIMIT_PER_MIN (défaut 120 ; 0 =
#     désactivé, comme dans les tests) ; mémoire bornée (_RATE_LIMIT_CLES_MAX) ;
#   - toutes adresses confondues : BUDGETLAB_RATE_LIMIT_GLOBAL_PER_MIN (défaut
#     3 000 ; 0 = désactivé), un DÉLESTAGE DE DERNIER RESSORT dimensionné sur la
#     capacité de l'instance. Le plafond global protège l'instance, pas les
#     utilisateurs : quiconque l'épuise coupe le service à tous, et la protection
#     par utilisateur exige une limite par adresse dont la clé est vérifiée
#     (BUDGETLAB_TRUST_PROXY, ci-dessous). Jamais de bannissement : un refus ne
#     consomme aucun jeton, le seau se recharge en une fenêtre (60 s) qu'on le
#     martèle ou non, et un refus global rend son jeton à la limite par adresse.
# Adresse cliente : le pair TCP, sauf si BUDGETLAB_TRUST_PROXY = N ≥ 1 déclare N
# proxys de confiance devant l'app ; la clé est alors le N-ième élément de
# `X-Forwarded-For` EN PARTANT DE LA FIN (1 = le dernier, celui qu'ajoute le
# proxy le plus proche). Chaque proxy AJOUTE l'adresse de son pair à la fin de
# la liste : les éléments de tête sont écrits par le client, qui peut les forger
# à volonté (une clé lue en tête rendrait la limite inopérante). Derrière Render,
# seuls les éléments de fin ajoutés par son infrastructure sont fiables : le bon
# N se vérifie au déploiement (une adresse forgée ne doit jamais apparaître dans
# le WARNING de refus). Sans proxy de confiance, ne posez pas la variable. Une
# adresse IPv6 compte pour son /64. Le « pair TCP » est `request.client`, qu'uvicorn
# réécrit LUI-MÊME depuis X-Forwarded-For quand le pair figure dans ses adresses de
# confiance (FORWARDED_ALLOW_IPS, 127.0.0.1 par défaut : c'est le cas en local,
# pas derrière Render) ; un client local peut donc y choisir sa clé, ce qui est sans
# enjeu hors production.
import ipaddress
import json
import logging
import math
import os
import threading
import time
from collections import OrderedDict
from typing import Any, Literal

from dotenv import load_dotenv
from fastapi import APIRouter, Depends, FastAPI, HTTPException, Request
from fastapi.encoders import jsonable_encoder
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.routing import APIRoute
from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, field_validator

from budget_simulator import BudgetSimulatorV45, EntreeInvalide, load_default_values
from budget_simulator import __version__ as VERSION_MOTEUR
from budget_simulator.engine.cadre import PROFILS_ELIGIBLES, RAMPE_ANNEES_MAX, RAMPE_LEVIERS_ELIGIBLES

load_dotenv()

DEBUG_MODE = os.getenv("DEBUG_MODE", "false").lower() == "true"

logging.basicConfig(
    level=logging.DEBUG if DEBUG_MODE else logging.INFO,
    format='%(asctime)s %(levelname)s [%(name)s] %(message)s',
    force=True,
)
logger = logging.getLogger(__name__)

# Horizon maximal servi : celui sur lequel le moteur est calibré (2025-2035).
# Au-delà, la trajectoire sort du domaine de validité (v0.6.7 : sur 50 ans, une
# consolidation maximale rendait une dette négative avec `valid: true`).
PERIODS_MAX = 10

# Limitation de débit de /simulate (cf. en-tête). 120/min par adresse : le
# simulateur du site relance un calcul au plus une fois par seconde de réglage
# (anti-rebond d'1 s), soit ~60/min pour un visiteur actif ; le double laisse
# passer deux visiteurs derrière la même adresse (établissement, rédaction, NAT
# d'opérateur) et borne un client automatisé à 2 calculs par seconde. 3 000/min
# au total : 50 calculs par seconde, l'ordre de la capacité d'un cœur (~7 ms le
# calcul en local, plus sur l'instance de production) — au-delà, refuser vaut
# mieux que laisser saturer le service ; en deçà, le plafond ne doit jamais
# mordre sur un usage réel. Il faut 25 adresses saturées en continu pour
# l'atteindre (3 000 / 120).
RATE_LIMIT_PAR_MIN_DEFAUT = 120
RATE_LIMIT_GLOBAL_PAR_MIN_DEFAUT = 3000
_RATE_LIMIT_CLES_MAX = 10_000
_CLE_GLOBALE = "*"


def _lire_limite_par_min(nom: str, defaut: float) -> float:
    """Variable d'environnement `nom` (requêtes par minute), ou `defaut` si
    absente ou vide. Une valeur invalide fait échouer le démarrage : une limite
    mal écrite ne se replie pas en silence sur une autre."""
    brut = os.getenv(nom, "").strip()
    if not brut:
        return float(defaut)
    valeur = float(brut)
    if not math.isfinite(valeur) or valeur < 0:
        raise ValueError(f"{nom}={brut!r} : nombre fini ≥ 0 attendu (0 = désactivé)")
    return valeur


def _lire_proxys_de_confiance() -> int:
    """BUDGETLAB_TRUST_PROXY : nombre de proxys de confiance devant l'app (0 si
    absente). Un booléen (« true ») ou tout autre texte fait échouer le
    démarrage : le nombre de proxys décide de l'élément lu, il ne se devine pas."""
    brut = os.getenv("BUDGETLAB_TRUST_PROXY", "").strip()
    if not brut:
        return 0
    if not brut.isdigit():
        raise ValueError(f"BUDGETLAB_TRUST_PROXY={brut!r} : nombre de proxys de confiance "
                         "attendu (0, 1, 2…) — 1 = dernier élément de X-Forwarded-For")
    return int(brut)


class _LimiteurDebit:
    """Seau à jetons par clé : `capacite` jetons au plus, rechargés au débit de
    `capacite` par minute ; une requête consomme un jeton. Au-delà de `cles_max`
    clés, la moins récemment vue est oubliée — l'équivalent d'un seau plein, donc
    sans effet pour une clé restée inactive une minute."""

    def __init__(self, par_minute: float, cles_max: int = _RATE_LIMIT_CLES_MAX,
                 horloge=time.monotonic):
        self.capacite = float(par_minute)
        self._debit = self.capacite / 60.0  # jetons par seconde
        self._cles_max = cles_max
        self._horloge = horloge
        self._seaux: OrderedDict[str, tuple[float, float, bool]] = OrderedDict()
        self._verrou = threading.Lock()

    def prendre(self, cle: str) -> tuple[float, bool]:
        """(0.0, False) si la requête passe ; sinon (secondes avant le prochain
        jeton, True au premier refus d'un épisode — pour le tracer une fois)."""
        maintenant = self._horloge()
        with self._verrou:
            jetons, dernier, en_refus = self._seaux.pop(cle, (self.capacite, maintenant, False))
            jetons = min(self.capacite, jetons + (maintenant - dernier) * self._debit)
            if jetons >= 1.0:
                resultat, en_refus = (0.0, False), False
                jetons -= 1.0
            else:
                resultat, en_refus = ((1.0 - jetons) / self._debit, not en_refus), True
            self._seaux[cle] = (jetons, maintenant, en_refus)
            while len(self._seaux) > self._cles_max:
                self._seaux.popitem(last=False)
        return resultat

    def rendre(self, cle: str) -> None:
        """Rend le jeton d'une requête acceptée ici puis refusée plus loin
        (plafond global) : ce refus ne coûte rien à la clé."""
        with self._verrou:
            if cle in self._seaux:
                jetons, dernier, en_refus = self._seaux[cle]
                self._seaux[cle] = (min(self.capacite, jetons + 1.0), dernier, en_refus)


_xff_ignore_signale = False


def _adresse_cliente(request: Request, proxys: int) -> str:
    """Clé du seau. Sans proxy de confiance (`proxys` = 0) : le pair TCP,
    `X-Forwarded-For` n'est jamais lu (le client l'écrit). Avec N proxys : le
    N-ième élément EN PARTANT DE LA FIN, celui qu'a ajouté le plus lointain des
    proxys de confiance — jamais un élément de tête, que le client contrôle ;
    liste trop courte ou élément invalide → le pair TCP. IPv6 regroupée par /64
    (l'unité qu'un abonné reçoit)."""
    global _xff_ignore_signale
    candidats = []
    valeurs = request.headers.getlist("x-forwarded-for")
    if proxys > 0:
        elements = [e.strip() for e in ",".join(valeurs).split(",")]
        if len(elements) >= proxys:
            candidats.append(elements[-proxys])
    elif valeurs and not _xff_ignore_signale:
        _xff_ignore_signale = True
        logger.warning("X-Forwarded-For reçu sans BUDGETLAB_TRUST_PROXY : la limite de débit "
                       "porte sur le pair TCP — derrière un proxy, c'est LE PROXY, donc une "
                       "seule clé pour tous les visiteurs (cf. en-tête d'api.py)")
    if request.client is not None:
        candidats.append(request.client.host)
    for brut in candidats:
        try:
            ip = ipaddress.ip_address(brut)
        except ValueError:
            continue
        if ip.version == 6 and ip.ipv4_mapped is not None:
            ip = ip.ipv4_mapped
        if ip.version == 6:
            return str(ipaddress.ip_network(f"{ip}/64", strict=False))
        return str(ip)
    return request.client.host if request.client is not None else "inconnu"


def _cle_masquee(cle: str) -> str:
    """La clé tronquée pour les journaux (IPv4 /24, IPv6 /48) : pas d'adresse
    complète dans les logs."""
    try:
        reseau = ipaddress.ip_network(cle, strict=False)
    except ValueError:
        return cle
    return str(reseau.supernet(new_prefix=24 if reseau.version == 4 else 48))


_limite_par_min = _lire_limite_par_min("BUDGETLAB_RATE_LIMIT_PER_MIN", RATE_LIMIT_PAR_MIN_DEFAUT)
_limite_globale_par_min = _lire_limite_par_min("BUDGETLAB_RATE_LIMIT_GLOBAL_PER_MIN",
                                               RATE_LIMIT_GLOBAL_PAR_MIN_DEFAUT)
_proxys_de_confiance = _lire_proxys_de_confiance()
_limiteur = _LimiteurDebit(_limite_par_min) if _limite_par_min > 0 else None
_limiteur_global = (_LimiteurDebit(_limite_globale_par_min, cles_max=1)
                    if _limite_globale_par_min > 0 else None)
logger.info("Limite de débit /simulate : %s par adresse (%s), %s au total",
            f"{_limite_par_min:g}/min" if _limiteur else "désactivée",
            f"X-Forwarded-For[-{_proxys_de_confiance}]" if _proxys_de_confiance else "pair TCP",
            f"{_limite_globale_par_min:g}/min" if _limiteur_global else "désactivée")


def _refus(attente: float, detail: str) -> HTTPException:
    secondes = max(1, math.ceil(attente))
    return HTTPException(status_code=429, detail=detail.format(secondes=secondes),
                         headers={"Retry-After": str(secondes)})


def _limiter_debit(request: Request) -> None:
    """Dépendance de POST /simulate : 429 au-delà de la limite par adresse, puis du
    plafond global (cf. en-tête). Le refus passe par le gestionnaire d'exceptions
    de FastAPI, donc par le CORS de l'app : le navigateur le lit comme un refus,
    pas comme une panne réseau."""
    cle = None
    if _limiteur is not None:
        cle = _adresse_cliente(request, _proxys_de_confiance)
        attente, nouveau_refus = _limiteur.prendre(cle)
        if attente:
            if nouveau_refus:
                logger.warning("Limite de débit /simulate atteinte (%s, %g/min) : 429",
                               _cle_masquee(cle), _limiteur.capacite)
            raise _refus(attente, "Trop de simulations en peu de temps depuis cette "
                                  "connexion : réessayez dans {secondes} s.")
    if _limiteur_global is not None:
        attente, nouveau_refus = _limiteur_global.prendre(_CLE_GLOBALE)
        if attente:
            if cle is not None:
                _limiteur.rendre(cle)
            if nouveau_refus:
                # Systémique (pic d'audience ou attaque distribuée) : ERROR, donc
                # remonté par l'observabilité de la production, une fois par épisode.
                logger.error("Plafond global de /simulate atteint (%g/min, toutes adresses) : "
                             "429 pour tous les visiteurs", _limiteur_global.capacite)
            raise _refus(attente, "Le simulateur reçoit trop de demandes en ce moment : "
                                  "réessayez dans {secondes} s.")


class RampeRequete(BaseModel):
    """Rampe générique (v0.7.0, lot D) : montée en charge linéaire des
    paramètres listés, du droit en vigueur au programme, sur `annees` budgets à
    partir de `annee_debut`. Forme validée ici (entier strict, liste de textes,
    aucune autre clé : 422) ; domaine et éligibilité par le moteur (422 en
    strict, correction tracée en tolérant). Depuis la release E, comme un
    profil « rampe », `annees` ≤ 2032 − `annee_debut` + 1 : la rampe finit au
    plus tard en 2032 (au-delà, ramenée à la borne en tolérant)."""
    model_config = ConfigDict(extra='forbid')
    annees: int = Field(strict=True)
    # Taille bornée (revue de sécurité) : une entrée par levier éligible au plus,
    # des noms courts ; au-delà, 422 avant toute validation du moteur.
    leviers: list[Annotated[str, StringConstraints(max_length=64)]] = Field(
        max_length=len(RAMPE_LEVIERS_ELIGIBLES))


class ProfilRequete(BaseModel):
    """Calendrier d'un montant en Md€ (release E, chantier W1), d'un des
    quatre taux et niveaux éligibles ou d'un des deux coefficients
    d'indexation : `forme` `plein` (chaque année), `rampe` (montée progressive
    jusqu'à la fin du mandat ; montants, taux et niveaux), `annee` (une seule
    année, `annee` entière obligatoire ; montants et coefficients d'indexation,
    pour un gel d'une année : l'écart de niveau reste ensuite) ou, depuis la
    v0.8.1, `valeurs` (montants, point d'indice et taux des cotisations
    patronales, `PROFILS_TAUX_A_VALEURS`, dont le chemin va dans un seul sens :
    `valeurs` = {"année": valeur} de
    chaque année, du début à une année ≤ 2032, sans lacune ; ensuite la valeur
    du programme ; année en quatre chiffres ASCII ; une année répétée dans
    l'objet JSON garde la DERNIÈRE valeur, comportement standard du JSON,
    avant toute validation). Forme validée ici (littéral, entiers stricts,
    nombres finis, aucune autre clé : 422 ; un nombre non fini, `NaN`,
    `Infinity` ou `1e400`, aussi : 422, jamais 500, `_RouteEntreesNonFinies`) ;
    éligibilité de la clé, années, domaine des montants et cohérence par le
    moteur (422 en strict, correction tracée en tolérant ; montants qui
    s'écartent de la référence alors que le programme la laisse inchangée
    compris)."""
    model_config = ConfigDict(extra='forbid')
    forme: Literal['plein', 'rampe', 'annee', 'valeurs']
    annee: int | None = Field(default=None, strict=True)
    # Durée d'une rampe (compatibilité avec `rampe.annees`) ; facultative, au
    # plus 2032 − annee_debut + 1 (la rampe finit au plus tard en 2032 ; borne
    # vérifiée par le moteur).
    annees: int | None = Field(default=None, strict=True)
    # Montants datés de la forme `valeurs` ; taille bornée (une année du mandat
    # par entrée au plus) : au-delà, 422 avant le moteur.
    valeurs: dict[Annotated[str, StringConstraints(max_length=4)],
                  Annotated[float, Field(strict=True, allow_inf_nan=False)]] | None = Field(
        default=None, max_length=RAMPE_ANNEES_MAX)


class SimulationRequest(BaseModel):
    """Requête de simulation avec validation stricte. Aucune clé hors
    `mesures`, `periods`, `annee_debut`, `rampe` et `profils` : 422 (v0.7.2,
    revue passe 1 ; `profils` depuis la release E). Avant, une faute de frappe
    (`annee_debu: 2030`) était ignorée en silence et la simulation tournait en
    mode historique."""
    model_config = ConfigDict(extra='forbid')
    mesures: dict[str, Any] | None = Field(default_factory=dict)
    periods: int = Field(default=10, ge=1, le=PERIODS_MAX)
    # Cadre temporel (v0.7.0, budget_simulator/engine/cadre.py) : première
    # année d'application du programme. Absent (ou 2026) = mode historique,
    # programme dès 2026 comme en v0.6.11. Entier STRICT (ni texte, ni
    # booléen, ni flottant : 422) ; le domaine [2026 ; 2032] est validé par le
    # moteur (422 en strict, correction tracée en tolérant).
    annee_debut: int | None = Field(default=None, strict=True)
    # Rampe générique (v0.7.0) : mode cadre seulement ; défaut, aucune rampe.
    # Alias, depuis la release E, d'un profil « rampe » sur chaque levier listé.
    rampe: RampeRequete | None = None
    # Profils temporels (release E, chantier W1) : {"levier.parametre":
    # {forme, annee?}}, mode cadre seulement. Taille bornée (une entrée par
    # paramètre éligible au plus, des clés courtes) : au-delà, 422 avant le
    # moteur.
    profils: dict[Annotated[str, StringConstraints(max_length=64)], ProfilRequete] | None = Field(
        default=None, max_length=len(PROFILS_ELIGIBLES))

    @field_validator('mesures')
    @classmethod
    def validate_mesures(cls, v):
        if v and len(str(v)) > 50000:
            raise ValueError('Le dictionnaire de mesures est trop volumineux')
        return v


def _texte_si_non_fini(objet):
    """``objet`` où chaque flottant non fini devient son texte JSON (``"NaN"``,
    ``"Infinity"``, ``"-Infinity"``) ; tout le reste à l'identique (récursif
    sur les dictionnaires, listes et tuples)."""
    if isinstance(objet, float) and not math.isfinite(objet):
        return 'NaN' if objet != objet else ('Infinity' if objet > 0 else '-Infinity')
    if isinstance(objet, dict):
        return {k: _texte_si_non_fini(v) for k, v in objet.items()}
    if isinstance(objet, (list, tuple)):
        return type(objet)(_texte_si_non_fini(v) for v in objet)
    return objet


class _RouteEntreesNonFinies(APIRoute):
    """Classe des routes du ``router`` (revue du moteur, v0.8.1). Un nombre non
    fini dans le corps (``NaN``, ``Infinity``, ou ``1e400`` que l'analyseur JSON
    lit comme l'infini) est une faute du client : 422. La réponse 422 standard
    de FastAPI recopie l'entrée fautive (``input``) ; un flottant non fini n'est
    pas sérialisable en JSON standard et la réponse échouait elle-même (500).
    Ici, l'erreur de validation est relancée avec ses nombres non finis écrits
    en texte, et rien d'autre ne change : le gestionnaire de l'application (par
    défaut, celui de FastAPI) rend la même réponse qu'avant pour toute autre
    entrée. Dans la classe de route, et non dans un gestionnaire de ``app`` :
    ``include_router`` garde la classe de chaque route, le correctif suit donc
    le routeur dans toute application qui l'inclut (SOURCE unique du contrat).
    Chaque refus de schéma est tracé (WARNING : emplacement et type de chaque
    erreur, jamais la valeur reçue), comme les refus d'entrée du moteur."""

    def get_route_handler(self):
        traiter = super().get_route_handler()

        async def route(request: Request):
            try:
                return await traiter(request)
            except RequestValidationError as exc:
                erreurs = exc.errors()
                # Emplacements bornés (clés écrites par le client : 64 caractères,
                # 10 erreurs au plus), jamais la valeur reçue.
                logger.warning("Requête %s rejetée (422, schéma) : %s", self.path,
                               [(tuple(str(x)[:64] for x in e.get('loc', ())), e.get('type'))
                                for e in erreurs[:10]])
                lisibles = _texte_si_non_fini(list(erreurs))
                if lisibles == list(erreurs):
                    raise   # aucun nombre non fini : l'erreur d'origine, intacte
                nouvelle = RequestValidationError(lisibles, body=_texte_si_non_fini(exc.body))
                # Contexte de l'endpoint (FastAPI récent, absent des anciennes versions).
                for attribut in ('endpoint_ctx', 'endpoint_function', 'endpoint_path',
                                 'endpoint_file', 'endpoint_line'):
                    if hasattr(exc, attribut):
                        setattr(nouvelle, attribut, getattr(exc, attribut))
                raise nouvelle from exc

        return route


router = APIRouter(route_class=_RouteEntreesNonFinies)


def _erreurs_d_entree(groupe: BaseExceptionGroup) -> list[str] | None:
    """Messages des erreurs d'entrée d'un ExceptionGroup strict, ou None si le
    groupe contient AUSSI autre chose (un bug moteur ne se déguise pas en
    faute client)."""
    entrees, reste = groupe.split(EntreeInvalide)
    if entrees is None or reste is not None:
        return None
    messages = []
    pile = [entrees]
    while pile:
        for exc in pile.pop().exceptions:
            if isinstance(exc, BaseExceptionGroup):
                pile.append(exc)
            else:
                messages.append(str(exc))
    return messages


@router.post("/simulate", dependencies=[Depends(_limiter_debit)])
async def simulate(request: SimulationRequest):
    """Lance une simulation budgétaire.

    Contrat (v0.6.7, noms de paramètres validés depuis v0.6.10) :
    - **422** : levier inconnu du registre `policy_measures.json` (avec la
      liste des clés), `periods` hors de [1, 10], payload trop volumineux ; et,
      en mode strict (`BUDGETLAB_STRICT=1` côté serveur), toute valeur
      invalide sur un paramètre déclaré (non numérique, non finie, hors
      domaine), ainsi que tout NOM de paramètre que le levier ne lit pas
      (faute de frappe : `{"tva_rate": {"tauxx": 0.25}}`, message qui donne
      les noms admis) et toute clé ignorée parce qu'une autre est fournie
      (modes exclusifs, ci-dessous). Le message liste un défaut par levier
      fautif, le premier rencontré (nom inconnu, puis valeur, puis mode
      exclusif) : corriger puis renvoyer peut en révéler un autre.
    - **200 en mode tolérant** (configuration de production) : une valeur hors
      domaine est **ramenée à la borne**, une valeur non finie (NaN, ±inf,
      entier trop grand pour un nombre flottant) est **retirée** (le levier
      applique son défaut), une valeur non numérique fait **échouer le
      levier** (effet compté nul, `_handler_failed: true` dans
      `measure_impacts`), un nom de paramètre inconnu est **ignoré** (le
      levier est appliqué avec ses autres paramètres, quelle que soit la
      valeur du nom inconnu, `null` compris), une clé masquée par un mode
      exclusif est **ignorée** (trajectoire du mode retenu). Rien n'est
      silencieux : chaque
      correction figure dans `report.warnings` (préfixe « Entrée ou sortie
      corrigée ») et passe `report.valid` à `false` ; le serveur trace un
      WARNING par levier.
    - `report.leviers_ecretes` (v0.7.2) : les valeurs que le moteur n'a pas
      appliquées telles quelles, sous forme structurée (les corrections des
      règles du rythme de l'âge, plus bas, n'y figurent pas : elles sont dans
      `report.warnings`). Champ `motif` :
      - `"domaine"` : valeur ramenée à une borne de domaine, une entrée par
        paramètre : `{"levier": "fonction_publique.effectifs", "demande":
        -600000, "applique": -500000.0, "borne": [-500000.0, 60000.0],
        "motif": "domaine"}`. Toujours absente en mode strict, qui refuse
        (422). Domaines : paramètres nommés (`PARAM_DOMAINS`) et intensité
        (`INTENSITE_DOMAINS`), `budget_simulator/constants.py`. Une demande
        non finie est rendue en texte (`"nan"`). Invalide le résultat.
      - `"vivier"` : cible du curseur `fonction_publique.effectifs` rabotée
        par le vivier de départs (67 % des départs cumulés, réforme de l'État
        comprise : début tardif du programme, ou curseur + réforme). Une
        entrée par simulation, celle de la DERNIÈRE année rabotée :
        `{"levier": "fonction_publique.effectifs", "demande": -500000,
        "applique": -420760.0, "borne": [-420760.0, null], "motif": "vivier",
        "annee": 2032}` (`applique` = stock de postes retiré à cette date, `borne`
        = capacité du vivier, sans borne haute). Limite structurelle du
        modèle, pas une entrée invalide : `report.valid` inchangé, même en
        mode strict ; un « Avis » dans `report.warnings` donne la période.
      Liste vide si rien n'est écrêté. Hors champ : `annee_debut` et
      `rampe.annees` hors domaine, signalés dans `report.warnings` seulement.
    - Noms admis par levier = les paramètres que le levier peut lire (handler
      Python, ou formule de `policy_measures.json` à défaut), y compris les
      paramètres internes exposés (`intensite`, `degressivite`…) :
      `budget_simulator/engine/_noms_parametres.py` (généré ;
      `docs/MEASURE_REGISTRY.md` pour les leviers à handler). Modes
      exclusifs (même module, `MODES_EXCLUSIFS`, huit leviers) : avec
      `intensite`, les clés héritées de `taxe_superprofits` (`taux`,
      `seuil_hausse`, `tous_secteurs`) et d'`exonerations_salaires`
      (`taux_exoneration`, `seuil_hausse`) ne sont pas lues ; avec
      `taux_remplacement`, `chomage_alloc.montant` non plus ; avec un
      rendement en Md€ (`fiscalite_capital.rendement_md`,
      `multinationales.rendement_tsn_md`,
      `operations_financieres.rendement_ttf_md`), les taux et paramètres de
      réaction du levier non plus ; avec `cotisations_salariales.montant_md`,
      `baisse_points` non plus ; avec `retraites.age_suit_la_loi`,
      `age_depart`, `age_immediat` et `age_annees_montee` non plus — les
      fournir ensemble est traité comme un nom non lu.
    - **Âge de la retraite** : `retraites.age_suit_la_loi` (1 = l'âge suit le
      calendrier de la loi ; 0 ou absente = pas de clé ; toute autre valeur
      est refusée en strict, ramenée au domaine sinon, et seul 1 applique la
      loi : en tolérant, au-dessus de 1 la clé vaut 1 (la loi), sous 0 elle
      vaut 0, entre 0 et 1 elle est retirée, et un texte ou un booléen fait
      échouer le levier des retraites, dont la dépense est alors comptée nulle
      (la loi, que porte la base) ; chaque correction invalide le résultat). Sans
      `age_depart` ni `age_suit_la_loi`, un bloc `retraites` appliqué compte
      62 ans et 9 mois chaque année (`RETRAITES_AGE_STATU_QUO_ANS`), et non
      la loi. L'écart d'un âge posé à la loi de l'année se compte par
      cinquièmes (en entier la cinquième année) ; un programme qui écrit un
      autre rythme le pose (aucun curseur ne l'envoie) :
      `retraites.age_immediat` (âge appliqué tout de suite : pour un début
      jusqu'en 2028, l'écart à la loi jusqu'à cet âge compte en entier dès
      l'année de début ; une baisse seulement, au moins `age_depart` et au
      plus la loi de l'année de début),
      `retraites.age_annees_montee` (pour un début jusqu'en 2028, plein effet
      de la montée de l'âge en 2 à 10 années au lieu de cinq ; un entier) et
      `retraites.duree_annees_montee` (même chose pour la durée de
      cotisation, à tout début). Les deux clés de l'âge exigent `age_depart`
      et un début jusqu'en 2028 (au-delà, le rythme écrit ne serait pas
      compté tel quel ; cinq ans écrits, la règle commune, restent admis).
      Hors de ces règles : 422 en strict ; sinon, une clé de l'âge est
      ignorée sans âge posé ou pour un début après 2028 (la règle commune
      s'applique), une part tout de suite hors de [`age_depart` ; loi de
      l'année de début] est ramenée dans cet intervalle et appliquée (la loi
      l'emporte si `age_depart` la dépasse), un nombre d'années non entier
      est ramené à l'entier le plus proche ; chaque correction figure dans
      `report.warnings` (« Entrée ou sortie corrigée », la valeur appliquée)
      et passe `report.valid` à `false`, jamais dans `report.leviers_ecretes`
      (bornes de domaine et vivier seulement).
    - Mode cadre (`annee_debut` > 2026), règle « présent = imposé, absent =
      hérité » (v0.7.2) : un paramètre présent est appliqué tel quel, même égal
      au budget voté ; un levier absent, ou un paramètre absent ou `null` d'un
      bloc présent, reçoit le droit en vigueur RÉAJUSTÉ sur l'atterrissage 2026
      (`cadre.mesures_effectives`) ; jusqu'en v0.7.1, une valeur égale au voté
      était remplacée par le réajusté. Exception, les leviers à
      modes exclusifs (`chomage_alloc`, `taxe_superprofits`,
      `exonerations_salaires`) : un bloc partiel n'hérite de rien, le handler
      lit ses défauts pour les paramètres absents. Un paramètre posé au budget
      voté mais différent du réajusté donne un « Avis » dans
      `report.warnings` (le réajustement est annulé, `report.valid`
      inchangé).
    - `report.valid` = le résultat se lit tel quel : aucune entrée corrigée,
      aucun levier en échec, aucune borne de sortie atteinte (variation
      annuelle du pouvoir d'achat ou de la compétitivité, Gini, dette ≥ 0). Il
      ne juge PAS la soutenabilité (une dette finale > 160 % figure dans
      `report.critical`).
    - `report.warnings` porte aussi des avis qui n'invalident pas le résultat
      (préfixe « Avis ») : bloc vide `{}` (le levier est appliqué avec TOUS ses
      défauts, ce qui n'est pas neutre pour `taxe_superprofits`), impact d'une
      mesure plafonné à 5 % du PIB (plafond du modèle : le montant du groupe,
      dépenses ou recettes, est raboté à 5 % du PIB de l'année, et
      `report.valid` reste vrai ; METHODOLOGIE, « Le plafond de 5 % du PIB
      par mesure »).
    - `null` = « pas de valeur », dans les deux modes (tolérant et strict) :
      - `null` sur un PARAMÈTRE (`{"csg": {"taux": null}}`) = défaut du
        levier pour ce paramètre, y compris pour un booléen
        (`{"taxe_superprofits": {"tous_secteurs": null}}` = tous secteurs,
        le défaut) — exactement comme si la clé était omise ;
      - `null` sur un LEVIER ENTIER connu (`{"taxe_superprofits": null}`) =
        levier ABSENT : non appliqué, absent des impacts, résultat identique à une
        requête sans cette clé. Un levier INCONNU reste rejeté en 422, même à
        `null`.
      Préférer omettre la clé ; le serveur trace un WARNING `PARAM_NULL`.
    - **429** : plus de `BUDGETLAB_RATE_LIMIT_PER_MIN` requêtes par minute
      (défaut 120) depuis la même adresse cliente, ou plus de
      `BUDGETLAB_RATE_LIMIT_GLOBAL_PER_MIN` (défaut 3 000, délestage de l'instance) toutes adresses
      confondues ; `Retry-After` donne le délai en secondes. Limites par
      processus, désactivées à 0 ; adresse = pair TCP, ou élément de fin de
      `X-Forwarded-For` si `BUDGETLAB_TRUST_PROXY` déclare des proxys de
      confiance (cf. en-tête du module).
    - **Cadre temporel (v0.7.0)** : `annee_debut` (entier, facultatif) est la
      première année d'application du programme. Absent ou 2026 = mode
      historique (programme dès 2026, sortie de v0.6.11). De 2027 à 2032 =
      mode cadre : avant `annee_debut`, le moteur applique le DROIT EN
      VIGUEUR (budget 2026 voté, reconduit à droit constant en 2027 ;
      `budget_simulator/data/droit_en_vigueur.json`), le programme ensuite,
      levier par levier, selon la règle « présent = imposé, absent = hérité »
      ci-dessus : `{}` est donc le statu quo du mode cadre, à une différence
      près avec le budget voté : le bloc `retraites` du droit en vigueur ne
      porte pas d'âge, et `{}` fige donc l'âge à 62 ans et 9 mois chaque
      année ; le budget voté s'écrit `{"retraites": {"age_suit_la_loi": 1}}`.
      En mode historique, un levier absent n'est pas appliqué. Non entier
      (texte, booléen, flottant) : 422 dans les
      deux modes ; hors [2026 ; 2032] : 422 en strict, ramené à la borne en
      tolérant (`report.valid` à `false`). `rampe` (facultative, mode cadre) :
      `{"annees": 1-6, "leviers": ["levier.parametre", …]}` (et au plus
      2032 − `annee_debut` + 1 depuis la release E : la rampe finit au plus
      tard en 2032), montée en charge linéaire du paramètre, de la valeur du
      droit en vigueur à celle du programme ; leviers éligibles : budgets et dotations en Md€ et leviers
      fiscaux des grandes entreprises (`engine/cadre.py`,
      `RAMPE_LEVIERS_ELIGIBLES`) ; aucune rampe par défaut. La réponse porte
      un bloc `cadre` (mode, `annee_debut`, années de droit en vigueur,
      identifiant du droit en vigueur, leviers modifiés, mesures effectives
      à partir du début, rampe effective, atterrissage 2026, plafond de
      l'impact total, calendriers).
    - **Profils temporels (release E)** : `profils` (facultatif, mode cadre)
      `{"levier.parametre": {"forme": "plein" | "rampe" | "annee" | "valeurs", "annee":
      2030}}` règle le calendrier d'un montant en Md€ (et de quatre taux ou
      niveaux, `PROFILS_TAUX_ET_NIVEAUX`, en `plein` ou `rampe` ; le taux des
      cotisations patronales, `PROFILS_TAUX_A_VALEURS`, admet aussi `valeurs`,
      à condition que le chemin, du droit en vigueur à la valeur du programme
      par les valeurs datées, aille dans un seul sens, paliers admis : sinon 422
      en strict, entrée ignorée et `report.valid` à `false` en tolérant ; et
      des deux coefficients d'indexation des pensions et des prestations,
      `PROFILS_INDEXATIONS`, en `plein` ou `annee` seulement : un gel d'une
      année laisse un écart de niveau permanent, sans rattrapage ; et du point
      d'indice, `fonction_publique.point_indice`, `PROFILS_NIVEAUX_ANNUELS`,
      en `plein`, `rampe` ou `valeurs`, `annee` refusée : la hausse de chaque
      année s'applique à sa valeur de l'année, et la part de la hausse du SMIC
      couverte par le point suit le point de l'année ; le SMIC lui-même n'a
      pas de calendrier) :
      `plein` (défaut,
      chaque année dès `annee_debut`), `rampe` (montée linéaire de la valeur
      de référence — droit en vigueur de l'année, ou neutre d'un levier absent
      du droit — à celle du programme, atteinte EXACTEMENT en 2032 ; avec
      `annees` facultatif, au plus 2032 − `annee_debut` + 1, atteinte en
      `annee_debut` + `annees` − 1, donc au plus tard en 2032 ; au-delà : 422 en
      strict, durée ramenée à la borne en tolérant, comme `rampe`), `valeurs`
      (v0.8.1, montants, point d'indice et taux des cotisations patronales seulement : `"valeurs": {"2028": 12.8, …}`, le montant de
      chaque année du début à une année ≤ 2032, sans lacune, chacun dans le domaine
      du paramètre ; la valeur du programme ensuite ; année en quatre chiffres
      ASCII ; montants appliqués tels qu'écrits, sans règle de monotonie (sauf
      le taux des cotisations patronales : chemin dans un seul sens) ; une
      année répétée dans l'objet JSON garde la DERNIÈRE valeur, comportement
      standard du JSON ; un montant qui s'écarte de la référence alors que le
      programme laisse le paramètre à sa référence, valeur égale ou absente,
      serait sans effet : 422 en strict, entrée ignorée et `report.valid` à
      `false` en tolérant ; tous à la référence : avis seulement), `annee` (la valeur
      du programme cette année-là seulement, la référence avant et après).
      Paramètres éligibles : `engine/cadre.py`, `PROFILS_ELIGIBLES`. La
      recette exceptionnelle n'admet que `annee` (défaut : `annee_debut`) et
      est refusée en mode historique. Forme mal écrite : 422 dans les deux
      modes ; clé non éligible, année hors de [`annee_debut` ; 2032], mode
      historique, ou `rampe` et `profils` ensemble : 422 en strict, profil
      ignoré (ou `profils` retenu) et `report.valid` à `false` en tolérant.
      `rampe` reste accepté comme alias d'un profil `rampe`. Bloc
      `cadre.profils` TOUJOURS émis (`{}` sans calendrier) : par clé, `forme`,
      `annee` (forme `annee`), `origine` (première année où le levier s'écarte
      du droit en vigueur) et `valeurs` (valeur appliquée chaque année du
      mandat).
    - **Corrections lisibles (release E)** : `report.corrections`, toujours
      présent : une entrée `{"regle", "leviers_ignores", "message"}` par règle
      déclenchée — `LEVIER_INCONNU` (moteur appelé comme bibliothèque ; l'API
      refuse déjà en 422), `X1` (`droits_succession` avec une intensité de
      `fiscalite_patrimoine` non nulle : `droits_succession` ignoré), `X2`
      (`transferts_etranger` avec un `rabot_uniforme` qui n'exclut pas l'UE :
      `transferts_etranger` ignoré). Les exclusions X1 et X2 : 422 en strict.
    - **Plafond de l'impact total** : `cadre.plafond_total` porte aussi
      `mode` (`avertissement`, défaut : aucune réduction, un « Avis » ;
      `reduction` : réduction proportionnelle au-delà de 10 % du PIB,
      comportement de v0.7.2),
      `impact_max_pct_pib` (impact total maximal mesuré, avant toute
      réduction) et `annee_impact_max` : tous deux `null` tant que le seuil
      n'est dépassé aucune année (le maximum n'est publié qu'au-delà du
      seuil).
    - **Sorties par groupe de mesures** : `measure_impacts` (une entrée par
      année) donne pour chaque groupe `recettes` et `depenses` (Md€ de
      l'année, comptés depuis les valeurs neutres du moteur), `par_levier`
      (montant de chaque paramètre réglé, somme = `recettes − depenses`) et
      `retour_direct` (Md€ que la paie publique et les prestations en espèces
      du groupe rendent aux recettes l'année même, ajoutés au solde hors du
      groupe ; pour `prestations_menages` et `rabot_uniforme`, il contient déjà
      leur clé `prelevements_sur_prestations`, à ne pas additionner) : l'effet
      du groupe sur le solde, avant toute réaction de l'économie, vaut
      `recettes − depenses + retour_direct`. Un groupe n'y
      figure qu'à partir de la première année où l'un de ses montants dépasse
      0,1 Md€ (ou qu'il touche les ménages, les inégalités ou la
      compétitivité). Le second tableau (`details`) porte `Part_TVA_Prix_PIB` (part
      de la TVA dans le prix du PIB, 1 sans changement de TVA).
    - **Filet de croissance (release E)** : bloc `cadre.filet_croissance`
      TOUJOURS émis : `borne_min_pct` et `borne_max_pct` (domaine de
      validité de la croissance réelle annuelle, en %), `annees` (années où
      la croissance en sort) et `ecretages` (par année : `annee`,
      `croissance_calculee_pct`, `croissance_retenue_pct`, en %) ; listes
      vides dans le domaine. La croissance n'est plus écrêtée : la valeur
      retenue est la valeur calculée (noms des champs conservés). Même
      information que l'avis « filet de croissance » de `report.warnings`,
      qui reste.
    - **500** : bug du moteur (y compris un résultat non fini), journalisé.
    """
    mesures = request.mesures or {}
    # Instantiation moteur (chargement policy_measures.json + registre).
    # En cas d'échec systémique (fichier corrompu, schema cassé) → 500.
    try:
        sim = BudgetSimulatorV45(periods=request.periods, mesures=mesures,
                                 annee_debut=request.annee_debut,
                                 rampe=request.rampe.model_dump() if request.rampe else None,
                                 profils=({cle: p.model_dump(exclude_none=True)
                                           for cle, p in request.profils.items()}
                                          if request.profils is not None else None))
    except Exception as e:
        logger.error("Échec instantiation moteur : %s", e, exc_info=True)
        raise HTTPException(
            status_code=500,
            detail=f"Erreur initialisation moteur: {e}" if DEBUG_MODE
            else "Erreur initialisation moteur. L'incident a été journalisé."
        )

    # Validation explicite des leviers : un POST avec une clé inconnue ne doit
    # pas retourner 200 status-quo silencieusement. Le moteur tolère (continue
    # silencieux dans orchestrator.apply_measures) par compat historique —
    # l'API publique impose l'invariant côté contrat externe.
    unknown_levers = sorted(set(mesures) - set(sim.measure_registry))
    if unknown_levers:
        logger.warning("Leviers inconnus rejetés : %s", unknown_levers)
        raise HTTPException(
            status_code=422,
            detail=(
                f"Leviers inconnus : {unknown_levers}. "
                f"Voir GET /scenarios pour les leviers valides."
            ),
        )

    try:
        results, details, report = sim.simulate()
    except BaseExceptionGroup as groupe:
        # Mode strict : le moteur collecte les échecs d'une année dans un
        # ExceptionGroup. Que des erreurs d'entrée → faute client, 422.
        erreurs = _erreurs_d_entree(groupe)
        if erreurs is not None:
            logger.warning("Simulation rejetée (mode strict, entrée invalide) : %s", erreurs)
            raise HTTPException(status_code=422,
                                detail=f"Paramètres invalides : {erreurs}")
        logger.error("Bug moteur (mode strict) : %s", groupe, exc_info=True)
        raise HTTPException(
            status_code=500,
            detail=f"Erreur interne du moteur : {groupe}" if DEBUG_MODE
            else "Erreur interne du moteur. L'incident a été journalisé."
        )
    except (EntreeInvalide, ValueError) as e:
        # Paramètres hors domaine (clamp/range moteur) — faute client légitime.
        logger.warning("Simulation rejetée (paramètres hors domaine) : %s", e)
        raise HTTPException(
            status_code=422,
            detail=f"Paramètres invalides: {e}"
        )
    except (KeyError, AttributeError, TypeError, ZeroDivisionError) as e:
        # Bug interne du moteur (clé manquante, type incohérent, /0).
        # 500 explicite, pas 400 — distinction « faute client » vs « bug serveur ».
        logger.error("Bug moteur (%s) : %s", type(e).__name__, e, exc_info=True)
        raise HTTPException(
            status_code=500,
            detail=f"Erreur interne du moteur ({type(e).__name__}). L'incident a été journalisé."
            if DEBUG_MODE
            else "Erreur interne du moteur. L'incident a été journalisé."
        )
    except Exception as e:
        logger.error("Erreur inattendue : %s", e, exc_info=True)
        raise HTTPException(
            status_code=500,
            detail=f"Erreur inattendue: {e}" if DEBUG_MODE else "Erreur interne inattendue."
        )

    if 'measure_impacts_by_year' not in report:
        # Drift de contrat moteur — échec systémique (le front affichera un
        # tableau d'impacts vide). logger.error → remontée Sentry côté infra.
        logger.error(
            "Drift contrat moteur : 'measure_impacts_by_year' absent du report "
            "(periods=%d, n_mesures=%d)",
            request.periods, len(mesures)
        )
    measure_impacts = report.pop('measure_impacts_by_year', [])
    # Bloc `cadre` (v0.7.0) : mode, année de début, droit en vigueur appliqué
    # avant elle, leviers modifiés par le programme.
    cadre_temporel = report.pop('cadre', None)

    payload = {
        "success": True,
        "results": results.to_dict(orient='records'),
        "details": details.to_dict(orient='records'),
        "report": report,
        "measure_impacts": measure_impacts,
        "cadre": cadre_temporel,
        "logs": sim.debug_logs[:200] if DEBUG_MODE else []
    }
    # Sérialisation éprouvée ICI : FastAPI encode la réponse APRÈS le retour
    # de l'endpoint, hors de tout `try`. Un NaN/inf moteur y lèverait au-dessus
    # du middleware CORS → 500 SANS en-tête CORS, que le navigateur ne voit que
    # comme un échec réseau. Ici, il devient un 500 explicite, avec CORS.
    try:
        json.dumps(jsonable_encoder(payload), allow_nan=False)
    except ValueError as e:
        logger.error("Résultat moteur non sérialisable (NaN/inf) : %s", e)
        raise HTTPException(
            status_code=500,
            detail="Résultat du moteur non fini. L'incident a été journalisé."
        )
    return payload


@router.get("/scenarios")
async def get_scenarios():
    """Retourne des scénarios d'exemple (toutes valeurs dans les domaines du
    moteur : chacun passe en mode strict sans correction). Ce ne sont pas les
    programmes publiés par le site. `status_quo` = valeurs par défaut du moteur
    (`config.load_default_values`), pas le budget voté : il pose des valeurs
    neutres (efforts de santé à 0, effectifs à 0…) qui, en mode cadre,
    remplacent le droit en vigueur (« présent = imposé »), et son bloc
    `retraites` ne porte pas d'âge, donc 62 ans et 9 mois chaque année, y
    compris en mode historique. Le budget voté s'écrit
    `{"retraites": {"age_suit_la_loi": 1}}` en mode cadre."""
    try:
        status_quo = load_default_values()
    except Exception as e:
        logger.error("Échec chargement valeurs par défaut : %s", e, exc_info=True)
        raise HTTPException(
            status_code=500,
            detail="Configuration des valeurs par défaut indisponible."
        )
    return {
        "status_quo": status_quo,
        "austerite": {
            "impot_societes": {"taux": 0.33},
            "tva_rate": {"taux": 0.23},
            "retraites": {"age_depart": 64.0}
        },
        "scandinave": {
            "retraites": {"age_depart": 64.0},
            "education": {"budget": 85.0},
            "transition_ecologique": {"investissement": 25.0},
            # Intensité ∈ [0 ; 1], cible = effort × 30 Md€ : 0,67 ≈ 20 Md€.
            # L'ancienne valeur 20 datait de la lecture en Md€, supprimée en
            # v0.6.3 (elle était clampée à 1,0, et rejetée en strict).
            "fraude_fiscale": {"effort": 0.67}
        },
        "relance_verte": {
            "transition_ecologique": {"investissement": 40.0},
            "education": {"budget": 85.0}
        }
    }


app = FastAPI(
    title="Simulateur Budget France API",
    description="API publique du moteur économique france-budget-simulateur (AGPL-3.0)",
    version="4.5"
)

# Origines CORS — surcharge via env var CORS_ORIGINS (séparées par virgules).
# Défaut : localhost dev seulement. Un déploiement ajoute son domaine publique.
_DEFAULT_CORS_ORIGINS = ",".join(
    f"http://localhost:{port}"
    for port in (3000, 3001, 3002, 3003, 3004, 3005, 5173, 8501)
)
CORS_ORIGINS = [
    origin.strip()
    for origin in os.getenv("CORS_ORIGINS", _DEFAULT_CORS_ORIGINS).split(",")
    if origin.strip()
]

app.add_middleware(
    CORSMiddleware,
    allow_origins=CORS_ORIGINS,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(router)


@app.get("/")
@app.head("/")
async def root():
    """Route racine — info API (supporte GET et HEAD pour health checks plateforme)."""
    return {
        "name": "France Budget API",
        "version": "4.5",
        "status": "running",
        "endpoints": {
            "health": "/health",
            "simulate": "/simulate (POST)",
            "scenarios": "/scenarios (GET)",
            "documentation": "/docs"
        },
        "debug_mode": DEBUG_MODE
    }


@app.get("/health")
async def health():
    """Health check. ``moteur_version`` (« vX.Y.Z ») : la version du moteur servi, lue dans
    ``budget_simulator.__version__`` ; deux versions peuvent servir le même contrat /simulate."""
    return {
        "status": "healthy",
        "version": "4.5",
        "moteur_version": f"v{VERSION_MOTEUR}",
        "service": "budget-simulator-api",
        "debug_mode": DEBUG_MODE
    }


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(
        "api:app",
        host=os.getenv("API_HOST", "0.0.0.0"),
        port=int(os.getenv("API_PORT", "8000")),
        reload=DEBUG_MODE
    )
