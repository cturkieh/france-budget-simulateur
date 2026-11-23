"""Bloc moteur — Inflation (courbe de Phillips ANCRÉE).

Méthode couverte :
- ``calculate_inflation`` : inflation de l'année à partir de l'état
  économique (output gap, impact TVA), bornée à [−0,3 % ; 3 %].
  Déterministe (bruit tiré retiré en v0.6.7). Ni règle monétaire, ni
  régimes « déflation » et « tensions » (retirés le 23/11/2026 : voir
  « RETIRÉ » ci-dessous) ; l'écart de chômage n'y est plus lu.
  La politique budgétaire n'y entre que par l'écart de production et par
  le passage de la TVA dans les prix (terme d'effort retiré, lot 1 :
  voir « RETIRÉ » ci-dessous).

Forme retenue : Phillips augmentée en ``output_gap`` uniquement (pas
de terme ``unemployment_gap`` direct, déjà corrélé via Okun → évite le
double-comptage), sous forme **ancrée** depuis la v0.6.1 (I12/R1) :

    π_t = (1−ρ)·(π* + κ_LR·gap_t) + ρ·π_{t−1}

soit, pour un gap constant, le point fixe π̄ = π* + κ_LR·gap.

Pourquoi cette réécriture — c'est une correction d'ALGÈBRE, pas de
calibration. La v0.6.0 posait ``(1−ρ)·π* + ρ·π_{t−1} + κ·gap`` avec le
terme de gap HORS de l'ancrage : son point fixe valait π* + [κ/(1−ρ)]·gap,
donc la grandeur homologue de la « pente de moyen terme » de la littérature
valait 0,35/0,50 = 0,70 — un nombre écrit nulle part et sourcé nulle part,
pendant que le code affichait 0,35. C'est le MÊME défaut de forme que
l'intercept AR(1) ≠ point fixe corrigé en v0.3.0, déplacé d'un terme. Les
deux formes sont équivalentes à κ = κ_LR·(1−ρ) près : ce qui change est que
le paramètre du code (``PHILLIPS_PENTE_MT``) est DÉSORMAIS directement la
pente estimable, et que ρ redevient un simple paramètre de VITESSE au lieu
d'un multiplicateur caché de la pente.

CE QUE « VITESSE ET NON NIVEAU » NE VEUT PAS DIRE (clôture de la revue
adverse, 2026-08-26). La propriété est vraie une fois le transitoire éteint —
écart entre ρ = 0,25 et ρ = 0,50 : 0,010 pt en moyenne 2031-2035, 0,000 pt en
2035. Elle ne dit RIEN de la fenêtre 2026-2030, qui EST le transitoire : le
moteur part de la graine ``INFLATION_BASE`` (1,0 %) et monte vers son ancrage
π* + κ_LR·gap ≈ 1,46 %, soit 0,46 pt plus haut. Sur cinq ans de montée, une
vitesse déplace la moyenne — mesuré 0,062 pt, contre 0,02 pt annoncé par le
dossier. Le corollaire du dossier (« ρ = 0,50 est de second ordre, ne pas
dépenser de crédibilité sur ce paramètre ») reste défendable, mais pour une
raison qui doit être TESTÉE et non supposée : la conformité au corridor de
déflateur tient sur toute la plage plausible de ρ (0,20 à 0,50), et c'est ce
que verrouille ``tests/test_phillips_v061.py``. La marge est mince et
déclarée : à la valeur livrée (0,50) la moyenne 2026-2030 est à 0,012 pt du
plancher de la fourchette.

Ancrage des anticipations (ce qui légitime la forme ancrée plutôt qu'un
AR(1) pur) : BCE, Survey of Professional Forecasters T3 2026 —
anticipations de long terme à 2,0 %, révision 0,0 malgré un IPCH 2026 à
2,7-3,0 % ; Banque de France, Billet de blog n° 335 (déc. 2023) — dans les
pays sans clause d'indexation, dont la France depuis 1983, la transmission
de l'inflation réalisée aux anticipations tombe sous 1/3 de sa valeur de
court terme aux horizons longs.

--------------------------------------------------------------------------
CE QUE MESURE LA VARIABLE ``inflation`` (arbitrage I17, v0.6.1)
--------------------------------------------------------------------------
Une seule variable sert TROIS indices économiquement différents :
  (i)   **déflateur du PIB** — ``self.deflateur_cumule *= (1 + inflation)``
        dans ``engine/orchestrator.py``, donc le DÉNOMINATEUR du ratio de
        dette, c'est-à-dire la sortie principale du site ;
  (ii)  **IPC**, pour le pouvoir d'achat — jusqu'en v0.6.6 seulement
        (``pa_macro = growth − inflation + 0,54 × inflation``, double
        retranchement : depuis v0.6.7 l'indice suit la croissance RÉELLE, que
        le déflateur affecte déjà) ;
  (iii) **indice d'indexation** des pensions et prestations (désindexations,
        ``handlers/depenses.py``, et part indexée de la dépense,
        ``INDEXATION_DEPENSES_INFLATION_PASSEE``).

Arbitrage v0.6.1 : la variable est CALÉE SUR LE DÉFLATEUR. L'INSEE tranche
explicitement (blog « Inflation : les déflateurs en comptabilité
nationale », sept. 2022) : « les ressources publiques étant plus ou moins
fonction du PIB en valeur plutôt que de la seule consommation, c'est plutôt
le déflateur du PIB qui importe pour apprécier le taux d'emprunt réel des
administrations publiques ». L'indexation LÉGALE des pensions se fait, elle,
sur l'IPC hors tabac.

**Biais résiduel DÉCLARÉ : −0,15 pt/an** sur les rôles (ii) et (iii) —
écart déflateur − prix à la consommation mesuré à −0,1/−0,2 pt en régime
normal (jusqu'à −0,6/−0,8 pt en année de choc énergétique).

CE BIAIS N'EST PAS CONSERVATEUR — IL FLATTE (correction du 2026-08-26). La
docstring a longtemps écrit l'inverse, en donnant pour preuve qu'il « minore
la dépense indexée ET minore la perte de pouvoir d'achat ». Les deux effets
nommés vont dans le MÊME sens, et c'est le sens favorable : une dépense
minorée AMÉLIORE le déficit et la dette — la sortie titre du site — et une
perte de pouvoir d'achat minorée est un indicateur embelli. Sur un simulateur
budgétaire, « conservateur » désigne l'erreur qui joue contre soi ; celle-ci
joue pour soi, dans les deux rôles à la fois.

MAGNITUDE, MESURÉE PAR CONTRE-ÉPREUVE (``tests/test_phillips_v061.py`` :
dépense primaire indexée sur l'IPC = déflateur + 0,15 pt, tout le reste
identique) : déficit 2030 −6,40 → −6,86 (+0,46 pt), déficit 2035 −10,70 →
−11,95 (+1,25 pt) ; dette 2030 129,65 → 130,93 (+1,28 pt), **dette 2035
159,35 → 164,85, soit 5,5 points de PIB**. Ce n'est pas un résidu de second
ordre : c'est l'ordre de grandeur d'un lot entier de corrections.

Il n'est PAS corrigé ici : tous les handlers consomment ``inflation``,
scinder en trois variables est un changement d'architecture qui s'instruit
séparément (la constante à créer serait alors un coin ``ECART_IPC_DEFLATEUR``,
jamais un littéral dupliqué). Ce qui change ici est ce qu'on en DIT — et
c'est précisément ce que la règle du projet exige : dire dans quel sens joue
chaque choix, sous peine d'être pire que le silence.

--------------------------------------------------------------------------
RETIRÉ (lot 1 des corrections d'équations, 15/11/2026) : terme d'effort (I18)
--------------------------------------------------------------------------
Jusqu'à v0.8.1, l'inflation recevait en plus un effet DIRECT de l'effort
budgétaire de t−1 : −0,12 × effort pour une consolidation, +0,08 × |effort|
pour une expansion, chaque année tant que l'effort durait. Dette déclarée
dès v0.6.1 (I18) : non sourcé, asymétrique, en double compte avec l'écart
de production. Revue des sources de novembre 2026 : aucun des modèles
institutionnels lus (Mésange, ThreeME, modèles du SEBC, Kilponen et al.
2019) n'a de terme direct de l'effort global sur les prix ; l'effet y passe
par la demande, ce que fait déjà la Phillips. Les études empiriques lues
mesurent un effet TOTAL, sans séparer effet direct et effet de demande :
Auerbach & Gorodnichenko 2017 (réponse du niveau des prix non significative)
et Checherita-Westphal & Pesso (BCE WP 2996, 2024), dont le résumé conclut
que « high debt levels tend to amplify the inflation response to fiscal
expansions ». Le moteur ne modélise pas cette amplification : limite
déclarée, dont le sens probable est une sous-estimation de l'inflation des
relances à la dette française. L'ancien terme ne la représentait pas : il
ne dépendait pas de la dette et il était plus fort pour les consolidations.
Appliqué à un NIVEAU d'effort, il faisait de plus dériver le niveau des prix
sans fin : un choc permanent d'un point de PIB laissait un écart d'inflation
de +0,12 à −0,19 point à 20 ans, l'écart de production refermé. Retiré sans
remplacement ; les seuls effets directs documentés sont propres à des
instruments (TVA, modélisée ci-dessous ; prix administrés de l'énergie).
Garde : ``tests/test_inflation_sans_terme_d_effort.py``. Ne pas réintroduire,
même symétrisé (la dérive resterait).
Aucune non-linéarité en L inversé n'est introduite : elle est sourcée mais
asymétrique par construction (plate en bas, raide en haut), ce qui en fait
une décision de neutralité et non un réglage.

--------------------------------------------------------------------------
RETIRÉ (vague du moteur, 23/11/2026) : règle monétaire ``rappel_bce``
--------------------------------------------------------------------------
Arbitrage du mainteneur du 18/11/2026. Jusqu'à v0.9.1, l'inflation de
l'année passait, après la courbe et la TVA, par une règle monétaire
propre au moteur : au-dessus de 2 % (``BCE_CIBLE_INFLATION``), rappel à
0,5 π + 0,5 × 2 % ; autour de 0,8 % (``BCE_PLANCHER_ACCOMMODANT``,
transition ±0,3 point), tirage vers 0,7 π + 0,3 π*. Les poids n'avaient
pas de source, ni le seuil de 0,8 % ; le seuil de 2 % était la cible de la
BCE (revue stratégique de 2021), qui porte sur l'inflation de la zone euro,
pas sur celle de la France. La règle faisait réagir la BCE à l'inflation
FRANÇAISE, par les prix : or la règle de taux de FR-BDF (Banque de France,
WP 736, tableau 3.1.1, p. 23) porte sur l'inflation de la zone euro, et le
modèle pose que « France does not influence the euro area » (p. 12) ; la
France pèse 191,08 ‰ de l'IPCH de la zone euro en 2025 (Eurostat,
``prc_hicp_cow``). Mesuré le 18/11/2026 sur le moteur d'alors (deux
mesures indépendantes, concordantes) : la règle se déclenchait pour trois
des dix programmes publiés, le plancher pour LR et l'Institut Montaigne
(elle relevait leurs prix, donc leur PIB nominal, dénominateur de la
dette), le rappel de surchauffe pour Nouvelle Énergie ; son retrait
déplace des rangs de dette 2032. Retirée sans remplacement : l'inflation
reste ancrée à sa tendance π* par la courbe elle-même. Ce qui RESTE : la borne [−0,3 % ; 3 %] en fin
de calcul, réglage technique distinct, instruit à part. Gardes :
``tests/test_phillips_v061.py`` (au-dessus de 2 % et autour de 0,8 %,
l'inflation est la courbe seule ; aucun lecteur de la règle).

--------------------------------------------------------------------------
RETIRÉS (vague du moteur, 23/11/2026) : régimes « déflation » et « tensions »
--------------------------------------------------------------------------
Arbitrage du mainteneur du 18/11/2026, les deux ensemble. Jusqu'à v0.9.1,
la courbe était multipliée par 0,80 en « déflation » (écart de production
< −2,5 % ET écart de chômage > +1 point) et par 1,08, plafonnée à 3 %, en
« tensions » (écart > +2 % ET écart de chômage < −1 point), à transition
continue (``engine/_regimes.py``, v0.6.7). Facteurs et seuils sans source,
et contraires à la forme déclarée ci-dessus (Phillips en écart de
production seul : l'écart de chômage n'y entrait que par ces régimes).
Il reste la courbe linéaire : la DG Trésor (Trésor-Éco n° 233, 2018) teste
une pente différente sous −1,5 point d'écart, rejette ce résultat comme
fragile et conclut qu'« une équation linéaire est pertinente ». Mesuré le
18/11/2026 sur le moteur d'alors (deux mesures concordantes) : quatre
programmes touchés, la déflation pour LR et l'Institut Montaigne, les
tensions pour Nouvelle Énergie et LFI. Cette mesure-là, prise avec la règle
monétaire encore en place, ne déplaçait aucun rang de dette. Ce n'est plus
vrai là où le retrait s'applique, après celui de la règle monétaire (mesure
du 23/11/2026 sur le socle de la vague, rangs de la dette la plus basse à
la plus haute) : en 2032, l'Institut Montaigne passe de la 5e à la 2e place
(PS, Horizons et LFI reculent d'un rang) ; en 2035, LR et Horizons
échangent les 3e et 4e places, le budget voté et LFI les 6e et 7e. Ce
qui RESTE : ``poids_expansion`` et ``poids_recession`` dans les
multiplicateurs (``simulator.FiscalMultipliers``), réglages techniques
instruits à part. Gardes : ``tests/test_phillips_v061.py`` (linéarité de
la fonction complète sur une grille qui traverse les anciens seuils ;
écart de chômage sans effet au bit ; aucun poids de régime lu ici).

État partagé ``self.inflation_precedente`` :
- Lu en entrée (terme d'inertie ``inflation_inertia *
  inflation_precedente``) puis réécrit par la DERNIÈRE instruction de
  ``calculate_inflation`` (``self.inflation_precedente = inflation``).
- Persistance inter-années N→N+1 : portée par ``simulate()`` (qui
  réaffecte ``inflation_precedente`` en fin de boucle annuelle), PAS
  par cette écriture in-méthode. Init / reset relèvent de l'hôte
  ``BudgetSimulatorV45``.
- Cette écriture in-méthode est conservée VOLONTAIREMENT bien qu'elle
  n'ait plus d'effet observable sur ``simulate()`` : elle neutralisait
  jadis un garde d'ajustement d'élasticité recettes (placé juste après
  l'appel), garde **SUPPRIMÉ en Phase 2 (2026-05-16, option B)** car
  mort par construction ET en double-comptage avec l'élasticité au PIB
  nominal de ``calculate_revenues``. Maintenue pour cohérence
  intra-méthode (inertie correcte si ``calculate_inflation`` était
  appelée 2× dans la même boucle). Détail/chiffrage : tombstone dans
  ``engine/orchestrator.py`` et ``docs/REFACTOR_SPLIT_PLAN.md``.

Lecture seule : ``self.economic_coeffs['inflation_inertia']``.
Sink de logs : ``self.debug_logs`` via ``_log_debug``.
Tous attributs d'instance de ``BudgetSimulatorV45``.
"""
from typing import Dict

import numpy as np

from .._logging import _log_debug
from ..constants import (
    INFLATION_STRUCTURELLE,
    PHILLIPS_PENTE_MT,
)


def point_fixe_phillips_ancree(output_gap: float) -> float:
    """π̄ = π* + κ_LR · gap — l'ancrage vers lequel converge le régime.

    Source UNIQUE de la courbe : ``calculate_inflation`` ne fait que la
    pondérer par l'inertie. La conséquence est testable directement — la
    pente observée sur le point fixe EST ``PHILLIPS_PENTE_MT`` — et la
    courbe est linéaire, donc symétrique autour de π* par construction.
    """
    return INFLATION_STRUCTURELLE + PHILLIPS_PENTE_MT * output_gap


class InflationMixin:
    """Bloc moteur — Inflation (courbe de Phillips ancrée)."""

    def calculate_inflation(self, year: int, economic_state: Dict) -> float:
        """Courbe de Phillips ancrée + passage de la TVA, bornée (ni règle monétaire ni régimes)."""
        output_gap = economic_state['output_gap']
        tva_impact = economic_state.get('tva_impact', 0)

        # Phillips ANCRÉE (forme output_gap uniquement, évite le double-comptage
        # output_gap/unemployment_gap corrélés via Okun) :
        #
        #     π_t = (1−ρ)·(π* + κ_LR·gap_t) + ρ·π_{t−1}
        #
        # L'ancrage TOUT ENTIER — tendancielle ET écart d'activité — est pondéré
        # par (1−ρ). Deux corrections successives du même piège :
        #  - v0.3.0 : dans un AR(1) i_t = c + ρ·i_{t-1} le point fixe est
        #    c/(1−ρ), pas c. L'intercept a été mis sous (1−ρ).
        #  - v0.6.1 (I12/R1) : le terme de gap était RESTÉ hors de l'ancrage,
        #    donc le point fixe valait π* + [κ/(1−ρ)]·gap et ρ multipliait
        #    silencieusement la pente — le code affichait 0,35 quand la
        #    grandeur homologue de la littérature valait 0,70, non sourcée.
        # Le paramètre du code EST désormais la pente de moyen terme.
        inertia = self.economic_coeffs['inflation_inertia']
        inflation = (
            (1 - inertia) * point_fixe_phillips_ancree(output_gap) +
            inertia * self.inflation_precedente
        )

        # Ni régime « déflation » ni régime « tensions » : retirés (vague du
        # moteur, 23/11/2026, docstring du module, « RETIRÉS ») ; la courbe
        # reste linéaire et l'écart de chômage n'est pas lu.

        # Pass-through TVA — gate temporel UNIQUE (l'orchestrateur transmet la
        # valeur sans condition d'année). Depuis la refonte 2026-06, l'inflation
        # de t est calculée AVANT les mesures de t : le tva_impact vient des
        # impacts de t−1, donc le pass-through frappe à year == 2 (l'année qui
        # suit l'entrée en vigueur des mesures, toutes actives dès Y1 dans ce
        # moteur — POLICY_START_YEAR). One-shot délibéré : pas de re-pass-through
        # les années suivantes (la persistance passe par l'inertie ρ = 0,5).
        # v0.6.7 (lot 3b) : plus de porte à 0,3 % du PIB de recettes de TVA — le
        # pass-through (30 %, plafonné à 0,2 pt) vaut déjà 0 en 0 ; la porte le
        # faisait naître d'un coup à +0,09 pt (curseur TVA à 20,63 % : −0,30 pt
        # de dette 2035, statu quo compris).
        # v0.7.0 (cadre temporel) : l'année du passage suit l'horloge de la TVA,
        # fournie par l'orchestrateur ; 2 (2027) par défaut et en mode
        # historique. Coefficient et plafond inchangés.
        # Release E (revue adverse, puis contre-vérification I1 et m1) : la TVA
        # à taux réduits (``fiscalite_indirecte``, un MONTANT qui admet les
        # calendriers « une seule année » et « rampe ») passe dans les prix par
        # la même règle, appliquée à l'INCRÉMENT annuel positif de sa recette
        # (lue à t−1, en Md€) : chaque marche d'une rampe passe, plafonnée à
        # 0,2 point ; quand une hausse antérieure est retirée, le passage déjà
        # fait est rendu au prorata du retrait (passage négatif symétrique) ;
        # une baisse sous zéro ne passe pas (règle de tva_rate).
        # Règle d'addition (m1) : seules les HAUSSES de l'année (tva_rate à son
        # horloge, incrément positif des taux réduits) s'additionnent avant le
        # plafond commun ; une baisse de l'un n'annule pas la hausse de l'autre.
        # tva_rate ne change qu'une fois : sans TVA à taux réduits, la règle
        # est celle de v0.7.2 au bit.
        hausse_tva = 0.0
        if year == economic_state.get('annee_pass_through_tva', 2) and tva_impact > 0:
            hausse_tva = tva_impact
        base_md, effet_passe = getattr(self, '_passage_tva_reduite', (0.0, 0.0))
        recette_md = max(economic_state.get('tva_reduite_recette_md', 0.0), 0.0)
        hausse_reduite = retrait = 0.0
        if recette_md > base_md:
            hausse_reduite = (recette_md - base_md) / economic_state['pib_nominal']
        elif recette_md < base_md:
            retrait = -effet_passe * (base_md - recette_md) / base_md
            effet_passe += retrait
        tva_passage = hausse_tva + hausse_reduite
        if tva_passage > 0:
            tva_pass_through = min(tva_passage * 0.3, 0.002)
            inflation += tva_pass_through
            effet_passe += tva_pass_through * hausse_reduite / tva_passage
            _log_debug(self.debug_logs, f"Y{year}: Impact TVA +{tva_pass_through*100:.2f}%")
        if retrait:
            inflation += retrait
            _log_debug(self.debug_logs, f"Y{year}: Retrait d'une hausse de TVA à taux réduits "
                                        f"{retrait*100:+.3f}%")
        self._passage_tva_reduite = (recette_md, effet_passe)

        # Aucune règle monétaire : ``rappel_bce`` est retirée (vague du moteur,
        # 23/11/2026, docstring du module, « RETIRÉ »). Seule la borne suit.

        # Bruit N(0 ; 0,05 %) RETIRÉ en v0.6.7, même raison que la croissance
        # (engine/growth.py) : un tirage à graine fixe n'est pas une calibration.
        inflation = np.clip(inflation, -0.003, 0.030)

        self.inflation_precedente = inflation
        return inflation
