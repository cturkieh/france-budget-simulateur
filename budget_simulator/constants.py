"""
Economic constants for BudgetLab France simulator.
All values documented with sources.
"""

import json
import math
import numbers
from pathlib import Path
from typing import NamedTuple

# Chemin absolu vers policy_measures.json (à la racine du projet, parent du package)
POLICY_MEASURES_PATH = Path(__file__).resolve().parent.parent / 'policy_measures.json'

# === BASELINE ECONOMIC PARAMETERS (réalisé INSEE 2025, comptes provisoires) ===
# Ancrage sur l'atterrissage RÉALISÉ INSEE 2025 (IR n°78 du 27/03/2026, reconfirmé Comptes de
# la Nation 29/05/2026 ; statut provisoire, révisable 03/2027), et non plus la prévision PLF.
# v0.7.2 : la dette, elle, a été RÉVISÉE par le compte de mai (Insee Première n° 2106,
# « Le compte des administrations publiques en 2025 », mai 2026, figure 5) : 3 460,5 Md€,
# 115,7 % du PIB, contre 115,6 % à l'IR n° 78. 1,157 × 2 991 = 3 460,6 Md€ (1,156 en
# donnait 3 457,6, 2,9 Md€ que l'atterrissage 2026 absorbait en ajustement stock-flux).
# Déficit et dette étaient déjà conformes ; on corrige les NIVEAUX (ratios honnêtes 57,2/52,1)
# et surtout la charge d'intérêts. Identité année 0 (orchestrator.py:348) : dépenses = depenses_base − intérêts.
PIB_BASE_2025_MD_EUR = 2991  # PIB nominal réalisé 2025 (INSEE)
DETTE_RATIO_2025 = 1.157  # 115,7 % du PIB fin 2025 (dette Maastricht 3 460,5 Md€, Insee Première n° 2106, mai 2026)
RECETTES_BASE_MD_EUR = 1562  # Recettes totales APU réalisées 2025 (INSEE) — ex-1545 (prévision PLF)
DEPENSES_BASE_MD_EUR = 1714  # Dépenses APU réalisées 2025 (INSEE) — ex-1698 (prévision PLF)
CHARGES_INTERET_MD_EUR = 64.7  # Charge d'intérêts APU réalisée 2025 (INSEE, +11,2%) — ex-56 (sous-évalué)

# === UNEMPLOYMENT (INSEE/DARES 2025) ===
CHOMAGE_BASE = 0.076  # 7.6% unemployment rate
CHOMAGE_NAIRU = 0.075  # Natural rate of unemployment
# Coût MARGINAL d'un mois de durée maximale d'indemnisation (Md€/an, au taux
# de remplacement de référence 60 %). Ancre : Unédic, « Effets de l'adaptation
# des règles d'assurance chômage à la conjoncture » (fév. 2023, actualisé
# 17/04/2023), CONFIRMÉE par l'ex-post « Réforme 2023 : premiers effets de la
# réforme de contracyclicité » (17-18/12/2025, p. 1) : la réduction 24→18 mois
# (<53 ans) économise « de l'ordre de 4,5 Md€ par an » en croisière, soit
# 4,5/6 = 0,75 Md€ par mois. Deux routes indépendantes convergent 5-10 % en
# dessous (via le stock d'allocataires : 0,70 ; bottom-up consommation : 0,67)
# → fourchette retenue 0,65-0,85 (testée). Très inférieur au coût MOYEN
# (36,6/18 ≈ 2,0 Md€/mois) : ~30 % des entrants seulement atteignent la fin de
# droits (ex-post 12/2025 p. 1 et 10), et les allocataires ne consomment que
# ~2/3 de leur durée potentielle (p. 7 : 10 mois indemnisés pour 15 mois de
# droit). Condition de validité : contracyclicité active, i.e. chômage BIT
# < 9 % (prévisions Unédic 10/2025 : 7,6-8,0 % sur l'horizon → OK).
# ⚠️ Périmètre (v0.6.4, revue adverse) : 0,75 est l'économie DU RÉGIME (elle
# inclut la validation des points de retraite, qui suit les JOURS indemnisés),
# quand la base du canal taux ci-dessous est ∝ au MONTANT de l'allocation —
# deux périmètres défendables qui ne coïncident pas (~7 %), déclaré. Et c'est
# l'économie du régime, PAS des APU : ~15 % revient en minima financés par
# l'État (bascule RSA/ASS +25 pts à ~625 €/mois vs ARE 1 040 €, Dares Focus
# n° 53 — non modélisé, déclaré).
# v0.6.3 : remplace le double comptage historique de _apply_chomage_alloc
# (durée dans `montant` PUIS delta_duree additif ⇒ ~2,89 Md€/mois).
COUT_CHOMAGE_MARGINAL_MOIS_MD = 0.75  # Md€/an par mois de durée — Unédic 4,5 Md€ / 6 mois (réforme 2023)
# Les trois ANCRES de la dérivation ci-dessus (v0.6.3, sorties du corps du
# handler où elles vivaient en locales) : la base « 36,6 Md€ à 60 % et 18 mois »
# est ce que le bloc de sourcing cite pour dériver 0,75 (4,5/6 sur la réforme
# 24→18) et pour le contraste marginal ≪ moyen (36,6/18 ≈ 2,0). Les séparer de
# la constante qu'elles justifient, c'est garantir qu'une révision de base
# laisse la justification fausse sans que rien ne rougisse.
CHOMAGE_DUREE_REF_MOIS = 18   # durée de référence (<55 ans, réforme avril 2025)
# Base du canal TAUX (v0.6.4, ex-40) : la somme des lignes du rapport financier
# Unédic 2025 qu'un changement de taux de remplacement met MÉCANIQUEMENT à
# l'échelle — ARE 32,124 + ARE Formation 1,718 (même montant journalier) +
# ASR/ASP 1,745 + autres 0,020 + ARCE 0,956 (60 % du reliquat de droits ARE,
# décret du 26/06/2023) = 36,563 (§5.1.2.1-5.1.2.2, p. 75-76, comptes 2025
# certifiés). EXCLUS, avec leur raison d'assiette : validation des points de
# retraite 2,43 Md€ (assiette = SJR, pas l'allocation — fiche Unédic
# « Trimestres et points de retraite », MAJ 04/07/2025 : une baisse de TAUX ne
# la réduit pas, une baisse de DURÉE si — c'est l'asymétrie que le canal
# marginal ci-dessus porte) ; contribution France Travail 4,98 (11 % des
# recettes N−2) ; primes CSP + aide fin de droits + IDR (forfaitaires) ;
# activité partielle. L'ancien 40 ≈ charges techniques hors France Travail
# (40,02 en 2025) : il agrégeait ces lignes non proportionnelles. CONVENTION
# déclarée : l'ASR/ASP (1,75) est incluse par périmètre de politique publique
# (le levier couvre le régime), pas par proportionnalité stricte — l'ASP
# ≥ 1 an d'ancienneté vaut 75 % d'un SJR calculé À PART ; l'exclure donnerait
# 34,8. Caveats : montée en charge de la réforme 2023 achevée en 2026
# (prévision Unédic 06/2026 p. 10) → 36,6 surestime LÉGÈREMENT le régime de
# croisière ; le « 37,2 » (allocations brutes ET aides, tableau 4 p. 15 de la
# même prévision) est une estimation pré-clôture qui inclut ~0,3 de
# forfaitaire.
CHOMAGE_MONTANT_REF_MD = 36.6  # Md€ ∝ allocation, à taux 60 % et 18 mois (Unédic 2025, dérivation ci-dessus)
CHOMAGE_TAUX_REF = 0.60       # taux de remplacement de la base
# Ancienne catégorie de dépense baseline « chomage » (v0.9.1,
# simulator.spending_categories_base, indexée u/u_base) : périmètre RÉGIME entier ≈
# allocations 35,6 + aides 1,3 + points retraite 2,4 + activité partielle ≈ 39,4
# (Unédic 2025), arrondi 40. Depuis le découpage du 23/11/2026, la ligne « chômage »
# de la base vaut 43,2 Md€ en 2025 (depense/lignes.py) et le moteur ne lit plus
# cette constante (seul un test la lit). Elle n'est PAS la base ∝ allocation du
# canal taux (CHOMAGE_MONTANT_REF_MD).
CHOMAGE_DEPENSE_BASELINE_MD = 40
# Facteurs de dégressivité (héritage v4.5, non re-sourcés par la passe v0.6.4
# qui n'a fait que les NOMMER — sortis des littéraux du handler, même geste que
# CHOMAGE_*_REF en v0.6.3) : une allocation dégressive verse ~15 % de moins sur
# une hausse, et une coupe dégressive économise ~15 % de plus. Chaque facteur
# s'applique AUX EUROS À LA SOURCE, PAR CANAL et sur le signe des euros de CE
# canal (delta_montant, delta_duree) — tous les canaux en euros (dépense, PA,
# compétitivité, Gini) le portent alors d'office. ⚠️ La question du SIGNE sur
# le canal durée est une dette de sourcing déclarée : sous un barème
# dégressif, les DERNIERS mois d'un droit sont les moins chers — une coupe de
# durée devrait plausiblement économiser MOINS, pas 15 % de plus (revue
# passe 1, v0.6.4) ; à instruire avec la dégressivité « seule » (économie de
# stock non modélisée), cf. backlog parent.
CHOMAGE_DEGRESSIVITE_FACTEUR_HAUSSE = 0.85
CHOMAGE_DEGRESSIVITE_FACTEUR_COUPE = 1.15

# === INEQUALITY (INSEE 2024) ===
# Indice de Gini du niveau de vie, dernière valeur publiée : INSEE, « Niveau de
# vie et indicateurs d'inégalités », série annuelle, parue le 09/07/2026
# (https://www.insee.fr/fr/statistiques/2491918, fichier
# reve-niv-vie-indic-inegalite.xlsx) : « Lecture : en 2024, l'indice de Gini du
# niveau de vie est de 0,302. » Série 2021-2024 : 0,294 ; 0,294 ; 0,297 ; 0,302.
# Jusqu'au lot 4 : 0,29, étiqueté « INSEE 2024 » à tort (aucune année récente
# de la série ne vaut 0,29).
GINI_BASE = 0.302  # Gini du niveau de vie France, 2024 (INSEE, 09/07/2026)

# --- Assemblage Gini (lot 4 — méthode unique ; arbitrage du mainteneur) ---
# Les handlers émettent des effets par mesure (METHODOLOGIE.md, § par levier),
# une fois, l'année où la mesure s'applique. Au POINT UNIQUE d'agrégation
# (engine/orchestrator.py, « Calcul Gini centralisé »), l'indice publié de
# l'année vaut GINI_BASE + facteur × somme des effets émis jusqu'à elle, borné
# par [GINI_SOFT_FLOOR ; GINI_HARD_CEILING]. Lot 4 : la convergence de 35 % par
# an vers cette cible et l'amortissement des baisses près du plancher, sans
# source, sont RETIRÉS (l'effet sur l'indice arrive l'année où la mesure
# s'applique ; les calendriers des programmes continuent de jouer).
# Facteur d'atténuation de la somme des émissions. Lot 4 :
#    1,0. Les coefficients sont désormais PHYSIQUES et bornés un par un (méthode
#    unique K × montant, § CANAUX GINI) : rien à atténuer. De la v0.4.0 au
#    lot 4, il valait 0,22, pour absorber la sur-réaction d'un facteur ~4 des
#    règles héritées, sur la seule justification « IPP/OFCE 2022 : un programme
#    redistributif de 5-10 % du PIB ≈ −0,02 à −0,03 de Gini », dont le passage
#    n'a pas été retrouvé ; la source même des coefficients le contredit (avec
#    0,22, l'effet des prestations ciblées serait environ cinq fois plus petit
#    que la contribution que publie l'INSEE).
GINI_IMPACT_SCALE = 1.0   # coefficients physiques (lot 4) ; 0,22 de la v0.4.0 au lot 4
GINI_SOFT_FLOOR = 0.25  # Borne basse de sécurité (source unique ; nom historique) : sous 0,25, seuls la Slovaquie, la Tchéquie, la Slovénie et la Belgique (Eurostat 2024). Garde-fou, plus d'amortissement (lot 4)
GINI_HARD_CEILING = 0.40  # Borne haute de sécurité (source unique, partagée orchestrator + EconomicConstraints)
# Garde de domaine : un recalibrage qui placerait la base hors des bornes de
# sécurité ferait publier une borne dès l'année de base. `raise` et non
# `assert` : python -O strip les asserts, la garde doit survivre en prod.
if not GINI_SOFT_FLOOR < GINI_BASE < GINI_HARD_CEILING:
    raise ValueError("GINI_SOFT_FLOOR < GINI_BASE < GINI_HARD_CEILING requis (bornes de sécurité)")
if not 0 < GINI_IMPACT_SCALE <= 1:
    raise ValueError("Facteur d'assemblage Gini hors domaine (SCALE ∈ ]0;1])")

# --- Émission Gini du levier chômage (v0.6.4) : deux canaux en € × un poids --
# Règle montant (canal taux) : GINI_ALLOC_PAR_MD_EUR, définie plus bas avec
# les coefficients de la méthode unique (§ CANAUX GINI, lot 4) : (G − C) / Y
# par Md€ d'allocations coupées, C au classement final (INSEE, Revenus et
# patrimoine des ménages 2024, ligne « Allocations chômage », en euros).
# Jusqu'au lot 4 : 0,004 / 5 = 0,0008, attribué à « OFCE 2023 » sans passage
# retrouvé, 2,6 fois la valeur physique de sa propre ancre (constat de ce
# bloc, ci-dessous). Source unique du « par euro » : le canal durée s'exprime
# en MULTIPLE de cette règle.
# Surpoids distributif du canal DURÉE, par euro coupé (v0.6.4, ex-0,002/6 mois
# qui portait un k implicite de 0,556 SANS SOURCE — différé M35 résolu, choix
# et limites documentés dans METHODOLOGIE.md § M35). Par euro, une coupe de
# durée frappe plus bas qu'une coupe de taux : elle tombe sur la cohorte FIN
# DE DROITS, dont la position se lit APRÈS la perte.
# Dérivation (données OBSERVÉES, aucune microsimulation publiée n'existe) :
#   1. Destins à +3 mois d'une fin de droits (Dares Focus n° 53, 06/10/2025,
#      cohorte S2 2022, <59 ans, Midas) : 31 % en emploi salarié, 18 % au RSA,
#      11 % à l'ASS, 71 % NI RSA NI ASS (partition réelle : « moins de 1 %
#      cumulent », note graphique 3). L'ASS EXISTE toujours (décret 2026-219 :
#      19,48 €/j) ; ARE moyenne 1 040 €/mois (T4 2025) vs ASS 584 €, RSA 652 €.
#   2. Positions distributives par population (DREES E&R n° 1368, 24/02/2026,
#      ERFS×DRM 2021, personnes en ménages bénéficiaires) : part D1+D2 —
#      ARE 26 %, ASS 59 %, RSA 76 % (population 20 %).
#   3. Poids relatif par indicateur I : k = Σ pᵢ·Iᵢ / I_ARE, le trou des 71 %
#      encadré (borne basse : ni-ni à la position ARE, plancher manifeste ;
#      borne haute : les 40 % ni emploi ni minimum à la position RSA), mix ASS
#      11 % et 20 % → parts D1+D2 : k ∈ [1,49 ; 2,25].
#   4. CORRECTION d'estimateur (vérification adverse, constat 22) : un ratio
#      de parts de déciles n'est PAS un ratio d'impacts Gini — sous l'identité
#      des coefficients de concentration (ΔG ∝ (C − G) par €, celle-là même de
#      ASU_GINI_BORNE_PAR_MD_EUR plus bas), les mêmes données donnent
#      k ∈ [1,29 ; 1,96], centre ≈ 1,6. La colonne « taux de pauvreté »
#      (k jusqu'à 2,72) est rétrogradée en contrôle de robustesse : un
#      headcount n'a pas de correspondance défendable vers une élasticité
#      de Gini.
# Fourchette testée [1,29 ; 1,96] = l'enveloppe de l'estimateur CORRIGÉ, pas
# de l'estimateur écarté (revue passe 1 : une fourchette mélangeant les deux
# aurait laissé passer k = 2,0, nommément écarté par M35). Un recalage hors
# fourchette = nouvelle source, re-déclarée en acte.
# VALIDITÉ PHYSIQUE, résultat positif (contre-
# vérification croisée, 30/08) : k = 1,6 implique C_durée = GINI_BASE −
# k×(GINI_BASE − GINI_C_ARE) ≈ −0,39 pour un plancher arithmétique C = −1 —
# ~30 % de l'impact Gini physiquement maximal pour les mêmes euros — ET ce C
# implicite est cohérent avec celui estimé indépendamment des déciles DREES
# pour le mix fin-de-droits (−0,27 à −0,49). La calibration est bornée des
# DEUX côtés par l'arithmétique, pas seulement ancrée à un ratio (l'objection
# v0.6.3 « aucune source » est soldée). Limites (détail METHODOLOGIE § M35) :
# trou des 71 % ; groupes DREES non disjoints ; millésime 2021 pré-réforme ;
# linéarité assumée. Lot 4 (méthode unique du Gini, § CANAUX GINI) : la règle
# montant qui porte ce surpoids est désormais PHYSIQUE, tirée des euros
# d'allocations au classement final (+0,000238 par Md€ coupé) — le gonflement
# de l'ancien 0,0008 a disparu, et le canal durée vaut k fois cette valeur,
# sous la borne arithmétique (1 + G) / Y (garde de CI des coefficients par
# Md€).
GINI_DUREE_SURPOIDS = 1.6  # sans dimension : par €, la durée frappe k fois plus bas que le taux
# Coefficient de concentration des ménages ARE, l'ancre qui rend le surpoids
# falsifiable (lot 4 : elle ne fixe plus la règle montant, tirée des euros
# d'allocations de l'INSEE) : C = 2·F̄ − 1 sur
# les parts publiées par la DREES, Études et Résultats n° 1368 (février 2026,
# graphique 1 et son fichier ER 1368_ASS.xlsx :
# personnes en ménages bénéficiaires de l'ARE par dixième de niveau de vie, D1
# à D5 : 13, 13, 13, 13, 11 % ; D6 à D10 : 37 %), chaque dixième à son rang
# médian (0,05 à 0,45) et D6-D10 au rang moyen posé r = 0,75 (sensibilité
# r 0,70 → 0,80 : C de −0,175 à −0,101). Recalcul du lot 4 : −0,138 ; la
# recette antérieure plaçait le bloc D3-D5 au rang 0,35 au lieu de 0,345 (son
# rang moyen pondéré), d'où −0,134. LIMITES déclarées : les parts sont des
# PERSONNES, pas des euros (l'ARE croît avec l'ancien salaire, donc les euros
# sont moins concentrés en bas que les personnes : |C| surestimé, l'effet
# d'une coupe comme d'une hausse surestimé) ; millésime 2021. Ne dépend PAS de
# GINI_BASE (seul le k_max en dépend). Recette de recalcul EXÉCUTÉE, pas en
# prose : test_le_c_implicite_du_canal_duree_reste_arithmetiquement_valide.
GINI_C_ARE = -0.138
# Garde de domaine (même famille que les `raise` de l'assemblage ci-dessus) :
# un surpoids qui impliquerait un coefficient de concentration < −1 serait
# arithmétiquement impossible (plus concentré que « tout au premier
# centile »). Couple trois constantes recalibrées indépendamment (GINI_BASE,
# GINI_C_ARE, GINI_DUREE_SURPOIDS) — un fork qui patche l'une sans lancer la
# suite casse ICI, à l'import, pas en silence.
if GINI_BASE - GINI_DUREE_SURPOIDS * (GINI_BASE - GINI_C_ARE) < -1.0:
    raise ValueError(
        "GINI_DUREE_SURPOIDS implique un coefficient de concentration < -1 "
        "(impossible arithmétique) — recalibrer k, GINI_C_ARE ou GINI_BASE ensemble"
    )

# === INFLATION & GROWTH ===
# INFLATION_BASE : graine d'inertie. Valeur initiale de `inflation_precedente`
# (terme AR(1) `inflation_inertia * inflation_precedente` de la courbe de
# Phillips) en année 0.
# Mécanisme (source unique) : INFLATION_BASE → base_params['inflation_base']
# (seedé dans simulator.py) → seed de `inflation_precedente` pour l'année 0.
# Ce même base_params['inflation_base'] est consommé à la fois par simulator.py
# et par orchestrator.py (chemin année 0) : aucun littéral 0.010 dupliqué.
# Ce N'EST PAS l'intercept de Phillips (cf. INFLATION_STRUCTURELLE ci-dessous)
# ni la cible BCE (BCE_CIBLE_INFLATION, 2,0 %, que lisait la règle monétaire du moteur, retirée
# par la vague de novembre 2026 : engine/inflation.py, docstring, « RETIRÉ »).
INFLATION_BASE = 0.011  # graine inertie année 0 = déflateur PIB 2025 réalisé +1,1 % (INSEE Première n° 2105, 29/05/2026, comptes de la Nation 2025 — révisé de +1,2 %)
# INFLATION_INERTIE : poids ρ de l'inflation PASSÉE dans la courbe de Phillips
# ancrée — π_t = (1−ρ)·(π* + κ·gap_t) + ρ·π_{t−1}. Paramètre de VITESSE de
# convergence vers l'ancrage, PAS de niveau (le point fixe n'en dépend pas).
#
# ⚠️ CHOIX DE CALIBRATION ENCADRÉ, PAS UNE ESTIMATION (la pente
# PHILLIPS_PENTE_MT, elle, est une estimation publiée depuis le 18/11/2026) :
# aucune institution ne publie de coefficient de
# pass-through des anticipations — vérifié 30/08/2026 contre BCE, blog
# « From peak back to target » (Böninghausen, Gosselin, Schupp, Vladu,
# 31/03/2026), qui documente l'ancrage à 2,0 % SANS en publier l'élasticité.
# L'encadrement retenu :
#  - direction : Banque de France, « Indexation des salaires sur les prix et
#    ancrage des anticipations d'inflation », Billet n° 335, déc. 2023 — dans
#    les pays SANS clause d'indexation, dont la France depuis 1983, la
#    transmission de l'inflation réalisée aux anticipations « diminue en
#    continu avec l'horizon de prévision pour s'établir à moins d'un tiers de
#    sa valeur à court terme pour les horizons à long terme » (citation
#    vérifiée 30/08/2026 sur la page du billet). ⚠️ borne la DIRECTION et
#    l'ordre de grandeur, pas ρ lui-même : le billet parle des ANTICIPATIONS,
#    ρ pèse l'inflation RETARDÉE d'une forme réduite.
#  - fourchette de travail du projet : 0,20-0,50 (déclarée dans
#    engine/inflation.py, conformité au corridor vérifiée sur toute la plage).
# Motif du 0,33 : la v0.6.2 portait 0,50 EN LITTÉRAL, sans source, au SOMMET
# de cette fourchette. 0,33 en occupe le milieu et est le point cohérent avec
# la direction BdF (« moins d'un tiers »). Effet mesuré (30/08/2026) :
# déflateur moyen 2026-2030 1,430 → 1,468 %, écart annuel max au sentier de
# la mission 0,160 → 0,130, corridors mission 10/10 verts ; la sensibilité de
# la calibration à ρ tombe de 0,062 à 0,046 pt (cf. test_phillips_v061).
INFLATION_INERTIE = 0.33  # ρ — v0.6.3, remplace le littéral nu 0,50 de simulator.py (jamais sourcé)
# INFLATION_STRUCTURELLE : inflation TENDANCIELLE de moyen terme France =
# POINT FIXE de la courbe de Phillips ancrée (engine/inflation.py).
# Refonte 2026-06 : la formule applique (1−ρ)·π* + ρ·π_{t-1}, donc cette
# constante EST le point de convergence du régime. L'ancienne forme
# (π* + ρ·π_{t-1}) en faisait un intercept brut → attracteur caché c/(1−ρ)
# = 3,0 %, bridé par le rappel BCE en équilibre permanent à 2,33 % : la doc
# promettait 1,5 % mais l'arithmétique livrait 2,33 (piège intercept AR(1)
# ≠ point fixe, diagnostic 2026-06-10).
#
# RECALAGE v0.6.1 (I15/R4) : 1,5 % → 1,6 %. La variable `inflation` du moteur
# est le DÉFLATEUR DU PIB (cf. arbitrage I17 dans engine/inflation.py), pas
# l'IPC — la calibration doit donc viser un déflateur. Chaîne d'ancrage,
# entièrement sourcée, maillon par maillon :
#   2,0 % IPCH zone euro   BCE, Survey of Professional Forecasters T3 2026 :
#                          anticipations de long terme 2,0 %, révision 0,0
#                          malgré un IPCH 2026 à 2,7-3,0 % (ancrage tenu).
#   → ≈1,75 % IPC France   Gouvernement, Rapport d'avancement annuel 2026 du
#                          plan budgétaire et structurel à moyen terme
#                          2025-2029 (avril 2026), NOTE 6, qui écrit
#                          explicitement l'écart : « en France, l'inflation
#                          au sens de l'IPC est légèrement plus faible sur
#                          longue période que celle au sens de l'IPCH ; à
#                          concept égal, les évolutions des prix sont un peu
#                          plus dynamiques pour les pays les moins riches de
#                          la zone euro ».
#   → ≈1,6 % déflateur     écart déflateur − prix à la consommation mesuré à
#                          −0,1/−0,2 pt en régime normal (INSEE, blog
#                          « Inflation : les déflateurs en comptabilité
#                          nationale », sept. 2022 ; décomposition officielle
#                          2026 du RAA p. 12 : −0,4 pt de prix de la demande
#                          intérieure, −0,2 pt de termes de l'échange).
# Cohérent avec le corridor officiel de déflateur 1,3/1,6/1,6/1,5/1,5 %
# (RAA 2026 Tableau n° 2 pour 2026-2029, mission IGF 07/2026 pour 2030),
# verrouillé par tests/test_calibration_mission_v060.py.
INFLATION_STRUCTURELLE = 0.016  # 1,6 % — point fixe Phillips, DÉFLATEUR du PIB tendanciel FR

# PHILLIPS_PENTE_MT : pente de MOYEN TERME de la courbe de Phillips sur
# l'output gap — c'est-à-dire, depuis la forme ancrée de la v0.6.1 (I12/R1),
# directement le paramètre de la formule : π̄ = π* + PHILLIPS_PENTE_MT · gap.
# Avant la v0.6.1 le code portait 0,35 HORS de l'ancrage, ce qui faisait de ρ
# un multiplicateur caché : la grandeur homologue de la littérature valait en
# réalité 0,35/0,50 = 0,70, jamais écrite et sans source.
#
# SOURCE (arbitrage du mainteneur du 18/11/2026) : l'estimation France de la
# DG Trésor — R. Faquet, « Le lien entre inflation et position dans le cycle
# depuis cinq ans », Trésor-Éco n° 233, décembre 2018, § 1.2 et encadré 2 :
# équation estimée sur 1997T1-2016T4, « D'après l'estimation, cette pente est
# 0,33 à moyen terme » ; la littérature converge « vers une pente de Phillips à
# l'écart de production de +0,3 pt pour la France ». L'ancienne justification
# du 0,20 (« aucune estimation publiée » pour la France, coefficients de
# FR-BDF « non publiés ») était fausse : elle est retirée.
# Écarts de forme (limites déclarées, pas des corrections) : l'étude porte sur
# l'IPC total en trimestriel ; le moteur applique la pente au déflateur du PIB,
# en annuel, avec l'écart de production de l'année précédente. La formule de
# la note 5 appliquée aux coefficients arrondis donne 0,315. L'encadré 3
# signale une pente non significative sous −1,5 point d'écart (méthode à
# seuils), résultat que la DG Trésor juge fragile : « une équation linéaire
# est pertinente ». Étendue des valeurs publiées : ≈ 0,065 (BCE, ECB WP
# n° 3133, oct. 2025, converti sur l'écart de production) à ≈ 0,65 (Banque de
# France, « Re-estimated FR-BDF », WP n° 1044, mai 2026, tableau 3.2.1,
# bloc de court terme, converti) ; zone euro ≈ 0,38 (Rue de la Banque n° 56).
# NEUTRALITÉ (§C.5) : la forme reste LINÉAIRE, donc symétrique par
# construction (même pente au-dessus et au-dessous du potentiel).
PHILLIPS_PENTE_MT = 0.33  # pente de moyen terme sur l'output gap — Trésor-Éco n° 233 (2018), estimation France

# OUTPUT_GAP_INITIAL : niveau de l'output gap posé sur l'année de BASE (2025),
# donc la valeur que lit la courbe de Phillips de la PREMIÈRE année simulée
# (l'année de base ne passe pas par la récurrence). Depuis la v0.6.7, l'écart de
# production suit l'identité (1 + gap_t) = (1 + gap_{t−1}) × (1 + g_t) / (1 + g*_t)
# (engine/orchestrator.py, prochain_output_gap), et le rappel vers le potentiel
# (λ = OUTPUT_GAP_RAPPEL = 0,2) vit dans l'équation de CROISSANCE (engine/growth.py) :
# c'est le PIB qui revient vers son potentiel. L'ancienne récurrence
# gap_t = 0,8·gap_{t−1} + 0,2·(g − g*), que ce commentaire disait non remplacée, ne
# l'est plus. On corrige ici le NIVEAU de départ, pas la LOI.
#
# v0.6.0 : −1,5 %, sans aucun commentaire de source, et DUPLIQUÉ en deux
# points de simulator.py (§B.2 item 19). v0.6.1 : −0,7 %, attribué à l'année de
# base alors que la source le donnait pour 2027 et 2028 (RAA 2026, Tableau n° 2
# p. 20 : −0,7 en 2027, −0,7 en 2028, −0,5 en 2029) — commentaire faux, corrigé.
# Arbitrage du mainteneur du 18/11/2026 : l'écart de production de 2025 du
# Gouvernement de septembre 2026, +0,2 % — avis du HCFP n° HCFP-2026-5 du
# 25/09/2026 sur les PLF et PLFSS 2027 (JORF du 02/10/2026), § 121 et
# tableau 17 ; mêmes valeurs dans les tableaux du RESF 2027 (fiche 7). Même
# source que le point de départ des prix de 2026 ; même règle que le taux
# d'emprunt : repris à chaque mise à jour de l'atterrissage. Le même tableau
# donne pour 2025 : Gouvernement +0,2, FMI −0,1, Rexecode −0,2, OFCE −0,4,
# OCDE −0,4, Commission −0,6 — le Gouvernement est le haut de la fourchette.
OUTPUT_GAP_INITIAL = 0.002  # +0,2 % — écart de production 2025, avis HCFP-2026-5, tableau 17 (Gouvernement)

# OUTPUT_GAP_RAPPEL (v0.6.7, B3 — arbitrage du mainteneur) : fraction de l'output
# gap (en NIVEAU) de fin d'année t−1 que la croissance de t corrige, soit une
# persistance de 1 − λ = 0,8 par an. Forme de l'équation d'output gap des
# modèles semi-structurels de projection du FMI : Berg, Karam & Laxton (2006),
# « Practical Model-Based Monetary Policy Analysis—A How-To Guide », IMF WP/06/81,
# éq. (1) ygap_t = β_ld·ygap_{t+1} + β_lag·ygap_{t−1} − β_RRgap·(RR−RR*)_{t−1} + …
# (ici λ = 1 − β_lag). La valeur 0,2 (persistance 0,8) est un CHOIX dans la
# fourchette β_lag 0,5-0,9 des auteurs (WP/06/80), arbitré puis confirmé le
# 07/10/2026 ; aucune source ne publie 0,8 pour la France : pas une estimation.
# Sans ce terme, un gap en niveau ne se refermait
# jamais : tout choc de demande devenait un écart permanent.
OUTPUT_GAP_RAPPEL = 0.2

# === RÉGIMES CONJONCTURELS — transition CONTINUE (v0.6.7, lot 3b) ===
# Chaque dépendance du moteur à la conjoncture (multiplicateur à la borne zéro
# des taux, hystérèses du chômage et du potentiel ; les facteurs récession /
# expansion des multiplicateurs, des dépenses en volume et de l'inflation sont
# retirés, arbitrages du mainteneur des 18, 22 et 23/11/2026) passe par un POIDS
# de régime w ∈ [0 ; 1] : rampe
# linéaire centrée sur le seuil historique (w = 0,5 au seuil), nulle à seuil − h,
# pleine à seuil + h (engine/_regimes.py). Jusqu'en v0.6.6 c'étaient des MARCHES :
# une variation infinitésimale d'un paramètre déplaçait la dette 2035 de 0,2 à
# 1,9 pt (scanner, tests/test_continuite_regimes_v067.py).
# Forme : modèles à transition lisse d'Auerbach & Gorodnichenko (2012),
# « Measuring the Output Responses to Fiscal Policy », AEJ: Economic Policy 4(2),
# 1-27, DOI 10.1257/pol.4.2.1 — « using regime-switching models, we find large
# differences in the size of spending multipliers in recessions and expansions »
# (résumé vérifié en ligne le 07/10/2026) ; leur STVAR (« smooth transition »)
# pondère les réponses des deux régimes par un poids F(z) continu de l'état. A&G
# emploient une logistique ; la rampe à support compact garde le régime NORMAL
# exactement neutre (poids nul au bit) et le plein régime exactement inchangé.
# Demi-largeurs = CHOIX déclarés, pas des estimations :
#  - ±1 pt sur l'output gap et l'écart de chômage (zone −3 % → −1 % autour du
#    seuil −2 % ; arbitrage de la session, 07/10/2026) ;
#  - ±0,5 pt sur la croissance : avec ±1 pt, la zone du seuil +2 % commencerait à
#    +1 % et engloberait la croissance NORMALE (0,9-1,2 % au statu quo) ;
#  - ±0,3 pt sur l'inflation : SANS LECTEUR depuis le 23/11/2026 (règle monétaire
#    du moteur retirée, engine/inflation.py, « RETIRÉ ») ; constante gardée en
#    attendant son retrait, aucun calcul ne la lit. Historique : elle étalait le
#    plancher accommodant de 0,8 % ; l'ancienne marche faisait REMONTER π de 0,80
#    à 1,04 % ; étalé sur ±0,2 pt la règle restait décroissante par endroits,
#    ±0,3 pt était la plus petite valeur ronde qui la gardait croissante avec
#    marge (pente minimale +0,15), la zone 0,5-1,1 % restant sous l'inflation la
#    plus basse du statu quo d'alors (1,34 %).
REGIME_DEMI_LARGEUR_ECART = 0.01
REGIME_DEMI_LARGEUR_CROISSANCE = 0.005
REGIME_DEMI_LARGEUR_INFLATION = 0.003

# === MULTIPLICATEURS BUDGÉTAIRES — recalibrage « central » (v0.6.7, arbitrage du mainteneur du 07/10/2026) ===
# Règle : chaque famille est calée sur la valeur CENTRALE de la littérature, mesurée
# dans le MOTEUR COMPLET (rappel vers le potentiel, Phillips, Okun, dette compris) :
# effet de NIVEAU sur le PIB réel, 4 ans après le début d'une impulsion PERMANENTE de
# 1 % du PIB (définition du FMI, WEO oct. 2014). Une famille déjà centrale ne bouge
# pas. Le choc d'investissement de calibrage (1 % du PIB permanent, levier éducation,
# statu quo) ne s'autofinance pas dans le banc de référence : multiplicateur cumulé
# × 0,51 < 1 — garde-fou sur ce choc, pas loi sur tout investissement (V2-06).
# Verrouillé par tests/test_multiplicateurs_centraux_v067.py (mesure dans le moteur).
# Sources vérifiées en ligne :
#  - FMI, WEO oct. 2014, ch. 3 « Is it time for an infrastructure push? » : +1 pt de
#    PIB d'investissement public → niveau de production +0,4 % la même année, +1,5 %
#    quatre ans après (économies avancées).
#  - Gechert S. (2015), « What fiscal policy is most effective? A meta-regression
#    analysis », Oxford Economic Papers 67(3), 553-580 (104 études) : dépenses
#    publiques ≈ 1, impôts et transferts 0,3 à 0,4 de moins, investissement public
#    ≈ +0,5 de plus.
#  - Ramey V. (2019), « Ten Years after the Financial Crisis », JEP 33(2), 89-114 :
#    « 0.6 to 1 for spending multipliers and −2 to −3 for tax change multipliers »
#    (États-Unis, chocs narratifs ; la fourchette fiscale n'est pas retenue comme
#    centrale pour la France, Gechert l'est).
# Investissement (lot 6, paramètres, arbitrage du mainteneur : le profil suit le tableau du FMI, source citée) : la
# cible porte sur le TOTAL (demande et canal d'offre) d'un levier de capital public, et sur tout le
# chemin H0 à H4 (H0 = année du choc) : FMI, WEO oct. 2014, ch. 3, tableau 3.4, colonne (1), p. 95
# (écarts-types 0,147 à 0,441 ; 17 économies avancées, 1985-2013 ; choc = erreur de prévision de
# l'investissement public, en part du PIB). Aucune estimation au-delà de quatre ans après le choc.
CHEMIN_CIBLE_INVESTISSEMENT = (0.457, 0.755, 1.035, 1.389, 1.539)
MULT_CIBLE_NIVEAU_4ANS = {
    'investissement': 1.5,   # WEO 2014 ch. 3, texte p. 82 (« 1.5 percent four years after ») ; Gechert ≈ 1 + 0,5.
                             # Lot 6 : valeur DOCUMENTAIRE, arrondi du dernier terme du chemin (1,539 → 1,5, comme
                             # le texte p. 82), relié par un test ; la cible opposable est le chemin complet
                             # CHEMIN_CIBLE_INVESTISSEMENT (tests/test_multiplicateurs_centraux_v067.py).
    'coupe_depenses': 0.8,   # Ramey 2019 : milieu de 0,6-1 (Gechert ≈ 1 : borne prudente) — sans facteur « confiance »
    'hausse_depenses': 0.8,  # = coupe (lot 5) : convention du mainteneur, pas d'asymétrie de signe retenue
                             # (même instrument, même coefficient ; Gechert 2015 ne teste pas le signe)
    'transferts': 0.65,      # Gechert 2015 : ≈ 1 − 0,35
    'remunerations_publiques': 0.65,  # = transferts (lot 5b, arbitrage du mainteneur) : entre QUEST 2010 (PIB
                             # privé 0,3, choc d'un an) et e-mod.fr 2017 (≈ 0,9 à 3 ans) ; profil par analogie
    'hausse_impots': 0.65,   # Gechert 2015 : ≈ 1 − 0,35
    'baisse_impots': 0.65,   # = hausse : aucune asymétrie de signe sourcée (cf. ci-dessous)
}
# Baisse d'impôts SYMÉTRIQUE de la hausse (v0.6.7, arbitrage du mainteneur : « pas prouvé = valeur
# centrale »). Jusqu'ici 0,7 × la hausse (« asymétrie hausse/baisse du moteur
# conservée (0,35/0,50) »), héritage sans source qui retirait 0,2 pt de PIB à 4 ans
# par point de PIB d'impôts rendu. Vérifié en ligne le 07/10/2026 : les études de
# référence (Romer & Romer 2010, Mertens & Ravn 2013, méta-analyse Gechert 2015)
# estiment UN coefficient pour les deux signes ; les seules estimations d'asymétrie
# se contredisent — États-Unis, la BAISSE l'emporte (Hussain & Malik 2016, JEDC 69 :
# « the output response to a tax increase is statistically insignificant, but output
# shows a significantly positive and permanent increase following a tax decrease » ;
# Jones, Olson & Wohar 2015, J. Macroeconomics 43, même sens) ; Royaume-Uni, la
# HAUSSE (Jones et al. : « tax cuts have no significant effect »). Pas d'asymétrie
# établie dans un sens : valeur centrale (METHODOLOGIE § Multiplicateurs). Verrouillé
# par tests/test_symetrie_impots_v067.py (rapport baisse/hausse à 4 ans, ±3 %).
# Coefficients d'impact k (FiscalMultipliers.base_multipliers) qui réalisent ces
# cibles dans le moteur, mesurés le 07/10/2026 (niveau à 4 ans avant → après) :
MULT_INVESTISSEMENT = 1.31    # inchangé à 1,2 jusqu'au lot 6 : 1,41 mesuré, cible 1,5 (−6 %, dans ±10 %).
                              # Lot 6 (release de paramètres, 16/11/2026) : l'impulsion agit dès l'année de
                              # son budget ; à 1,2, le niveau à 4 ans tombait à 1,29. Recalé par la sécante
                              # sur le banc de tests/test_multiplicateurs_centraux_v067.py pour retrouver
                              # le niveau d'avant le lot (1,4098 ; k = 1,3096 → 1,31), pas la cible 1,5 :
                              # le lot change le calendrier, pas les niveaux.
MULT_COUPE_DEPENSES = 0.811   # 0,60 → 0,81 (÷1,10 « confiance ») → 0,74 sans ce facteur : 0,58 → 0,80
                              # (0,7963 → 0,8004). k = 0,81/1,10 sans le facteur : 44 cas au bit.
                              # Lot 5 (15/11/2026) : vaut aussi pour une HAUSSE de dépense courante
                              # (nom historique) ; elle prenait MULT_TRANSFERTS (0,74 à 4 ans au
                              # banc, contre 0,79 pour la coupe). Valeur inchangée.
                              # Lot 6 (release de paramètres, 16/11/2026) : 0,74 → 0,811 (k = 0,8107),
                              # niveau à 4 ans de la coupe ramené à sa valeur d'avant le lot (0,794), le
                              # calendrier de l'impulsion l'ayant fait tomber à 0,720.
MULT_TRANSFERTS = 0.785       # 0,50 → 0,71 : 0,44 → 0,65 ; 0,71 → 0,688 (lot 1, release de paramètres,
                              # 15/11/2026) : le 0,71 était calé sur une relance 100 % transferts
                              # SOUS éviction ; éviction retirée, il donnait 0,672 (+3,4 %). Recalé par
                              # bissection sur le banc de tests/test_multiplicateurs_centraux_v067.py
                              # (0,6882) : hausse 0,650, coupe 0,650 à 4 ans. Un calage fait avant le
                              # retrait du terme d'effort de l'inflation (éviction seule neutralisée)
                              # donnait 0,684 ; sur l'état sans les trois mécanismes, 0,684 donne 0,646.
                              # Lot 6 (release de paramètres, 16/11/2026) : 0,688 → 0,785 (k = 0,7849),
                              # niveau à 4 ans ramené à 0,650 (0,563 après le calendrier de l'impulsion).
MULT_HAUSSE_IMPOTS = 0.674    # 0,50 → 0,615 : 0,52 → 0,65 ; lot 6 (release de paramètres, 16/11/2026) :
                              # 0,615 → 0,674 (k = 0,6739), niveau à 4 ans ramené à 0,646 (0,584 après le
                              # calendrier de l'impulsion)
MULT_BAISSE_IMPOTS = 0.674    # 0,35 → 0,455 → 0,63 → 0,615 (= k hausse) : 0,33 → 0,45 → 0,65 ;
                              # lot 6 : 0,674, toujours = k hausse (convention de symétrie, lot 1).
                              # Lot 1 (15/11/2026) : le 0,63 compensait l'éviction, qui ne
                              # frappait que les expansions ; éviction retirée, il donnait une
                              # baisse 3,6 % au-dessus de la hausse (test de symétrie à ±3 %
                              # rouge) : retour au coefficient de la hausse, conséquence
                              # mécanique du retrait (pas un recalage sur une nouvelle cible).
TAUX_PRELEVEMENTS_AUTOFINANCEMENT = 0.51  # recettes/PIB du moteur : seuil d'autofinancement = 1 / 0,51

# BCE_PLANCHER_ACCOMMODANT : SANS LECTEUR depuis le 23/11/2026 — la règle
# monétaire du moteur est retirée (arbitrage du mainteneur du 18/11/2026,
# engine/inflation.py, « RETIRÉ ») ; constante gardée en attendant son retrait,
# aucun calcul ne la lit. Historique : seuil bas de cette règle, pendant de
# BCE_CIBLE_INFLATION (seuil haut), nommé en v0.6.1 ; sous ce seuil le plancher
# tirait l'inflation vers la tendancielle, et en v0.6.0 il se déclenchait DÈS
# L'ANNÉE 1 du statu quo (0,725 % pré-garde → 0,95 % publiée). Le test qui
# vérifiait les deux garde-fous inertes en statu quo est remplacé
# (tests/test_phillips_v061.py : la règle n'a plus aucun lecteur).
BCE_PLANCHER_ACCOMMODANT = 0.008  # 0,8 % — seuil de la politique monétaire accommodante
# --- Dette et croissance : AUCUN lien direct modélisé (limite déclarée ;
# arbitrage du mainteneur du 23/11/2026). Le niveau de la dette ne freine ni la
# croissance effective ni la croissance potentielle ; la dette pèse sur le solde
# par la prime de taux (PRIME_TAUX_*) et par la charge d'intérêts. Raison : les
# sources ne donnent pas de coefficient établi, et le moteur n'en pose pas sans
# source. Heimberger, « Do Higher Public Debt Levels Reduce Economic Growth? »,
# wiiw WP 211 (2021), Journal of Economic Surveys 37(4), 2023, p. 1061-1089
# (méta-analyse de 826 estimations tirées de 48 études) : −0,14 point de
# croissance annuelle par +10 points de dette/PIB en moyenne brute, mais « we
# cannot reject a zero effect after correcting for publication bias », sans
# seuil universel. Kumar & Woo, « Public Debt and Growth », FMI WP/10/174
# (2010) : −0,15 à −0,2 point par +10 points de dette INITIALE dans les
# économies avancées (corrélation entre pays). Pescatori, Sandri & Simon,
# « Debt and Growth: Is There a Magic Threshold? », FMI, Working Paper du
# 13/02/2014 : « no evidence of any particular debt threshold », la trajectoire
# de la dette comptant autant que son niveau. Sever, « Government Debt and
# Growth: The Role of R&D », FMI WP/25/36 (2025) : effet par les branches
# intensives en recherche, aucun coefficient pour le PIB entier. Relevé :
# docs/plans/suite-backlog-2026-11/reglages-techniques/
# dette-croissance-sources-2026-11-23.md du dépôt parent. Garde :
# tests/test_trainee_dette_retiree.py.

# --- Éviction (« crowding-out ») : RETIRÉE au lot 1 des corrections d'équations
# (15/11/2026 ; arbitrage du mainteneur du 21/10/2026, « option C »). Ses trois
# constantes (seuil de dette 1,0 ; intensités 0,002 et 0,006, calibration v3.0
# déclarée SANS SOURCE) n'ont plus de lecteur. Reste le facteur ×0,95 des
# multiplicateurs au-delà de 110 % du PIB (simulator.py,
# FiscalMultipliers.adjustments['high_debt']) : dans tout le domaine publié la
# dette lue dépasse ce seuil, le facteur s'applique à tous les appels et il est
# absorbé par la calibration des MULT_* ci-dessus. Aucune réduction des
# multiplicateurs liée au niveau de dette n'est donc modélisée dans le domaine
# publié ; la dette agit par la prime de taux (PRIME_TAUX_*), et sur aucune
# croissance (bloc ci-dessus). Le facteur reste une marche à 110 %, inerte dans
# ce domaine : dette de modèle déclarée. Garde : tests/test_eviction_retiree.py.

# --- Croissance potentielle, année par année ---
# Prévision du Gouvernement (rapport annuel d'avancement 2026, « RAA », inchangée
# au projet de loi de finances pour 2027), telle que la reproduit le Haut Conseil
# des finances publiques : avis n° 2026-3, tableau 11, ligne « Gouvernement
# (RAA 26), 10 avr. » : 1,2 / 1,2 / 1,2 / 1,2 / 1,0 % de 2025 à 2029 (« Elle est de
# 1,2 % par an (1,0 % en 2029, Tableau 11) ») ; avis n° 2026-5, tableau 17, ligne
# « Gouvernement, 18 sept » : 1,2 / 1,2 / 1,2 / 1,2 / 1,0 / 1,0 % de 2025 à 2030
# (docs/plans/veille-2026-11-24/projections/hcfp_2026-3_raa2026.txt, l. 1151-1166,
# et hcfp_2026-5_plf2027.txt, l. 2061-2078, du dépôt parent ; relus le 26/11/2026).
# La mission Jaravel/Ragot/Tavernier/Valla (07/2026) la reprend pour 2027 à 2029 :
# « la prévision de croissance potentielle du rapport annuel d'avancement (RAA)
# pour 2026 est de 1,2 % en 2027 et 2028, puis 1,0 % à partir de 2029 […] La
# mission juge plausible ce scénario » ; au-delà, « en prolongeant au-delà de 2029
# les hypothèses du RAA » (docs/plans/suite-backlog-2026-11/sources-rythmes-base/
# pdf/mission.txt du dépôt parent, l. 389-394 et 1169-1170 ; arbitrage du
# mainteneur du 23/11/2026). Le tendanciel suit ce profil : 1,2 % de 2025 à 2028,
# 1,0 % dès 2029 et ensuite. Jusqu'au 26/11/2026, le moteur gardait 1,1 % pour 2025
# et 2026 en écrivant la source muette sur ces années ; elle donne 1,2 %.
# Le tendanciel d'entrée (base_params, publié pour 2025, consommé en 2026) est une
# seule valeur : celle de 2026, égale à celle de 2025 dans la source (garde :
# tests/test_croissance_potentielle_raa.py). Le potentiel total du moteur
# (croissance_potentielle_totale()) = tendanciel + offre structurelle + offre de
# travail, ces deux dernières nulles au statu quo. Calé sur rien d'autre : le
# corridor de la mission qui en résulte (tests/test_calibration_mission_v060.py)
# est publié tel quel (METHODOLOGIE).
CROISSANCE_POTENTIELLE_MISSION = 0.011  # moyenne 2027-2030 de la prévision du RAA 2026 (seuils d'hystérèse ci-dessous)
CROISSANCE_POTENTIELLE_RAA_2026 = {2025: 0.012, 2026: 0.012, 2027: 0.012, 2028: 0.012,
                                   2029: 0.010}  # puis la dernière valeur
CROISSANCE_POTENTIELLE = CROISSANCE_POTENTIELLE_RAA_2026[2026]  # tendanciel d'entrée (2025 et 2026) : 1,2 %


def croissance_potentielle_de_l_annee(annee: int) -> float:
    """Tendanciel de la prévision pour l'année civile ``annee`` :
    CROISSANCE_POTENTIELLE avant la première année de la prévision, sa valeur de
    l'année ensuite, sa dernière valeur au-delà (prolongement de la mission)."""
    premiere, derniere = min(CROISSANCE_POTENTIELLE_RAA_2026), max(CROISSANCE_POTENTIELLE_RAA_2026)
    if annee < premiere:
        return CROISSANCE_POTENTIELLE
    return CROISSANCE_POTENTIELLE_RAA_2026[min(annee, derniere)]



# Bornes de l'hystérèse du tendanciel, RELATIVES à sa valeur de départ décalée du
# profil de l'année (croissance_potentielle_de_l_annee) : −0,4 / +0,1 point, soit
# [0,8 ; 1,3 %] pour un tendanciel de 1,2 %. Absolues, elles
# rendraient l'hystérèse POSITIVE impossible dès qu'un tendanciel de départ
# dépasse le plafond, tout en laissant la négative : asymétrie défavorable aux
# seuls programmes expansifs.
HYSTERESE_POTENTIEL_MARGE_BASSE = 0.004
HYSTERESE_POTENTIEL_MARGE_HAUTE = 0.001
# Hystérèses lues sur la croissance CYCLIQUE (v0.6.7, lot 3b) : écart de la
# croissance au potentiel TOTAL, comme la loi d'Okun depuis la correction I6.
# Lues sur le NIVEAU de croissance, elles compteraient la croissance d'OFFRE comme
# un boom : un choc d'offre (bonus au-dessus du tendanciel) ferait baisser le
# chômage (propriété P1, tests/test_okun_potentiel_v061.py).
# Seuils historiques en croissance (chômage −1,5 / +2,0 % ; potentiel ±2,0 %)
# ré-exprimés en écart à la moyenne 2027-2030 de la prévision officielle (1,1 %,
# CROISSANCE_POTENTIELLE_MISSION) : identiques en valeur pour une économie qui croît
# de 1,1 %. Le tendanciel de 2025 et 2026 (1,2 %) ne les déplace pas.
HYSTERESE_CHOMAGE_ECART_BAS = -0.015 - CROISSANCE_POTENTIELLE_MISSION    # −2,6 pts
HYSTERESE_CHOMAGE_ECART_HAUT = 0.020 - CROISSANCE_POTENTIELLE_MISSION    # +0,9 pt
HYSTERESE_POTENTIEL_ECART_BAS = -0.020 - CROISSANCE_POTENTIELLE_MISSION  # −3,1 pts
HYSTERESE_POTENTIEL_ECART_HAUT = 0.020 - CROISSANCE_POTENTIELLE_MISSION  # +0,9 pt
CROISSANCE_2025 = 0.008  # +0,8 % en volume — INSEE Première n° 2105, 29/05/2026 (comptes de la Nation 2025 ; même publication que le déflateur INFLATION_BASE, appariement obligatoire)

# === FISCAL PARAMETERS ===
# v0.6.0 (audit externe 08/2026, constat 1) : TAUX_INTERET_BASE ne sert PLUS de
# taux marginal — il n'amorce que le taux moyen du STOCK hérité (~1,9 %, charge
# 2025 ≈ 64,7 Md€ / 3 457 Md€). Le taux marginal des émissions nouvelles est
# reconstruit ci-dessous : ancre zone euro + spread France piloté par la
# simulation (dette, effort). Recalé en calibration sur le corridor de la
# mission Jaravel/Ragot/Tavernier/Valla (IGF, 07/2026) : taux apparent
# 2,2 % → 3,1 % (2026-2030), charge 78 → 124 Md€.
TAUX_INTERET_BASE = 0.0200  # amorce 2026 du taux moyen du stock hérité, périmètre
                            # TOUTES APU — recalée v0.6.0 sur le taux apparent 2026
                            # de la mission Jaravel/Ragot/Tavernier/Valla (2,2 %,
                            # Tableau 6) : blend 84,1 % × 2,00 + 15,9 % × taux marginal
                            # (repricing linéaire demi-vie 4 ans, cf. engine/debt.py)
                            # ≈ 2,23 % au calage d'août 2026 (3,47 %), ≈ 2,26 % depuis
                            # la mise à jour de novembre 2026 (3,64 %) ; amorce non recalée. Distinct du taux moyen 2025 périmètre ÉTAT
                            # (~1,87 % = 64,7 Md€ / 3 457 Md€, Cour des comptes) :
                            # le périmètre APU intègre des dettes plus chères
                            # (Cades, hôpitaux, locales).

# --- Taux marginal v0.6.0 : ancre + spread -------------------------------
# Architecture : toute la littérature estime l'effet de la dette sur le SPREAD,
# jamais sur le taux total. Le moteur ne prévoit pas la politique monétaire :
# l'ancre zone euro est une constante exogène datée (choix de design assumé).
ANCRE_TAUX_ZONE_EURO = 0.0282  # calage 08/2026 (Bund 10 ans 3,24 % − 59 pb de coin de maturité = 2,65 %) + 17 pb : lecture 1, la hausse de la mesure AFT portée par l'ancre
# Point d'ancrage OBSERVÉ : « Taux Moyen Pondéré OAT (moyenne des émissions
# annuelles 2026) », 3,64 % au 31/10/2026 (AFT, chiffres clefs de
# https://www.aft.gouv.fr/fr, relu le 17/11/2026), lu au ratio de dette 117,6 %.
# Seule la SOMME ancre + écart est mesurée ; leur partage est une construction
# (aucune source ne le publie, cf. METHODOLOGIE § Taux). Règle : à chaque version
# du moteur, reprendre le dernier chiffre publié de cette même mesure — garde :
# tests/test_taux_reference_aft.py.
SPREAD_ANCRAGE_DETTE = 1.176
SPREAD_ANCRAGE = 0.0082
# Pentes du spread, en fraction de taux par point de dette/PIB (1 pt = 0.01) :
# 2 pb/pt sous 90 % · 3 pb/pt au-delà, à tout niveau de dette : la forme
# linéaire de Pamies, Carnot et Patarau 2021 (Commission européenne, DP 141,
# tableau 1 : 2,91 pb), convergente avec Laubach 2009, Baldacci-Kumar 2010 et
# Gruber-Kamin 2010 ; les scénarios centraux des projections officielles
# (Gouvernement, Commission européenne, Haut-commissariat à la Stratégie et au
# Plan) ne font pas monter les taux avec la dette (arbitrage du mainteneur du
# 24/11/2026). Limite déclarée (METHODOLOGIE § Taux) : les formes non linéaires
# de la même étude donnent davantage au-delà de 90 % (quadratique : 4,4 pb à
# 120 %, 6,2 à 150 % ; par palier : 5,7), et la Commission, dans le scénario de
# tension financière d'un an de son Debt Sustainability Monitor 2025, retient
# avec cette étude 0,06 point de prime par point de dette au-dessus de 90 %.
SPREAD_PENTE_SOUS_90 = 0.0002
SPREAD_PENTE_AU_DELA_90 = 0.0003
# Plafond absolu de stress (borne, pas une prévision). Ancrage épisode :
# Portugal 2011 (spread 459 pb). Avec 3 pb/pt, la courbe sans effort ne
# l'atteint qu'au-delà de 260 % de dette (au-delà de 240 % avec la pénalité
# d'effort maximale).
TAUX_PLAFOND_ABSOLU = 0.080

# --- Prime de taux sur l'effort budgétaire ------------------------------
# NB sémantique (revue adverse 24/08) : `effort_budgetaire` est un NIVEAU
# d'effort vs baseline, pas un flux annuel — le cumul partiel avec le
# déplacement le long de la courbe de dette est BORNÉ par les caps ci-dessous
# (choix assumé, documenté METHODOLOGIE § Taux).
# 20 pb par point de PIB d'effort — FMI WEO oct. 2010 ch. 3 ; Furceri,
# Goncalves & Li 2025 (20-30 pb) ; Laubach 2009 (25 pb) ; vécu France
# 2024-2026 : 15-21 pb/pt (OMFIF). Symétrique JUSQU'AUX PLAFONDS (caps
# asymétriques : remise −40 pb, mission ; pénalité +60 pb), amplifiée par
# la dette au-delà de 90 % (ACL,
# BCE WP 411 : non-linéarité de la dette, la forme est sourcée, la
# paramétrisation est un choix). Falaise +100 pb v0.5.1 SUPPRIMÉE : aucune source
# pour un saut à un seuil d'effort donné (cf. engine/debt.py, motif mis à jour en
# 11/2026 — l'ancien « +21 pb de spread 2024-2026 » est dépassé par l'automne 2026).
PRIME_TAUX_PAR_PT_EFFORT = 0.0020
PRIME_TAUX_SEUIL_DETTE = 0.90
PRIME_TAUX_PENTE_DETTE = 1.00
PRIME_TAUX_CAP_MALUS = 0.0060   # ~2× le pic France 2024-2026 (32 pb, OMFIF)
# Plafond de la REMISE : mission Jaravel/Ragot/Tavernier/Valla (07/2026), encadré 4 :
# « La mission pose l'hypothèse favorable que l'engagement dans une stratégie de
# consolidation pourrait conduire à une baisse des taux de l'ordre de 0,4 %, à 3,3 % »
# (docs/plans/suite-backlog-2026-11/sources-rythmes-base/pdf/mission.txt du dépôt
# parent, l. 1160-1164 ; arbitrage du mainteneur du 23/11/2026). La pénalité (60 pb),
# la pente et l'amplification par la dette sont des choix du moteur, à part.
PRIME_TAUX_CAP_BONUS = 0.0040   # 40 pb

# Semi-élasticité du solde public au PIB — constante de CONTRÔLE, pas de calcul.
# Le moteur la produit par CONSTRUCTION (ELASTICITE_PO_PIB = 1,0 + dépenses
# chômage indexées sur le taux de chômage) ; le test-propriété
# tests/test_asymetries_v060.py vérifie qu'elle ressort dans [0,50 ; 0,60].
# Sources : FIPECO/Ecalle (0,55) ; OCDE ECO/WKP(2020)44 (0,5 moyenne, 0,66 max) ;
# CE Mourre, Poissonnier & Lausegger DP 098 (2019). Les « stabilisateurs » en
# escalier ajoutés au TAUX DE CROISSANCE (v0.5.1) étaient une erreur de nature
# et un triple comptage — supprimés en v0.6.0 (audit 08/2026, constat 3).
SEMI_ELASTICITE_SOLDE_PIB_FRANCE = 0.55

# Coût complet chargé d'un agent public (masse salariale FP 330 Md€ / 5,5 M
# d'agents — DGAFP 2024, INSEE 2024). SOURCE UNIQUE v0.6.0 : les deux handlers
# fonction publique (réforme ET effectifs) valorisent un poste au même coût ;
# v0.5.1 utilisait 40 k€ dans l'un et 60 k€ dans l'autre sans périmètre
# documenté (audit 08/2026, constat 4). En euros 2025 : les deux handlers
# l'expriment en euros de l'année par l'indice de prix des dépenses du moteur
# (v0.6.7 — figé, il valorisait un poste 60 k€ en 2035 comme en 2026).
COUT_MOYEN_AGENT_FP_EUR = 60000
# Départs naturels annuels dans la fonction publique (retraites) — le vivier
# UNIQUE dans lequel puisent le non-remplacement de la réforme de l'État et le
# curseur effectifs (anti-double-comptage v0.6.0 : l'objectif d'effectifs est
# servi d'abord par les non-remplacements que la réforme réalise déjà).
DEPARTS_ANNUELS_FP = 157000
# Taux maximal de non-remplacement de ces départs, PARTAGÉ par la réforme de
# l'État et le curseur effectifs (v0.6.7, réfutation des handlers) : celui de la
# réforme à son intensité maximale (20 : 50 % + 10 × 1,7 point, cf.
# handlers/efficience.py). Le curseur ne peut pas faire ce que la réforme ne peut
# pas — réforme + curseur ≤ ce taux × les départs cumulés depuis la première
# cohorte. Valeur de construction du moteur, pas une estimation sourcée (repère :
# la RGPP 2007-2012 visait un départ sur deux, 50 %).
FP_TAUX_NON_REMPLACEMENT_MAX = 0.67

# Constantes RETIRÉES par la refonte « assemblage temporel » (2026-06,
# cf. docs/plans/refonte-annee1-assemblage.md du repo parent) :
# - AMORCAGE_DEPENSES_Y1 (ex-0.009) : taux exogène de la « bridging year » 2026.
#   Supprimée AVEC le régime spécial année 1 : la récurrence unique chaînée
#   (engine/expenditures.py) applique le tendanciel par catégorie dès Y1 —
#   aucune institution (CBO/OBR/DG Trésor) n'a d'année 1 à mécanique spéciale.
#   NE PAS réintroduire : tout taux Y1 exogène posé sur une formule non chaînée
#   est jeté au passage à Y2 (cause racine n°2 du diagnostic 2026-06-10).
# - EROSION_RECETTES (ex-0.002, « CPO 2023 ») : érosion forfaitaire globale qui
#   rendait l'élasticité PO/PIB de facto 0,933. Remplacée par
#   ELASTICITE_PO_PIB = 1.0 ci-dessous ; une érosion réelle se modélise PAR
#   TAXE (mesure explicite), jamais en taux global.

# === CIBLE D'INFLATION BCE ===
# SANS LECTEUR depuis le 23/11/2026 : le rappel monétaire du moteur est retiré
# (arbitrage du mainteneur du 18/11/2026, engine/inflation.py, « RETIRÉ ») ;
# constante gardée en attendant son retrait, aucun calcul ne la lit. Source de la
# valeur : cible symétrique 2 % de la BCE (revue stratégique 2021), qui porte sur
# l'inflation de la zone euro. Historique : jusqu'à v0.9.1, seuil et point
# d'ancrage du rappel (au-dessus, blend 50/50 vers la cible) ; refonte 2026-06 :
# garde-fou de surchauffe (l'ancien seuil 2,3 % en faisait un thermostat).
BCE_CIBLE_INFLATION = 0.020

# === ÉLASTICITÉ DES PRÉLÈVEMENTS OBLIGATOIRES AU PIB NOMINAL ===
# HCFP note 2023-01 (séries 2002-2022) : élasticité observée 1,01-1,07, non
# significativement différente de 1 ; convention CBO/OBR/DG Trésor = 1,0 à
# politique inchangée. Consommée par engine/revenues.py (refonte 2026-06).
ELASTICITE_PO_PIB = 1.0


# Constantes retirées 2026-05-17 (audit pré-open-source) : RETIREMENT,
# HEALTH REFORM POTENTIAL, PHASING COEFFICIENTS, FISCAL MULTIPLIERS —
# 0 consommateur (valeurs ré-hardcodées dans les handlers concernés avec
# leurs propres sources). Drift documentaire supprimé. Si un besoin de
# source unique émerge, recâbler côté handler (chantier dédié, golden
# master à régénérer), ne pas réintroduire une constante orpheline.

# === COEFFICIENTS NICHES SOCIALES TGE ===
# IMPORTANT — Pourquoi ces coefficients sont à 0 :
# Test runtime de calibration (mai 2026) : la cible Bozio-Wasmer 2024 (138k emplois pour
# suppression 60 Md€ ≈ +0.48 pt chômage) est ATTEINTE uniquement par le multiplicateur
# fiscal du moteur (cascade : +recettes → -croissance → +chômage via Okun β=0.35).
# Suppression 60 Md€ → -140 630 emplois Y10 mesuré (vs 138k cible) sans coefficient direct.
# Avec coefficient direct 0.008/Md€, l'effet était amplifié ×9 à 95× (double-comptage).
# Conclusion : aucun signal direct nécessaire. Constantes conservées à 0 pour traçabilité
# de la décision et possibilité de réactiver si la modélisation du multiplicateur évolue.
COEFF_CHOMAGE_NICHES_SOCIALES_TGE = 0.0
# (COEFF_PA_NICHES_SOCIALES_TGE, à 0, supprimée en v0.6.8 : un impôt sur les
# entreprises n'a plus aucun canal direct vers le pouvoir d'achat, engine/rdb.py.)

# === COEFFICIENTS COMPÉTITIVITÉ TGE (DG Trésor 2019, OCDE 2024) ===
# Impact one-time sur indice compétitivité par Md€ supprimé.
COEFF_COMPETITIVITE_NICHES_FISCALES_TGE = 0.015
COEFF_COMPETITIVITE_NICHES_SOCIALES_TGE = 0.020  # Symétrique inverse cotisations patronales
COEFF_COMPETITIVITE_SUBVENTIONS_TGE = 0.008

# === ELASTICITE REVENU IMPOSABLE — Saez-Diamond 2011 ===
# ETI sur tranche supérieure IR (Lehmann-Sicsic IPP 2020 : 0.20-0.30, médian 0.25).
ETI_TRANCHE_SUPERIEURE = 0.25

# === ANNÉE DE DÉPART DES POLITIQUES SIMULÉES ===
# Première année d'application des mesures (Y1). Hardcodée auparavant en
# `year_start = 2026` dans chaque handler — centralisée ici pour qu'un
# changement d'horizon (ex. campagne active 2027) ne soit pas un grep-replace.
POLICY_START_YEAR = 2026

# === PLAFOND DE L'IMPACT TOTAL DES MESURES (FMI 2010) ===
# Seuil sur la somme des |Δ dépenses| + |Δ recettes| de toutes les mesures
# d'une année, rapportée au PIB, mesurée dans les deux modes
# (engine/orchestrator.py, apply_measures) et publiée dans
# `cadre.plafond_total` (années au-delà, impact maximal). Au-delà, l'effet
# dépend de PLAFOND_TOTAL_MODE (bloc RELEASE E — W1) : 'avertissement'
# (défaut, décision D6 du mainteneur du 12/11/2026) n'en réduit aucun et émet
# un avis (seuil d'avertissement) ; 'reduction' (comportement v0.7.2, toujours
# disponible) réduit tous les impacts au prorata. Porte sur les écarts au
# DÉFAUT du moteur. Valeur
# INCHANGÉE depuis v4 (littéral 0.10 jusqu'en v0.7.0) ; nommée ici pour que le
# calcul et le bloc `cadre.plafond_total` lisent la même source.
PLAFOND_IMPACT_TOTAL_PIB = 0.10

# Domaine de validité de la croissance réelle annuelle (engine/growth.py,
# calculate_growth) : bornes de validité des multiplicateurs linéaires.
# Valeurs INCHANGÉES (littéraux jusqu'à la release E) ; noms conservés (contrat
# du bloc cadre.filet_croissance). Plus d'écrêtage depuis l'arbitrage du
# mainteneur du 16/11/2026 (aucune source ne le fondait) : une croissance hors
# du domaine est publiée telle quelle et un avis la signale (contre-vérification
# adverse m6) ; il n'invalide pas le rapport.
CROISSANCE_FILET_MIN = -0.035
CROISSANCE_FILET_MAX = 0.025

# === CONJONCTURE OBSERVÉE (v0.6.9) — tables par année calendaire, VIDES ===
# Pourquoi : la croissance de l'année part du potentiel et y revient (rappel
# OUTPUT_GAP_RAPPEL) ; aucun terme ne représente un choc DÉJÀ CONSTATÉ par la
# statistique publique (le cas qui motive la case est la croissance 2026 ; écarts
# et sources : plan cité ci-dessous, § 1 et § 3). Le seul réglage existant capable
# de faire tomber une année à la croissance observée serait un écart de production
# absurde. D'où une case explicite, identique pour tous les scénarios, publiée et
# sourcée année par année.
# v0.6.9 livre le MÉCANISME seul (sortie bit-identique, golden masters
# inchangés) ; les valeurs, sourcées INSEE/HCFP, sont une release distincte.
# Plan : docs/plans/v069-recalage-macro-2026.md du dépôt parent, § 4.
#
# CHOCS_DEMANDE_OBSERVES[année] : points de croissance (fraction : −0,0076 =
# −0,76 pt) AJOUTÉS à la croissance de l'année par l'orchestrateur, après
# calculate_growth et avant tous ses lecteurs (PIB, Okun, recettes, écart de
# production, hystérèse du potentiel). Choc de DEMANDE : il ouvre un écart de
# production que la Phillips lit l'année suivante, comme tout choc de demande ;
# il n'est ni une impulsion budgétaire (aucun multiplicateur) ni un choc
# d'offre (le potentiel n'est touché que par l'hystérèse, qui lit la croissance
# cyclique). Il n'est pas écrêté par le filet [−3,5 % ; +2,5 %] de la croissance
# modélisée : c'est une donnée observée, pas une sortie du modèle.
# COIN_PRIX_CONSOMMATION[année] : prix de la consommation des ménages − prix du
# PIB (fraction), CUMULÉ en niveau (le coin d'une année reste acquis ensuite) :
# P_t = déflateur × coin fiscal × Π_{y ≤ t}(1 + coin_y). Il ne touche QUE le
# prix de l'indice de pouvoir d'achat (engine/rdb.py) : termes de l'échange,
# hausse de prix IMPORTÉS que le déflateur du PIB ne contient pas. Déflateur,
# recettes, dépenses indexées, dette, Gini et compétitivité n'y voient rien.
CHOCS_DEMANDE_OBSERVES: dict[int, float] = {}
COIN_PRIX_CONSOMMATION: dict[int, float] = {}
# Horizon des clés : années SIMULÉES servies par l'API (2025 est l'année de
# base, un réalisé). Littéral : la limite de l'API (PERIODS_MAX = 10) vit dans
# api.py, qui importe ce module — il n'existe pas de constante d'horizon du
# moteur dont le dériver. Couplage aux deux sources vérifié en CI
# (tests/test_conjoncture_observee_v069.py).
CONJONCTURE_PREMIERE_ANNEE = POLICY_START_YEAR
CONJONCTURE_DERNIERE_ANNEE = 2035
# Domaine du MÉCANISME, pas une calibration : |valeur| ≤ 0,03 (3 points de
# croissance par an, 3 points de prix). Le choc observé n'est jamais écrêté,
# mais le modèle qui le reçoit a des filets qui, eux, mordent en silence
# (valid reste vrai) : mesuré le 14/10/2026 sur les dix scénarios publiés et le
# statu quo, un choc d'une seule année, ±A, chaque année 2026-2035 (220 cas),
# et un coin ±A chaque année : à ±0,10, le filet de croissance [−3,5 % ; +2,5 %]
# (rebond tronqué alors que le choc ne l'est pas), les filets du chômage
# (plancher et plafond) et le plancher d'inflation écrêtent dans 136 cas, et un
# coin de ±0,10 par an porte l'indice de pouvoir d'achat 2035 vers 41 ou 306 ;
# à ±0,03, aucune borne de sortie ne mord, seul le filet de
# croissance, sur le rebond de l'année suivante d'un choc NÉGATIF, pour des
# programmes déjà proches du plafond de +2,5 % (7 cas ; 1 à −0,01 ; aucun à
# ±0,0076). Une valeur livrée est donc vérifiée par test (aucun filet
# supplémentaire sous les tables livrées). Conséquence assumée : un choc de
# l'ampleur de 2020 n'est PAS encodable tel quel dans cette case. La garde
# attrape aussi l'erreur d'unité (−0,76 écrit pour −0,0076 : effet × 100).
CONJONCTURE_AMPLITUDE_MAX = 0.03


def valider_table_conjoncture(nom: str, table: object) -> None:
    """Lève ``ValueError`` si ``table`` n'est pas un dict {année simulée : nombre
    fini dans le domaine du mécanisme}. Appelée à l'import (ci-dessous) et par
    ``conjoncture_observee`` à chaque simulation (un dict reste mutable) : zéro
    échec silencieux, une table fautive ne s'applique jamais en partie.
    ``raise`` et non ``assert`` : ``python -O`` strip les asserts."""
    if type(table) is not dict:
        raise ValueError(f"{nom} : dict {{année: valeur}} attendu, reçu {type(table).__name__}")
    for annee, valeur in table.items():
        if isinstance(annee, bool) or not isinstance(annee, numbers.Integral):
            raise ValueError(f"{nom} : clé {annee!r} non entière (année calendaire attendue)")
        if not CONJONCTURE_PREMIERE_ANNEE <= annee <= CONJONCTURE_DERNIERE_ANNEE:
            raise ValueError(
                f"{nom}[{annee}] : hors horizon des années simulées "
                f"[{CONJONCTURE_PREMIERE_ANNEE} ; {CONJONCTURE_DERNIERE_ANNEE}]")
        if isinstance(valeur, bool) or not isinstance(valeur, numbers.Real):
            raise ValueError(f"{nom}[{annee}] = {valeur!r} : nombre attendu")
        if not math.isfinite(valeur):
            raise ValueError(f"{nom}[{annee}] = {valeur!r} : valeur non finie")
        if abs(valeur) > CONJONCTURE_AMPLITUDE_MAX:
            raise ValueError(
                f"{nom}[{annee}] = {valeur!r} : hors du domaine du mécanisme "
                f"(±{CONJONCTURE_AMPLITUDE_MAX} : au-delà, les filets du modèle écrêtent "
                f"en silence ; erreur d'unité ? fraction attendue, −0,0076 pour −0,76 pt)")


class ConjonctureObservee(NamedTuple):
    """Tables qu'applique UNE simulation (copies validées). Les champs portent
    les noms des tables de ce module : c'est la SEULE liste de ces noms (garde
    d'import, accesseur, messages, tests) — l'orchestrateur y accède par
    attribut, une faute de frappe lève au lieu d'ignorer la table."""
    CHOCS_DEMANDE_OBSERVES: dict[int, float]
    COIN_PRIX_CONSOMMATION: dict[int, float]


def conjoncture_observee() -> ConjonctureObservee:
    """Tables que la simulation applique : relues dans CE module à l'appel (une
    table remplacée en test ou par un recalage est bien celle appliquée, jamais
    une liaison périmée ignorée), revalidées (un dict reste mutable après la
    garde d'import), copiées et normalisées en {int: float} (une simulation
    applique une table figée).

    Une table devenue invalide APRÈS l'import est un défaut du serveur, pas une
    entrée de l'appelant : ``RuntimeError`` — l'API répond 500 et journalise une
    ERROR (remontée Sentry) —, jamais ``ValueError``, qu'elle traduit en 422
    « paramètres invalides » avec un simple WARNING."""
    copies = {}
    for nom in ConjonctureObservee._fields:
        table = globals()[nom]
        try:
            valider_table_conjoncture(nom, table)
        except ValueError as e:
            raise RuntimeError(f"Table de conjoncture invalide après l'import (défaut "
                               f"du serveur, pas de l'appelant) : {e}") from e
        copies[nom] = {int(annee): float(valeur) for annee, valeur in table.items()}
    return ConjonctureObservee(**copies)


for _nom in ConjonctureObservee._fields:
    valider_table_conjoncture(_nom, globals()[_nom])
del _nom

# === FLAGS INTERNES (sentinelles dans dict d'impact) ===
# Marque les mesures dont le handler a raise — détecté par golden master / tests stricts
# pour éviter qu'une régression silencieuse ne passe quand la mesure était à default.
HANDLER_FAILED_KEY = '_handler_failed'

# === FILET DE PLAUSIBILITÉ DU TAUX DE CHÔMAGE ===
# Bornes de bout de course de `UnemploymentMixin.calculate_unemployment` : elles
# ne CALIBRENT rien (aucune trajectoire livrée ne les approche — vérifié en CI
# scénario par scénario, cf. tests/test_cloture_revue_lot3.py), elles évitent
# qu'un enchaînement d'entrées aberrantes ne publie un taux hors du plausible.
# Littéraux inline depuis la v0.4 ; nommées en v0.6.1 parce que la correction
# de la rétraction de la bosse seniors les lit DEUX fois — un clip qui mord
# doit être mesurable des deux côtés, sinon l'écart n'est pas réconciliable.
CHOMAGE_CLIP_MIN = 0.04
CHOMAGE_CLIP_MAX = 0.12

# === DOMAINES LÉGITIMES DES PARAMÈTRES D'INTENSITÉ (Lot C Item 1) ===
# Garde-fou scénario/API : le slider frontend borne déjà l'utilisateur ;
# ce registre protège les entrées HORS-UI (scénarios, API, config) qui
# n'ont AUCUN clamp backend. Domaines vérifiés sur le code handler
# (1 explorateur + 3 agents adverses, 2026-05-17 — cf.
# docs/MINI_DESIGN_ITEM1_BORNE_INTENSITE.md §2).
#   fiscalite_patrimoine : delta = bloc (63,0 Md€ en 2025, qui suit le PIB) × intensite ; docstring
#     "-0.3 = baisse 30%, 0 = statu quo, +0.3 = hausse 30%"
#     (handlers/fiscalite_menages.py::_apply_fiscalite_patrimoine,
#      clamp historique de défense en profondeur conservé dans la fonction).
#   optimisation_dette / isf_climatique / taxe_superprofits /
#     exonerations_salaires : intensité fractionnaire [0,1]
#     (0 = inactif, 1 = plein effet ; aucun clamp backend).
# v0.6.3 : plus AUCUNE exclusion pour bimodalité — les lectures bimodales de
# fraude_sociale ET fraude_fiscale (∈[0,1] = intensité, >1 = Md€ legacy) sont
# supprimées des handlers (discontinuités à effort = 1,0 : +1,56 Md€/an côté
# social, −29 Md€ de recettes côté fiscal) ; les deux leviers sont bornés par
# PARAM_DOMAINS ci-dessous.
INTENSITE_DOMAINS = {
    'optimisation_dette': (0.0, 1.0),
    'isf_climatique': (0.0, 1.0),
    'taxe_superprofits': (0.0, 1.0),
    'exonerations_salaires': (0.0, 1.0),
    'fiscalite_patrimoine': (-0.3, 0.3),
}

# === DOMAINES LÉGITIMES DES PARAMÈTRES NOMMÉS (revue 2026-08-04) ===
# Même philosophie qu'INTENSITE_DOMAINS, clé (measure_id, param) : couvre les
# handlers SYMÉTRISÉS (retraites, prestations), où l'arithmétique uniforme a
# remplacé les if/elif directionnels qui neutralisaient un NaN par accident
# (comparaisons False → terme sauté). Sans ce registre, un NaN hors-UI
# empoisonne toute la trajectoire sans un signal, et une valeur aberrante
# (indexation=-10) déplace la dette de 21 pts en silence. Domaines = union
# des bornes UI (leverMeta.js) et des scénarios publiés. Extension complète
# aux autres params nommés = chantier « contrat de params » (Item 2), différé.
#
# ÉTAGE 1 / ÉTAGE 2 (clôture revue adverse, 2026-08-26). Ce registre est
# l'étage 2 — les BORNES. L'étage 1, la FINITUDE, ne dépend PLUS de lui :
# `engine/_param_domain.py::_refuser_non_finis` refuse NaN/±inf sur tout
# paramètre numérique de toute mesure, au registre ou non. Il le fallait :
# tant que la porte ne regardait les valeurs que pour les leviers listés ici,
# un NaN sur `csg.taux` ou `collectivites.dotation` rendait déficit et dette
# `nan` sur tout l'horizon publié SANS exception, même sous BUDGETLAB_STRICT.
#
# Les deux paramètres que le lot 9 a rendus PORTEURS (le scénario de référence
# les pose désormais hors défaut) entrent donc ici, avec les bornes que
# `policy_measures.json` publie déjà pour eux — source unique, vérifiée par
# `test_les_bornes_declarees_sont_celles_du_registre_public`.
# `fraude_sociale` ET `fraude_fiscale` ENTRENT au registre (v0.6.3) :
# bimodalité supprimée des deux handlers, effort = intensité pure ∈ [0;1]
# (union UI + scénarios publiés, efforts encodés 0 à 1,0 des deux côtés).
# Domaine du taux de remplacement, nommé UNE fois (revue passe 1 v0.6.4 : le
# couple 0,45/0,80 était dupliqué entre l'entrée `taux_remplacement` et la
# dérivation du domaine `montant`, un littéral de dict ne pouvant pas
# s'auto-référencer).
# Release E (revue adverse) : la borne basse est portée à un budget chômage de
# 24,85 Md€ en montant (valeur à encoder d'un programme, release de paramètres ;
# règle « domaine = union UI + valeurs à encoder »). Le montant n'est qu'une
# autre écriture du taux (montant = base × taux / 60 %, modes exclusifs) : la
# borne basse du TAUX est dérivée de celle du montant (≈ 40,7 %), pour que les
# deux écritures couvrent la même plage ; celle du montant est posée telle
# quelle (une dérivation aller-retour en flottant pourrait la placer à
# 24,850000000000001 et écrêter la valeur demandée). Borne haute inchangée.
CHOMAGE_MONTANT_MIN_MD = 24.85
_CHOMAGE_TAUX_DOMAINE = (CHOMAGE_TAUX_REF * CHOMAGE_MONTANT_MIN_MD / CHOMAGE_MONTANT_REF_MD, 0.80)

# v0.6.7 (audit externe, oct. 2026) : le registre ne couvrait que 16 des 55
# paramètres auxquels `policy_measures.json` publie un min/max — `tva_rate.taux
# = 20` (TVA à 2 000 %) passait sans borne et sortait un pouvoir d'achat de
# −296. Il est désormais DÉRIVÉ du registre public (source unique : les bornes
# d'UI qu'il publie), et ce dict-ci ne porte plus que ce que le registre ne
# peut pas dire : un paramètre qu'il ne publie pas, ou un domaine qu'il publie
# trop étroit pour les scénarios servis. Règle inchangée : domaine = union des
# bornes d'UI et des valeurs des scénarios publiés, jamais plus étroit
# (verrouillé par test_les_bornes_contiennent_ui_et_scenarios_publies et
# test_les_bornes_couvrent_tous_les_scenarios_publies). Les `intensite` des
# leviers d'INTENSITE_DOMAINS restent à leur porte dédiée (sémantique legacy
# `intensite: None` = slider non posé), jamais bornés deux fois.
_PARAM_DOMAINS_MOTEUR = {
    'chomage_alloc': {
        # Non publié par le registre (l'UI pose `taux_remplacement`, le
        # registre ne décrit que le mode legacy `montant`).
        'taux_remplacement': _CHOMAGE_TAUX_DOMAINE,
        # v0.6.4 : le mode legacy `montant` est une représentation du taux
        # (taux = TAUX_REF × montant/base) — son domaine se DÉRIVE de celui du
        # taux au lieu d'ouvrir une porte qui le contourne (avant : aucune
        # borne, montant=200 valait taux 3,28 sans clamp).
        'montant': (
            CHOMAGE_MONTANT_MIN_MD,
            CHOMAGE_MONTANT_REF_MD * _CHOMAGE_TAUX_DOMAINE[1] / CHOMAGE_TAUX_REF,
        ),
    },
    'collectivites': {
        # 95 et non 100 : `im_competitivite_2029` pose 95, SOUS le min publié
        # par le registre (100). Divergence PRÉ-EXISTANTE entre un scénario
        # publié et la borne d'UI, découverte en posant ce domaine. Elle est
        # accueillie, pas tranchée ici : borner à 100 clamperait un scénario
        # servi en production (−4,0 Md€ de dotation effacés en silence), et
        # « corriger » le scénario serait changer un chiffrage à l'occasion
        # d'une garde. 150 et non 140 : c'est le max du curseur réel (cf.
        # infra).
        'dotation': (95.0, 150.0),
    },
    # Deux classes d'écart, constatées en v0.6.7 en dérivant les 55 domaines.
    # (1) Des scénarios publiés posent des valeurs au-delà du curseur d'UI
    # (effectifs, point d'indice, fusions et numérisation des agences,
    # recrutements d'enseignants, rénovation). (2) Le curseur RÉEL du site
    # (`LEVER_META`, relu par generate_measure_registry dans
    # tests/snapshots/measure_registry.json) dépasse le max que le registre
    # publie pour 5 paramètres (dotation 150, AME 2,5, fusions et numérisation
    # 100, rénovation 40) : avant v0.6.7, un visiteur qui posait la dotation à
    # 150 était clampé à 140 (WARNING serveur, rien côté client). Le domaine
    # est élargi à la valeur extrême servie ou posable, pas au-delà (garde :
    # test_les_curseurs_reels_tiennent_dans_les_domaines).
    # v0.6.11 (re-encodage LR du 02/11/2026) : −400 000 = cible d'effectifs du
    # livret LR « Comptes publics » du 12/10/2026 (400 000 départs non remplacés
    # sur le quinquennat), valeur de scénario servie → domaine élargi à cette
    # valeur, même règle que ci-dessus.
    # v0.7.2 (décision du mainteneur du 08/11/2026, banc effectifs −480 k/−500 k
    # du 08/11/2026) : borne basse portée à −500 000. Elle couvre le −480 000
    # d'un programme annoncé avec une marge, et reste sous la capacité du
    # vivier d'un mandat 2028-2032 en mode cadre (FP_TAUX_NON_REMPLACEMENT_MAX ×
    # DEPARTS_ANNUELS_FP × 5 cohortes = 525 950 ; 631 140 sur les 6 cohortes
    # 2027-2032 du mode historique). Le banc montre un effet proportionnel, sans
    # écrêtage, à −480 000 et −500 000, pour un début en 2028 sans réforme de
    # l'État (garde test_borne_effectifs_sous_le_vivier_du_mandat,
    # tests/test_parametres_v072.py). Ailleurs, le vivier peut raboter la cible :
    # début en 2029 ou après (moins de cohortes pour la même cible en 2032), ou
    # curseur + réforme de l'État (même vivier). Le stock retiré prend alors du
    # retard et rattrape la cible quand le vivier a assez grandi : en 2033 pour
    # un début en 2029, un an plus tard par année de début (jamais dans
    # l'horizon 2035 pour un début en 2032 à −500 000). Ce rabot est signalé
    # dans report.leviers_ecretes (motif « vivier ») et par un avis.
    # Borne haute (release E, revue adverse) : +140 000 postes, valeur à
    # encoder d'un programme (release de paramètres). Une CRÉATION ne puise pas
    # dans le vivier des départs (seul plafond interne du handler, côté
    # réductions) : aucun rabot ; la garde v0.7.2 de la borne basse est
    # inchangée (tests/test_domaines_release_e.py).
    'fonction_publique': {
        'effectifs': (-500_000.0, 140_000.0),
        'point_indice': (-2.0, 10.0),
    },
    'fonction_publique_reforme': {
        'fusion_agences': (0.0, 100.0),
        'digitalisation': (0.0, 100.0),
    },
    'education': {
        'enseignants': (-20_000.0, 60_000.0),
        # v0.6.11 (re-encodage Horizons du 02/11/2026) : +20 % = hausse de la
        # rémunération moyenne des enseignants annoncée par le candidat (réponses
        # sur l'école, 23/10/2026), au-delà du curseur d'UI (15) → valeur de
        # scénario servie, domaine élargi à cette valeur, pas au-delà.
        'salaires': (-5.0, 20.0),
    },
    'transition_ecologique': {
        'renovation': (0.0, 40.0),
    },
    'immigration': {
        'ame': (0.0, 2.5),
    },
    # Lot de corrections du 26/11/2026 (contre-vérification D, constat M4) : les trois efforts de santé n'avaient
    # aucune borne (1 000 % d'effort à l'hôpital rendait 129,66 Md€ d'économies, résultat valide). Le handler les
    # lit en pour cent et divise par 100 (handlers/depenses.py : 100 = tout le potentiel de la réforme) ; les
    # curseurs du site vont de 0 à 100 au pas de 5 (relus dans tests/snapshots/measure_registry.json) ; le budget
    # voté pose 15, 20 et 10. Domaine = celui des curseurs. Le registre public ne publie pas ces paramètres.
    'sante': {
        'effort_hopital': (0.0, 100.0),
        'effort_ambu': (0.0, 100.0),
        'effort_prev_org': (0.0, 100.0),
    },
    # Même lot : le taux d'exonération du mode hérité d'`exonerations_salaires` est la part des cotisations
    # exonérée ; le mode à curseur unique le pose égal à l'intensité, bornée à [0 ; 1] (INTENSITE_DOMAINS,
    # handlers/additionnels.py). Les autres clés héritées sans domaine sont listées, avec leur motif, par
    # tests/test_domaines_parametres_admis.py.
    'exonerations_salaires': {
        'taux_exoneration': (0.0, 1.0),
    },
}


def _deriver_param_domains() -> dict:
    """Domaines publiés par `policy_measures.json` (min/max de chaque paramètre
    numérique), surchargés par `_PARAM_DOMAINS_MOTEUR`. Lu une fois à l'import :
    un registre absent ou illisible empêche le moteur de démarrer, comme il
    l'empêcherait de simuler (config.load_policy_config)."""
    registre = json.loads(POLICY_MEASURES_PATH.read_text(encoding='utf-8'))
    domaines: dict = {}
    for mesure in registre.get('mesures', []):
        for param, spec in (mesure.get('parametres') or {}).items():
            if spec.get('min') is None or spec.get('max') is None:
                continue
            if param == 'intensite' and mesure['id'] in INTENSITE_DOMAINS:
                continue
            domaines.setdefault(mesure['id'], {})[param] = (
                float(spec['min']), float(spec['max']))
    for measure_id, params in _PARAM_DOMAINS_MOTEUR.items():
        domaines.setdefault(measure_id, {}).update(params)
    return domaines


PARAM_DOMAINS = _deriver_param_domains()


def _deriver_types_logiques() -> tuple:
    """Paramètres LOGIQUES du registre public (`policy_measures.json`), lus une
    fois à l'import comme `PARAM_DOMAINS` : (booléens, interrupteurs, clés de
    présence), chacun {mesure: frozenset(paramètres)}.

    - booléen : `type: boolean` (valeurs admises true, false, 0, 1) ;
    - interrupteur 0/1 : `type: toggle`, ou un nombre de min 0, max 1 et pas 1
      (`csg.progressive`, `asu.asu_activation`) — un booléen y vaut 0/1 ;
    - clé de présence : `type: presence`, domaine [0, 1] (`retraites.
      age_suit_la_loi`). 1 pose la clé, 0 vaut la clé absente : la porte la
      retire avant le contrôle des modes exclusifs. Ni interrupteur (un
      booléen y est refusé, comme un texte) ni quantité (toute valeur autre que
      0 et 1 est refusée en strict, retirée et signalée sinon).

    Lus par la porte des valeurs (`engine/_param_domain.py`) : un booléen n'est
    pas un nombre sur une QUANTITÉ bornée (`fonction_publique.effectifs: true`
    passait pour un poste), et un nombre autre que 0/1 n'est pas un booléen
    (`chomage_alloc.degressivite: 5` activait la dégressivité) — audit des
    limites du moteur v0.8.1, gardes d'entrée."""
    registre = json.loads(POLICY_MEASURES_PATH.read_text(encoding='utf-8'))
    booleens: dict = {}
    interrupteurs: dict = {}
    presences: dict = {}
    for mesure in registre.get('mesures', []):
        for param, spec in (mesure.get('parametres') or {}).items():
            if spec.get('type') == 'boolean':
                booleens.setdefault(mesure['id'], set()).add(param)
            elif spec.get('type') == 'presence':
                presences.setdefault(mesure['id'], set()).add(param)
            elif spec.get('type') == 'toggle' or (
                    spec.get('min') == 0 and spec.get('max') == 1 and spec.get('step') == 1):
                interrupteurs.setdefault(mesure['id'], set()).add(param)
    return ({m: frozenset(p) for m, p in booleens.items()},
            {m: frozenset(p) for m, p in interrupteurs.items()},
            {m: frozenset(p) for m, p in presences.items()})


PARAM_BOOLEENS, PARAM_INTERRUPTEURS, PARAM_PRESENCES = _deriver_types_logiques()

# === BORNES PHYSIQUES DES INDICES DE SORTIE (v0.6.7, audit externe) ===
# Garde-fous de PLAUSIBILITÉ, pas des calibrations : variation annuelle
# maximale des indices base 100 (pouvoir d'achat, compétitivité), au-delà de
# laquelle le résultat sort du domaine de validité du modèle. Sans elles, une
# variation ≤ −100 % inversait le signe de l'indice (TVA à 2 000 % → pouvoir
# d'achat −296). Maximum mesuré sur les scénarios publiés (v0.6.7) : 7,3 %/an
# pour le pouvoir d'achat, 2,2 %/an pour la compétitivité — les bornes ne
# mordent sur aucun (verrouillé par test_bornes_de_sortie_ne_mordent_sur_aucun_scenario_publie).
# Quand une borne mord : valeur bornée, `report['valid'] = False`, mention
# dans `report['warnings']`.
PA_VARIATION_ANNUELLE_MAX = 0.15            # ±15 % de l'indice par an
COMPETITIVITE_VARIATION_ANNUELLE_MAX = 10.0  # ±10 points de % par an

# === INDICE DE POUVOIR D'ACHAT : RDB-MOTEUR (v0.6.8, engine/rdb.py) ===
# Définition INSEE : revenu disponible brut (RDB) des ménages déflaté par le
# prix de leur dépense de consommation, rapporté au nombre d'unités de
# consommation (UC). Sources vérifiées en ligne le 07/10/2026 (pages HTML et
# résumés d'articles, aucun PDF) ; une valeur sans source en ligne le dit.
#
# RDB 2025 : 1 861,1 Md€ en 2024 (INSEE, France portrait social, « Revenu
# disponible brut et pouvoir d'achat des ménages », 18/11/2025, fig. 2) × (1 +
# 0,5 %), évolution en valeur 2025 (INSEE, « La consommation des ménages en
# 2025 », fig. 3 ; Insee Première n° 2105, « Les comptes de la Nation en
# 2025 », mai 2026). Dérivé : le niveau 2024 peut avoir été révisé en mai 2026.
RDB_MENAGES_2025_MD_EUR = 1870.0
# Taux d'épargne 2025 : 17,9 % du RDB (INSEE, « La consommation des ménages en
# 2025 », fig. 3). Sert à passer du RDB à la dépense de consommation, assiette
# de l'effet prix de la fiscalité indirecte.
TAUX_EPARGNE_MENAGES_2025 = 0.179
# Croissance annuelle du nombre d'UC : l'effet « par UC » retire 0,5 pt au
# pouvoir d'achat en 2024 et 0,3 pt en 2025 (Insee Première n° 2105, note de la
# fig. 4) ; moyenne arrondie 0,4 %, celle qu'implique la prévision 2026 de
# l'INSEE (pouvoir d'achat −0,3 %, −0,7 % par UC : Note de conjoncture de juin
# 2026, vue d'ensemble). Moyenne longue 2010-2024 : 0,6 %/an (France portrait
# social 2025) — non retenue, la croissance démographique ralentit. Constante,
# identique pour tous les scénarios : elle fixe le NIVEAU de tous les indices,
# pas leurs écarts.
CROISSANCE_UC_ANNUELLE = 0.004
# Rémunérations des APU 2025 : 370,0 Md€ cotisations des employeurs incluses,
# 247,6 Md€ en brut (FIPECO, « Le niveau et l'évolution de la masse salariale
# publique »). Part nette du brut : 0,80 — calculée à partir des taux de
# service-public.fr (fiche F468 : retenue pour pension 11,10 % du traitement
# indiciaire ; CSG-CRDS 9,7 % sur 98,25 % du brut) avec une part de primes de
# l'ordre de 25 % du brut (RAFP 5 % des primes) ; cette part de primes n'est PAS
# sourcée en ligne ici. Avant impôt sur le revenu (non déduit : borne haute).
REMUNERATIONS_APU_2025_MD_EUR = 370.0
REMUNERATIONS_APU_BRUT_2025_MD_EUR = 247.6
PART_NETTE_DU_BRUT_AGENTS_PUBLICS = 0.80
# Part de la dépense salariale publique (coût employeur) qui devient un revenu
# disponible des agents : 247,6 / 370,0 × 0,80 ≈ 0,535.
PART_NETTE_REMUNERATIONS_APU = (REMUNERATIONS_APU_BRUT_2025_MD_EUR
                                / REMUNERATIONS_APU_2025_MD_EUR
                                * PART_NETTE_DU_BRUT_AGENTS_PUBLICS)
# === PAIE PUBLIQUE : RÈGLE UNIQUE (arbitrages du mainteneur du 17/11/2026) ===
# Toute variation de paie publique (rémunérations des agents en place, postes créés ou supprimés) est au
# coût employeur dans la dépense et suivie d'une seule façon (engine/paie_publique.py) : retour direct aux
# recettes de l'année, demande des ménages sur le net, postes rangés selon le service qu'ils rendent.
# Taux de retour : la part du coût employeur qui revient aux administrations l'année même (cotisations
# des employeurs publics à des caisses publiques, retenues des agents), complément de la part nette
# ci-dessus ; aucune nouvelle valeur.
TAUX_RETOUR_PAIE_PUBLIQUE = 1.0 - PART_NETTE_REMUNERATIONS_APU   # ≈ 0,465
# Part des postes de la fonction publique (curseur des effectifs, postes non remplacés de la réforme de
# l'État) rendus dans un service INDIVIDUEL, comptée comme un prix (comme une hausse de salaire) ; le reste
# compte en volume. Un poste d'un service individuel (éducation, santé : méthode « output » des comptes
# nationaux, SEC 2010 § 10.29, p. 297 ; Insee, « Le partage volume-prix, base 2014 », p. 21) relève le PIB
# en valeur sans en relever le volume ; un poste d'un service collectif (méthode des intrants, § 10.30,
# p. 298 ; même note, tableau 40) compte en volume.
# Valeur (release de paramètres) : effectifs physiques au 31/12/2023, DGAFP, Rapport annuel sur l'état de la
# fonction publique, édition 2025 (relu le 17/11/2026) : ministère de l'Éducation nationale, hors
# établissements publics, 1 105,1 milliers (p. 16, figure 4) ; hôpitaux, Ehpad hospitaliers compris,
# 1 110,2 milliers (p. 20) ; toute la fonction publique 5 803,9 milliers (p. 14, figure 2). DÉDUCTION : la
# part croise ces effectifs avec la méthode de l'Insee (aucune source ne la publie) ; lecture stricte, ce que
# l'Insee mesure à coup sûr par la méthode « output » ; pondérée par les effectifs, pas par les salaires.
# Lecture large (éducation avec ses établissements publics, toute la fonction publique hospitalière, filières
# sociale et médico-sociale de la territoriale) : 0,518, borne haute déclarée dans la METHODOLOGIE.
PART_SERVICES_INDIVIDUELS_FP = (1105.1 + 1110.2) / 5803.9   # ≈ 0,382
# Postes d'enseignants : un service individuel (même note de l'Insee, tableau 41, enseignement non
# marchand, « Méthode Output » : les effectifs d'élèves servent d'indicateur de volume) ; tous en prix.
PART_SERVICES_INDIVIDUELS_ENSEIGNANTS = 1.0
# Coût d'un poste d'enseignant (euros, non indexé), valeur du handler de l'éducation, déplacée ici sans
# changement pour que hausses et postes lisent la même source.
COUT_POSTE_ENSEIGNANT_EUR = 65000
# Masse des enseignants au COÛT COMPLET (release de paramètres), sur laquelle se lit une revalorisation en
# points : cotisation de l'État au compte d'affectation spéciale « Pensions » (CAS) comprise, comme dans les
# comptes nationaux (Insee, « Dépenses et recettes des comptes publics », billet du 24/10/2025 : la
# comptabilité budgétaire de l'État « intègre dans le coût du travail des fonctionnaires une cotisation
# sociale employeur »). Titre 2 du projet de loi de finances pour 2026, mission « Enseignement scolaire »,
# programmes 140, 141 et 139, colonne PLF 2026 (projet annuel de performances, p. 49, 102 et 212, relus le
# 17/11/2026), en M€ : total hors CAS, contribution au CAS (taux de 82,3 % pour les civils, p. 50 et 103),
# rémunérations d'activité, autres cotisations.
_ENSEIGNANTS_T2_HORS_CAS = 17642.473505 + 26309.533786 + 7901.521123        # 51 853,5
_ENSEIGNANTS_T2_CAS = 10211.500624 + 13336.950442 + 72.599556               # 23 621,1
_ENSEIGNANTS_T2_ACTIVITE = 15106.218311 + 22425.488663 + 5750.482025        # 43 282,2
_ENSEIGNANTS_T2_AUTRES_COTISATIONS = 2320.883772 + 3543.969846 + 2044.189126  # 7 909,0
# DÉDUCTION : les 50 Md€ du handler sont une masse hors CAS (51,9 Md€ hors CAS pour ces trois programmes) ;
# portés au coût complet : 50 × (hors CAS + CAS) / hors CAS ≈ 72,8 Md€.
BASE_REMUNERATIONS_ENSEIGNANTS_MD_EUR = (50.0 * (_ENSEIGNANTS_T2_HORS_CAS + _ENSEIGNANTS_T2_CAS)
                                         / _ENSEIGNANTS_T2_HORS_CAS)
# Taux de retour de la paie des enseignants, le même pour leurs hausses et leurs postes (DÉDUCTION, même
# source) : cotisations des employeurs (autres cotisations + CAS) et retenues des agents sur leurs
# rémunérations d'activité (1 − PART_NETTE_DU_BRUT_AGENTS_PUBLICS), rapportées au coût complet : ≈ 0,5325.
TAUX_RETOUR_PAIE_ENSEIGNANTS = ((_ENSEIGNANTS_T2_AUTRES_COTISATIONS + _ENSEIGNANTS_T2_CAS
                                 + (1.0 - PART_NETTE_DU_BRUT_AGENTS_PUBLICS) * _ENSEIGNANTS_T2_ACTIVITE)
                                / (_ENSEIGNANTS_T2_HORS_CAS + _ENSEIGNANTS_T2_CAS))
# === PRÉLÈVEMENTS SOCIAUX SUR LES PRESTATIONS EN ESPÈCES (arbitrage du mainteneur du 18/11/2026) ===
# Une prestation en espèces versée en plus (en moins) porte la CSG, la CRDS et la Casa de sa nature, qui
# reviennent aux administrations l'année même (engine/prelevements_prestations.py : retour aux recettes,
# demande des ménages et revenu disponible sur le net, comme la paie publique). Taux par nature au taux
# effectif moyen observé (lecture « A » du mainteneur), figés sur tout l'horizon ; un seul taux par nature,
# valable pour un euro marginal (ni seuils de revenu fiscal ni foyers : limite déclarée). Le PLFSS compte ce
# retour dans ses évaluations (PLFSS 2026, annexe 9, art. 44 ; PLFSS 2027, annexe 9, art. 35 : montants « net
# de l'effet retour CSG ») sans en publier le taux ; le taux plein du barème sur une pension vaut 9,1 % (CSG
# 8,3 %, CSS art. L. 136-8, II, 2° ; CRDS 0,5 %, ordonnance n° 96-50 ; Casa 0,3 %, CSS art. L. 137-41).
# Pensions : CSG sur les retraites (base et complémentaires) en 2025, 25 439 M€ (Commission des comptes de la
# Sécurité sociale, octobre 2026, fiche 1.3, tableau 3, p. 55), rapportée aux pensions et rentes déclarées en
# 2025, 414 Md€ (DGFiP Statistiques n° 53, novembre 2026, tableau 1) : ≈ 6,14 %. DÉDUIT, dénominateur d'un
# autre périmètre (rentes et pensions d'invalidité comprises, net de la CSG déductible), biais non signé ; CSG
# seule : la CRDS et la Casa des pensions ne sont pas dans ce numérateur.
TAUX_PRELEVEMENTS_PENSIONS = 25.439 / 414.0
# Allocations de chômage : 0 faute de source (le taux effectif moyen demande l'assiette des allocations du
# rapport financier de l'Unédic, non rouvert) : limite déclarée. Taux facial : 6,2 % (CSS art. L. 136-8, II,
# 1°), la CSG ne pouvant faire passer l'allocation nette sous le SMIC (art. L. 136-1-2, II, 4°).
TAUX_PRELEVEMENTS_CHOMAGE = 0.0
# Solidarité (ligne « minima sociaux » du moteur, 90 Md€ en 2025 : RSA 12, aides au logement 15, allocations
# familiales 50, autres 13, composition écrite dans la docstring de _apply_prestations_indexation) : CRDS de
# 0,5 % sur les aides personnelles au logement et les prestations familiales (ordonnance n° 96-50, art. 14, II,
# 7° et 8° ; taux : CCSS octobre 2026, fiche 5.6), RSA exonéré, « autres » comptées à 0 (composition non
# publiée) : 0,5 % × 65 / 90 ≈ 0,36 %. La ligne de 90 Md€ et sa composition sont sans source (limite, à revoir
# avec le nouveau découpage des lignes) ; ce taux vaut aussi pour la part solidarité des prestations aux
# ménages et pour la baisse de prestations d'une hausse du SMIC.
TAUX_PRELEVEMENTS_SOLIDARITE = 0.005 * 65.0 / 90.0
# Prestations exonérées : RSA et AAH, exonérés de CSG et de CRDS (service-public.fr, fiche F2971), et
# prestations en nature (franchises et participations de santé).
TAUX_PRELEVEMENTS_EXONEREES = 0.0
# HAUSSE DU SMIC : EFFETS POSTE PAR POSTE (lot SMIC, arbitrage du mainteneur du
# 16/11/2026). Effets d'une hausse de 1 % du SMIC sur le solde des finances
# publiques, en M€ de 2017, signe du SOLDE (+ = l'améliore) : groupe d'experts sur
# le SMIC, rapport 2017, tableau 9 (PDF p. 82 ; modèle Saphir 2017, DG Trésor ;
# France métropolitaine, ménages ordinaires ; sans effet sur l'emploi, par
# hypothèse de la source), relu le 16/11/2026 :
# https://www.tresor.economie.gouv.fr/Articles/284b121f-b187-4280-b327-05f18064c3fa/files/2463e652-7de5-4cd4-b7da-6756e7c1374b
# Total −240 M€ par point. La paie publique suppose une diffusion de la hausse
# identique dans la fonction publique et dans le secteur privé (même page).
SMIC_TRESOR_SOLDE_PAR_POINT_M_EUR_2017 = {
    'cotisations_employeurs_nettes_des_allegements': -400.0,
    'prelevements_des_salaries': 240.0,
    'paie_publique': -260.0,
    'prestations': 110.0,
    'impot_sur_le_revenu': 70.0,
}
# Même rapport, tableau 8 (PDF p. 81) : revenu agrégé des ménages, par point de
# hausse — revenu brut +1 110 M€, revenu disponible +690 M€ (= 1 110 − 240 de
# prélèvements des salariés − 70 d'impôt sur le revenu − 110 de prestations).
SMIC_TRESOR_REVENU_BRUT_PAR_POINT_M_EUR_2017 = 1110.0
SMIC_TRESOR_REVENU_DISPONIBLE_PAR_POINT_M_EUR_2017 = 690.0
# Mise à l'échelle des montants de 2017 : salaires et traitements bruts (D11) de
# 2017, même tableau et même fichier que SALAIRES_BRUTS_2025_MD (Insee, comptes
# nationaux annuels base 2020, tableau 2.101, fichier du 22/05/2026, relu le
# 16/11/2026), puis PIB nominal de l'année depuis 2025.
SALAIRES_BRUTS_2017_MD = 880.657
# Référence de la hausse du SMIC (lot SMIC, arbitrage du mainteneur du
# 16/11/2026). Un montant de programme se lit tel qu'il est écrit : un SMIC brut
# mensuel de son année d'application (l'origine du levier), comparé à cette
# référence portée à la même année avec l'indice de prix des dépenses du moteur
# (la revalorisation légale fait déjà partie du statu quo) ; la hausse, fixée à
# l'origine, est ensuite conservée en pourcentage. La valeur du droit en vigueur
# se lit dans les euros de l'année de référence : elle est neutre à toute
# origine (handlers/additionnels.py, _smic_de_reference). Valeur : le dernier
# SMIC brut mensuel paru au Journal officiel, 12,31 € de l'heure, soit 1 867,02 €
# par mois sur la base de 35 heures (arrêté du 22 mai 2026 relatif au relèvement
# du salaire minimum de croissance, JORF n° 0121, en vigueur au 1er juin 2026,
# relu le 16/11/2026) :
# https://www.legifrance.gouv.fr/jorf/id/JORFTEXT000054126589
# Limites : la règle légale de revalorisation ajoute à l'inflation la moitié du
# gain de pouvoir d'achat du salaire horaire de base des ouvriers et employés,
# que le moteur ne compte pas (référence légèrement basse) ; ancre à mettre à
# jour à la parution du décret de décembre 2026.
SMIC_BRUT_MENSUEL_REFERENCE_EUR = 1867.02
SMIC_ANNEE_DE_REFERENCE = 2026
# Part nette officielle du SMIC (lot SMIC) : SMIC net mensuel au 1er juin 2026,
# 1 477,93 € (service-public.fr, fiche F2300, « Salaire minimum de croissance
# (Smic) »), rapporté au brut ; ≈ 0,7916. Convertit en brut un montant de
# programme écrit en net (handlers/additionnels.py, smic_brut_du_net).
SMIC_NET_MENSUEL_REFERENCE_EUR = 1477.93
PART_NETTE_DU_BRUT_SMIC = SMIC_NET_MENSUEL_REFERENCE_EUR / SMIC_BRUT_MENSUEL_REFERENCE_EUR
# PART DE LA FISCALITÉ INDIRECTE QUI PÈSE SUR LA CONSOMMATION DES MÉNAGES — elle
# dépend de la BASE de chaque handler (revue passe 1 v0.6.8, M2), et c'est le
# handler qui l'applique en émettant le canal ``prelevements_indirects`` :
#  - TVA taux normal (``_apply_tva_rate``) : part 1,0, aucune constante. Depuis
#    le lot 3, la base est le point net du taux de 20 % (Trésor-Éco n° 371),
#    payé par les ménages ET par les entreprises qui ne récupèrent pas la TVA ;
#    la part des ménages n'est publiée que tous taux confondus : 1,0 est une
#    borne haute, limite déclarée (METHODOLOGIE, tableau des canaux) ;
#  - TVA énergie (``_apply_tva_energie``) : base = TOUTE la consommation
#    d'électricité et de gaz (120 Md€, entreprises comprises ; assiette de
#    convention, sans source, voir TVA_ENERGIE_CONSO_*) → part de la TVA
#    nette qui pèse sur la consommation des ménages : 65,1 % des recettes de
#    TVA nette 2022 proviennent des ménages, « dont 86 % provenaient de leur
#    consommation et 14 % de leurs investissements » (DG Trésor, « Analyse de
#    la composition des recettes de TVA », citée par le Sénat, rapport n° 942
#    (2024-2025) ; vie-publique.fr : 14,1 % APU, 19,4 % entreprises) →
#    0,651 × 0,86 = 0,560. Moyenne TOUS BIENS appliquée à l'énergie faute de
#    répartition propre sourcée (approximation déclarée) ;
#  - taxe carbone (``_apply_transition_ecologique``) : recette TOTALE de la
#    composante carbone → PART_MENAGES_COMPOSANTE_CARBONE ci-dessous.
PART_MENAGES_TVA_2022 = 0.651
PART_CONSOMMATION_DANS_TVA_MENAGES = 0.86
PART_CONSOMMATION_MENAGES_TVA_TOTALE = PART_MENAGES_TVA_2022 * PART_CONSOMMATION_DANS_TVA_MENAGES
# Part de la composante carbone payée par les ménages : 5,3 Md€ sur 8,2 Md€ en
# 2019 (Conseil général de l'économie, « Les outils de régulation économique du
# carbone », § 5.6 « Qui paye quoi » : « Les taxes sur les carburants et
# combustibles représentent près de 36 Md€, dont 8,2 Md€ au titre de la
# composante carbone. Elles sont payées à 65 % par les ménages » ; « […] 22,3
# Md€, dont 5,3 Md€ de composante carbone, hors TVA » payables par les
# ménages). Carburants et chauffage : consommation, pas investissement.
PART_MENAGES_COMPOSANTE_CARBONE = 5.3 / 8.2
# Part des taxes foncières payée par les ménages : 27,015 Md€ sur 44,179 Md€ en
# 2025 (Insee, comptes nationaux annuels base 2020 publiés le 29/05/2026,
# tableau 3.217 « Principaux impôts par catégorie », ligne « Taxe foncière » des
# impôts divers sur la production, D292, et « dont taxe foncière payée par les
# ménages », ménages « purs », hors entreprises individuelles) : même tableau et
# même année que la base du bloc (PATRIMOINE_TAXE_FONCIERE_MD). Jusqu'au lot 3 :
# 26,1 / 42,9 (FIPECO, 2024), appliqué à une base de 36 Md€. La part
# entreprises est un impôt d'entreprise : aucun effet direct sur le pouvoir
# d'achat (arbitrage 1). Sert au seul canal ``prelevements_directs`` de
# ``_apply_fiscalite_patrimoine`` (le budget garde la recette entière).
PART_MENAGES_TAXE_FONCIERE = 27.015 / 44.179
# Répercussion d'une variation de fiscalité indirecte sur les prix à la
# consommation, ASYMÉTRIQUE :
#  - Benzarti, Carloni, Harju & Kosonen (2020), « What Goes Up May Not Come
#    Down: Asymmetric Incidence of Value-Added Taxes », JPE 128(12), 4438-4474 :
#    « prices respond twice as much to VAT increases as to VAT decreases »,
#    asymétrie persistante plusieurs années, retrouvée sur toutes les
#    variations de TVA de l'UE 1996-2015 ;
#  - Carbonnier (2007), « Who pays sales taxes? Evidence from French VAT
#    reforms, 1987-1999 », JPubE 91(5-6), 1219-1229 : BAISSES de TVA, part du
#    consommateur 57 % (automobiles) et 77 % (travaux d'entretien du logement) ;
#  - Benzarti & Carloni (2019), « Who Really Benefits from Consumption Tax
#    Cuts? », AEJ: Economic Policy 11(1), 38-63 : baisse de TVA de la
#    restauration (2009), « firm owners pocketed more than 55 percent »,
#    consommateurs les moins bénéficiaires.
# Hausse : répercussion complète (1,0), hypothèse standard que l'asymétrie ×2
# rend cohérente avec des baisses répercutées à 50-77 %. Baisse : 0,5 = la
# hausse / 2 (JPE 2020), entre le cas restauration (< 0,2) et Carbonnier (0,57
# à 0,77) — la mesure-cadre de l'UE, pas un secteur isolé.
REPERCUSSION_HAUSSE_FISCALITE_INDIRECTE = 1.0
REPERCUSSION_BAISSE_FISCALITE_INDIRECTE = 0.5
# Allocation aux adultes handicapés (AAH) 2025 : 15,9 Md€ (Sénat, avis n° 147
# t. V sur le PLF 2025, « Solidarité, insertion et égalité des chances » :
# « les crédits dédiés au versement de l'AAH représentent 15,9 milliards
# d'euros pour 2025 »). Part EN ESPÈCES de l'ancienne catégorie « dépendance »
# de la v0.9.1 (APA + AAH, 35 Md€), que garde l'assiette en attente du rabot :
# l'APA est une prestation EN NATURE (elle finance un plan d'aide, DREES), hors
# RDB comme les remboursements de santé. Sert au canal ``prestations`` du rabot
# uniforme (handlers/montaigne.py) et, depuis le découpage du 23/11/2026, à la
# ligne « handicap » de la base (depense/lignes.py).
AAH_2025_MD_EUR = 15.9
# Rabot uniforme (handlers/montaigne.py) : part du PIB de la défense exclue de
# l'assiette, dont la catégorie « équipements » (exclue en entier) ; le reste est
# retiré au prorata des autres catégories. Défense au périmètre de la note
# source, exclue avec la charge de la dette et la contribution à l'Union
# européenne : Institut Montaigne, « Budget base zéro : décider sous la
# contrainte », novembre 2025, p. 81 : « dépenses de défense portées à 2,7 % du
# PIB d'ici 2029, soit 91 Md€ », note 113 : « En intégrant les pensions ». La
# note fixe ce niveau pour 2029 ; le moteur garde cette part du PIB chaque année
# du rabot, 2028 compris, comme il garde le taux de 8 % après 2029 (convention
# déclarée, METHODOLOGIE). Valeur neutre (0,0) jusqu'au lot 3 : seule la
# catégorie « équipements » était exclue.
MONTAIGNE_DEFENSE_PART_PIB = 0.027
# Rabot uniforme : contribution de la France au budget de l'Union européenne,
# comprise dans la catégorie « autres » du moteur. Les catégories somment la
# dépense primaire des administrations publiques (Insee, tableau 3.201) et
# « autres » en est le résidu ; cette dépense compte l'opération D76
# « Ressources propres de l'UE fondées sur la TVA et le RNB ». Montant 2025 :
# Eurostat, comptes nationaux annuels des secteurs (nasa_10_nf_tr), France,
# administrations publiques (S13), D76 versé = 22 983 M€ (provisoire, mise à
# jour du 29/10/2026 ; données transmises par l'Insee). Le moteur ne projette
# pas sa hausse (la note l'estime à 44 Md€ en 2029, nouveau cadre financier et
# remboursement du plan de relance) : elle suit le chemin de sa catégorie.
CONTRIBUTION_UE_2025_MD = 22.983

# === CALIBRATION RETRAITES (METHODOLOGIE.md § Retraites ; source de chaque barème à son bloc) ===
# Coefficients budgétaires du handler retraites (handlers/depenses.py), nommés
# pour la garde CODE→DOC de tests/test_methodologie_consistency.py — la dérive
# ×2 constatée le 2026-08-04 (code 16/4 vs doc et tooltips 8/2) est le mode de
# défaillance que ce verrou bloque désormais.
# --- Référence d'âge = CALENDRIER LÉGAL, pas une valeur figée (v0.6.1, I3) ---
# La loi fixe l'âge d'ouverture des droits (AOD) par GÉNÉRATION, pas par année :
# loi n° 2025-1403 du 30/12/2025 (LFSS 2026), art. 105, I, 1°, qui réécrit
# l'article L. 161-17-2 du code de la sécurité sociale (« 1968 » remplacé par
# « 1969 » pour l'âge de 64 ans ; « Soixante-deux ans et neuf mois, pour les
# assurés nés entre le 1er janvier 1963 et le 31 mars 1965 ; […] Soixante-trois
# ans, pour les assurés nés entre le 1er avril et le 31 décembre 1965 ; […] » ),
# pour les pensions prenant effet à compter du 1er septembre 2026 ; même table
# dans la circulaire Cnav 2026-07 du 05/03/2026 (« L'âge cible de 64 ans
# s'applique à compter de la génération 1969 (au lieu de 1968) ») et sur
# service-public.gouv.fr (actualité A18825 du 27/02/2026).
# (premier mois de naissance (année, mois), âge légal en années) ; la dernière
# ligne vaut pour toutes les générations suivantes.
RETRAITES_AOD_PAR_GENERATION = (
    ((1963, 1), 62.75),   # du 1er janvier 1963 au 31 mars 1965 : 62 ans et 9 mois
    ((1965, 4), 63.0),    # du 1er avril au 31 décembre 1965 : 63 ans
    ((1966, 1), 63.25),   # 1966 : 63 ans et 3 mois
    ((1967, 1), 63.5),    # 1967 : 63 ans et 6 mois
    ((1968, 1), 63.75),   # 1968 : 63 ans et 9 mois
    ((1969, 1), 64.0),    # à partir de 1969 : 64 ans
)
# Passage de la génération à l'année civile, CONVENTION DÉCLARÉE (la loi n'en
# donne aucune) : l'âge de l'année est celui de la dernière génération qui
# atteint son âge légal au plus tard le 31 décembre de l'année. Toutes les
# conventions raisonnables donnent 63,0 en 2028, 63,25 en 2029, 63,75 en 2032
# et 64,0 dès 2033 (la génération 1969 atteint 64 ans en janvier 2033) ; celle-ci
# donne en plus 63,5 en 2030 et 63,75 en 2031, en quarts d'année exacts (une
# moyenne pondérée par mois d'entrée donnerait 63,42 et 63,58).
#
# Pourquoi l'écart se mesure au CALENDRIER LÉGAL : la dépense de base suit la loi.
# Ses rythmes viennent de la mission IGF de juillet 2026, qui « tient compte de
# la suspension de la réforme des retraites jusqu'en 2028 » (dépenses qui
# « progressent moins vite qu'en 2027 du fait de la reprise de la réforme des
# retraites à partir de 2028 »), puis du COR (rapport de juin 2026, législation
# en vigueur, suspension comprise) : la montée vers 64 ans est DANS la base. Un
# âge de l'année égal à l'âge légal de l'année ne chiffre donc rien ; tout autre
# âge chiffre son écart à la loi, dans les quatre canaux (_seniors.py).
RETRAITES_REF_AGE_ANS = RETRAITES_AOD_PAR_GENERATION[0][1]         # 62 ans et 9 mois (2026-2027)
RETRAITES_REF_AGE_CIBLE_ANS = RETRAITES_AOD_PAR_GENERATION[-1][1]  # 64 ans (génération 1969)
RETRAITES_REF_DUREE_ANS = 42.5           # référence 2025 : 170 trimestres

# --- Âge quand aucun âge n'est posé : 62 ans et 9 mois demandés chaque année ---
# Décision du mainteneur du 23/11/2026 : le point de départ est l'âge valable
# aujourd'hui (génération 1964, ligne 1 de la table ci-dessus), pas la loi. Une
# requête sans âge (clé absente, ``null``, valeur non finie que la porte retire)
# chiffre donc, contre la base qui porte la loi, le maintien de 62 ans et 9 mois
# au-delà de 2027 : un écart nul en 2026-2027, puis −0,25 an en 2028 jusqu'à
# −1,25 an dès 2033. Cet écart passe, comme tout écart d'âge, par la montée en
# charge de cinq ans (PHASING_RETRAITES_5ANS, 20 % en 2028 … 100 % en 2032) : l'âge
# effectivement compté vaut 62,95 / 63,05 / 63,05 / 62,95 ans de 2028 à 2031 et
# 62,75 ans à partir de 2032 seulement (mesure du 26/11/2026, METHODOLOGIE
# § Retraites, tableau de l'âge compté). Appliquer la loi est un choix explicite,
# la clé ``retraites.age_suit_la_loi`` (écart nul chaque année) ; poser un âge X
# ouvre son écart à la loi l'année de début du programme, monté sur cinq ans. Un
# seul nombre, gardé par tests/test_age_statu_quo_et_loi.py contre l'âge légal de 2026.
RETRAITES_AGE_STATU_QUO_ANS = 62.75


def _calendrier_aod_par_annee(table) -> dict[int, float]:
    """Âge légal de chaque année civile où une génération de ``table`` atteint
    son âge (règle déclarée ci-dessus), calculé mois de naissance par mois de
    naissance, en mois entiers : aucune valeur annuelle n'est saisie."""
    debuts = [annee * 12 + mois - 1 for (annee, mois), _ in table]
    ages_mois = [round(age * 12) for _, age in table]
    par_annee: dict[int, float] = {}
    # Chaque génération de la table, et la première de la dernière ligne (au-delà,
    # l'âge ne change plus).
    for i, debut in enumerate(debuts):
        fin = debuts[i + 1] if i + 1 < len(debuts) else debut + 1
        for naissance in range(debut, fin):
            atteint = naissance + ages_mois[i]
            # Naissances croissantes, âges non décroissants : la dernière écrite
            # pour une année est celle de la dernière génération qui l'atteint.
            par_annee[atteint // 12] = table[i][1]
    return par_annee


_RETRAITES_AOD_PAR_ANNEE = _calendrier_aod_par_annee(RETRAITES_AOD_PAR_GENERATION)
# Première année civile où l'âge légal vaut la cible (2033) : au-delà, la
# référence est plate. Dérivée de la table, jamais saisie.
RETRAITES_REF_AGE_ANNEE_CIBLE = min(a for a, age in _RETRAITES_AOD_PAR_ANNEE.items()
                                    if age == RETRAITES_REF_AGE_CIBLE_ANS)


def retraites_ref_age_ans(year: int) -> float:
    """Âge légal d'ouverture des droits applicable l'année civile ``year``.

    62,75 ans jusqu'en 2027, 63,0 en 2028, 63,25 en 2029, 63,5 en 2030, 63,75 en
    2031 et 2032, 64,0 dès 2033 (table de la loi par génération et règle de
    passage à l'année ci-dessus). Bornée des deux côtés : avant la première année
    de la table, le premier âge ; après la dernière, la cible.
    """
    if year in _RETRAITES_AOD_PAR_ANNEE:
        return _RETRAITES_AOD_PAR_ANNEE[year]
    if year < min(_RETRAITES_AOD_PAR_ANNEE):
        return RETRAITES_REF_AGE_ANS
    return RETRAITES_REF_AGE_CIBLE_ANS


# --- Barème d'âge v0.6.1 : PLAT et SYMÉTRIQUE, 6,0 Md€ par année d'âge ---
# Remplace le barème à 2 segments de la v0.6.0 (14,2 avant 64 ans / 6,0 au-delà).
# Le 14,2 venait d'une COLLISION NUMÉRIQUE entre deux « 17,7 Md€ » sans rapport
# (cf. METHODOLOGIE.md § Retraites, table de passage) : celui du Sénat mêlait
# l'âge ET l'accélération Touraine, sur le seul système de retraites, en euros
# courants 2030 et en montée en charge partielle. Rapporté à une année d'âge,
# il surestimait le rendement d'un facteur ≈ 2,4.
#
# Les deux sources primaires qui chiffrent réellement UNE année d'âge sur les
# moindres dépenses convergent au dixième :
#  - DG Trésor, « Effets d'une mesure d'âge sur le solde des APU », document
#    n° 12 de la séance plénière du COR du 27/01/2022, diapositive 5 : −0,4 pt
#    de PIB pour un report de 2 ans, soit 0,20 pt/an × 2 991 Md€ = 5,98 Md€.
#    https://www.cor-retraites.fr/sites/default/files/2022-01/Doc12_Mesure%20d%27%C3%A2ge_DG%20Tr%C3%A9sor_V2.pdf
#  - Cour des comptes, « Situation financière et perspectives du système de
#    retraites », février 2025, tableau n° 6, p. 72 (variante symétrique
#    générations 1964-1968, exercice 2035, Md€ constants 2024) : +6,0 Md€ de
#    moindres dépenses par année d'âge (4,3 base + 1,7 complémentaires).
#    https://www.ccomptes.fr/sites/default/files/2025-03/20250220-Situation-financiere-et-perspectives-du-systeme-de%20retraites.pdf
# Repère de conversion, pas une validation du barème d'âge : le Dossier en bref du
# COR du 26/03/2026 écrit « une consolidation financière de 0,2 point de PIB ex ante
# (6 milliards d'euros) pour la baisse du niveau des pensions ou la hausse des
# cotisations salariales ou employeurs » (relu le 26/11/2026) : le rapport 0,2 point
# = 6 Md€ y porte sur les pensions et les cotisations ; pour l'âge, le même calibrage
# pose « un relèvement d'un an de l'âge effectif de liquidation ».
#
# PLAT sur tout le domaine [60 ; 67] et SYMÉTRIQUE dans les deux sens
# (arbitrage du propriétaire, 25/08/2026). Deux choix à assumer, déclarés dans
# METHODOLOGIE.md § Retraites :
#  1. AU-DELÀ DE 65 ANS, aucune source consultée ne chiffre 65→66 ni 66→67
#     alors que le domaine UI monte à 67 : prolonger le palier est une
#     convention, pas une estimation. Le rendement décroissant est réel mais
#     DOUX (0,285 → 0,25 → 0,20-0,25 pt sur le solde système), jamais en falaise.
#  2. SYMÉTRIE STRICTE : le facteur d'asymétrie publié (0,70 à la baisse) est
#     mesuré sur le seul palier 64→63 et découle d'une hypothèse explicite sur
#     les carrières longues ; rien ne le valide de 62 vers 60. L'appliquer
#     allégerait mécaniquement le coût affiché des programmes d'abaissement de
#     l'âge, donc prendrait parti. Bande de sensibilité publiée : une baisse
#     d'une année d'âge coûte de 4,2 à 6,0 Md€/an.
#
# PÉRIMÈTRE : moindres dépenses de pension UNIQUEMENT. Le canal cotisations
# (Cour T6 : +2,4 Md€/an ; DG Trésor : +1,5) n'a PAS de slot dans ce handler —
# il naît du canal PIB/emploi (lot « emploi seniors » du chantier v0.6.1), ce
# qui rend le double comptage structurellement impossible.
RETRAITES_COEFF_AGE_MD_EUR = 6.0

RETRAITES_COEFF_DUREE_MD_EUR = 4.0       # Md€/an par année de cotisation (2 Md€/semestre, plein régime)
# --- Désindexation des pensions (v0.6.7, audit Codex 10/2026, bloc B constat 2) ---
# Économie = PART × masse nominale de la catégorie `retraites` de l'année ×
# [1 − Π (1 + (1 − δ)π⁺_{s−1}) / (1 + π⁺_{s−1})], π⁺ = max(π, 0), δ = 1 − indexation
# (ratio EXACT depuis v0.6.10, contre-audit externe V2-03 : la masse de l'année
# est déjà pleinement revalorisée ; jusqu'en v0.6.9, 1 − Π (1 − δπ⁺) au premier
# ordre), une revalorisation par an dès POLICY_START_YEAR, chacune à l'inflation
# de l'ANNÉE PRÉCÉDENTE — 2026 au
# taux légal effectif REVALORISATION_PENSIONS_2026 (handlers/depenses.py,
# réfutation des handlers : c'était l'inflation de l'année courante, gel 2026 =
# 4,48 Md€).
# Remplace RETRAITES_EROSION_INDEXATION_MD_EUR = 1,5 Md€/an par année et par
# point d'écart, indépendant de l'inflation et non sourcé : sur 380 Md€ de
# pensions, une inflation implicite de 0,39 % — quatre fois moins qu'une
# revalorisation réelle (1,1 à 1,6 %).
# PART INDEXÉE : la masse sur laquelle porte une désindexation décidée par la
# loi (régimes de base et pensions publiques ; Agirc-Arrco est revalorisé par
# les partenaires sociaux). Calée sur l'OFCE — P. Madec, billet du 30/06/2025
# « Impôts et prestations : quels effets attendre d'une « année blanche » ? » :
# gel au 1er janvier 2026 d'une revalorisation de 1,1 % = 3,7 Md€ d'économie,
# soit 336 Md€ de masse indexée, rapportés à la masse nominale 2026 de la
# catégorie du moteur au statu quo (390,7 Md€) : 336 / 390,7 = 0,86.
# Dérivation faite en v0.6.7 sous la formule au premier ordre (économie = part ×
# masse × 1,1 %). Sous le ratio exact (v0.6.10), le même gel vaut part × masse ×
# 1,1 % / 1,011 = 3,66 Md€ : toujours dans la tolérance de l'ancrage (0,05 Md€),
# la part n'est donc PAS re-dérivée dans cette release d'équation (paramètres et
# équations en releases séparées). La dérivation cohérente avec le ratio exact
# rapporterait à la masse pleinement revalorisée, 336 × 1,011 = 339,7 Md€ :
# 339,7 / 390,7 = 0,87 — re-calage renvoyé à une release de paramètres.
# PLUS AUCUN LECTEUR DANS LE MOTEUR depuis la vague de novembre 2026 (arbitrage du
# mainteneur du 23/11/2026) : un gel des pensions porte sur les pensions dont la loi
# fixe la revalorisation, PENSIONS_GELABLES_2025 (301,8 Md€ en 2025, sous-masse de la
# ligne des retraites, budget_simulator/depense/lignes.py), sans part indexée ; la
# ligne de 390,7 / 380 Md€ dont 0,86 était dérivée n'existe plus. L'ancrage OFCE de
# tests/test_desindexation_v067.py porte désormais sur cette assiette (3,38 Md€ contre
# 3,7, écart expliqué), et la garde code ↔ documentation de
# tests/test_methodologie_consistency.py sur la sous-masse. Valeur gardée ici, sans
# effet sur aucun calcul.
RETRAITES_PART_MASSE_INDEXEE = 0.86
# REVALORISATION DES PENSIONS AU 1ER JANVIER 2026 : un FAIT, pas une sortie du
# moteur — 0,9 % (coefficient 1,009, art. L161-25 CSS : prix hors tabac sur douze
# mois ; le gel du PLFSS 2026 a été rejeté). Sources : service-public.fr,
# « Pensions de retraite de base : quelle revalorisation au 1er janvier 2026 ? »
# (https://www.service-public.fr/particuliers/actualites/A17919) ; circulaire
# Cnav 2025/29 du 22/12/2025. C'est la revalorisation 2026 qu'évite un programme
# qui gèle ou sous-indexe les pensions ; les suivantes portent l'inflation du
# moteur de l'année précédente. La part indexée ci-dessus reste déduite du point
# OFCE avec SON hypothèse (1,1 % → 3,7 Md€, soit 336 Md€) : au taux effectif, le
# même gel vaut 3,0 Md€. Les prestations (revalorisées au 1er avril) gardent
# INFLATION_BASE pour 2026 : leur taux effectif n'a pas été vérifié.
REVALORISATION_PENSIONS_2026 = 0.009
RETRAITES_EROSION_PLATEAU_ANS = 7        # revalorisations comptées au plus : renouvellement des cohortes, l'écart au statu quo cesse de croître
# Prestations sociales hors pensions (levier ``prestations_indexation``) : dix
# revalorisations comptées au plus (l'ancien plafond « 10 ans » du levier), sans
# plateau de cohortes — un barème sous-indexé le reste pour tous les
# bénéficiaires. Nommé à la relecture adverse finale de la release E (I-1) :
# c'est aussi le N de la part gardée du Gini au retour d'un gel (min(k, N)/N).
PRESTATIONS_REVALORISATIONS_MAX = 10

# --- Canal redistributif du levier d'âge -----------------------------------
# Reculer l'âge de départ pénalise davantage les catégories à faible espérance
# de vie (COR 2024, « effet hétérogène espérance de vie » : ouvriers −6 ans
# d'espérance de vie vs cadres, taux d'emploi des 55-64 ans 52 % vs 71 %).
# Lot 4 : ZÉRO FAUTE DE SOURCE (règle du mainteneur). Aucune des sources
# consultées (COR, rapport annuel 2024 ; étude d'impact du PLFRSS 2023 ; DREES,
# Les retraités et les retraites 2025 ; Insee Première n° 1946 ; Insee
# Analyses Hauts-de-France n° 155) ne chiffre l'effet d'un âge de départ sur le
# Gini du niveau de vie ; « COR 2024 » ne documente que l'hétérogénéité
# d'espérance de vie et d'emploi des seniors. Sens de la limite : un recul de
# l'âge accroît probablement les inégalités (espérance de vie et emploi des
# seniors plus faibles chez les ouvriers) — effet omis, à l'avantage des
# programmes qui reculent l'âge, au détriment de ceux qui l'avancent.
# Jusqu'au lot 4 : +0,001 par 1,25 année d'écart au droit en vigueur (avant le
# facteur d'atténuation 0,22), sans source. Le mécanisme (écart à la référence
# de l'année, résidu des cohortes) est gardé, pour qu'une valeur sourcée
# puisse y être posée sans toucher au handler.
RETRAITES_GINI_PAR_ANNEE_ECART = 0.0

# Part de l'effet redistributif du canal d'ÂGE ré-émise les années SUIVANT celle
# où la mesure ouvre son écart (lot 4 : l'indexation suit désormais son écart en
# euros, sans résidu). CONVENTION DE MODÉLISATION ASSUMÉE, pas une valeur sourcée :
# une réforme d'âge déplace le niveau des inégalités UNE FOIS (les 100 %), puis
# ne laisse qu'un flux — les nouvelles cohortes de retraités qui entrent chaque
# année dans le régime modifié. L'émission annuelle est CUMULÉE par
# ``gini_cible_cumul`` : sans ce résidu la trajectoire serait plate, avec un
# résidu de 1,0 elle dériverait linéairement avec l'horizon.
RETRAITES_GINI_RESIDU_FLUX = 0.10

# --- Canal indexation : effet redistributif ---------------------------------
# Lot 4 (méthode unique) : l'effet suit l'ÉCART EN EUROS des pensions non
# versées (euros de 2025), × le coefficient GINI_PENSIONS_PAR_MD (§ CANAUX GINI).
# Jusqu'au lot 4 : RETRAITES_GINI_PAR_POINT_DESINDEXATION = 0,005 × (1 −
# indexation) à l'ouverture de l'écart, puis 10 % de flux chaque année, et la
# part gardée min(k, N)/N au retour au calendrier ; son commentaire annonçait
# « +0,005 pour 100 % → 90 % » (un facteur 10 de trop) et citait l'OFCE Policy
# Brief n° 124, qui ne contient aucun indice de Gini. Par Md€, l'ancienne règle
# valait environ −0,00013 à −0,0002, deux à trois fois le coefficient actuel.
# (RETRAITES_PA_GEL_TOTAL = 0,007, « −0,7 %/an de pouvoir d'achat pour un gel
# total », SUPPRIMÉE en v0.6.8 : réémise chaque année, elle composait un niveau
# en croissance. Les pensions non versées entrent désormais au RDB des ménages
# en euros — canal prestations, engine/rdb.py.)

# === PROFILS DE PHASING (montée en charge progressive) ===
# Format : tableau indexé par year_idx (0=Y1=2026, 1=Y2=2027, ...), borné à la dernière valeur.
# Retraites : montée en charge sur cinq ans (linéaire 0,2 → 1,0), hypothèse commune de mise en œuvre, la même pour
# tous les programmes qui n'écrivent aucun rythme (un rythme écrit : `_seniors.termes_ecart_age`), et non un délai
# mesuré. Cinq ans de montée puis un palier, c'est la forme de la courbe « AOD − 1
# an » de la Cour des comptes (« Situation financière et perspectives du système de retraites », février 2025,
# graphique n° 32, p. 71 : âge maintenu à 63 ans à partir de la génération 1964, quand la loi de 2023 montait d'un
# trimestre par génération) ; la courbe « AOD + 1 an symétrique (générations 1964 à 1968) » du même graphique atteint
# son palier en 2033, après six ans. Pour un âge changé d'un coup, les sources ne disent pas toutes la même chose :
# effet dépassant le milliard d'euros dès la première année pour un trimestre (Cour, même rapport, annexe n° 3, p. 95) ;
# solde des retraites à un, deux, cinq ans et à long terme selon la DG Trésor, l'I-MIP et l'OFCE (COR, séance du
# 26/03/2026, document n° 2, tableau 4), dont les montées diffèrent : limite 36 b de la METHODOLOGIE, qui écrit les
# trois lignes. La mention « COR 2024 » qui figurait ici est retirée (26/11/2026) : aucune source de ce nom n'est citée
# pour cette montée.
PHASING_RETRAITES_5ANS = (0.20, 0.40, 0.60, 0.80, 1.00, 1.00)
# Nombre d'années de cette montée, la règle commune (5), dérivé de la table et jamais saisi. Un programme qui écrit un
# autre rythme le pose (décision du mainteneur du 26/11/2026) : `retraites.age_annees_montee` et
# `retraites.duree_annees_montee` donnent le nombre d'années N jusqu'au plein effet, un N-ième par an, qui REMPLACE les
# cinquièmes ; N égal à ce nombre est la règle commune, au bit (`_seniors.part_des_generations`). Une part de l'âge
# appliquée tout de suite (`retraites.age_immediat`) ne passe par aucune montée : pensions en entier dès l'année de
# début, activité aux profils du COR sans délai de progressivité (ABSORPTION_OFFRE_SENIORS, RESORPTION_CHOMAGE_SENIORS).
RETRAITES_ANNEES_MONTEE_REGLE_COMMUNE = PHASING_RETRAITES_5ANS.index(1.00) + 1
# Niches fiscales TGE — Cour des comptes 2024 : débouclage 30-50% Y1, 70% Y2, 100% Y3+.
PHASING_NICHES_FISCALES_TGE = (0.40, 0.70, 1.00, 1.00, 1.00, 1.00)

# === CANAL EMPLOI SENIORS (v0.6.1 — I7 à I10) ===
# Une mesure d'âge n'agit pas seulement sur les pensions versées : elle
# augmente l'offre de travail, donc le PIB potentiel, donc les recettes.
# Les trois briques ci-dessous forment une IDENTITÉ COMPTABLE et ne se
# livrent pas séparément (COR, séance plénière du 26 mars 2026, Document
# n° 3 « Effets macroéconomiques d'une mesure d'âge », encadré 2) :
#   A. moindres dépenses de pension       → handler retraites
#      (RETRAITES_COEFF_AGE_MD_EUR ci-dessus)
#   D. surcroît d'offre de travail → PIB  → OFFRE_SENIORS_* ci-dessous
#   E. bosse de chômage transitoire       → CHOMAGE_SENIORS_* ci-dessous
#   F. fuite sociale résiduelle           → FUITE_SOCIALE_RESIDUELLE
# Les cotisations retraite (ligne B de la Cour) et les autres recettes
# publiques (ligne C) n'ont AUCUN slot : elles naissent entièrement du
# canal PIB, ce qui rend le double comptage structurellement impossible
# (arbitrage du propriétaire, 25/08/2026). Voir RETRAITES_PART_COTISATIONS_PO.
#
# Source commune du volet macro : COR, séance plénière du 26 mars 2026,
# « Impact macroéconomique des leviers d'équilibre financier d'un système de
# retraite », Documents n° 2 (SG-COR, tableau 4), n° 3 (DG Trésor), n° 4
# (I-MIP/CepreHANK), n° 5 (OFCE/EmeRaude) et Dossier en bref.
# https://www.cor-retraites.fr/reunions-du-cor/impact-macroeconomique-leviers-dequilibre-financier-dun-systeme-retraite

# --- D. Offre de travail → NIVEAU de PIB (I7) ---------------------------
# +0,80 pt de NIVEAU de PIB par année d'AOD à long terme : milieu du
# consensus des trois équipes du COR, publié tel quel par le Conseil
# (Dossier en bref du 26/03/2026 : « 0,7 à 0,9 point de PIB », « 210 000 à
# 240 000 emplois »). Modèles individuels à long terme (Doc n° 2, T4) :
# I-MIP 0,93 / OFCE 0,78 / DG Trésor 0,7 à 20 ans.
#
# ATTENTION — c'est un effet de NIVEAU, pas de TAUX. Le moteur ne consomme
# que l'INCRÉMENT annuel de ce niveau (engine/growth.py,
# update_labour_supply) : l'incrément maximal vaut +0,12 pt de croissance,
# une seule année. La v0.6.0 ajoutait « +0,8 pt » au taux de croissance
# CHAQUE année, ce qui composait à ~+8 % de PIB en dix ans — quatorze fois
# l'effet publié. C'était l'une des deux raisons du retrait de ce canal.
OFFRE_SENIORS_PIB_NIVEAU_LT = 0.0080

# Profil d'ABSORPTION macroéconomique — moyenne des trois modèles du COR
# (Doc n° 2, T4 : 0,107 / 0,297 / 0,433 / 0,600 / 0,723 / 0,855 % de PIB aux
# horizons 1 / 2 / 5 / 10 / 20 ans / LT), normalisée sur sa valeur de long
# terme (0,855) : 0,125 / 0,347 / 0,507 / 0,702 / 0,846 / 1,000.
# CHOIX À ASSUMER : les horizons 3, 4 et 6 à 9 ans ne sont pas publiés —
# interpolation log-linéaire entre les points publiés (0,393 et 0,446 pour
# Y3-Y4 ; 0,541 / 0,578 / 0,617 / 0,658 pour Y6-Y9).
# Consommée par le moteur depuis le lot du rythme de l'âge (26/11/2026), et
# seulement pour un rythme écrit par un programme : telle quelle pour la part
# d'un âge appliquée tout de suite (le calibrage du COR est « sans délai de
# progressivité »), multipliée par une montée en N années sinon
# (`_seniors.termes_ecart_age`). La règle commune lit la table câblée
# ci-dessous, dont un test-propriété vérifie qu'elle est le produit de ce profil
# par la montée en charge par cohortes (arrondi au millième).
ABSORPTION_OFFRE_SENIORS = (0.125, 0.347, 0.393, 0.446, 0.507,
                            0.541, 0.578, 0.617, 0.658, 0.702)

# Table effectivement consommée = absorption × montée en charge par cohortes
# (PHASING_RETRAITES_5ANS). CHOIX À ASSUMER : les deux profils décrivent des
# phénomènes distincts — l'absorption du choc par l'économie d'un côté, le
# rythme d'entrée des générations concernées de l'autre ; le calibrage COR
# est explicitement SANS progressivité (Dossier en bref : « Il n'intègre
# aucun délai de progressivité »), quand le volet budgétaire du moteur
# applique déjà une montée en charge sur 5 ans. Le raisonnement est solide,
# le PRODUIT n'est mesuré par personne : sa sensibilité est testée
# (tests/test_emploi_seniors_v061.py, P3 tourne avec ET sans).
PHASING_OFFRE_SENIORS = (0.025, 0.139, 0.236, 0.357, 0.507,
                         0.541, 0.578, 0.617, 0.658, 0.702)

# --- E. Bosse de chômage transitoire (I8) --------------------------------
# +0,18 pt de taux de chômage par année d'AOD, AU PIC.
#
# DÉRIVATION MAISON, à ne JAMAIS présenter comme une estimation officielle :
# la valeur ex ante est irréductiblement NON TRANCHÉE entre les équipes du
# COR (Doc n° 2, T4, à 1 an : DG Trésor 0,00 / I-MIP −0,15 / OFCE +0,55 ; à long
# terme, I-MIP −0,40 et OFCE 0,00 ; relu le 26/11/2026).
# Trois routes indépendantes, convergentes à ±0,04 pt, donnent 0,13 / 0,19 /
# 0,21 (moyenne 0,18) ; elles partent de la part « chômage » du devenir des
# séniors décalés, stable à 26-27 % sur deux méthodologies et deux sources
# de données indépendantes :
#  - Dubois Y. & Koubi M., « Relèvement de l'âge de départ à la retraite :
#    quel impact sur l'activité des séniors de la réforme des retraites de
#    2010 ? », Insee, document de travail G2016/08 (2016) et Insee Analyses
#    n° 30 (05/01/2017) — 26 % (hommes) / 27 % (femmes) ;
#    https://www.insee.fr/fr/statistiques/fichier/2121629/G2016-08.pdf
#  - Rabaté S. & Rochut J., « Employment and substitution effects of raising
#    the statutory retirement age in France », Journal of Pension Economics
#    and Finance 19(3), 2020, p. 293-308 — 27 % ;
#    https://shs.hal.science/halshs-01622346/document
#  - base démographique : population active 31 802 milliers, chômage 7,3 %
#    (COR 26/03/2026, Doc n° 4, note 7).
# Position dans le débat : entre DG Trésor 0,0 et OFCE +0,55, très loin de
# Mésange +0,7 / e-mod.fr +0,5 — ces deux chiffres sont ceux de la note 121
# de la Cour des comptes (février 2025, p. 67 : « le chômage augmente à
# horizon de 10 ans de 0,7 point dans Mesange et de 0,5 point dans e-mod.fr »)
# et le désaveu, lui, est au CORPS de cette même page 67, pas dans la note :
# « les recherches micro-économétriques menées sur la réforme de 2010 ont
# montré que l'évolution du chômage observée ne correspondait pas à celle
# prédite par les modèles ». (Localisation recalée au lot 7 : le verbatim
# était attribué à la note 121, qui porte les chiffres et non le désaveu.)
CHOMAGE_SENIORS_PIC = 0.0018

# Profil de RÉSORPTION — seule série publiée présentant une résorption
# complète : OFCE/EmeRaude (COR 26/03/2026, Doc n° 2, T4 : 0,55 / 0,56 /
# 0,31 / 0,20 / 0,09 / 0,00 pt aux horizons 1 / 2 / 5 / 10 / 20 ans / LT),
# rebasée sur son maximum (0,56 à 2 ans). CHOIX À ASSUMER : Y3-Y4 et Y6-Y9
# sont des interpolations log-linéaires entre points publiés.
# Même usage qu'ABSORPTION_OFFRE_SENIORS ci-dessus : consommée seulement pour un
# rythme écrit par un programme (part tout de suite, montée en N années) ; la
# règle commune lit la table câblée ci-dessous.
# Mécanisme sourcé de la résorption (COR Doc n° 6, partie 3) : l'offre de
# travail accrue ralentit les salaires et le revenu global de l'économie
# augmente — les deux canaux relèvent la demande de travail.
RESORPTION_CHOMAGE_SENIORS = (0.98, 1.00, 0.82, 0.67, 0.554,
                              0.507, 0.465, 0.426, 0.390, 0.357)

# Table effectivement consommée = résorption × montée en charge par cohortes
# (même choix assumé que pour l'offre). Écart de chômage résultant, par
# année d'AOD : 0,035 / 0,072 / 0,089 / 0,097 / 0,100 / 0,091 / 0,084 /
# 0,077 / 0,070 / 0,064 pt — pic +0,10 pt en Y4-Y5.
PHASING_CHOMAGE_SENIORS = (0.196, 0.400, 0.492, 0.536, 0.554,
                           0.507, 0.465, 0.426, 0.390, 0.357)

# --- F. Fuite sociale résiduelle (I9) ------------------------------------
# +9,6 % de la moindre dépense brute de pension, et NON 20 %.
# Cour des comptes, février 2025, p. 67-68, citant DREES note BRET n° 21-43,
# janvier 2022 et DARES note SD-EMT–DSIDE, janvier 2022 (les deux notes
# primaires N'ONT PAS été consultées directement — à citer via la Cour,
# p. 67, note 125, jamais en première main) : « l'augmentation des
# prestations sociales et d'assurance chômage serait de l'ordre de 20 % des
# économies brutes attendues pour le système de retraites. 52 % de cette
# augmentation serait liée aux prestations d'assurance chômage, 36 % aux
# indemnités journalières et 12 % aux minima sociaux. »
# On ne retient donc que 48 % × 20 % = 9,6 % (IJ + minima) : la part
# assurance-chômage (52 %) est DÉJÀ produite endogènement par la catégorie
# de dépense `chomage` du moteur, indexée sur le taux de chômage — que la
# brique E ci-dessus fait précisément bouger. L'inscrire aussi dans le
# handler serait un double comptage.
# Vérification croisée : au pic, +0,10 pt appliqué à la catégorie `chomage`
# (CHOMAGE_DEPENSE_BASELINE_MD, facteur u/u_base avec u_base = 7,6 %) donne
# 0,53 Md€, contre
# 52 % × 20 % × 6,0 = 0,62 Md€ dans la clé DREES/DARES — écart 14 %.
# Corroboration indépendante : Rabaté & Rochut 2020, « crowding out effects
# […] around one fifth of the fiscal gains ».
FUITE_SOCIALE_RESIDUELLE = 0.096

# --- Contrôle du double comptage des cotisations (I10) -------------------
# Constante de CONTRÔLE, pas de calcul : aucun code ne la consomme, seul un
# test-propriété s'en sert. Cour des comptes, février 2025, tableau n° 6,
# p. 72 (décalage d'un an de l'AOD, variante symétrique générations
# 1964-1968, exercice 2035, Md€ constants 2024) : dépenses de retraites
# +6,0 / cotisations retraites +2,4 / autres recettes publiques +9,3 /
# ensemble des APU +17,7. La part des prélèvements additionnels qui relève
# des cotisations retraite vaut donc 2,4 / (2,4 + 9,3) = 20,5 %.
# C'est la grandeur que la DG Trésor DÉDUIT avant d'appliquer son taux de
# 53 % au surcroît de PIB (COR 26/03/2026, Doc n° 3, encadré 2, note 6 :
# « les cotisations retraites sont déduites du surcroît de recettes
# publiques, étant déjà comptabilisées dans le solde du système de
# retraites »). Le moteur, lui, applique ELASTICITE_PO_PIB = 1,0 au PIB : il
# produit donc les DEUX lignes d'un coup — ce qui n'est correct QUE parce
# que le handler retraites n'a aucun slot cotisations.
# Contre-épreuve T5 p. 68 (réforme 2023 entière) : 5,5 / (5,5 + 10,9) =
# 33,5 % ; l'écart s'explique par l'objet (T5 mêle 2 ans d'AOD ET
# l'accélération de la durée d'assurance). Fourchette de contrôle 20-33 %.
RETRAITES_PART_COTISATIONS_PO = 0.205

# === CALIBRATION PRÉVENTION SANTÉ (v0.6.1, I19-I20) ===
# Curseur `sante.prevention_budget` (handlers/depenses.py, « MESURE 2 :
# PRÉVENTION ») : budget ABSOLU de prévention institutionnelle, dont le
# handler ne consomme que l'écart à la base.
#
# --- I19 : l'assiette et l'amplitude du curseur ---------------------------
# Deux sources indépendantes, MÊME nomenclature (System of Health Accounts) :
# - DREES, « Les dépenses de santé en 2023 — Résultats des comptes de la
#   santé », Panoramas édition 2024, FICHE 21, TABLEAU 1 (et série longue) :
#   prévention institutionnelle 7 516 M€ en 2023. L'édition 2025 a RÉVISÉ la
#   série : 8 657 M€ en 2023 et 8 731 M€ en 2024 (PLFSS 2026, annexe 5
#   « Prévention », p. 47, source DREES, comptes de la santé), sur une dépense
#   courante de santé au sens international (DCSi) de 333 Md€ (même annexe,
#   p. 79). La base 7,5 du curseur appartient à l'ancien millésime ; la passer
#   à ≈ 8,7 est une décision ouverte (release de paramètres), qui réduirait la
#   tranche avec retour à ≈ 2,6 Md€ (la borne, en niveau, ne bouge presque pas).
#   https://drees.solidarites-sante.gouv.fr/sites/default/files/2025-02/Les%20d%C3%A9penses%20de%20sant%C3%A9%20en%202023_MEL2ok.pdf
# - OCDE, « Health at a Glance 2025 — Country note : France », novembre 2025 :
#   « France spends 2.3 % of total health spending on prevention […] less than
#   the OECD average of 3.4 % ».
#   https://www.oecd.org/en/publications/2025/11/health-at-a-glance-2025-country-notes_2f94481e/france_fc92ff53.html
#   ⇒ 2,3 % × 333 = 7,66 Md€ : les deux chemins coïncident à 1 % près.
#
# DEUX PIÈGES DE LECTURE, tous deux documentés dans METHODOLOGIE.md :
# (a) la bosse 2020-2022 (9 272 → 16 515 → 12 175 M€) est du COVID (tests,
#     vaccins, masques) et ne doit JAMAIS servir de base — l'OCDE note le
#     retour « to historical levels of 3 % in 2023 » ;
# (b) le périmètre SHA EXCLUT la prévention en consultation ordinaire, les
#     dépistages hors dépistage organisé, une grande partie de la vaccination
#     et la prise en charge des facteurs de risque (toutes en CSBM). En
#     périmètre large la Cour des comptes chiffre l'effort français à
#     ≈ 15 Md€/an (« La politique de prévention en santé », communication au
#     comité d'évaluation et de contrôle de l'Assemblée nationale, 1er
#     décembre 2021, p. 44, données 2016) : le curseur pilote l'agrégat SHA,
#     PAS les 15.
DEPENSE_COURANTE_SANTE_MD_EUR = 333.0  # DCSi 2024 (DREES, comptes de la santé éd. 2025)
PREVENTION_PART_FRANCE = 0.023         # OCDE, Health at a Glance 2025, country note France
PREVENTION_PART_OCDE = 0.034           # idem, moyenne OCDE
PREVENTION_BASE_MD_EUR = 7.5           # DREES fiche 21 T1 (7 516 M€ en 2023) ≈ 2,3 % × DCSi
# Borne haute du curseur = convergence vers la moyenne OCDE. DÉRIVÉE, pas
# saisie : l'amplitude (0 → +3,7 Md€/an) est ainsi sourcée, alors que
# l'amplitude de la v0.5.1 (0 → +3,0) l'était par accident.
PREVENTION_PLAFOND_MD_EUR = round(
    PREVENTION_BASE_MD_EUR
    + (PREVENTION_PART_OCDE - PREVENTION_PART_FRANCE) * DEPENSE_COURANTE_SANTE_MD_EUR,
    1,
)  # = 11,2 Md€
#
# --- I20 : le taux de compensation (le dernier « repas gratuit ») ---------
# La v0.5.1 écrivait `roi_cumul = min(annees_roi * 0.25, 2.0)`, et son
# commentaire assumait le résultat : à partir de 2034, la mesure ne coûtait
# plus rien. Sémantique réelle : à 1,00 l'euro dépensé est intégralement
# gagé ; à 2,00 la mesure RAPPORTE autant qu'elle coûte, chaque année, pour
# toujours (+10 Md€/an de prévention réduisaient la dette 2035 d'environ
# 42 Md€). Trois sources primaires l'interdisent :
# - Cohen J.T., Neumann P.J., Weinstein M.C., « Does Preventive Care Save
#   Money? Health Economics and the Presidential Candidates », New England
#   Journal of Medicine 358(7):661-663, 14/02/2008, DOI 10.1056/NEJMp0708558
#   — 19 % seulement des interventions préventives sont cost-saving (599
#   études, ~1 500 ratios dont 279 préventifs), contre 18 % des traitements
#   curatifs : l'espérance du retour est très inférieure à 1.
#   https://www.nejm.org/doi/full/10.1056/NEJMp0708558
# - van Baal P.H.M. et al., « Lifetime Medical Costs of Obesity : Prevention
#   No Cure for Increasing Health Expenditure », PLoS Medicine 5(2):e29,
#   05/02/2008 — « lifetime health expenditure was highest among
#   healthy-living people » : les années de vie gagnées coûtent, contre-effet
#   entièrement absent du moteur.
#   https://journals.plos.org/plosmedicine/article?id=10.1371/journal.pmed.0050029
# - Vos T. et al., « ACE-Prevention Final Report », University of Queensland /
#   Deakin University, septembre 2010 —
#   23 interventions préventives dominantes sur 123 évaluées (25 sur 150 avec
#   les 2 curatives), dont 20 forment le paquet « dominant » : 4,6 Md AU$
#   investis ⇒ 11 Md AU$ d'économies de santé, ratio 2,4 (rapport, p. 23 et
#   25). C'est la BORNE HAUTE ABSOLUE (sélection optimale, vie entière), pas
#   une moyenne.
#   https://public-health.uq.edu.au/files/571/ACE-Prevention_final_report.pdf
# - OCDE, « The Heavy Burden of Obesity — The Economics of Prevention », 2019,
#   CHAPITRE 6 (Goryakin et al.) — la meilleure intervention y vaut 13 Md USD
#   PPA cumulés 2020-2050 sur 36 pays, soit ≈ 0,012 Md€ par pays et par an.
#   Le « six-fold economic return » du résumé exécutif du MÊME rapport est un
#   retour PIB/emploi, pas budgétaire : hors périmètre d'un solde public.
#   https://www.oecd.org/en/publications/the-heavy-burden-of-obesity_67450d67-en/full-report/component-11.html
#
# ⚠️ CE QUI N'EXISTE PAS, et ne doit jamais être fabriqué (§ B.3-22 du dossier
# de sourcing v0.6.1) : l'effet budgétaire net d'un euro SUPPLÉMENTAIRE de
# prévention EN FRANCE n'est publié par aucune institution. L'IGAS n° 2024-027R
# (Bras & Monasse, oct. 2024) dit pourquoi — le champ « est encore peu
# structuré en France, et mobilise de façon insuffisante des analyses
# d'efficience » (synthèse, § 1 ; cf. aussi le titre du § 1.3.3 : « L'absence
# de dynamique en France autour des études d'efficience »). [v0.6.3 : la
# citation qui figurait ici auparavant n'apparaissait dans aucun des deux
# rapports IGAS — remplacée par le libellé réel, vérifié au PDF.]
# PREVENTION_OFFSET_CENTRAL_CAP est donc — et restera — un CHOIX DE
# MODÉLISATION ASSUMÉ, borné par la littérature internationale ci-dessus,
# JAMAIS présenté comme sourcé. Ce que les sources établissent, c'est
# seulement qu'il est < 1 (d'où le plafond dur) et qu'il est différé.
#
# Ancrage français des ordres de grandeur — Cour des comptes, note sur
# l'Ondam du 14/04/2025 (https://www.ccomptes.fr/fr/documents/74821) :
# 1 an d'espérance de vie sans incapacité ≈ 1,5 Md€ économisés ; prévention
# des maladies chroniques 400 M€ ; prévention de la perte d'autonomie jusqu'à
# 1,2 Md€ ⇒ ≈ 1,6 Md€ à horizon 2029, et par un MEILLEUR CIBLAGE, pas par une
# dépense additionnelle. C'est la borne haute crédible pour la France.
#
# Le délai de 4 ans (contre 2) : Fourcade N. & Cash R., « Comment évaluer
# l'efficacité économique de la prévention ? », Regards n° 61 (EN3S), mai
# 2023, p. 41 (« les bénéfices économiques de la prévention sont souvent
# postérieurs aux dépenses engagées ») et ACE-Prevention (14 % de la dépense
# décaissée en année 1).
# La forme de la rampe est une CONVENTION : aucune courbe de rendement
# décroissant n'est publiée (§ B.3-24), mais deux éléments convergents
# interdisent un rendement constant et non borné — Cohen 2008 (« des
# dépistages fréquents sont plus efficaces mais moins efficients ») et
# l'IGAS 2024 (aucune évaluation d'efficience disponible en France).
# NB de sourcing (corrigé à la release E, vérification du 12/11/2026) : le
# rapport de la Cour des comptes « La politique de prévention en santé »
# (communication au comité d'évaluation et de contrôle de l'Assemblée
# nationale, 1er décembre 2021) EXISTE ; une version antérieure de ce
# commentaire le disait introuvable, par confusion avec une autre attribution
# à la Cour, sur les retraites, réellement introuvable (§ B.1-5, garde de
# citation). Il chiffre l'effort à ≈ 15 Md€ en périmètre large (données 2016)
# et juge que ces dépenses « produisent néanmoins des résultats médiocres »
# (p. 29), mais ne publie AUCUN taux de rendement : il sert au périmètre
# ci-dessus, pas au taux de compensation, que les deux appuis restants
# bornent.
PREVENTION_OFFSET_HARD_CEILING = 1.00   # plafond DUR : au-delà, la mesure se paierait elle-même
PREVENTION_OFFSET_CENTRAL_CAP = 0.50    # plafond central — CHOIX DE MODÉLISATION ASSUMÉ
PREVENTION_OFFSET_RAMP_PER_YEAR = 0.10  # montée en charge annuelle du taux (convention)
PREVENTION_OFFSET_LAG_YEARS = 4         # années pleines sans aucun retour


def _valider_domaine_prevention(cap_central, plafond_dur, rampe, delai):
    """Garde de domaine des constantes de prévention.

    Même philosophie que ``GINI_SOFT_FLOOR < GINI_BASE < GINI_HARD_CEILING`` :
    un recalibrage qui inverserait les bornes rendrait la prévention gratuite
    sans qu'aucun test de trajectoire ne le voie sur l'horizon publié.
    ``raise`` et non ``assert`` : ``python -O`` strip les asserts, la garde
    doit survivre en prod.
    """
    if not 0 < cap_central <= plafond_dur <= 1:
        raise ValueError(
            "Prevention : 0 < CENTRAL_CAP <= HARD_CEILING <= 1 requis "
            f"(reçu cap={cap_central}, plafond={plafond_dur}) — au-delà de 1 "
            "la mesure rapporterait plus qu'elle ne coûte, ce qu'aucune source "
            "n'autorise."
        )
    if rampe <= 0 or delai < 0:
        raise ValueError(
            f"Prevention : rampe > 0 et délai >= 0 requis (reçu rampe={rampe}, "
            f"délai={delai})"
        )


_valider_domaine_prevention(
    PREVENTION_OFFSET_CENTRAL_CAP,
    PREVENTION_OFFSET_HARD_CEILING,
    PREVENTION_OFFSET_RAMP_PER_YEAR,
    PREVENTION_OFFSET_LAG_YEARS,
)

# === CALIBRATION ALLOCATION SOCIALE UNIQUE (v0.6.1, I22-I26) ===
# Handler `asu` (handlers/depenses.py, `_apply_asu`). La v0.5.1 en faisait une
# machine à économies (−11,5 Md€/an à plein régime) ; la SEULE évaluation
# administrative de la réforme chiffre un effet budgétaire pérenne compris
# entre 0 et +2 Md€/an de COÛT. Ce bloc remplace six coefficients dont trois
# portaient une source introuvable ou réfutée.
#
# --- SOURCE PIVOT ---------------------------------------------------------
# Assemblée nationale, commission des affaires sociales, « Mission "flash" sur
# l'opportunité et les modalités de la création d'une allocation sociale
# unique », rapporteures N. Colin-Oesterlé et S. Runel, JUILLET 2025 —
# restitue les chiffrages DREES + Igas (modèle Ines) de JUIN 2024.
# https://www.assemblee-nationale.fr/dyn/17/documents/mf%20alloc/l17n781706050_document.pdf
#
# Fait n° 1 — le périmètre. « Le contenu de cette réforme s'est clarifié et
# l'objectif s'est révélé être davantage une harmonisation des bases de
# ressources et une évolution des barèmes qu'une création d'allocation unique
# […] créer une allocation unique pour tous stricto sensu n'est pas
# souhaitable. » Périmètre effectif = RSA + prime d'activité + APL, via un
# « revenu social de référence ». Les prestations familiales N'Y SONT PAS
# (position identique de F. Lenglart : « unifier […] et non pas les
# fusionner »). Montants publiés (2022) : RSA 11,97 Md€, prime d'activité
# 10 Md€ (10,6 Md€ en 2024, Cour des comptes 2026), APL 15,4 Md€ ; les
# « allocations familiales » que le moteur chiffrait 52 Md€ valent en réalité
# 32,3 Md€ de prestations familiales, ET sont hors réforme.
#
# Fait n° 2 — les seuls scénarios chiffrés COÛTENT :
#   référence à coût constant  : 0 Md€/an, −0,3 à −0,4 pt de pauvreté,
#                                3,9 M de gagnants pour 4,0 M de PERDANTS ;
#   référence +2 Md€ pérennes  : +2 Md€/an, −0,6 pt ;
#   scénario bis +2 Md€        : +2 Md€/an, −1,1 pt, 4,6 M de gagnants
#                                (+110 €/mois) et 2,9 M de perdants.
#
# Fait n° 3 — les économies de gestion ne sont PAS chiffrées, et la mission le
# dit : « les moyens à la disposition des rapporteurs durant cette mission
# n'ont pas permis d'en estimer précisément le montant ».
ASU_PERIMETRE_MD_EUR = 39.0   # périmètre de la réforme : RSA + prime d'activité + APL
# NB de sourcing (§ B) — écart SIGNALÉ, PAS COMBLÉ : la somme des trois lignes
# citées vaut 37,4 Md€ (11,97 + 10 + 15,4) là où le récapitulatif du dossier de
# sourcing v0.6.1 retient 39 Md€ pour ce même périmètre. AUCUNE des sources
# consultées n'écrit la réconciliation de ces 1,6 Md€ : on ne l'invente pas, et
# on ne bricole pas non plus la somme pour qu'elle tombe juste.
# Ce qui rend l'écart SANS ENJEU de chiffrage — et il faut le dire, sinon un
# lecteur croira que 39 Md€ multiplie quelque chose : cette constante n'entre
# dans AUCUN calcul du handler. C'est un LIBELLÉ, pas un coefficient (verrouillé
# par `test_perimetre_est_un_libelle_pas_un_coefficient`). Elle existe pour que
# le périmètre officiel soit lisible là où le moteur affichait « 90 Md€ dont
# 52 d'allocations familiales » — deux erreurs en une, le montant ET le champ.
ASU_PLAFONNEMENT_MIN = 0.50      # 50 % du SMIC net — borne basse du curseur
ASU_PLAFONNEMENT_MAX = 0.70      # 70 % du SMIC net — borne haute du curseur
ASU_PLAFONNEMENT_DEFAUT = 0.65   # défaut moteur (config.py)
#
# --- I23 : l'économie de gestion, arithmétiquement bornée -----------------
# Cour des comptes, « La prime d'activité », communication au Sénat (art. 58-2°
# LOLF), janvier 2026 — annexe au rapport d'information Sénat n° 728
# (2025-2026), MM. Bazin et Barros, déposé le 10/06/2026, chapitre « Le coût de
# la gestion par la CNAF », p. 101-102.
# https://www.senat.fr/rap/r25-728/r25-728-annexe.pdf
#   coûts de gestion TOTAUX de la CNAF (2023)          ≈ 3 Md€
#   gestion de la prime d'activité (coût complet)      360 M€ (79 €/dossier/an)
#   gestion du RSA                                     282 M€ (2018), 265 (2019)
#   plafond quinquennal de gestion (COG)               9,5 Md€ (2018-2022)
#                                                      → 12,7 Md€ (2023-2027), +34 %
# ⇒ `ECO_SIMPLIFICATION = 6,0 Md€/an` représentait le DOUBLE de la gestion de
# TOUTE la branche famille : même en supprimant intégralement la CNAF on
# n'économise que 3 Md€. Sur le périmètre réel de l'ASU la masse mobilisable
# est de 0,8 à 1,0 Md€/an. Et le sens de court terme est NÉGATIF : la COG
# 2023-2027 augmente les moyens de gestion de 34 %, notamment pour absorber
# « le pic d'activité en relation de service lié à la "solidarité à la
# source" » (≈ 700 ETPMA en CDD) — la réforme coûte de la gestion avant d'en
# économiser.
# ⚠️ Ce que la valeur retenue N'EST PAS (§ B.3-26) : une estimation officielle.
# La mission parlementaire DÉCLARE ne pas avoir pu chiffrer ces économies. Le
# 0,3 Md€/an est une DÉRIVATION (part de la gestion CNAF mobilisable), à
# présenter comme telle. La source retirée — « médiane IFRAP » — est une note
# de think tank auditionnée au titre de la société civile au même rang que le
# collectif Alerte : faire porter le coefficient le plus lourd de l'ASU par une
# note de plaidoyer était un risque de neutralité direct (§ C.2), indépendamment
# de la justesse du chiffre.
ASU_GESTION_CNAF_TOTALE_MD_EUR = 3.0    # gestion de TOUTE la branche famille (Cour/Sénat n° 728)
ASU_GESTION_MOBILISABLE_MD_EUR = 1.0    # borne haute de la masse mobilisable sur RSA + PA + APL
ASU_ECO_SIMPLIFICATION_MD_EUR = 0.3     # central retenu (dérivation, fourchette 0,2-0,5)
#
# --- I24 : la fraude structurelle sort de l'ASU ---------------------------
# Cour des comptes, « Certification des comptes du régime général de sécurité
# sociale et du CPSTI — exercice 2024 », mai 2025.
# https://www.ccomptes.fr/sites/default/files/2025-05/20250516-certification-comptes-securite-sociale-2024.pdf
# L'indicateur de risque financier résiduel à 24 mois vaut 8,0 % ⇒ 6,3 Md€ en
# 2024. Ce n'est PAS un gisement : « Les indus non détectés représentent 64 %
# des anomalies estimées au titre de ces trois prestations (36 % pour les
# rappels) » — 30 à 36 % de ce montant est de l'argent DÛ aux allocataires, que
# détecter AUGMENTE la dépense. Le résidu de fraude qualifiée est par ailleurs
# déjà porté par le curseur « Fraude sociale », dont l'ASU réduit le potentiel
# de 30 % (contrat anti-double-comptage `_phasing.asu_phasing`, option A).
# ⇒ aucune constante : la composante est SUPPRIMÉE du handler.
#
# --- I22/I26 : l'effort pérenne remplace l'« économie de plafonnement » ----
# Le curseur `asu_plafonnement` pilotait une économie de 4 à 8 Md€/an qu'AUCUNE
# source ne porte. Il pilote désormais l'effort budgétaire pérenne, dont
# l'amplitude est exactement celle des scénarios DREES/Igas : de la variante
# « à coût constant » (0) à la variante « +2 Md€ pérennes ».
# CONVENTION DÉCLARÉE (§ B) : la DREES/Igas ne publie pas de correspondance
# entre un niveau de plafond et un montant d'effort. L'interpolation linéaire
# entre les deux bornes est un CHOIX DE MODÉLISATION, retenu parce qu'il garde
# le sens économique du curseur (un plafond plus généreux coûte plus cher) sans
# ajouter aucune valeur hors de l'amplitude chiffrée.
ASU_EFFORT_PERENNE_MAX_MD_EUR = 2.0     # variante « +2 Md€ pérennes » (DREES/Igas juin 2024)
#
# Plancher du SOLDE pérenne (effort net de l'économie de gestion), en Md€/an.
# La variante la MOINS coûteuse que la DREES/Igas ait chiffrée est celle
# « à coût constant » : effet budgétaire pérenne EXACTEMENT NUL, pour 3,9 M de
# gagnants et 4,0 M de perdants. Aucun des scénarios publiés ne dégage
# d'économie nette (fait n° 2 du § I22). L'économie de gestion, elle, est une
# DÉRIVATION (§ B.3-26) : elle peut au mieux COMPENSER l'effort qu'elle
# accompagne, jamais retourner le signe de la réforme.
# Sans ce plancher, l'interpolation linéaire de l'effort (0 → 2,0 Md€ sur
# [50 % ; 70 %]) passait sous les 0,3 Md€/an de gestion pour tout plafond
# inférieur à 53 % — dont le premier cran du curseur — et la réforme dégageait
# un gain net permanent de 0,3 Md€/an que la source ne documente nulle part
# (défaut relevé par la revue adverse de phase 1, corrigé au lot 7).
ASU_SOLDE_PERENNE_PLANCHER_MD_EUR = 0.0
#
# --- I22 : le coût de transition, absent du moteur ------------------------
# AN, mission flash juillet 2025 : « un coût cumulé de 2 à 13,4 milliards
# d'euros [sur quatre ans] — hors hausse du taux de recours (2,4 milliards
# d'euros d'après DGALN) ». Rapport Lenglart 2024 : surcoût de transition avec
# compensation 5 à 5,8 Md€ (3,9 à 4,7 Md€ relativement à l'effort pérenne de
# 2 Md€). La v0.5.1 ne portait que 0,5 Md€, en 2026, et rien ensuite.
# ⚠️ Réduire le non-recours AUGMENTE la dépense : le moteur traitait la baisse
# du non-recours comme un pur gain redistributif gratuit.
# CHOIX ASSUMÉS, tous deux déclarés plutôt que comblés :
#  (a) valeur retenue = le PLANCHER de la fourchette officielle. C'est le choix
#      le moins pénalisant pour les programmes qui portent l'ASU — la
#      correction joue déjà contre eux, elle ne doit pas surcharger ;
#  (b) profil UNIFORME sur les quatre années : SIMPLIFICATION ASSUMÉE.
#      [v0.6.3 : la justification antérieure (« la source publie une enveloppe
#      cumulée, jamais un profil annuel ») était FAUSSE — le rapport de la
#      mission flash contient une table « Trajectoire du surcoût selon le mode
#      de transition » avec les profils annuels (ex. Tr5+JR2 total 2,0 =
#      0,0/2,1/0,9/0,0). Le profil uniforme reste retenu comme simplification,
#      il n'est plus présenté comme imposé par la source.] ;
#  (c) [v0.6.3, RÉVISÉ] la hausse du recours (2,4 Md€/an, DGALN via la mission
#      flash) est désormais PÉRENNE, montant avec le phasing : le chiffrage
#      officiel se déclare lui-même « hors hausse du taux de recours (2,4
#      milliards d'euros d'après la DGALN) » — l'ajouter n'est pas du double
#      comptage, c'est COMPLÉTER le chiffrage de la source. Le rattachement
#      antérieur à la seule montée en charge (0,6 Md€/an × 4 ans puis zéro)
#      n'était soutenu par aucune source. Ordre de grandeur du gisement
#      total si recours à 100 % : ≈ 2,5 Md€/an RSA (DREES ER n° 1370,
#      05/2026) + ≈ 5,3 Md€/an prime d'activité (ER n° 1379, 08/07/2026)
#      ≈ 7,8 Md€/an — AUCUN scénario de la mission ne suppose le recours
#      intégral, le moteur retient le seul montant que la source attache à
#      la réforme (2,4). Que cela retourne un levier « économies » en coût
#      est le constat de la source, pas un choix du modèle.
ASU_COUT_TRANSITION_PLANCHER_MD_EUR = 2.0    # borne basse publiée (4 ans, cumulé)
ASU_COUT_TRANSITION_PLAFOND_MD_EUR = 13.4    # borne haute publiée (4 ans, cumulé)
ASU_COUT_TRANSITION_RETENU_MD_EUR = ASU_COUT_TRANSITION_PLANCHER_MD_EUR
ASU_COUT_RECOURS_MD_EUR = 2.4                # hausse du taux de recours (DGALN, volet logement)
ASU_TRANSITION_ANNEES = 4                    # durée de la montée en charge (ASU_PHASING_SCHEDULE)
#
# --- I25 : aucun effet emploi, aucune compétitivité ------------------------
# Cour des comptes 2026, rapport prime d'activité, CHAPITRE 3, dont le titre
# est : « Des effets significatifs sur les revenus des ménages modestes mais
# pas d'effets observables sur l'emploi ». « L'étude conduite par l'Institut
# des politiques publiques à la demande de la Cour montre que la réforme de la
# prime d'activité de 2019 n'a pas eu d'effets observables sur l'emploi […] et
# ce dans les différentes sous-populations analysées. » « Près de 80 % des
# personnes interrogées affirment ne pas tenir compte de la prime d'activité
# dans leur comportement d'emploi » (189 577 allocataires tirés au sort,
# 6 519 répondants, redressé). Étude sous-jacente : IPP, « La réforme de 2019
# de la prime d'activité », octobre 2023, co-financement Cour des comptes /
# DGCS, publiée par France Stratégie.
# https://www.strategie-plan.gouv.fr/files/files/Actualites/2023-10-30%20-%20Rapport%20IPP%20-%20La%20r%C3%A9forme%20de%202019%20de%20la%20prime%20d%E2%80%99activit%C3%A9/ipp_-_reforme_2019_prime_dactivite_-_octobre_2023_v3.pdf
# Un dispositif de 10,6 Md€ et 4,81 M de bénéficiaires ne produit aucun effet
# emploi mesurable ⇒ il est exclu qu'une refonte de barèmes en produise un.
# ⇒ aucune constante : les canaux `chomage` et `competitivite` sont SUPPRIMÉS.
#
# --- I26 : pouvoir d'achat et Gini ----------------------------------------
# POUVOIR D'ACHAT — dérivable, et beaucoup plus petit que les +0,3 % du code.
# Reconstruction depuis le scénario bis DREES/Igas : 4,6 M × 110 €/mois × 12 =
# +6,1 Md€ de gains, 2,9 M × 110 €/mois × 12 = −3,8 Md€ de pertes, soit un
# transfert net de ≈ +2,3 Md€/an — c'est-à-dire, par construction, l'effort
# budgétaire lui-même. L'effet sur le revenu disponible agrégé vaut donc
# l'effort rapporté au RDB, et il est NUL à coût constant (pur transfert entre
# ménages).
# Assiette : le dossier v0.6.1 cite « environ 1 700 Md€ » comme ORDRE DE
# GRANDEUR non sourcé et renvoie explicitement à l'assiette du moteur. On
# retient donc les 1 380 Md€ déjà utilisés dans ce fichier pour dériver
# l'ex-INDEXATION_BASELINE_RATIO. L'écart entre
# les deux assiettes n'est pas arbitré : avec 1 700 Md€ l'effet PA serait 19 %
# plus faible. Sensibilité à publier, pas à masquer.
# Lot 4 : ce montant est la MASSE DES NIVEAUX DE VIE du champ de l'INSEE
# (niveau de vie moyen × nombre d'unités de consommation), et non le revenu
# disponible brut des comptes nationaux (1 870 Md€, RDB_MENAGES_2025_MD_EUR) :
# ordre de grandeur déduit, 30 900 € par unité de consommation (INSEE, 2024)
# × environ 44,5 millions d'unités ≈ 1 370 Md€, ±3 %. L'étiquette « INSEE 2024,
# RDB » portée jusqu'au lot 4 était fausse ; le nom historique est gardé.
MASSE_NIVEAUX_DE_VIE_MD_EUR = 1380.0   # Y du Gini : masse des niveaux de vie (voir ci-dessus)
RDB_MENAGES_MD_EUR = MASSE_NIVEAUX_DE_VIE_MD_EUR   # nom historique (ASU, tests)
# v0.6.8 : ne sert PLUS qu'à la borne Gini ci-dessous (l'indice de pouvoir
# d'achat lit RDB_MENAGES_2025_MD_EUR, 1 870 Md€, INSEE). L'aligner
# changerait le Gini : passe dédiée (colonne Gini figée en v0.6.8).
#
# GINI — ⚠️ AUCUNE SOURCE NE PUBLIE L'EFFET GINI DE L'ASU (§ B.3-25). Les
# scénarios officiels donnent un TAUX DE PAUVRETÉ ; convertir −1,1 pt de
# pauvreté en points de Gini serait une dérivation non sourcée. Le moteur ne
# la fabrique pas. Ce qu'il retient à la place est une BORNE THÉORIQUE
# entièrement explicite, présentée comme telle :
#   un transfert net de E Md€ vers le bas de la distribution déplace l'indice
#   de Gini de ΔG = (E / RDB) × (C − G), où C est le coefficient de
#   concentration du transfert. En posant C = −1 — le cas LIMITE où la totalité
#   du transfert est reçue par le tout premier centile — on obtient la plus
#   grande amélioration arithmétiquement possible : ΔG = −(E / RDB) × (1 + G).
# Toute concentration réelle est moins extrême, donc l'effet réel est PLUS
# PETIT.
# Lot 4 (méthode unique, § CANAUX GINI ; arbitrage du mainteneur) : le levier
# ne retient plus ce majorant. Il prend le coefficient des prestations ciblées
# de l'INSEE au classement final (GINI_SOLIDARITE_PAR_MD : prestations
# familiales, aides au logement, minima sociaux, prime d'activité, la famille
# que l'ASU fusionne), × le transfert net (effort + recours). Limite déclarée,
# de sens non établi : la concentration propre du transfert net de l'ASU n'est
# publiée nulle part (le scénario bis DREES/Igas compte 4,6 millions de
# gagnants et 2,9 millions de perdants, sans les répartir par dixième). Ordre
# de grandeur : à +2 Md€/an, l'indice baisse d'environ 0,001. La borne
# ci-dessous reste la borne arithmétique d'une prestation (C = −1), que gardent
# les tests de borne.
ASU_GINI_BORNE_PAR_MD_EUR = (1.0 + GINI_BASE) / RDB_MENAGES_MD_EUR


def _valider_domaine_asu(eco_simplification, mobilisable, gestion_totale,
                         effort_max, perimetre, transition, plancher, plafond):
    """Garde de domaine des constantes ASU.

    Deux impossibilités doivent rester INATTEIGNABLES par recalibrage, parce
    qu'elles sont exactement les défauts que le lot 5 corrige :
    1. une économie de gestion supérieure à la masse mobilisable, elle-même
       supérieure à la gestion de toute la branche famille (le 6,0 Md€/an de
       la v0.5.1 valait le double des 3 Md€ de la CNAF) ;
    2. un coût de transition hors de la fourchette officiellement publiée.
    ``raise`` et non ``assert`` : ``python -O`` strip les asserts, la garde
    doit survivre en prod.
    """
    if not 0 <= eco_simplification <= mobilisable <= gestion_totale:
        raise ValueError(
            "ASU : 0 <= ECO_SIMPLIFICATION <= MOBILISABLE <= gestion CNAF "
            f"totale requis (reçu {eco_simplification} / {mobilisable} / "
            f"{gestion_totale}) — au-delà, l'ASU économiserait plus que ne "
            "coûte la gestion de toute la branche famille (Cour des comptes, "
            "Sénat n° 728, p. 101-102)."
        )
    if not plancher <= transition <= plafond:
        raise ValueError(
            f"ASU : coût de transition {transition} hors de la fourchette "
            f"publiée [{plancher} ; {plafond}] Md€ cumulés sur quatre ans "
            "(AN, mission flash juillet 2025)."
        )
    if not 0 < effort_max <= perimetre:
        raise ValueError(
            f"ASU : effort pérenne maximal {effort_max} incohérent avec le "
            f"périmètre {perimetre} Md€."
        )


_valider_domaine_asu(
    ASU_ECO_SIMPLIFICATION_MD_EUR,
    ASU_GESTION_MOBILISABLE_MD_EUR,
    ASU_GESTION_CNAF_TOTALE_MD_EUR,
    ASU_EFFORT_PERENNE_MAX_MD_EUR,
    ASU_PERIMETRE_MD_EUR,
    ASU_COUT_TRANSITION_RETENU_MD_EUR,
    ASU_COUT_TRANSITION_PLANCHER_MD_EUR,
    ASU_COUT_TRANSITION_PLAFOND_MD_EUR,
)


def asu_plafonnement_borne(plafonnement: float) -> float:
    """Plafond ASU ramené dans le domaine publié [50 % ; 70 %] du SMIC net.

    SOURCE UNIQUE du bornage, consommée par ``asu_effort_perenne_md_eur`` ET
    par le libellé publié du handler : une valeur hors domaine (API, scénario
    mal encodé) ne doit jamais être ni chiffrée ni AFFICHÉE, sinon le lecteur
    voit un plafond que la DREES/Igas n'a pas simulé.

    NaN → la borne HAUTE, comportement rétabli au lot 7. ``min(max(…))``
    PROPAGE NaN (``0,50 > nan`` est faux, donc ``max`` retient ``nan`` ; idem
    pour ``min``) : le NaN traversait le bornage, contaminait l'effort, le
    solde et toute la trajectoire de dette, et le libellé publié affichait
    « plafond nan% ». Rendre la borne haute est le seul choix conservateur
    disponible — c'est la lecture la plus COÛTEUSE du domaine, donc une valeur
    illisible ne peut jamais acheter une économie. Ce chemin n'est pas
    théorique : la porte unique ``validate_param_domains`` CLAMPE un NaN au
    lieu de lever en mode tolérant, le handler chiffre donc bien ce que ce
    bornage lui rend (même raisonnement que ``_seniors``).
    """
    if plafonnement != plafonnement:      # NaN, seul réel non égal à lui-même
        return ASU_PLAFONNEMENT_MAX
    return min(max(plafonnement, ASU_PLAFONNEMENT_MIN), ASU_PLAFONNEMENT_MAX)


def asu_effort_perenne_md_eur(plafonnement: float) -> float:
    """Effort budgétaire pérenne (Md€/an) pour un plafond donné, en régime.

    Interpolation linéaire DÉCLARÉE (cf. bloc ci-dessus) entre les deux seules
    variantes chiffrées par la DREES/Igas : « à coût constant » (0 Md€/an) au
    plafond le plus bas, « +2 Md€ pérennes » au plafond le plus haut. Bornée
    des deux côtés : une entrée hors domaine est ramenée dans l'amplitude
    publiée, jamais extrapolée.
    """
    borne = asu_plafonnement_borne(plafonnement)
    part = (borne - ASU_PLAFONNEMENT_MIN) / (ASU_PLAFONNEMENT_MAX - ASU_PLAFONNEMENT_MIN)
    return ASU_EFFORT_PERENNE_MAX_MD_EUR * part


def asu_solde_perenne_md_eur(plafonnement: float) -> float:
    """Solde budgétaire pérenne de l'ASU en régime (Md€/an, > 0 = coût).

    SOURCE UNIQUE de ce que la réforme coûte une fois montée en charge :
    l'effort de barème, NET de la seule économie défendable (la gestion), et
    PLANCHÉ à ``ASU_SOLDE_PERENNE_PLANCHER_MD_EUR``.

    Le plancher n'est pas une précaution numérique, c'est le contenu de la
    source : la variante la moins coûteuse chiffrée par la DREES/Igas est
    « à coût constant » — solde EXACTEMENT nul. Une économie de gestion
    dérivée ne peut pas faire mieux que la variante officielle la plus
    favorable ; elle compense l'effort, elle ne le retourne pas.

    Le handler ne fait que consommer cette fonction et lui appliquer la montée
    en charge : le plancher n'est donc re-dérivable nulle part ailleurs — même
    contrat que ``asu_plafonnement_borne`` pour le domaine du curseur.

    LECTURE ÉQUIVALENTE, et c'est celle qui explique le reste du handler :
    ``max(effort − gestion, 0)`` vaut exactement ``effort − min(gestion,
    effort)``. Le plancher revient donc à dire que **l'économie de gestion ne
    peut pas dépasser l'effort qu'elle compense**. C'est pourquoi les canaux
    Gini et pouvoir d'achat restent indexés sur l'EFFORT et non sur ce solde :
    ce qui arrive aux ménages, c'est le transfert (l'effort), pas le solde du
    Trésor. Le plancher ne retire rien aux ménages — il refuse seulement
    d'inscrire au budget un gain net que la source ne documente pas.
    """
    return max(
        asu_effort_perenne_md_eur(plafonnement) - ASU_ECO_SIMPLIFICATION_MD_EUR,
        ASU_SOLDE_PERENNE_PLANCHER_MD_EUR,
    )


def asu_cout_transition_md_eur(year: int, origine: int = POLICY_START_YEAR) -> float:
    """Coût de transition de l'année ``year`` (Md€, >0 = surcoût).

    Enveloppe = plancher officiel (2 Md€ cumulés sur quatre ans), répartie
    uniformément sur les quatre années de montée en charge
    (``ASU_PHASING_SCHEDULE``). Zéro avant l'entrée en vigueur comme après :
    c'est un coût de bascule, pas une charge pérenne.

    v0.6.3 : la hausse du taux de recours (``ASU_COUT_RECOURS_MD_EUR``) est
    SORTIE de cette enveloppe — elle était comptée 0,6 Md€/an pendant quatre
    ans puis PLUS RIEN, ce qu'aucune source ne soutient : une réforme dont
    l'objet est de résorber le non-recours ne cesse pas de le payer en
    année 5. Elle est désormais émise par le handler comme charge PÉRENNE
    montant avec le phasing (cf. ``_apply_asu``).

    ``origine`` (v0.7.0) : horloge de l'ASU (POLICY_START_YEAR en mode
    historique, ``annee_debut`` pour un programme qui l'active).
    """
    ecoule = year - origine
    if not 0 <= ecoule < ASU_TRANSITION_ANNEES:
        return 0.0
    return ASU_COUT_TRANSITION_RETENU_MD_EUR / ASU_TRANSITION_ANNEES


def asu_cout_recours_md_eur(phasing: float) -> float:
    """Coût PÉRENNE de la hausse du taux de recours (Md€/an, >0 = surcoût).

    v0.6.3 : troisième et dernière composante du coût ASU, aux côtés de
    ``asu_solde_perenne_md_eur`` (barème) et ``asu_cout_transition_md_eur``
    (bascule). ``phasing`` = calendrier ``asu_phasing`` : le recours monte
    avec la réforme puis reste à 2,4 Md€/an pour toujours — une réforme dont
    l'objet est de résorber le non-recours ne cesse pas de le payer en
    année 5. Indépendant du plafond, donc hors du plancher du solde pérenne
    (motif : bloc I22/I26 ci-dessus). Composition : ``asu_cout_annuel_md_eur``.
    """
    return phasing * ASU_COUT_RECOURS_MD_EUR


class AsuCout(NamedTuple):
    """Décomposition du coût ASU d'une année (Md€, >0 = surcoût)."""
    transition: float   # bascule, 4 premières années, indépendante du plafond
    recours: float      # pérenne, monte avec le phasing puis reste
    perenne: float      # barème (solde plancher), déjà multiplié par le phasing

    @property
    def total(self) -> float:
        return self.transition + self.recours + self.perenne


def asu_cout_annuel_md_eur(plafonnement: float, year: int, phasing: float,
                           origine: int = POLICY_START_YEAR) -> AsuCout:
    """LA porte de composition du coût ASU — le coût d'une année se dérive
    de ``constants.py`` seul, par cet appel unique.

    v0.6.3 (revue type-design) : les trois composantes ont trois conventions
    temporelles différentes (régime à multiplier / déjà annualisée / déjà
    phasée) qu'aucune signature ne distingue — composées à la main chez
    l'appelant, un double-phasing du recours ou un oubli du ``phasing ×``
    devant le solde type-checkaient et passaient les tests de bornes. Le
    handler lit ``.total`` et ne compose plus rien ; les tests assertent les
    champs (dont le seul point où un double-phasing rougit : une année de
    phasing PARTIEL, cf. test_asu_v061).
    """
    return AsuCout(
        transition=asu_cout_transition_md_eur(year, origine),
        recours=asu_cout_recours_md_eur(phasing),
        perenne=phasing * asu_solde_perenne_md_eur(plafonnement),
    )


# === CALIBRATION FRAUDE SOCIALE (v0.6.3) ===
# Sorties de l'inline du handler (revue passe 0) : depuis le fix de monotonie,
# ces trois nombres ne calibrent plus seulement un rendement — leur produit
# DÉTERMINE LE SEUIL DE SATURATION (budget saturant = GISEMENT/(ROI×EFFICACITÉ
# ×phasing) ⇒ effort ≈ 0,435 à plein régime) au-delà duquel le curseur d'un
# programme ne change plus rien. Un point de bascule qui touche au classement
# RN/LR vs LFI doit être grepable et son déplacement visible en revue.
# ⚠️ STATUTS INÉGAUX, hérités de la passe de sourcing v0.6.1 (docstring du
# handler) : le GISEMENT est le cap IGAS (fraude réellement recouvrable
# 6-8 Md€/an — la Cour, certification 2024, suggère un gisement brut d'indus
# plutôt vers 4,0-4,4 : dette d'audit connue, le plafond « théorique »
# historique de 13 Md€ était de toute façon shadowé par ce cap et a été
# retiré du calcul) ; le ROI 8,75 n'est publié par AUCUNE source consultée
# (valeur NON AUDITÉE) ; l'efficacité 0,70 idem.
FRAUDE_SOCIALE_GISEMENT_MD_EUR = 8.0        # cap IGAS (borne haute 6-8), gisement recouvrable/an
FRAUDE_SOCIALE_ROI = 8.75                   # € identifiés par € de contrôle — NON AUDITÉ (v0.6.1)
FRAUDE_SOCIALE_EFFICACITE_RECUPERATION = 0.70  # part des sommes identifiées effectivement recouvrées
# Garde de domaine : le budget saturant DIVISE par ROI × EFFICACITÉ × phasing,
# et un gisement ≤ 0 rendrait le levier muet (ou son budget négatif) sans
# aucun signal ; un ROI nul INVERSERAIT la monotonie que la v0.6.3 vient de
# rétablir. `raise` et non `assert` : python -O strip les asserts, la garde
# doit survivre en prod (même convention que Gini et _valider_domaine_asu).
if not (0 < FRAUDE_SOCIALE_GISEMENT_MD_EUR
        and 0 < FRAUDE_SOCIALE_ROI
        and 0 < FRAUDE_SOCIALE_EFFICACITE_RECUPERATION <= 1):
    raise ValueError(
        "Calibration fraude sociale hors domaine : GISEMENT > 0, ROI > 0, "
        "EFFICACITÉ ∈ ]0;1] requis (le seuil de saturation en divise).")


def fraude_budget_saturant_md_eur(phasing: float, asu_ph: float = 0.0) -> float:
    """Budget de contrôle au-delà duquel le gisement IGAS n'a plus rien à
    rendre (Md€) — LE point de bascule du levier fraude sociale.

    v0.6.3 (revue type-design) : ce seuil existait en cinq exemplaires
    (prose « ≈ 0,435 » × 2, re-dérivations manuelles × 3 dans les tests),
    aucun calculé. Source unique désormais : à plein régime,
    ``fraude_budget_saturant_md_eur(1.0) / 3`` donne l'effort de saturation.
    À rendement nul (avant l'entrée en vigueur), renvoie l'infini : tout le
    budget est engagé, rien n'est récupéré — comportement historique.
    Le résiduel ASU (``asu_ph``) réduit le gisement, donc le seuil.
    """
    gisement = FRAUDE_SOCIALE_GISEMENT_MD_EUR * (1 - 0.30 * asu_ph)
    rendement = (FRAUDE_SOCIALE_ROI
                 * FRAUDE_SOCIALE_EFFICACITE_RECUPERATION * phasing)
    return gisement / rendement if rendement > 0 else float('inf')

# === CALIBRATION ÉCONOMIQUE ===
# INDEXATION_BASELINE_RATIO (0,54, « protection d'indexation » des revenus des
# ménages, assiette 1 380 Md€) : SUPPRIMÉE en v0.6.7 (audit Codex 10/2026, bloc C
# constat 4). Le pouvoir d'achat retranchait l'inflation d'une croissance déjà
# RÉELLE, puis en rendait 54 % ; l'indice suit désormais la croissance réelle
# (engine/orchestrator.py). Ne pas réintroduire : il n'y a plus rien à compenser.

# === PART DES DÉPENSES PUBLIQUES INDEXÉES SUR L'INFLATION PASSÉE ===
# Contrat DISTINCT de l'ex-INDEXATION_BASELINE_RATIO (qui chiffrait la protection des
# REVENUS DES MÉNAGES pour le pouvoir d'achat, assiette 1 380 Md€ de revenus) :
# celui-ci chiffre la part de la DÉPENSE PUBLIQUE (assiette 1 649 Md€ de
# primaire) qui suit l'inflation de l'année PRÉCÉDENTE ; le solde (0,46) suit
# celle de l'année même. Le 0,54 est une CALIBRATION (refonte de juin 2026),
# pas un chiffre lu dans une source. La fiche FIPECO « L'impact de l'inflation
# sur le déficit public » (08/04/2026, § B.1), longtemps citée ici, ne le fonde
# pas : elle compte environ 500 Md€ de prestations sociales indexées, de droit
# ou de fait, soit environ 30 % de cette assiette ; citation retirée comme
# fondement (arbitrage du mainteneur du 21/11/2026). Même valeur 0,54 que
# l'ex-INDEXATION_BASELINE_RATIO par coïncidence de calibration : un
# recalibrage de l'un NE DOIT PAS entraîner l'autre silencieusement (revue
# type-design 2026-06-10). Équation gardée telle quelle (arbitrage du 21/11/2026,
# « option C ») : les salaires publics suivent eux aussi les prix, en un an
# environ, sans qu'aucun texte l'impose (limite déclarée dans METHODOLOGIE,
# « Salaires publics et prix »).
# Consommée par engine/expenditures.py (π_idx, refonte assemblage temporel).
INDEXATION_DEPENSES_INFLATION_PASSEE = 0.54


# ===========================================================================
# CANAUX GINI — v0.6.1 lot 6 (items I27 à I30)
# ===========================================================================
# Rappel de périmètre, valable pour TOUT ce bloc : l'indicateur publié par le
# simulateur est le Gini du NIVEAU DE VIE (revenu disponible par unité de
# consommation, définition INSEE). N'y entre donc que ce qui passe par le
# revenu disponible des ménages. Un transfert EN NATURE (école, hôpital,
# recherche) n'y entre pas — non par oubli du modèle, mais par construction de
# l'indicateur. C'est ce périmètre, et non un coefficient, qui explique les
# zéros de ce bloc.
#
# --- I28 : taxe carbone ----------------------------------------------------
# Le moteur v0.6.0 émettait +0,002 de Gini pour +50 €/tCO2, en s'appuyant sur
# une note attribuée à l'OFCE que la collecte de sourcing v0.6.1 n'a pas pu
# retrouver (§ B.4-31 : citation RETIRÉE, jamais réécrite). Ce chiffre est en
# outre exactement le DOUBLE de ce que les deux évaluations françaises
# réellement publiées permettent de dériver.
#
# SOURCES PRIMAIRES :
#   - Douenne T. (2020), « The Vertical and Horizontal Distributive Effects of
#     Energy Taxes: A Case Study of a French Policy », The Energy Journal,
#     41(3), p. 231-253. Version de travail en accès libre : FAERE Working
#     Paper 2018.10 — http://faere.fr/pub/WorkingPapers/Douenne_FAERE_WP2018.10.pdf
#   - Institut des politiques publiques (IPP), « The redistributive effects of
#     carbon taxation in France », Note IPP n° 34, juillet 2018 —
#     https://www.ipp.eu/wp-content/uploads/2018/07/n34-notes-IPP-July2018.pdf
#
# POLITIQUE ÉVALUÉE PAR CES DEUX SOURCES : passage du prix du carbone de 22 à
# 44,6 €/tCO2, hors électricité, 4,1 Md€/an de recettes. Taux d'effort
# D1 = 0,55 % du revenu disponible contre D10 = 0,20-0,21 % (ratio ≈ 2,6). Le
# chèque énergie (354 M€, soit 8,6 % des recettes) ne corrige pas cette
# régressivité.
# DÉRIVATION : coefficient de concentration de la taxe C ≈ +0,12 à +0,13
# (robuste sur 4 spécifications) ⇒ +1,1 × 10⁻⁴ de Gini par Md€ de recettes ;
# taux de conversion IPP 0,181 Md€ par €/tCO2 ⇒ +0,0010 de Gini pour
# +50 €/tCO2 (fourchette 0,0009-0,0011). Confiance : DÉFENDABLE.
#
# ⚠️ CONDITION DE VALIDITÉ — LE SIGNE PEUT S'INVERSER. Le coefficient suppose
# l'ABSENCE DE RECYCLAGE des recettes, ce qui est bien le cas dans ce moteur
# (la taxe carbone abonde le budget général). Douenne montre qu'avec une
# compensation forfaitaire, les déciles D1 à D5 deviennent GAGNANTS et que le
# signe s'inverse. Écrire « la taxe carbone est régressive » sans cette
# condition serait une demi-vérité. Le jour où un scénario encode une
# redistribution forfaitaire des recettes, ce coefficient cesse de valoir.
#
# LOT 4 — PÉRIMÈTRE : 0. La dérivation ci-dessus mesure un TAUX D'EFFORT
# (taxe payée rapportée au revenu disponible), c'est-à-dire un niveau de vie
# NET des taxes sur la consommation, le concept de l'IPP. L'indicateur publié
# est le Gini du niveau de vie de l'INSEE, mesuré AVANT les prix : « Le revenu
# disponible […] comprend les revenus d'activité nets des cotisations
# sociales, les indemnités de chômage, les retraites et pensions, les revenus
# du patrimoine […] et les autres prestations sociales perçues, nets des impôts
# directs » (INSEE, définition c1458). Une taxe sur la consommation n'y entre
# pas (arbitrage du mainteneur : concept INSEE strict, prix exclus ; même règle
# pour la TVA et les accises). La valeur de l'autre concept, +0,0010 pour
# +50 €/tCO2, reste documentée ici et dans METHODOLOGIE.md comme variante.
#
# Prix de référence : 44,6 €/tCO2, valeur de la composante carbone française
# gelée depuis 2018, et cible de la politique évaluée par la Note IPP n° 34.
# SOURCE UNIQUE : cinq littéraux 44.6 cohabitaient dans le handler (valeur par
# défaut, recettes, Gini, pouvoir d'achat, compétitivité) — un recalibrage de
# la référence n'en aurait atteint qu'une partie.
CARBONE_PRIX_REFERENCE_EUR_T = 44.6
GINI_TAXE_CARBONE_PAR_EUR_TONNE = 0.0   # périmètre INSEE (lot 4) ; concept IPP : +0,0010 pour +50 EUR/tCO2
#
# --- I29 : aides à la rénovation énergétique -------------------------------
# Le moteur v0.6.0 émettait −0,001 pour +5 Md€ (soit −2,0 × 10⁻⁴/Md€) en
# s'appuyant sur une publication attribuée à l'agence de la transition
# écologique que la collecte de sourcing v0.6.1 n'a pas pu retrouver
# (§ B.4-31 : citation RETIRÉE, jamais réécrite). Bon signe, ~1,7× trop
# faible.
#
# SOURCES PRIMAIRES :
#   - ONRE/SDES, « Les rénovations énergétiques aidées du secteur résidentiel
#     entre 2016 et 2020 », résultats provisoires, février 2023,
#     graphiques 11 à 14 —
#     https://www.statistiques.developpement-durable.gouv.fr/media/6235/download?inline
#     MaPrimeRénov' concentre 60 % des économies d'énergie sur les déciles
#     D1-D4 (« Habiter mieux Sérénité » 64 % ; CEE uniforme ; l'ancien CITE
#     était au contraire ANTI-redistributif : D1+D2 8 %, D10 14 %). Part
#     D1-D4 de l'ensemble des aides : 32 % en 2016 → 42 % en 2020.
#   - Observatoire national de la précarité énergétique (ONPE), « Tableau de
#     bord de la précarité énergétique », édition 2024 (données Anah 2023) —
#     https://www.precarite-energie.org/wp-content/uploads/2024/06/onpe-tableau-de-bord-v3.pdf
#     « 505 126 dossiers MaPrimeRénov' engagés en 2023. 67 % des dossiers
#     concernent les ménages modestes et très modestes. »
#
# DÉRIVATION : coefficient de concentration C ≈ −0,25 [−0,24 ; −0,26]
# (testé sur 3 profils de déciles compatibles avec la contrainte ONRE)
# ⇒ ΔGini ≈ −3,4 × 10⁻⁴ par Md€ sur base revenu disponible.
#
# ⚠️ HYPOTHÈSE DÉCLARÉE — confiance DÉFENDABLE, jamais SOLIDE (§ B.4-30 du
# dossier de sourcing) : aucune publication ne ventile les MONTANTS versés par
# décile. L'ONRE publie des économies d'énergie, l'ONPE des nombres de
# dossiers. On suppose donc que les euros suivent le profil des ÉCONOMIES
# D'ÉNERGIE. Hypothèse CONSERVATRICE : les taux de prise en charge plus élevés
# des ménages « Bleu » et « Jaune » rendraient le profil en euros PLUS
# pro-pauvres, donc le coefficient plus fort en valeur absolue.
#
# LOT 4 — PÉRIMÈTRE : 0. Jusqu'ici ce bloc écrivait que l'aide « entre
# légitimement dans le revenu disponible ». C'est faux au sens de l'INSEE :
# le revenu disponible ne comprend, côté transferts, que « les indemnités de
# chômage, les retraites et pensions […] et les autres prestations sociales
# perçues » (définition c1458) ; une aide à des TRAVAUX est un transfert en
# capital (aide à l'investissement), pas une prestation sociale, et elle n'est
# pas dans le champ de la redistribution monétaire de l'INSEE (France,
# portrait social 2025, fiche « Redistribution monétaire », définitions :
# prestations familiales, aides au logement, minima sociaux, prime
# d'activité). Même règle que l'éducation (I27) et les droits de succession.
# La dérivation ci-dessus (C ≈ −0,25) reste documentée : elle vaudrait pour un
# indicateur élargi aux transferts en capital, qui n'est pas celui du site.
GINI_RENOVATION_PAR_MD_EUR = 0.0   # périmètre INSEE (lot 4) ; hors champ : −0,00034 par Md EUR
#
# --- I27 : éducation — zéro PAR CONSTRUCTION, et non par oubli -------------
# AUCUNE CONSTANTE, délibérément. `_apply_education` émet `'gini': 0.0` en
# clair, avec son motif de périmètre. L'ancien fallback de
# `engine/micro_impacts.py` retranchait 0,04 × (dépense / PIB) — coefficient
# sans aucune source (0 occurrence dans METHODOLOGIE.md), asymétrique (une
# COUPE d'éducation émettait exactement 0) et récurrent (le Gini dérivait
# linéairement avec l'horizon).
# Aucune élasticité « +1 Md€ d'éducation → ΔGini » n'existe dans la
# littérature (§ B.4-28), et ce n'est pas un trou de collecte : les
# évaluations distributives françaises travaillent en microsimulation sur
# BARÈMES (OpenFisca, TAXIPP, Ines), et une dépense d'éducation n'a pas de
# barème. On ne fabrique donc pas le chiffre.
# Ce que les sources donnent porte sur l'indicateur ÉLARGI (revenus élargis à
# l'ensemble de l'économie), qui n'est PAS celui du site : André M., Barrau A.,
# Renaud T. (Insee), « Revenus des ménages élargis à l'ensemble de l'économie
# en 2023 », Insee Analyses n° 118, avril 2026, figures 2 et 3 —
# https://www.insee.fr/fr/statistiques/8974371 (les transferts en nature
# expliquent 51 % de la réduction des inégalités, indice de concentration
# −0,115). Même sur cet indicateur, l'ordre de grandeur reste du SECOND ORDRE :
# déplacer le Gini élargi de 0,01 demanderait ≈ 72 Md€, soit +70 % du budget
# de l'éducation nationale.
#
# --- I30 : recherche publique — zéro ASSUMÉ et argumenté -------------------
# AUCUNE CONSTANTE. Aucune étude, française ou internationale, n'estime
# l'incidence distributive de la dépense publique de R&D sur les ménages
# (§ B.4-29). Trou de la LITTÉRATURE, pas de la collecte : la R&D publique
# s'évalue par ses RENDEMENTS (Guellec & van Pottelsberghe, élasticité 0,17 —
# déjà utilisée par le canal compétitivité du même handler), pas par son
# incidence. Ce qui existe à la place est une CONVENTION comptable : l'INSEE
# classe la diffusion de la recherche parmi les dépenses de consommation
# COLLECTIVE (non individualisables), aux côtés de la défense, de la police et
# de la justice, réparties par hypothèse — avec trois variantes publiées
# (uniforme, proportionnelle au revenu, mixte) et l'avertissement de l'INSEE
# que ces hypothèses « sont déterminantes ».
#
# --- FIN DU FALLBACK GÉNÉRIQUE (lot 7) ------------------------------------
# `GINI_FALLBACK_IMPOT_SOCIETES_NON_SOURCE = 0.03` vivait ici. C'était la
# dernière règle par `measure_id` du collecteur Gini, héritée de la v4.5, et
# la seule encore VIVANTE après le lot 6. Elle est RETIRÉE, sans valeur de
# remplacement — règle du § I27 du dossier de sourcing : non sourcé ⇒ on
# supprime, on ne recalibre pas.
# Trois raisons, dans l'ordre de gravité :
#  (a) AUCUNE SOURCE. Le handler `_apply_impot_societes` dit lui-même « PAS
#      D'IMPACT MICRO : répercussion prix uniforme sur tous déciles » ; le
#      coefficient contredisait le handler qu'il complétait.
#  (b) ASYMÉTRIE. `if recettes > 0` : une HAUSSE d'IS émettait
#      `-0,03 × recettes/PIB`, une BAISSE exactement zéro. Même classe de
#      défaut que l'asymétrie des multiplicateurs corrigée en v0.6.0 (§ C.4).
#  (c) LE MOTIF DE CONSERVATION DU LOT 6 ÉTAIT FAUX, et il a été mesuré :
#      la suppression déplace le Gini 2035 de +0,000114 sur `lfi_2027` et de
#      +0,000074 sur `ps_2027`, soit deux ordres de grandeur SOUS la précision
#      publiée (trois décimales). Les sept autres scénarios sont
#      bit-identiques. Aucun chiffre publié ne bouge.
# La re-dérivation de GINI_IMPACT_SCALE (§ B.4-33 : « non calculable en
# l'état », « ne pas bricoler ») n'a jamais dépendu de ce fallback ; lot 4 :
# sans objet, le facteur vaut 1,0 (méthode unique ci-dessous).
#
# --- LOT 4 : MÉTHODE UNIQUE DU GINI (K × montant) --------------------------
# Une seule règle pour tout levier dont l'effet passe par le revenu disponible
# des ménages (périmètre rappelé en tête de ce bloc) :
#   ΔGini brut = K × Δmontant (Md€, au signe du paramètre du levier),
#   K = (C − G) / Y pour une prestation (effet d'un Md€ VERSÉ en plus),
#   K = −(C − G) / Y pour un prélèvement (effet d'un Md€ PRÉLEVÉ en plus),
# où C est le coefficient de concentration de l'instrument AU CLASSEMENT FINAL
# des niveaux de vie, G le Gini du niveau de vie et Y la masse des niveaux de
# vie du champ (MASSE_NIVEAUX_DE_VIE_MD_EUR). C'est la dérivée du Gini publié
# par rapport à une composante du revenu (Lerman et Yitzhaki, 1985) : elle se
# calcule au classement de l'indice publié, après redistribution.
#
# BORNE ARITHMÉTIQUE (aucune hypothèse) : C ∈ [−1 ; 1]. Un prélèvement ne peut
# pas réduire l'indice de plus de (1 − G) / Y par Md€ (tout payé par la
# personne la plus aisée) ; une prestation, pas de plus de (1 + G) / Y (tout
# versé à la plus modeste), le cas limite que retient l'ASU. Trois gardes :
# garde d'import ci-dessous (coefficients nommés de ce bloc) ; garde de CI sur
# toute constante du module dont le nom suit un style du dépôt (« …GINI…PAR_MD »,
# « …GINI…PAR_<n>MD », tests/test_gini_methode_unique_lot4.py) ; garde de CI
# qui ne dépend d'aucun nom : chaque levier du registre, chaque paramètre sur
# son domaine, effet émis par Md€ sous la borne
# (tests/test_gini_borne_registre_lot4.py).
#
# DONNÉES DU CLASSEMENT FINAL : INSEE, Revenus et patrimoine des ménages,
# édition 2024 (enquête Revenus fiscaux et sociaux 2021) — fiche 1.4,
# figure 1 « Composition du niveau de vie selon le dixième de niveau de vie en
# 2021 » (part de chaque composante dans le niveau de vie de chaque dixième,
# en %, fichier RPM2024-F4.xlsx) et fiche 1.3, figure 1 (niveau de vie moyen
# de chaque dixième, de 8 820 à 64 840 €). Montant de la composante par
# dixième = part × niveau de vie moyen ; C et G sont calculés sur les MÊMES
# dixièmes (trapèzes), pour que le regroupement pèse sur les deux.
# Recoupement publié (classement INITIAL) : INSEE, France, portrait social
# 2025, fiche « Redistribution monétaire », figure 2 (progressivité B et part A
# de chaque transfert, décomposition de Kakwani). Elle mesure la pente d'un
# pseudo-Gini (ménages classés avant redistribution) : (V − P) / Y pour une
# prestation, −(P + V) / Y pour un prélèvement, avec V = Σ |A × B| / 1000. Ces
# K dépassent ceux du classement final de 19 % (prestations) à 45 % (CSG) ;
# seul le prélèvement sur les plus hauts patrimoines (IFI), que la fiche 1.4
# ne sépare pas, garde la figure 2 (le classement change peu tout en haut).
# LIMITES déclarées : (1) regroupement par dixièmes : les écarts internes à
# chaque dixième sont ignorés (sur la figure 1 de la fiche « Redistribution
# monétaire », le regroupement minore les K de 3 à 7 %) ; avec le Gini publié
# de 2021 (0,294) au lieu de celui des mêmes dixièmes (0,286), les K varient
# de 1 à 12 % ; (2) premier ordre : linéaire en montant ; un retrait de T Md€
# vaut T × (C − G) / (Y ± T), soit 8 % d'écart à 120 Md€ ; (3) Y : ordre de
# grandeur déduit (niveau de vie moyen 2024, 30 900 € par unité de
# consommation, INSEE, × environ 44,5 millions d'unités de consommation du
# champ ≈ 1 370 Md€, ±3 %) ; K est inversement proportionnel à Y ; (4) un
# montant constant en euros courants garde son effet alors que son poids dans
# un revenu qui croît baisse (environ 3 % par an d'écart à 2025) ; les leviers
# dont l'assiette suit la masse de dépense (indexation, rabot) lisent leur
# montant en euros de 2025 ; les montants des programmes sont lus dans l'unité
# de leur encodage.
INSEE_RPM2024_NIVEAU_DE_VIE_DIXIEMES = (8820, 14010, 16980, 19590, 21980, 24470, 27310, 31020, 37060, 64840)
INSEE_RPM2024_COMPOSITION = {
    # composante : part dans le niveau de vie de chaque dixième (%, valeur
    # absolue pour les prélèvements), fiche 1.4, figure 1, écrite comme publiée
    # (entiers compris)
    'prestations_familiales': (14.7, 8.5, 5.4, 3.7, 2.8, 2.2, 1.6, 1.1, 0.7, 0.2),
    'prestations_logement': (12.8, 5.5, 2.1, 0.9, 0.5, 0.3, 0.2, 0.2, 0.1, 0.1),
    'minima_sociaux': (16.7, 7.2, 3.5, 2, 1.1, 0.8, 0.5, 0.4, 0.3, 0.1),
    'prime_activite': (3, 3.2, 2.4, 1.5, 0.8, 0.6, 0.3, 0.2, 0.1, 0),
    'pensions_retraites': (16.9, 25.2, 29.2, 29, 26.9, 28.9, 26.5, 25.8, 24.5, 16),
    'allocations_chomage': (9.2, 6.8, 5.4, 4.5, 3.7, 2.4, 2.3, 2, 1.7, 1.5),
    'revenus_patrimoine': (2.5, 2.3, 2.8, 2.8, 3, 3.7, 4.5, 5.4, 7.6, 22.7),
    'salaires': (28.4, 45.6, 55.2, 63.1, 69.2, 70.5, 75.4, 77.3, 78.8, 73.5),
    'csg_crds': (4.6, 6.5, 8, 8.9, 9.8, 10.2, 10.8, 11.3, 11.9, 14.1),
    'impot_revenu_patrimoine': (2, 0.4, 0.6, 0.7, 1.4, 1.9, 3.9, 4.8, 7.3, 14),
}


def _concentration_groupee(montants, poids=None) -> float:
    """Concentration groupée (trapèzes) de montants rangés du groupe le plus
    modeste au plus aisé ; poids = part de population de chaque groupe
    (groupes égaux par défaut)."""
    poids = poids or [1.0 / len(montants)] * len(montants)
    total, cumul, aire = float(sum(montants)), 0.0, 0.0
    for m, w in zip(montants, poids):
        suivant = cumul + m / total
        aire += w * (cumul + suivant) / 2
        cumul = suivant
    return 1.0 - 2.0 * aire


GINI_DIXIEMES_RPM2024 = _concentration_groupee(INSEE_RPM2024_NIVEAU_DE_VIE_DIXIEMES)   # 0,286


def _gini_ecart_rang_final(*composantes: str) -> float:
    """(C − G) / Y au classement final, C et G sur les mêmes dixièmes (fiche
    1.4 × fiche 1.3) : effet d'un Md€ VERSÉ en plus de la composante (son
    opposé pour un Md€ prélevé ou coupé)."""
    nv = INSEE_RPM2024_NIVEAU_DE_VIE_DIXIEMES
    montants = [sum(INSEE_RPM2024_COMPOSITION[c][i] for c in composantes) * nv[i] for i in range(len(nv))]
    return (_concentration_groupee(montants) - GINI_DIXIEMES_RPM2024) / MASSE_NIVEAUX_DE_VIE_MD_EUR


INSEE_FPS2025_REDISTRIBUTION = {
    # transfert : (part dans le niveau de vie A en %, progressivité B), figure 2
    'prelevements': (-16.9, 2.2),
    'prestations': (5.8, 9.5),
    'cotisations_famille': (-3.1, 0.4),
    'contributions_sociales': (-7.3, 0.8),
    'impot_revenu': (-6.4, 4.6),
    'impot_fortune_immobiliere': (-0.1, 5.2),
}
GINI_REDUCTION_VERTICALE_FPS2025 = sum(
    abs(INSEE_FPS2025_REDISTRIBUTION[k][0]) * INSEE_FPS2025_REDISTRIBUTION[k][1]
    for k in ('prelevements', 'prestations')) / 1000   # V = 0,0923


def _gini_k_prestation(transfert: str) -> float:
    """Recoupement, classement INITIAL : K d'un Md€ VERSÉ en plus d'une
    prestation de la figure 2, (V − P) / Y."""
    return (GINI_REDUCTION_VERTICALE_FPS2025
            - INSEE_FPS2025_REDISTRIBUTION[transfert][1] / 10) / MASSE_NIVEAUX_DE_VIE_MD_EUR


def _gini_k_prelevement(transfert: str) -> float:
    """Recoupement, classement INITIAL : K d'un Md€ PRÉLEVÉ en plus d'un
    prélèvement de la figure 2, −(P + V) / Y."""
    return -(INSEE_FPS2025_REDISTRIBUTION[transfert][1] / 10
             + GINI_REDUCTION_VERTICALE_FPS2025) / MASSE_NIVEAUX_DE_VIE_MD_EUR


GINI_BORNE_PRELEVEMENT_PAR_MD = (1.0 - GINI_BASE) / MASSE_NIVEAUX_DE_VIE_MD_EUR   # 0,00051
GINI_BORNE_PRESTATION_PAR_MD = (1.0 + GINI_BASE) / MASSE_NIVEAUX_DE_VIE_MD_EUR    # 0,00094

# COEFFICIENTS SOURCÉS AU CLASSEMENT FINAL (fiche 1.4), signés : effet d'un
# +1 Md€. Prestations ciblées (prestations familiales, aides au logement,
# minima sociaux, prime d'activité) — levier prestations_menages (solidarité),
# indexation des prestations, minima et AAH du rabot. Recoupement figure 2 :
# −0,000622.
GINI_SOLIDARITE_PAR_MD = _gini_ecart_rang_final(
    'prestations_familiales', 'prestations_logement', 'minima_sociaux', 'prime_activite')   # −0,000521
# CSG et CRDS : prélèvement faiblement progressif, une hausse réduit l'indice
# (jusqu'au lot 4, le levier écrivait le signe contraire, « CSG légèrement
# régressive », sans passage retrouvé). Recoupement figure 2 : −0,000125.
GINI_CSG_PAR_MD = -_gini_ecart_rang_final('csg_crds')                      # −0,0000863
# Cotisations salariales, au signe d'un Md€ RENDU aux salariés (baisse) :
# estimation de France Budget par un proxy, les salaires de la fiche 1.4 de
# l'Insee (une baisse proportionnelle au salaire rend des euros répartis comme
# les salaires). Incertitude d'un facteur 2 environ : les plafonds des
# cotisations vieillesse les rendent moins concentrées en haut que les
# salaires (effet probablement SURESTIMÉ). Valable pour une baisse uniforme ;
# le signe s'inverse pour une baisse ciblée sur les heures supplémentaires
# (Insee 2020). Recoupements : figure 2 (cotisations famille, classement
# initial) +0,0000959 ; estimation antérieure par quintiles de l'Insee
# (décision du mainteneur du 12/11/2026) +0,00006 à +0,0001 — le classement
# final passe SOUS cette plage.
GINI_COTIS_SAL_PAR_MD = _gini_ecart_rang_final('salaires')                 # +0,0000541
# Prélèvements sur les ménages les plus aisés : IFI, « le prélèvement le plus
# progressif » (figure 2, conservée : la fiche 1.4 ne sépare pas l'IFI) — IFI
# du levier patrimoine, ISF, impôt plancher, tranche supérieure de l'IR (dont
# la concentration est au moins celle de l'IFI : valeur prudente, entre ce K
# et la borne). Recoupement : la transformation de l'ISF en IFI (INSEE,
# France, portrait social 2019) donne −0,00036 à −0,00040.
GINI_HAUT_PATRIMOINE_PAR_MD = _gini_k_prelevement('impot_fortune_immobiliere')  # −0,000444
# Impôt sur le revenu (ligne « Impôt sur le revenu et le patrimoine » de la
# fiche 1.4). Recoupement figure 2 : −0,000400.
GINI_IR_PAR_MD = -_gini_ecart_rang_final('impot_revenu_patrimoine')       # −0,000297
# Allocations chômage (règle montant du levier chomage_alloc, par Md€ COUPÉ,
# positif) : ligne « Allocations chômage », en euros. Le canal durée en vaut
# GINI_DUREE_SURPOIDS fois. L'ancre DREES (GINI_C_ARE, en tête de fichier)
# compte des personnes, pas des euros, et majorait l'effet (+0,000319) : elle
# reste l'ancre de validité du surpoids de durée.
GINI_ALLOC_PAR_MD_EUR = -_gini_ecart_rang_final('allocations_chomage')    # +0,000238
# Hors du revenu disponible (périmètre, voir l'en-tête du bloc) : droits de
# succession et de donation (transfert en capital ; le levier l'écrit lui-même
# pour le pouvoir d'achat), taxe foncière (absente de la liste des impôts
# directs de la définition c1458).
GINI_SUCCESSIONS_PAR_MD = 0.0
GINI_TAXE_FONCIERE_PAR_MD = 0.0

# RÈGLES À PLAGE PUBLIÉE : valeur = centre de la plage, sauf mention ; les
# bornes sont recalculées depuis les tableaux publiés par
# tests/test_gini_methode_unique_lot4.py.
# Pensions de retraite, par Md€ VERSÉ (hors du champ de la fiche
# « Redistribution monétaire », qui compte les pensions dans le revenu
# initial) :
# - −0,0000474 : toutes pensions, variation proportionnelle, classement final
#   (fiche 1.4, « Pensions et retraites ») ;
# - −0,0000895 : gel des pensions de base, IPP, rapport 2025-2026, chapitre 2,
#   tableau 2.2 (« Gel retraites 2026 » : −0,21 / −0,17 / −0,10 % du niveau de
#   vie des 50 % les plus modestes / 50 à 90 % / 10 % les plus aisés), trois
#   groupes pesés par les parts de masse de l'INSEE 2024 (S50 30,1 %, S90
#   75,1 %). Sur les dixièmes de l'INSEE, ce regroupement en trois groupes
#   MAJORE l'écart des pensions de 8 % : la borne n'est pas recalée.
GINI_PENSIONS_PLAGE_PAR_MD = (-0.0000474, -0.0000895)
GINI_PENSIONS_PAR_MD = sum(GINI_PENSIONS_PLAGE_PAR_MD) / 2                # −0,0000685
# Abattement de 10 % sur les pensions (impôt des retraités), par Md€ PRÉLEVÉ :
# IPP, même tableau, « Suppression abattement retraite » (−0,18 / −0,40 /
# −0,32 %), trois groupes : −0,0000855 brut ; −0,0000949 corrigé du
# regroupement (rapport dix dixièmes / trois groupes mesuré sur la CSG, 1,11 ;
# sur l'IR, 1,03). LIMITE DÉCLARÉE : la source chiffre la SUPPRESSION ; le
# levier décrit le forfait de 2 000 € du projet de loi de finances 2026, plus
# progressif par Md€ net (IPP, billet du 29/07/2025 : gains sous le 40e
# centième, pertes au-dessus du 50e, sans tableau chiffré) : effet
# probablement sous-estimé en valeur absolue.
GINI_ABATTEMENT_RETRAITES_PLAGE_PAR_MD = (-0.0000855, -0.0000949)
GINI_ABATTEMENT_RETRAITES_PAR_MD = sum(GINI_ABATTEMENT_RETRAITES_PLAGE_PAR_MD) / 2   # −0,0000902
# Revenus du capital (prélèvement forfaitaire, prélèvements sociaux du
# capital), par Md€ PRÉLEVÉ : plage −0,000398 à −0,000506, valeur = BORNE
# BASSE sourcée (en valeur absolue) :
# - −0,000398 : IPP, même tableau, « Suppression PFU » (−0,08 / −0,13 /
#   −2,26 %), trois groupes : borne basse, le regroupement cache la
#   concentration du dernier centième ;
# - −0,000506 : borne arithmétique d'un prélèvement.
# Plus lâche : la fiche 1.4 (« Revenus du patrimoine », toutes assiettes,
# livrets exonérés compris) donne −0,000273. Sens : pour une variation du taux
# des prélèvements sociaux, dont l'assiette est moins concentrée que le gain
# du prélèvement forfaitaire, l'effet est probablement surestimé ; pour la
# sortie du prélèvement forfaitaire, sous-estimé.
GINI_CAPITAL_PLAGE_PAR_MD = (-0.000398, -0.000506)
GINI_CAPITAL_PAR_MD = GINI_CAPITAL_PLAGE_PAR_MD[0]                         # −0,000398
# Hausse de 2026 de la CSG sur les revenus du capital (droit en vigueur) : le
# levier csg porte un taux GLOBAL ; le budget voté pose le taux qui produit le
# rendement voté sur l'assiette du levier (data/droit_en_vigueur.json ;
# docs/SCENARIOS_POLITIQUES.md, § budget voté). La part du taux comprise entre
# la référence du levier (9,7 %) et ce taux est donc un prélèvement sur les
# revenus du capital : elle prend le coefficient du capital, le même que le
# levier fiscalite_capital quand un programme retire cette hausse (un seul
# instrument, un seul coefficient ; lot 4). Le reste d'une variation du taux
# prend celui de la CSG.
CSG_TAUX_DROIT_EN_VIGUEUR_2026 = 0.098039
# Décote de l'impôt sur le revenu (levier impot_revenu.decote), par Md€ de
# recette (décote réduite) : Conseil des prélèvements obligatoires, rapport
# particulier n° 2 (mai 2024), tableau n° 34 (gain de la décote par dixième de
# revenu déclaré par unité de consommation : 0,0 / 0,0 / 0,1 / 0,8 / 1,6 /
# 2,0 / 1,8 / 1,0 / 0,2 / 0,1 Md€) : C = 0,134. LIMITE DÉCLARÉE : classement par
# revenu déclaré, pas par niveau de vie (la seule source qui ventile la décote).
GINI_C_DECOTE = 0.1342
GINI_IR_DECOTE_PAR_MD = (GINI_BASE - GINI_C_DECOTE) / MASSE_NIVEAUX_DE_VIE_MD_EUR  # +0,000122
# SMIC, par unité de hausse relative du SMIC brut mensuel, celle que lit le
# levier : SMIC du programme rapporté au SMIC de référence de l'année
# d'application (référence datée, handlers/additionnels.py, _smic_de_reference),
# moins 1 ; 0,10 = +10 %. Le chiffrage source est lui aussi relatif (une
# hausse de 1 % du SMIC de l'année), si bien que l'unité ne dépend pas de
# l'année de la référence. Source : rapport du
# groupe d'experts sur le SMIC du 1er décembre 2017 (DG Trésor, Saphir 2017,
# microsimulation statique, à emploi inchangé), gains de revenu disponible
# d'une hausse de 1 % par dixième de niveau de vie initial : graphique n° 41
# (30 / 60 / 90 / 100 / 110 / 100 / 80 / 60 / 40 / 20 M€, C = −0,065) et
# graphique n° 45 (110 M€ au 4e dixième, C = −0,069). Effet de +1 % : −0,080 %
# de l'indice en 2017 (G 0,289, Y ≈ 1 060 Md€) ; aux grandeurs de 2024 (G 0,302,
# Y 1 380 Md€, gains × 1,30, la croissance de la masse salariale nominale),
# −0,0239 à −0,0244 par unité de hausse. Le tableau n° 12 (« Indice de Gini
# −0,1 % ») en est l'arrondi. Y de 2017 et facteur 1,30 (2017 à 2024) : déduits ;
# de 2017 à 2025, les salaires bruts des comptes nationaux croissent de 1,314
# (SALAIRES_BRUTS_2025_MD / SALAIRES_BRUTS_2017_MD), qui donnerait −0,0241 à
# −0,0247, dans l'arrondi de la plage.
# CONVENTION DÉCLARÉE : extrapolation linéaire de +1 % aux hausses encodées
# (jusqu'à +21 %) ; sens : la diffusion au-dessus du SMIC, la dégressivité de
# la prime d'activité et les effets d'emploi signalés par le même rapport
# rendent probablement la baisse de l'indice SURESTIMÉE pour les fortes
# hausses.
GINI_SMIC_PLAGE_PAR_HAUSSE = (-0.0231, -0.0244)
GINI_SMIC_PAR_HAUSSE = sum(GINI_SMIC_PLAGE_PAR_HAUSSE) / 2                 # −0,02375

# ZÉRO FAUTE DE SOURCE (règle du mainteneur : sans source, zéro et limite
# déclarée, avec son sens) :
# - Impôt sur le revenu ciblé (impot_revenu_cible) et élargissement de l'IR
#   (elargissement_ir) : ces leviers ne disent pas quel instrument ils portent
#   (seuil d'entrée, première tranche, décote, exonération ciblée). Sources
#   consultées, chacune pour un instrument précis : INSEE, France, portrait
#   social 2022, figure 4 (baisse du taux de la première tranche de 2020 :
#   +0,000109 à +0,000120 par Md€ de baisse, l'indice MONTE) ; IPP, rapport
#   2025-2026, chapitre 2, tableau 2.2 (baisse de 10 % des seuils, hausse d'un
#   point des taux) ; Conseil des prélèvements obligatoires, rapport
#   particulier n° 2, tableau n° 34 (décote). Aucune ne décrit un instrument
#   que ces leviers désignent. Sens : une mesure qui vise les
#   dixièmes du milieu (concentration sous G) réduirait l'indice, une baisse du
#   bas du barème l'augmenterait : le signe dépend de l'instrument.
GINI_IR_CIBLE_PAR_MD = 0.0
# - CSG progressive par dixième (recette nulle) : aucun chiffrage dans les
#   sources consultées (INSEE, fiche « Redistribution monétaire » 2025 ; IPP
#   2025, tableau 2.2 ; Conseil des prélèvements obligatoires, rapport
#   particulier n° 2) ; « OFCE 2023, modèle Allemagne », cité jusqu'ici, sans
#   passage retrouvé. Sens : une CSG rendue plus
#   progressive à recette constante réduirait l'indice : effet omis, au
#   détriment des programmes qui l'activent (aucun programme publié).
GINI_CSG_PROGRESSIVE = 0.0
# - Âge de départ : RETRAITES_GINI_PAR_ANNEE_ECART (bloc des retraites).

# Garde d'import : un recalibrage qui sortirait un coefficient de la borne
# arithmétique casse ICI, pas en silence (même famille que les gardes de
# l'assemblage). La garde de CI couvre en plus toutes les constantes du module.
for _nom, _k, _borne in (
        ('GINI_SOLIDARITE_PAR_MD', GINI_SOLIDARITE_PAR_MD, GINI_BORNE_PRESTATION_PAR_MD),
        ('GINI_PENSIONS_PAR_MD', GINI_PENSIONS_PAR_MD, GINI_BORNE_PRESTATION_PAR_MD),
        ('GINI_ALLOC_PAR_MD_EUR', GINI_ALLOC_PAR_MD_EUR, GINI_BORNE_PRESTATION_PAR_MD),
        ('GINI_CSG_PAR_MD', GINI_CSG_PAR_MD, GINI_BORNE_PRELEVEMENT_PAR_MD),
        ('GINI_COTIS_SAL_PAR_MD', GINI_COTIS_SAL_PAR_MD, GINI_BORNE_PRELEVEMENT_PAR_MD),
        ('GINI_HAUT_PATRIMOINE_PAR_MD', GINI_HAUT_PATRIMOINE_PAR_MD, GINI_BORNE_PRELEVEMENT_PAR_MD),
        ('GINI_IR_PAR_MD', GINI_IR_PAR_MD, GINI_BORNE_PRELEVEMENT_PAR_MD),
        ('GINI_CAPITAL_PAR_MD', GINI_CAPITAL_PAR_MD, GINI_BORNE_PRELEVEMENT_PAR_MD),
        ('GINI_IR_DECOTE_PAR_MD', GINI_IR_DECOTE_PAR_MD, GINI_BORNE_PRELEVEMENT_PAR_MD),
        ('GINI_ABATTEMENT_RETRAITES_PAR_MD', GINI_ABATTEMENT_RETRAITES_PAR_MD, GINI_BORNE_PRELEVEMENT_PAR_MD)):
    if not abs(_k) <= _borne:
        raise ValueError(f"{_nom} = {_k!r} dépasse la borne arithmétique {_borne!r} par Md€")
del _nom, _k, _borne


# ===========================================================================
# === RELEASE E — SOCLE ===
# ===========================================================================
# Release d'équations « E » : onze nouveaux leviers (contrat de spécification
# du dépôt parent, docs/plans/contrat-curseurs-release-E-2026-11.md, § 1.3 et
# § 7.2). Ce bloc ne change AUCUN résultat :
#   (1) des littéraux de handlers existants reçoivent un nom, à valeur égale et
#       dans le même ordre d'opérations (golden masters inchangés, sans
#       régénération) ;
#   (2) les coefficients par Md€ des nouveaux leviers sont écrits comme des
#       EXPRESSIONS de ces noms, jamais comme des nombres recopiés ;
#   (3) les données sourcées des nouveaux leviers, chacune avec sa source.
# Chaque chantier (W1 à W6) n'écrit que dans SON bloc, plus bas : un levier
# appartient à un seul chantier.
#
# RÈGLE DE SIGNE (relecture adverse du contrat, B1) : une constante
# « …_PAR_MD » est SIGNÉE et vaut l'effet d'un +1 Md€ du paramètre du levier
# (+1 Md€ de recette, ou +1 Md€ de dépense). Un handler écrit
# « effet = COEFFICIENT × montant » et n'ajoute jamais de signe ; une constante
# extraite garde le signe du littéral qu'elle remplace.
# Verrouillé par tests/test_release_e_socle.py.

# --- Constantes extraites des handlers existants (valeur et signe inchangés)
# handlers/fiscalite_menages.py, _apply_fiscalite_patrimoine : +10 Md€ de
# recette patrimoniale = −0,002 de compétitivité. (Gini : méthode unique du
# lot 4, § CANAUX GINI ; jusqu'ici −0,010 pour 10 Md€.)
PATRIMOINE_COMPET_PAR_10MD = -0.002
# _apply_isf_climatique : −0,002 de compétitivité pour 12 Md€ de recette
# nette ; taux maximal du barème (1 %) ; phasage de la collecte (0,5 l'année de
# mise en place, 1,0 ensuite). Gini : méthode unique du lot 4 (coefficient de
# l'IFI × recette nette d'année pleine, § CANAUX GINI) ; jusqu'ici −0,020 pour
# 12 Md€ de recette BRUTE (avant remplacement de l'IFI), phasage compté deux fois.
ISF_COMPET_PAR_12MD = -0.002
ISF_TAUX_MAX = 0.01
ISF_PHASAGE = (0.5, 1.0)
# _apply_impot_revenu : suppression de la décote = 7,5 Md€ de recette (Gini :
# coefficient de la décote du lot 4, § CANAUX GINI ; jusqu'ici +0,003) ;
# plancher du facteur comportemental (élasticité du revenu imposable). Tranche
# supérieure : Gini = coefficient de l'IFI × Md€ de recette (lot 4) ; jusqu'ici
# −0,008 pour +5 points, attribué à « OFCE 2023 » sans passage retrouvé (jusqu'à
# −0,0075 par Md€, quinze fois la borne arithmétique d'un prélèvement).
IR_RECETTE_DECOTE = 7.5
ETI_PLANCHER_FACTEUR = 0.5
# _apply_cotisations_salariales : coût d'un point de cotisation (Md€) = 1 % de
# la masse salariale brute 2025, tous salariés, public compris : salaires et
# traitements bruts (D11) des comptes de la Nation, Insee, comptes nationaux
# annuels base 2020, tableau 2.101, 2025 = 1 157,166 Md€ (comptes publiés
# le 29/05/2026). Même tableau, même année et même périmètre que la masse des
# cotisations salariales (COTIS_SAL_MASSE_2025_MD) : « baisser de X points »
# signifie « baisser le taux moyen de X points ». Décision du mainteneur du
# 12/11/2026 (dossier du dépôt parent
# docs/plans/cout-point-cotisation-sources-2026-11.md) ; jusqu'à la release E,
# 6 Md€ sans source (vraisemblablement un point sur l'assiette du seul secteur
# privé vers 2018-2019). C'est un majorant du rendement d'une baisse d'un point
# du taux légal (une partie de D11 est hors assiette) ; borne basse sourcée :
# 9,74 Md€ (salariés, cotisation déplafonnée, Commission des comptes de la
# Sécurité sociale, octobre 2026, encadré 2).
SALAIRES_BRUTS_2025_MD = 1157.166
COUT_PAR_POINT_COTIS_SAL = SALAIRES_BRUTS_2025_MD / 100
# Lot 3 : le point est un taux, il suit son assiette (la masse salariale, au PIB
# nominal) depuis l'année de la masse (_indice_pib_source) ; un programme qui
# écrit des Md€ s'encode en montant (``montant_md``), constant en euros courants.
ANNEE_SOURCE_COTIS_SAL = 2025
# _apply_cotisations_salariales : retour d'impôt sur le revenu (arbitrage du mainteneur du 18/11/2026). Une
# cotisation salariale est déductible du revenu imposable (CGI, art. 83, 1° et 2° bis) : la baisser relève le
# revenu imposable du montant baissé (PLF 2018, évaluations préalables, article 38, PDF p. 204 : « à hauteur du
# montant des cotisations salariales supprimées »), donc l'impôt sur le revenu, l'année même ; la relever le
# réduit d'autant. Taux : taux marginal moyen d'imposition des salariés du privé, 17,10 % en 2018 (même
# évaluation préalable, § 4.3 et tableau, PDF p. 206), celui que l'Assemblée nationale applique aux 14,1 Md€ de
# cotisations salariales supprimées (rapport n° 273 de la commission des finances sur le PLF 2018, tome III,
# commentaire de l'article 38 : +2,41 Md€, « évaluation sommaire » du rapporteur) ; appliqué au montant entier,
# comme dans ce calcul publié (la lecture « × 0,9 », abattement de 10 % du CGI art. 83, est une déduction, non
# retenue). Limites déclarées : taux de 2018 (un rapport particulier du CPO de mai 2024, données 2019, qui
# n'engage pas le CPO, donne 12,6 %) ; taux du privé pour toute la masse (17,90 % pour le secteur public, non
# distingué) ; aucun barème, donc aucun changement de tranche pour une très grosse baisse ; calendrier du retour
# depuis le prélèvement à la source non vérifié ; rien pour la CSG (part déductible fixée en points par le CGI,
# art. 154 quinquies : aucun programme n'écrit de loi de déductibilité). Le levier SMIC compte son propre impôt
# sur le revenu (tableau 9 du Trésor, SMIC_TRESOR_SOLDE_PAR_POINT_M_EUR_2017), sans ce taux.
TAUX_RETOUR_IR_COTISATIONS_SALARIALES = 0.171

# _apply_cotisations_salariales : effet sur l'indice de Gini PAR Md€ de
# cotisations rendu aux salariés (baisse), positif : une baisse proportionnelle
# au salaire accroît légèrement les inégalités de niveau de vie.
# C'est une estimation de France Budget, pas une valeur de la littérature :
# aucune étude publiée ne chiffre une baisse uniforme de cotisations
# salariales. Méthode : effet statique de premier ordre
# ΔGini ≈ s × (C − G) / (1 + s), calculé par quintiles de niveau de vie (Insee,
# France, portrait social 2025, figure 1 : cotisations famille, substitut d'une
# cotisation proportionnelle au salaire brut, et niveau de vie par quintile ;
# CCSS octobre 2026 pour la masse), plage +0,00006 à +0,0001 par Md€, retenue au
# haut de la plage ; incertitude d'un facteur 2 environ. Valable pour une baisse
# uniforme de quelques points, effet statique seul (le signe s'inverse pour une
# baisse ciblée, heures supplémentaires : Insee 2020). Décision du mainteneur du
# 12/11/2026 (dossier du dépôt parent
# docs/plans/cout-point-cotisation-sources-2026-11.md, § 5). Un coefficient par
# Md€ rend le Gini indépendant de la convention du point. Jusqu'à la release E :
# +0,0027 par point de 6 Md€ (≈ +0,00045 par Md€), attribué à une source
# introuvable, quatre à sept fois au-dessus de cette estimation.
# Lot 4 : GINI_COTIS_SAL_PAR_MD est désormais défini avec la méthode unique
# (§ CANAUX GINI) : les salaires au classement final de l'INSEE (+0,0000541
# par Md€ rendu, sous la plage ci-dessus, que tirait le classement initial ;
# 0,0001 jusqu'au lot 4).
# _apply_tva_rate : TVA +2 points = −0,0005 de compétitivité. La recette du
# levier est la fonction recette_tva_taux ci-dessous, que le handler APPELLE.
# Gini : 0 depuis le lot 4 (périmètre INSEE, niveau de vie mesuré avant les
# prix ; § CANAUX GINI, I28) ; jusqu'ici +0,005 pour +2 points, attribué à
# « OFCE 2024 » sans passage retrouvé.
TVA_GINI_PAR_2PTS = 0.0
TVA_COMPET_PAR_2PTS = -0.0005
# _apply_tva_energie : consommations d'électricité et de gaz soumises à la TVA
# (Md€). Assiette de CONVENTION, sans source (relevé du 26/11/2026 : aucune source
# primaire trouvée ; entreprises comprises, qui déduisent la TVA) : METHODOLOGIE
# § TVA Energie Differenciee, limite. Gini : 0 depuis le lot 4 (même périmètre) ;
# jusqu'ici variation du taux × 0,05, sans source.
TVA_ENERGIE_GINI_PAR_TAUX = 0.0
TVA_ENERGIE_CONSO_ELECTRICITE_MD = 60.0
TVA_ENERGIE_CONSO_GAZ_MD = 60.0
# handlers/competitivite.py : compétitivité par Md€ d'impôt sur les sociétés,
# d'impôts de production et d'IS exceptionnel, valeurs positives telles que
# les handlers les écrivent (une BAISSE d'impôt améliore la compétitivité).
IS_COMPET_PAR_MD = 0.015
IMPOTS_PRODUCTION_COMPET_PAR_MD = 0.020
IS_EXCEPTIONNEL_COMPET_PAR_MD = 0.003
# Ancienne masse des pensions de l'année de base (v0.9.1,
# simulator.spending_categories_base['retraites'], Md€). Depuis le découpage du
# 23/11/2026, la ligne « retraites » de la base vaut 416,0 Md€ en 2025
# (depense/lignes.py) et le moteur ne lit plus cette constante (seul un test la lit).
MASSE_RETRAITES_2025_MD_EUR = 380


# _apply_tva_rate (curseur du taux NORMAL) : rendement NET d'un point du seul
# taux de 20 % en 2025, 7,5 Md€ (DG Trésor, Trésor-Éco n° 371, septembre 2025,
# « Analyse de la composition des recettes de TVA », p. 4, tableau 2
# « Rendement d'un point TVA 2025 net total et par taux » : ensemble 11,4 ;
# 2,1 % 0,4 ; 5,5 % 2,0 ; 10 % 1,6 ; 20 % 7,5). Net = après retrait de la TVA
# payée par les administrations publiques sur leurs propres achats (brut du
# taux de 20 % : 8,9, tableau 1) : le moteur compte le solde de toutes les
# administrations et n'augmente pas leur dépense quand la TVA monte. Le point
# est « vieilli avec l'évolution des recettes totales de TVA en comptabilité
# nationale » (note 5), donc calé sur les recettes encaissées. Chiffrage
# statique (« hors effets induits sur les comportements de consommation ») :
# les élasticités de recette_tva_taux restent celles du moteur (convention
# sans source écrite). Assiette exprimée en part du PIB de l'année (elle suit
# le PIB nominal). Jusqu'au lot 3 : 0,53 × PIB × 0,9 = 14,24 Md€ par point au
# PIB 2025, toute la consommation des ménages, taux réduits compris — plus que
# le point brut de TOUS les taux (13,7).
TVA_POINT_NET_TAUX_NORMAL_2025_MD = 7.5
TVA_ASSIETTE_TAUX_NORMAL_PART_PIB = TVA_POINT_NET_TAUX_NORMAL_2025_MD / (0.01 * PIB_BASE_2025_MD_EUR)


def recette_tva_taux(taux: float, pib: float, chomage: float) -> float:
    """Variation de recette (Md€) du levier ``tva_rate`` au taux ``taux``
    (référence 20 %), au PIB nominal ``pib`` et au taux de chômage
    ``chomage``. Le handler l'appelle ; les coefficients par Md€ de la TVA
    ciblée ne la lisent pas (recette de référence figée). Assiette : point net du taux
    de 20 % (TVA_ASSIETTE_TAUX_NORMAL_PART_PIB, part du PIB de l'année) ;
    élasticité de l'assiette, majoration en chômage élevé et coude au-delà de
    22 % : conventions du moteur, inchangées."""
    assiette = TVA_ASSIETTE_TAUX_NORMAL_PART_PIB * pib
    base_elasticity = -0.2 if taux > 0.20 else -0.1
    if chomage > 0.10:
        base_elasticity *= 1.2
    adjusted_base = assiette * (1 + base_elasticity * (taux - 0.20))
    delta_revenue = (taux - 0.20) * adjusted_base
    if taux > 0.22:
        delta_revenue *= (1 - 0.2 * (taux - 0.22) / 0.03)
    return delta_revenue


# --- Horizon du mandat (arbitrages du mainteneur du 07/11/2026) -------------
# Premier budget du nouvel élu : 2028 ; fin du quinquennat : 2032. Le cadre
# temporel (engine/cadre.py) borne ``annee_debut`` à ANNEE_DEBUT_MAX, égale à
# ANNEE_FIN_MANDAT (verrouillé par test) ; défini ici parce que constants.py
# ne peut pas importer le cadre (qui l'importe).
ANNEE_PREMIER_BUDGET_MANDAT = 2028
ANNEE_FIN_MANDAT = 2032
HORIZON_MANDAT_ANNEES = ANNEE_FIN_MANDAT - ANNEE_PREMIER_BUDGET_MANDAT + 1

# --- Coefficients par Md€ des nouveaux leviers (dérivés, signés) -----------
# Prestations de solidarité et pensions : GINI_SOLIDARITE_PAR_MD (sourcé) et
# GINI_PENSIONS_PAR_MD (plage publiée), définis avec la méthode unique
# (§ CANAUX GINI, lot 4). Jusqu'au lot 4 : −0,0008 (la règle chômage « OFCE 2023 ») et
# −0,00024 (l'émission effective du levier retraites sur le mandat).
# Recettes sur le patrimoine : GINI_SUCCESSIONS_PAR_MD (0, hors revenu
# disponible) et GINI_CAPITAL_PAR_MD (plage publiée), même bloc ; jusqu'au
# lot 4, la règle du levier fiscalite_patrimoine (−0,001 par Md€, deux fois
# la borne arithmétique d'un prélèvement).
COMPET_PATRIMOINE_PAR_MD = PATRIMOINE_COMPET_PAR_10MD / 10
# Impôt plancher : compétitivité = émission EFFECTIVE de l'ISF par Md€ de
# recette d'année pleine (le phasage entre DEUX fois dans la compétitivité de
# _apply_isf_climatique : l'effet émis vaut le quart de la règle affichée ;
# reproduit à l'identique, hors du périmètre du lot 4). Gini : corrigé AVEC
# l'ISF au lot 4 — les deux lisent GINI_HAUT_PATRIMOINE_PAR_MD (§ CANAUX GINI)
# × recette nette d'année pleine ; jusqu'ici GINI_ISF_EFFECTIF_PAR_MD, le quart
# de la règle de l'ISF.
COMPET_ISF_EFFECTIF_PAR_MD = ISF_COMPET_PAR_12MD / 12 * ISF_PHASAGE[0] ** 2
# Impôt sur le revenu ciblé : GINI_IR_CIBLE_PAR_MD (zéro faute de source,
# § CANAUX GINI, lot 4), le même que l'élargissement de l'IR.
# TVA à taux réduits : règle de ``tva_rate`` (+2 points) rapportée à une
# recette de référence FIGÉE, celle que rendait la fonction du taux normal à
# +2 points (taux 22 %), au PIB et au chômage de l'année de base, en v0.8.1
# (assiette 0,53 × PIB, élasticité −0,2, × 0,9 ; mêmes opérations, même
# ordre : valeurs identiques au bit). Lot 3 : ces coefficients d'un AUTRE levier
# ne lisent plus ``recette_tva_taux`` ; sans cela, corriger le rendement d'un
# point du taux normal aurait presque doublé en silence l'effet par Md€ de la
# TVA ciblée (compétitivité ; Gini à 0 depuis le lot 4, périmètre INSEE). Leur
# révision relève d'une passe dédiée (tests/test_tva_ciblee_coefficients.py).
TVA_RECETTE_REFERENCE_TVA_CIBLEE_MD = (0.22 - 0.20) * (0.53 * PIB_BASE_2025_MD_EUR * (1 + -0.2 * (0.22 - 0.20))) * 0.9
GINI_TVA_PAR_MD = TVA_GINI_PAR_2PTS / TVA_RECETTE_REFERENCE_TVA_CIBLEE_MD
COMPET_TVA_PAR_MD = TVA_COMPET_PAR_2PTS / TVA_RECETTE_REFERENCE_TVA_CIBLEE_MD
# Accises sur l'énergie : règle de ``tva_energie`` par Md€ de recette (0 depuis
# le lot 4 : périmètre INSEE).
GINI_TVA_ENERGIE_PAR_MD = TVA_ENERGIE_GINI_PAR_TAUX / (TVA_ENERGIE_CONSO_ELECTRICITE_MD + TVA_ENERGIE_CONSO_GAZ_MD)
# Impôts d'entreprise : +1 Md€ d'impôt en plus = perte de compétitivité.
COMPET_IS_PAR_MD = -IS_COMPET_PAR_MD
COMPET_IMPOTS_PRODUCTION_PAR_MD = -IMPOTS_PRODUCTION_COMPET_PAR_MD
COMPET_IS_EXCEPTIONNEL_PAR_MD = -IS_EXCEPTIONNEL_COMPET_PAR_MD

# --- Données sourcées des nouveaux leviers ---------------------------------
# Impôt plancher sur les patrimoines de plus de 100 M€ : rendement SANS
# comportement d'un taux de 2 %, « 20 milliards d'euros, avec une marge
# d'erreur de 5 » (Sénat, rapport n° 689, 2025) ; année source 2025.
R_REF_PLANCHER = 20.0
# Évitement de l'impôt plancher : part de la recette mécanique perdue par
# l'exil, l'optimisation, la sous-évaluation et la moindre accumulation des
# SEULS contribuables visés (les effets sur la croissance et les autres
# recettes sont calculés par le moteur). Fourchette publiée, en % du rendement
# statique : de 15 % (Saez et Zucman, « Progressive Wealth Taxation »,
# Brookings Papers on Economic Activity, automne 2019, tableau 2 p. 461 :
# contrôle fort) à 55 % environ (Jakobsen et al., Danemark, p. 36 : 54 % sur
# la marge intensive, moindre accumulation comprise, long terme). Confiance
# faible : aucune estimation pour un impôt plancher différentiel incluant les
# biens professionnels ; assiette très concentrée. Aucun chiffre non publié
# (note de la DG Trésor) n'est utilisé.
EVITEMENT_PLANCHER_FOURCHETTE_PCT = (15, 55)
# Défaut du paramètre d'évitement : milieu de la fourchette (0,35), décision
# du mainteneur du 11/11/2026. Donnée, pas équation.
EVITEMENT_PLANCHER_DEFAUT = (EVITEMENT_PLANCHER_FOURCHETTE_PCT[0] + EVITEMENT_PLANCHER_FOURCHETTE_PCT[1]) / 2 / 100
# Revenus du capital, part impôt sur le revenu du prélèvement forfaitaire :
# assiette = rendement 2022 (7,2 Md€, Sénat, rapport n° 689) / taux (12,8 %),
# prise comme valeur 2025 sans revalorisation (hypothèse prudente, qui
# sous-estime une hausse comme une baisse).
A_CAPITAL_IR = 7.2 / 0.128
# Revenus du capital, prélèvements sociaux : revenus du patrimoine (≈ 81 Md€)
# et produits de placement (≈ 110 Md€) (Commission des comptes de la Sécurité
# sociale, octobre 2026, fiche 1.5 ; Voies et moyens 2027) ; somme calculée.
A_CAPITAL_PS = 191.0
# Revenus du capital : seule la part de l'assiette sociale soumise au
# prélèvement forfaitaire (A_CAPITAL_IR, dividendes, intérêts, plus-values)
# réagit au taux total ; le reste (A_CAPITAL_PS − A_CAPITAL_IR : revenus
# fonciers, produits de placement hors prélèvement forfaitaire) ne réagit
# qu'aux prélèvements sociaux (handlers/recettes_taux.variation_capital_hors_indice).
# Borne de VRAISEMBLANCE du sommet de recette qui en résulte (non lue par le
# calcul, vérifiée par test) : taux de Laffer des revenus du capital en France,
# ≈ 57 % sans l'élasticité croisée des revenus du travail, ≈ 43 % avec
# (Lefebvre, Lehmann et Sicsic, « Estimating the Laffer tax rate on capital
# income: cross-base responses matter! », Scandinavian Journal of Economics
# 127(2), 2025, p. 460-489, DOI 10.1111/sjoe.12578, résumé ; réformes
# françaises 2008-2017).
TAUX_LAFFER_CAPITAL_FOURCHETTE_PCT = (43, 57)
# Taxe sur les services numériques : 902 M€ perçus en 2025 au taux de 3 %
# (Voies et moyens 2027 ; CIBS, art. L453-70).
A_TSN = 0.902 / 0.03
# Taxe sur les transactions financières : 2 888 M€ en 2026, première année
# pleine au taux de 0,4 % (Voies et moyens 2027 ; CGI, art. 235 ter ZD).
V_REF_TTF = 2.888 / 0.004
# Droits de mutation à titre gratuit en 2025 : 21,052 Md€, dont successions
# 16,070 et donations 4,982 (Insee, comptes nationaux annuels base 2020 publiés
# le 29/05/2026, tableau 3.217, ligne « Droits de mutation à titre gratuit »
# des impôts en capital, D91). Même cadre comptable que la référence du moteur
# (comptes des administrations publiques). DMTG_2025_MD (successions ET
# donations) : borne basse SOURCÉE du levier ``droits_succession`` (jamais
# relevée), qui porte sur les deux. DMTG_SUCCESSIONS_2025_MD (successions
# seules) : la part des successions (le bloc ``fiscalite_patrimoine`` compte,
# avec les donations, arbitrage du mainteneur, successions ET donations). Jusqu'au lot 3, deux valeurs de cadres différents : 21,2 Md€ de
# l'annexe Voies et moyens 2027 pour la borne, 15 Md€ de successions d'une note
# du CAE antérieure à 2021 pour le bloc.
DMTG_2025_MD = 21.052
DMTG_SUCCESSIONS_2025_MD = 16.070
# Borne haute de ``droits_succession.variation`` (Md€ par an) : décision du
# mainteneur du 12/11/2026, le plus haut supplément annoncé par un programme
# publié, compté tel quel (la borne +20 de la première version n'était pas
# sourcée). Aucune décote d'évitement : pour une forte hausse, aucune étude ne
# permet de chiffrer la part évitée, qui dépend de la fermeture des dispositifs
# dérogatoires (dossier du dépôt parent
# docs/plans/evitement-successions-sources-2026-11.md) ; l'infobulle le dit.
DMTG_VARIATION_MAX_MD = 25.0
# Bloc du levier ``fiscalite_patrimoine`` (IFI + droits de succession et de
# donation + taxe foncière) et IFI que remplace ``isf_climatique`` : recettes de l'année source
# ANNEE_SOURCE_PATRIMOINE, en Md€. L'intensité du levier est un pourcentage de
# ces recettes, donc un taux : l'assiette suit le PIB nominal depuis l'année
# source (règle « un taux suit son assiette », _indice_pib_source), comme l'IFI
# remplacé (jusqu'au lot 3 : bloc figé en euros, IFI remplacé à +2 % par an
# depuis 2026, convention propre au levier). Valeurs : Insee, comptes
# nationaux annuels base 2020 publiés le 29/05/2026, tableau 3.217 « Principaux
# impôts par catégorie », 2025 — même cadre comptable que la référence du
# moteur (comptes des administrations publiques) :
# - IFI : ligne « Impôt sur la fortune (IFI, ex ISF) » des autres impôts
#   courants (D59), 2,714 Md€ (2024 : 2,682). L'exécution budgétaire 2025
#   (Voies et moyens 2026, révisé : 2,965 Md€) est d'un autre cadre comptable ;
# - successions ET donations : DMTG_2025_MD (même tableau, D91), 21,052 Md€.
#   CHANGEMENT DE PÉRIMÈTRE, arbitrage du mainteneur : jusqu'ici le bloc ne
#   comptait que les successions (16,070 Md€) ; les donations (4,982) y
#   entrent, comme dans le levier ``droits_succession`` ;
# - taxe foncière : ligne « Taxe foncière » des impôts divers sur la production
#   (D292), 44,179 Md€ (dont ménages 27,015, PART_MENAGES_TAXE_FONCIERE).
#   Recoupement : DGCL, BIS n° 209, foncier bâti et non bâti de toutes les
#   collectivités en 2025, 44,3 Md€.
# Jusqu'au lot 3 : IFI 2, successions 15, foncière 36 (53 Md€, « DGFiP 2024 »,
# référence non retrouvée), soit 16 % sous les comptes nationaux.
ANNEE_SOURCE_PATRIMOINE = 2025
PATRIMOINE_IFI_MD = 2.714
PATRIMOINE_SUCCESSIONS_MD = DMTG_2025_MD  # successions ET donations (arbitrage du mainteneur)
PATRIMOINE_TAXE_FONCIERE_MD = 44.179
# Recette de l'ISF (``isf_climatique``) : la recette nette de l'ISF complet est
# calée en euros de l'année source ANNEE_SOURCE_ISF, puis suit le PIB nominal
# (règle « un taux suit son assiette », _indice_pib_source), comme l'IFI qu'elle
# remplace et comme l'impôt plancher. Année source = celle de l'IFI remplacé :
# convention de symétrie, déclarée (METHODOLOGIE, § ISF climatique). Les
# chiffrages publiés qui calent la recette (campagne de 2024, recette « par
# an ») ne fixent pas d'année de base. Jusqu'au lot 3, la recette brute restait
# fixe en euros alors que l'IFI déduit suivait le PIB.
ANNEE_SOURCE_ISF = 2025
# Bornes hautes de trois montants (Md€ par an), décision du mainteneur du
# 12/11/2026 : les objectifs de dépense qu'un programme publié écrit en part du
# PIB ou du revenu national brut (RNB) sont comptés pour tous ; chaque borne est
# relevée jusqu'au plus haut de ces objectifs, au PIB de 2032 de la référence du
# moteur (3 565,1 Md€ ; mesures vides, début 2028), arrondi au pas du curseur
# supérieur (les bornes de la première version, 20, 10 et 20, n'étaient pas
# sourcées). Écart à l'objectif = objectif − dernier niveau officiel. Aucune
# borne ne change un calcul : chaque Md€ du curseur reste un Md€ de dépense.
# Garde : tests/test_release_p_bornes_objectifs.py (l'objectif recalculé sur la
# référence est sous la borne, à moins d'un pas).
# - Recherche publique : base 10 Md€ + (1,5 − 0,75) point de PIB = 36,74 → 37.
#   1,5 % du PIB pour la recherche du secteur public en 2032 (le plus haut
#   objectif publié) ; 0,75 % du PIB en 2024 : « L’effort de recherche des
#   administrations représente 0,75 % du PIB en 2024 » (MESR-SIES, note flash
#   n° 2026-16, révisée en octobre 2026).
RECHERCHE_BUDGET_MAX_MD = 37.0
# - Aide extérieure : (0,7 − 0,42) point de RNB = 10,15 → 10,5. Aide publique
#   au développement à 0,7 % du RNB (objectif publié) ; « 0,42 % du revenu
#   national brut (RNB) » en 2025 (document de politique transversale
#   « Politique française en faveur du développement », annexe au projet de
#   loi de finances pour 2027) ; RNB = PIB × 3 042 365 / 2 991 055,9 (Eurostat,
#   2025, M€). Un euro d'aide est compté comme un euro de dépense publique.
TRANSFERTS_ETRANGER_MAX_MD = 10.5
# - Crédits des ministères : 14,6 Md€ de crédits annoncés (plus haut montant
#   écrit par un programme publié) + (1 − 0,646) point de PIB = 27,22 → 28.
#   Dépense publique culturelle à 1 % du PIB (objectif publié) ; services
#   culturels de toutes les administrations, 18 963,0 M€ en 2024 pour un PIB de
#   2 935 236,2 M€ (Eurostat, dépenses des administrations publiques par
#   fonction, COFOG 08.2).
CREDITS_ETAT_MAX_MD = 28.0
# Prélèvement sur recettes au profit de l'Union européenne, 28 440 M€, et
# crédits de paiement de la mission « Aide publique au développement »,
# 3 569 M€ (loi de finances pour 2026). Leur somme est la borne basse SOURCÉE
# du levier ``transferts_etranger``.
PSR_UE_2026_MD = 28.44
APD_MISSION_2026_MD = 3.569
# Cotisations sociales effectives à la charge des salariés (D613CE) en 2025,
# CSG et CRDS exclues (classées en impôts) : Insee, comptes de la Nation 2025,
# tableau 2.101 = 138,217 Md€. Borne de suppression totale de
# ``cotisations_salariales``, dérivée au coût du point du moteur : D613CE / 1 %
# de D11 = le taux moyen réel des cotisations salariales, ≈ 11,94 points.
COTIS_SAL_MASSE_2025_MD = 138.217
COTIS_SAL_POINTS_SUPPRESSION = COTIS_SAL_MASSE_2025_MD / COUT_PAR_POINT_COTIS_SAL
# Année source de chaque assiette d'impôt à taux : l'assiette suit le PIB
# nominal depuis cette année (BudgetSimulatorV45._indice_pib_source).
ANNEE_SOURCE_PLANCHER = 2025
ANNEE_SOURCE_CAPITAL = 2025
ANNEE_SOURCE_TSN = 2025
ANNEE_SOURCE_TTF = 2026
# Bénéfices des multinationales imposés en France, borne haute PROVISOIRE (À
# SOURCER) : 21 % de l'impôt sur les sociétés perdu par transfert de bénéfices
# (Tørsløv, Wier et Zucman, Review of Economic Studies 90(3), 2023, ligne
# France, millésime 2015) × 60 Md€ d'IS net (valeur de competitivite.py) ; à
# figer sur l'IS net exécuté 2025.
BENEFICES_RECUPERES_MAX = 0.21 * 60

# --- Les onze leviers de la release et leurs valeurs NEUTRES ---------------
# Ordre du contrat (§ 1.1). Neutre = valeur d'un paramètre qui laisse toutes
# les sorties identiques au bit. Source UNIQUE : ``valeur_defaut`` de l'entrée
# du levier dans policy_measures.json, lue une fois à l'import (même mécanisme
# que _deriver_param_domains) ; le site les relira dans le registre généré. Un
# paramètre de mode exclusif (``rendement_*``) n'a pas de valeur_defaut : son
# neutre est l'ABSENCE de la clé. Les squelettes du socle rendent un effet nul
# au neutre et refusent toute autre valeur (handlers/_types.levier_non_livre).
LEVIERS_RELEASE_E = (
    'depenses_publiques', 'prestations_menages', 'transferts_etranger',
    'droits_succession', 'impot_plancher_patrimoine', 'fiscalite_capital',
    'multinationales', 'operations_financieres', 'fiscalite_indirecte',
    'impot_revenu_cible', 'recette_exceptionnelle',
)


def _deriver_neutres_release_e() -> dict:
    """``{levier: {paramètre: valeur neutre}}`` des leviers de la release E,
    lus dans policy_measures.json. Un levier absent du registre empêche le
    moteur de démarrer (même règle que PARAM_DOMAINS) : jamais un neutre
    deviné."""
    registre = {m['id']: m for m in json.loads(
        POLICY_MEASURES_PATH.read_text(encoding='utf-8')).get('mesures', [])}
    absents = [levier for levier in LEVIERS_RELEASE_E if levier not in registre]
    if absents:
        raise RuntimeError(
            f"policy_measures.json : levier(s) de la release E absent(s) du registre : {absents}")
    return {levier: {param: spec['valeur_defaut']
                     for param, spec in (registre[levier].get('parametres') or {}).items()
                     if 'valeur_defaut' in spec}
            for levier in LEVIERS_RELEASE_E}


NEUTRES_RELEASE_E = _deriver_neutres_release_e()

# --- Leviers inscrits au registre mais NON LIVRÉS (squelettes) --------------
# Liste UNIQUE des leviers dont le handler est encore un squelette du socle :
# effet nul aux valeurs neutres, toute autre valeur refusée
# (handlers/_types.levier_non_livre : jamais un levier muet). Les outils et
# tests qui essaient chaque levier du registre à une valeur non neutre (les
# mini-scénarios standalone de tests/snapshots/coverage_scenarios.py, les
# balayages de PARAM_DOMAINS) les sautent tant qu'ils sont listés : un levier
# non livré n'a pas de mini-scénario. Chaque chantier RETIRE ses leviers en
# livrant leurs corps (une ligne par chantier, séparées, pour des fusions sans
# conflit). Gardes (tests/test_release_e_socle.py) : la liste nomme EXACTEMENT
# les squelettes qui lèvent ; elle doit être VIDE avant tout tag (test
# d'intégration actif avec BUDGETLAB_RELEASE_E_PRET=1).
# Release E intégrée : les onze leviers sont livrés, la liste est VIDE.
LEVIERS_NON_LIVRES = frozenset()

# === RELEASE E — W1 ===
# Contrat et garde-fous (porte des leviers inconnus, exclusions mutuelles,
# profils temporels, valeurs datées, plafond mesuré dans les deux modes :
# avertissement par défaut, décision D6 du mainteneur du 12/11/2026 ;
# réduction disponible et testée).

# --- Exclusions mutuelles (contrat § 4.1) -----------------------------------
# Deux leviers qui feraient varier LE MÊME euro : quand toutes les conditions
# d'une règle sont vraies, le levier ``ignore`` est retiré du programme (porte
# d'entrée, engine/_param_domain.appliquer_exclusions). Strict :
# LeviersIncompatibles (422) ; tolérant : correction tracée (report.valid =
# false), lisible dans report.corrections. Une condition porte sur la valeur
# demandée ; un paramètre absent ou ``null`` vaut le défaut du levier
# (NEUTRES_RELEASE_E, puis config.load_default_values), ou, pour un levier
# absent de ces deux sources, la valeur de ``defauts`` (défaut écrit dans son
# handler). Un paramètre sans défaut connu est un défaut de cette table
# (RuntimeError), jamais une condition fausse en silence.
EXCLUSIONS_MUTUELLES = {
    'X1': {
        'ignore': 'droits_succession',
        'avec': 'fiscalite_patrimoine',
        'conditions': (
            ('droits_succession', 'variation', '!=', 0),
            ('fiscalite_patrimoine', 'intensite', '!=', 0),
        ),
        'motif': ("le curseur de la fiscalité du patrimoine fait déjà varier les droits de "
                  "succession : la même recette ne se compte qu'une fois"),
        'defauts': {},
    },
    'X2': {
        'ignore': 'transferts_etranger',
        'avec': 'rabot_uniforme',
        'conditions': (
            ('transferts_etranger', 'montant', '!=', 0),
            ('rabot_uniforme', 'taux_reduction', '>', 0),
            ('rabot_uniforme', 'exclure_ue', '==', 0),
        ),
        'motif': ("le rabot uniforme qui n'exclut pas la contribution à l'Union européenne "
                  "(exclure_ue = 0) la coupe déjà : la même dépense ne se coupe qu'une fois"),
        # Défauts du handler (handlers/montaigne.py, _apply_rabot_uniforme :
        # params.get('taux_reduction', 0), params.get('exclure_ue', 1)), le levier
        # n'ayant pas d'entrée dans config.load_default_values.
        'defauts': {('rabot_uniforme', 'taux_reduction'): 0, ('rabot_uniforme', 'exclure_ue'): 1},
    },
}

# --- Plafond de l'impact total (contrat § 5.4, décision D6) -----------------
# PLAFOND_IMPACT_TOTAL_PIB (10 % du PIB, inchangé) est mesuré dans les deux
# modes. 'reduction' : comportement v0.7.2, réduction proportionnelle des
# impacts au-delà du seuil ; 'avertissement' : aucune réduction, un avis et le
# bloc cadre.plafond_total (années, impact maximal). DÉFAUT 'avertissement' :
# décision D6 du mainteneur du 12/11/2026, prise en connaissant la condition
# d'arrêt du banc W1 (11/11/2026 : sans réduction, le filet de croissance
# [−3,5 % ; +2,5 %] mord davantage, une année, sur un scénario publié) ; le
# mode 'reduction' reste disponible et testé. Relu à chaque simulation.
PLAFOND_TOTAL_MODES = ('reduction', 'avertissement')
PLAFOND_TOTAL_MODE = 'avertissement'

# === RELEASE E — W2 ===
# Dépenses, prestations, transferts vers l'étranger. Aucune constante propre :
# le handler de prestations_menages (handlers/transferts_menages.py) lit les
# coefficients signés du bloc socle (GINI_SOLIDARITE_PAR_MD,
# GINI_PENSIONS_PAR_MD) ; les deux formules sont dans policy_measures.json.

# === RELEASE E — W3 ===
# Recettes en Md€ sans comportement, déplafonnement des cotisations
# salariales. Aucune constante propre : les quatre handlers
# (handlers/recettes_montants.py) lisent les coefficients signés du bloc socle,
# et la borne du déplafonnement (COTIS_SAL_POINTS_SUPPRESSION, bloc socle) est
# portée par policy_measures.json, vérifiée à 1e-9 par tests/test_release_e_w3.py.

# === RELEASE E — W4 ===
# Impôts à taux avec comportement (handlers/recettes_taux.py : impôt plancher,
# revenus du capital, multinationales, opérations financières ; contrat du
# dépôt parent, § 1.2-5 à 1.2-8 et § 3). Les données sourcées (assiettes,
# rendement de référence du plancher, années sources, défaut de l'évitement
# EVITEMENT_PLANCHER_DEFAUT) sont au bloc SOCLE et ne sont pas recopiées ici ;
# les taux de référence (droit voté) sont les neutres du registre
# (NEUTRES_RELEASE_E). Ce bloc ne nomme que deux conventions d'unité des
# formules du contrat et le taux d'IS de référence des bénéfices récupérés.

# Impôt plancher : taux du texte auquel R_REF_PLANCHER est sourcé (2 % au-delà
# de 100 M€, proposition de loi, Sénat, rapport n° 689, 2025). Rendement
# mécanique d'un taux τ : R_REF_PLANCHER × τ / PLANCHER_TAUX_TEXTE (assiette
# statique implicite du texte, 1 000 Md€ en 2025 [CALCUL]).
PLANCHER_TAUX_TEXTE = 0.02
# Taxe sur les transactions financières : unité du paramètre
# ``elasticite_volume`` = perte de volume par +0,1 point de taux (0,001).
TTF_PAS_ELASTICITE_VOLUME = 0.001


def _defaut_du_registre(levier: str, parametre: str) -> float:
    """``valeur_defaut`` d'un paramètre de policy_measures.json ; un défaut
    absent empêche le moteur de démarrer (jamais une valeur devinée)."""
    registre = {m['id']: m for m in json.loads(
        POLICY_MEASURES_PATH.read_text(encoding='utf-8')).get('mesures', [])}
    try:
        return registre[levier]['parametres'][parametre]['valeur_defaut']
    except KeyError as e:
        raise RuntimeError(
            f"policy_measures.json : {levier}.{parametre} sans valeur_defaut") from e


# Bénéfices récupérés (``multinationales.benefices_recuperes``) : montant écrit
# « au taux d'IS de 25 % » (taux normal, CGI art. 219) = défaut du levier
# ``impot_societes`` au registre ; mis à l'échelle par le taux d'IS du
# scénario (règle M1 du contrat : ΔR₁ = b × τ_IS / TAUX_IS_REFERENCE_BENEFICES).
TAUX_IS_REFERENCE_BENEFICES = _defaut_du_registre('impot_societes', 'taux')

# === RELEASE E — W6 ===
# Effet d'offre structurel : ÉCHELLE (engine/growth.py,
# GrowthMixin.SUPPLY_EFFECTS / update_potential_growth). Reprise de la passe
# « échelle » préparée en novembre 2026 et jamais publiée (code et test seuls).
# Jusqu'à la release E, le bonus d'un levier valait coeff × log2(1 + |Δ|) (Δ en
# Md€/an d'écart au défaut), puis Σ clippée à ±0,20 pt : le plafond était
# atteint dès Δ ≈ 1 Md€ (transition_invest : 0,0020 × log2(2) = 0,0020), 1 Md€
# et 50 Md€ recevaient la même prime, et le seul effet d'offre valait −5 à −7 pt
# de dette 2035 pour SEPT des dix programmes publiés, quel que soit leur montant.
# Un défaut d'échelle, favorable aux petits montants (revue adverse v0.6.11).
# Désormais le bonus est LINÉAIRE dans le flux annuel — la forme qu'implique une
# fonction de production à élasticité constante au STOCK de capital public : un
# flux Δ soutenu accroît le stock de Δ par an, donc la croissance potentielle de
# ε × Δ / K par an (stock K supposé constant sur l'horizon, écart ≤ 3 % du
# PIB) — puis SATURÉ en douceur vers le plafond conventionnel ±0,20 pt (tanh,
# borné par construction, voir OFFRE_PLAFOND). La recherche publique est en forme
# STOCK et LOGARITHMIQUE depuis le lot 2, hors du plafond (ε × Δln(K_RD + A),
# engine/growth.py, _contribution_du_stock).
#
# Capital public (transition_ecologique.investissement) :
#   ε : Bom & Ligthart (2014), « What Have We Learned From Three Decades of
#   Research on the Productivity of Public Capital? », Journal of Economic
#   Surveys 28(5), 889-916 (DOI 10.1111/joes.12037), méta-analyse de 578
#   estimations : élasticité moyenne 0,106 (0,083 à court terme, 0,122 à long
#   terme, capital de l'administration centrale ; presque doublée pour les seules
#   infrastructures « cœur » locales). Valeur centrale retenue. Ramey (2020, NBER
#   WP 27625) argue que ces estimations sont biaisées vers le HAUT (choix optimal
#   du capital public, effets d'équilibre général) et calibre θ_G = 0,05 — borne
#   basse de l'incertitude.
#   K : actifs non financiers des APU fin 2025, 2 945 Md€ (98,5 % du PIB), dont
#   37 % de terrains (INSEE, comptes de patrimoine 2025, tableaux 8.2xx, lus via
#   FIPECO, « Le patrimoine des administrations publiques à la fin de 2025 »,
#   2026 : génie civil 35 %, bâtiments non résidentiels 13 %, le reste armes,
#   logements, incorporels). Le capital PRODUCTIF est pris hors terrains :
#   2 945 × (1 − 0,37) ≈ 1 855 Md€ (62 % du PIB).
#   Efficience : FMI (2015), « Making Public Investment More Efficient », Policy
#   Paper, 11/06/2015 : écart d'efficience moyen 27 %, 13 % dans les économies
#   avancées — 87 % d'un euro investi devient du capital productif.
#   → pente = 0,106 × 0,87 / 1 855 ≈ 5,0e-5 par Md€/an : +0,005 pt de potentiel
#   par Md€/an ; 1 % du PIB (≈ 30 Md€) ≈ +0,15 pt/an, cohérent avec FMI WEO oct.
#   2014 ch. 3 / Abiad, Furceri & Topalova (2016, J. Macroeconomics 50) : +1 pt de
#   PIB d'investissement public → niveau de PIB +0,4 % l'année même, +1,5 % à
#   4 ans (demande ET offre, économies avancées).
# Recherche publique (recherche_publique.budget) :
#   ε : Fieldhouse & Mertens, « The Returns to Government R&D: Evidence from U.S.
#   Appropriations Shocks », Dallas Fed WP 2305 (rév. 11/2024 ; AER 116(11), 2026) :
#   élasticité de production du capital de R&D public ≈ 0,11 (total), soit 0,06
#   pour la R&D NON militaire (note 2 ; +1 % de capital R&D → PGF +0,2 % à long
#   terme dans la projection de base ; rendements 140-210 %). Forme stock du
#   canal (lot 2, arbitrage du mainteneur du 15/11/2026 ; engine/growth.py,
#   _contribution_du_stock). Retenu : 0,06 (R&D civile — le levier est
#   « recherche fondamentale : CNRS, CEA, universités » ; borne prudente de la
#   fourchette 0,06-0,20).
#   Délai (DELAI_EFFET_RD_PUBLIQUE_ANNEES, arbitrage du mainteneur du 23/11/2026) :
#   la productivité suit la dépense de 6,5 ans. Jones & Summers, « A Calculation
#   of the Social Returns to Innovation », NBER WP 27863 (2020), p. 13-14 : « A
#   simple approach to potential delays assumes that R&D investments borne today
#   increase productivity permanently starting D years in the future » ;
#   « Aggregating across the different types of research, a middle-of-the-road
#   delay estimate may be 6.5 years, and a conservative estimate would be 10
#   years ». Fieldhouse & Mertens, « The Social Returns to Public R&D », NBER WP
#   33780 (2025), p. 15, sur leur propre relation productivité-stock de la même
#   année : « not necessarily realistic. That said, Appendix Figure E.1 of
#   Fieldhouse and Mertens (2024) shows that the Cobb-Douglas functional form
#   seems reasonable in this context » (leur annexe E.1 vérifie ce calendrier sur
#   données américaines) ; le délai retenu vient de Jones & Summers, pas de cette
#   remarque. Limite : les études vont d'un effet immédiat
#   (Fieldhouse & Mertens 2024 ; FMI, Fiscal Monitor 04/2024, ch. 2, annexe 2.5 :
#   montée linéaire sur 8 ans) à un effet nul (van Elk et al., CPB DP 313, 2015 ;
#   Soete, Verspagen & Ziesemer, UNU-MERIT WP 2020-014, effet négatif sur la
#   productivité en France) ; le moteur retient la force de l'effet de Fieldhouse
#   & Mertens et le délai central de Jones & Summers.
#   Ce que vaut ce chiffre : la moyenne, pondérée par la dépense, de TOUTE la R&D
#   américaine (Jones & Summers, note 9, p. 14) : « 62.5% of recent U.S. R&D
#   spending represents product development […], 20% […] applied research […],
#   and the remaining 17% […] basic research » ; « a 3-year delay for product
#   development R&D, a 6-year delay for applied R&D, and 20-year delay for basic
#   R&D, the average delay […] would be 6.5 years » ; en version prudente (5, 10 et
#   30 ans), 10 ans. Même page : « For basic research, the delays are naturally
#   longer » (Adams 1990 : 20 ans). En France, « Le secteur des administrations
#   consacre 51 % de sa DIRD à la recherche fondamentale et les entreprises 7 % de
#   leur DIRD » (MESR, SIES, note d'information 22.15, décembre 2022, données
#   2020) : un délai plus long que 6,5 ans serait défendable pour ce levier. Le
#   moteur retient le chiffre que la source imprime comme « middle-of-the-road »,
#   entre les études propres à la recherche publique (effet la même année chez
#   Fieldhouse & Mertens, montée sur 8 ans au FMI) et les 20 ans de la recherche
#   fondamentale (arbitrage du mainteneur du 23/11/2026). Conséquence : au contrat
#   du site (mode cadre, début 2028), le premier gain de productivité arrive en
#   2034 ; jusqu'en 2032 le levier n'agit que comme une dépense, et tout délai de
#   6,5 ans ou plus donne la même dette 2032 (RN, LFI, PS identiques avec 6,5, 10
#   ou 20 ans) ; en 2035, 10 ans au lieu de 6,5 donnerait RN +0,38, LFI +0,78, PS
#   +0,41 point de dette (mesures du 23/11/2026).
#   K_RD : stock net de R&D des administrations publiques (S13) fin 2025,
#   133,81 Md€ : Insee, comptes nationaux annuels (base 2020), « Comptes de
#   patrimoine en 2025 », publié le 30/07/2026, tableau 8.204, ligne N1171N
#   « Recherche et développement (net) » (Eurostat nama_10_nfa_bs, même ligne :
#   4,42 à 4,55 % du PIB chaque année de 2010 à 2025 hors 2020-2021). Usure δ
#   (DEPRECIATION_RD_PUBLIQUE, que SUPPLY_EFFECTS['recherche_publique'] lit) :
#   consommation de capital fixe de 2025 rapportée au stock d'ouverture, même
#   publication, tableau 8.214, ligne N1171 : 26,17 / 130,50 ≈ 20,05 %/an (19,9 à
#   20,4 % chaque année de 2019 à 2025). Arbitrage du mainteneur du 23/11/2026.
#   → forme du lot 2 (arbitrage du mainteneur du 16/11/2026) : contribution
#   ε × [ln(1 + A_t / K_t) − ln(1 + A_{t−1} / K_{t−1})], A le stock ajouté par le
#   programme — la calibration à ÉLASTICITÉ CONSTANTE que l'étude donne pour un
#   modèle (p. PDF 31 : « For the purpose of calibrating an aggregate production
#   function with constant elasticities […] can be multiplied by 0.5 », d'où le
#   0,06), aux rendements décroissants doux. Stock de base K_t = K_RD × PIB_ref_t /
#   PIB_2025, PIB en valeur de RÉFÉRENCE : celui de la simulation de référence du
#   même mode, le droit en vigueur avec la loi des retraites (simulator.py,
#   REQUETE_DE_REFERENCE ; en mode cadre, le budget voté), le même pour tous les
#   programmes (engine/growth.py, _stock_de_base_du_canal ; arbitrage du mainteneur
#   du 23/11/2026 et correction B1 de sa réfutation) : sa part dans le PIB est
#   stable depuis 2010 (Eurostat, ci-dessus). Pour les petits montants, ε / K_t :
#   4,5e-4 en 2025 (+0,045 pt par Md€ ajouté au stock), puis en raison inverse du
#   PIB en valeur de référence.
# Rénovation énergétique (transition_ecologique.renovation) : PAS d'effet d'offre.
#   DG Trésor, Trésor-Éco n° 394 (07/2026), « ThreeME : un modèle macroéconomique
#   vert… », tableau 1 : une hausse de 50 % des subventions à la rénovation des
#   logements (version hybride) donne +2,21 / +2,62 pt de PIB à 1 et 2 ans
#   (demande), +0,93 à 5 ans, −0,36 à 10 ans, +0,08 à 30 ans, −0,04 à long
#   terme : un effet de DEMANDE transitoire (porté ici par le multiplicateur
#   keynésien, profil INVEST), aucun effet de niveau durable. La valeur 0,0010
#   (v3.1, « FMI 2020 », sans référence précise) n'avait pas de source.
# Éducation (education.budget) : canal au délai de 15 ans (hors horizon simulé,
#   inerte sur 2026-2035) ; pente posée à la moitié de celle du capital public,
#   soit le rapport des coefficients de la v3.1 (0,0010 / 0,0020) — CONVENTION
#   sans source propre, déclarée, sans effet publié.
# Saturation des canaux en FLUX : plafond ±0,20 pt (OFFRE_PLAFOND, borne
#   conventionnelle de la v3.1, sans source : aucune étude lue ne fixe de plafond
#   annuel au gain de croissance — Fieldhouse & Mertens, FMI Fiscal Monitor 2024,
#   QUEST III, CBO) atteint asymptotiquement :
#   bonus_flux = OFFRE_PLAFOND × tanh(Σ_canaux en flux pente × Δ / OFFRE_PLAFOND).
#   Linéaire à l'origine (dérivée = pente), monotone, impair, continu, borné.
#   Mi-plafond à 0,549 × 0,20 / pente : ≈ 22 Md€/an de capital public ; 90 % à
#   59 Md€/an. Lot 2 (arbitrage du mainteneur du 16/11/2026) : la recherche sort du
#   plafond, remplacé pour elle par sa forme logarithmique ; il ne s'applique plus
#   qu'aux canaux en flux (capital public de l'État et des collectivités,
#   rénovation, éducation), dont la forme stock attend une source pour sa
#   dépréciation et son délai. Les en retirer sans forme stock rendrait leur effet
#   de niveau illimité (contribution linéaire non dépréciée) : point ouvert,
#   déclaré. Recherche et canaux en flux s'additionnent ensuite.
ELASTICITE_PIB_CAPITAL_PUBLIC = 0.106      # Bom & Ligthart 2014, moyenne des 578 estimations
EFFICIENCE_INVESTISSEMENT_PUBLIC = 0.87     # 1 − 0,13 : écart d'efficience des économies avancées (FMI 2015)
CAPITAL_PUBLIC_PRODUCTIF_MD_EUR = 2945 * (1 - 0.37)  # ≈ 1 855 Md€ : actifs non financiers APU hors terrains (INSEE 2025 via FIPECO)
ELASTICITE_PIB_CAPITAL_RD_PUBLIC = 0.06    # Fieldhouse & Mertens, R&D civile (note 2)
DELAI_EFFET_RD_PUBLIQUE_ANNEES = 6.5       # Jones & Summers 2020 (NBER WP 27863, p. 14) : années entre la dépense et la productivité
DEPRECIATION_RD_PUBLIQUE = 26.17 / 130.50  # Insee, tableau 8.214, N1171 : consommation de capital fixe 2025 / stock d'ouverture (≈ 20,05 %)
CAPITAL_RD_PUBLIC_MD_EUR = 133.81          # Insee, tableau 8.204, N1171N : stock net de R&D des APU fin 2025, Md€
OFFRE_PENTE_CAPITAL_PUBLIC = (ELASTICITE_PIB_CAPITAL_PUBLIC * EFFICIENCE_INVESTISSEMENT_PUBLIC
                              / CAPITAL_PUBLIC_PRODUCTIF_MD_EUR)   # ≈ 5,0e-5 par Md€/an (+0,005 pt)
OFFRE_PENTE_RENOVATION = 0.0               # ThreeME (Trésor-Éco 394) : aucun effet de niveau durable
OFFRE_PENTE_EDUCATION = OFFRE_PENTE_CAPITAL_PUBLIC * 0.5  # convention v3.1 (rapport 1/2), canal inerte sur l'horizon
OFFRE_PLAFOND = 0.002                      # ±0,20 pt, canaux en flux seulement depuis le lot 2 (convention v3.1, sans source)

# --- Dotation aux collectivités : part investie (lot 5c, arbitrage du mainteneur du 16/11/2026) ---
# Une variation de collectivites.dotation est prise pour cette part comme une variation d'investissement
# local, pour le reste comme de la dépense courante, dans les deux sens ; l'effet direct sur le déficit reste
# d'un euro pour un euro. La part investie prend le traitement du curseur collectivites.investissement :
# flux d'investissement, coefficient et profil de l'investissement productif (impulsion comptée depuis le
# défaut) et, en mode cadre seulement, effet d'offre collectivites_invest compté depuis la dotation du droit
# en vigueur (simulator.py, PARTS_INVESTIES). Sources : Caisse des Dépôts, Éclairages n° 8 (sept. 2015),
# « Impact des dotations de l'État sur l'investissement des collectivités : une approche économétrique
# (2001-2013) » — élasticité de l'investissement aux dotations de 0,14 (communes) à 0,40 (départements) la
# première année, « symétrie à court terme », 0,40 pour les communes après trois baisses successives ;
# rapportée aux montants 2013 (DGCL, Les collectivités locales en chiffres 2015) : 0,20 à 0,26 € par euro la
# première année, 0,41 à 0,59 € pour une baisse durable (0,47 à 0,61 € d'après la simulation 2014-2017 de
# l'étude). Cour des comptes, Les finances publiques locales (sept. 2018), p. 69-86 : DGF réduite de 11,2 Md€
# (2013-2017), investissement local inférieur de 10,8 % en 2017 (environ 0,6 € par euro, sans
# contrefactuel), cycle électoral non neutralisé. 0,5 est le CENTRE de la fourchette des baisses durables,
# pas un chiffre publié (variantes 20 % et 60 % et limites : METHODOLOGIE, encadré du lot 5c).
PART_DOTATION_INVESTIE = 0.5

# === FIN RELEASE E ===
