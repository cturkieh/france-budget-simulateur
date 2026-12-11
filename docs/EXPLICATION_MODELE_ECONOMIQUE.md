# MODELE ECONOMIQUE DU SIMULATEUR

**Version** : 4.0
**Date** : Juin 2026
**Auteur** : Budget Lab France

---

## Table des Matieres

1. [Vue d'Ensemble](#vue-densemble)
2. [Variables Macroeconomiques](#variables-macroeconomiques)
3. [Finances Publiques](#finances-publiques)
4. [Dynamique de la Dette](#dynamique-de-la-dette)
5. [Pouvoir d'Achat](#pouvoir-dachat)
5 bis. [Inégalités (indice de Gini)](#inégalités-indice-de-gini)
6. [Boucles de Retroaction](#boucles-de-retroaction)
7. [Multiplicateurs Keynesiens](#multiplicateurs-keynesiens)
8. [Mecanismes de Second Ordre](#mecanismes-de-second-ordre)
9. [Contraintes Macro-economiques](#contraintes-macro-economiques)
10. [Exemples Numeriques](#exemples-numeriques)

---

## Vue d'Ensemble

Le simulateur modelise les interactions entre 4 blocs principaux :

```
[1. VARIABLES MACRO]  ->  [2. FINANCES PUBLIQUES]
         |                          |
[3. POUVOIR D'ACHAT]  <-  [4. DETTE & DEFICIT]
```

Ces blocs sont interconnectes par des boucles de retroaction qui capturent les effets de second ordre des politiques economiques.

**Nouveaute v3.0** : Le modele utilise desormais un systeme de multiplicateurs keynesiens **par mesure** (weighted blend), un profil temporel de decroissance (DECAY_PROFILE) calibre sur la litterature empirique, et plusieurs mecanismes de second ordre (cicatrice d'austerite et crowding-out differencie — tous deux retires au lot 1, 15/11/2026 —, boost investissement sur la croissance potentielle).

**Nouveaute v3.1** : Le DECAY_PROFILE est desormais **differencie** en 3 profils (TAXES, TRANSFERS, INVEST) melanges selon la composition des mesures. La croissance potentielle beneficie d'un nouveau mecanisme **supply-side** dynamique par canal (recherche, transition ecologique, education) avec delais, depreciation et rendements decroissants.

**Nouveaute v4.0 (refonte « assemblage temporel », juin 2026)** : les flux budgetaires sont calcules par des recurrences chainees uniques appliquees des l'annee 1 (plus de regime special 2026), les recettes suivent le PIB nominal contemporain avec une elasticite unitaire, la courbe de Phillips converge reellement vers son point fixe, et la boucle annuelle est reordonnee. **Nouveaute v4.1 (aout 2026)** : la courbe de Phillips est ANCREE (le terme d'output gap passe dans l'ancrage, le parametre du code devient directement la pente de moyen terme, 0,20 en aout 2026, 0,33 depuis la mise a jour de novembre 2026, Trésor-Éco n° 233) et son point fixe est recale sur le deflateur du PIB a 1,6%.

**Sequence annuelle de calcul (v4.0 ; calendrier de l'impulsion corrige au lot 6, v0.9.0) :**
```
1. Budget de l'annee chiffre « hors de son propre effet » : la suite 2 a 5 tourne une premiere fois sans
   l'effet de ce budget sur l'activite, sur une copie de l'etat, puis cette copie est jetee
2. Croissance de l'annee — AVEC l'impulsion du budget de l'annee ; prix de l'annee
3. PIB nominal de l'annee (deflateur contemporain)
4. Chomage (loi d'Okun sur la croissance de l'annee)
5. Flux budgetaires organiques AUX PRIX DE L'ANNEE (recettes, depenses), puis mesures de l'annee
```

L'ancien ordre calculait les flux avec la croissance et l'inflation de l'annee precedente pendant que le PIB portait celles de l'annee courante : le numerateur des ratios budgetaires vivait un an derriere le denominateur (bug d'assemblage, corrige v4.0).

**Le budget agit des son annee (lot 6).** Jusqu'au lot 6, la croissance de l'annee etait calculee avant les mesures de l'annee et ne voyait que le budget de l'annee precedente : une mesure ne touchait l'activite, et donc les recettes et le chomage qu'elle entraine, qu'a partir de l'annee SUIVANT son premier budget. Le code presentait ce retard comme un « lag standard » qui evitait un calcul en boucle (mesures -> activite -> recettes -> mesures) ; aucune source n'etait citee. Toutes les evaluations publiees relues donnent au contraire un effet des l'annee du choc : pour un point de PIB d'investissement public, +0,46 % de PIB l'annee meme et +1,54 % quatre ans apres (FMI, Perspectives de l'economie mondiale, octobre 2014, chapitre 3, tableau 3.4) ; +1,31 % la premiere annee dans le modele Mesange de l'Insee et de la DG Tresor (2017, p. 102), +0,78 % pour une depense publique generique (p. 105) ; de +0,8 a +1,2 % selon l'instrument dans le modele de l'OFCE (2011, tableau 5). Desormais, le budget de chaque annee agit des cette annee, avec toute sa premiere annee d'effet : Mesange fait demarrer ses chocs au premier trimestre de la premiere annee (p. 100), et le moteur chiffre chaque mesure en annee pleine ; aucune source relue ne retient une demi-annee. La boucle de calcul est evitee sans retard : le budget de l'annee est d'abord chiffre comme si son propre effet sur l'activite n'avait pas encore joue (c'etait deja la facon de le chiffrer avant le lot 6, mais un an plus tard), puis l'annee est calculee avec son effet. Un calcul en boucle jusqu'a stabilisation, ecarte, coutait au moins cinq fois plus de temps de calcul (vingt-deux fois dans le premier prototype), contre deux fois pour la methode retenue. Restent decales d'un an, sans source et declares comme limites : l'effet direct de certaines mesures sur le chomage (cout du travail, SMIC, allocations) et le passage d'une hausse de TVA dans les prix (METHODOLOGIE, « Calendrier de l'impulsion »).

---

## Variables Macroeconomiques

### 1. Croissance (Growth)

**Formule generale :**
```
Growth = Potentiel + Multiplicateur fiscal + Rappel vers le potentiel + Effets second ordre
```

**Composantes :**

- **Potentiel** : capacité productive de l'économie. Le moteur suit la prévision du Gouvernement, reprise et
  jugée plausible par la mission IGF de juillet 2026 : **tendanciel de 1,2 % en 2026** (comme en 2025 ; avis du
  Haut Conseil des finances publiques n° 2026-3, tableau 11, et n° 2026-5, tableau 17), **1,2 % en 2027 et 2028**
  aussi, puis **1,0 % à partir de 2029**,
  prolongé ensuite comme le fait la mission (arbitrage du mainteneur du 23/11/2026). L'investissement productif
  peut l'augmenter (§ « Croissance Potentielle Supply-Side »).
- **Dette et croissance : aucun lien direct** (arbitrage du mainteneur du 23/11/2026). Jusque-là, une « traînée
  de dette » retirait 0,005 point de croissance par point de dette au-delà de 90 % du PIB. Elle est retirée :
  les études ne donnent pas de coefficient établi (la méta-analyse de Heimberger, 2023, ne peut pas exclure un
  effet nul une fois corrigé le biais de publication). La dette pèse par la prime de taux et la charge
  d'intérêts. Limite : si la dette freine vraiment la croissance, le moteur avantage, dans la mesure de cet
  effet, les programmes qui la font monter.

**Influences SUR la croissance :**
- Chomage haut -> Croissance basse (main d'oeuvre inactive)
- Rigueur budgetaire -> Croissance basse (multiplicateur fiscal)
- (Cicatrice d'austerite au-dela de 3 % du PIB : RETIREE au lot 1, 15/11/2026 — voir « Mecanismes de second ordre »)

**Influences DE la croissance :**
- Croissance -> PIB reel en hausse
- Croissance -> Chomage en baisse (loi d'Okun)
- Croissance -> Pouvoir d'achat en hausse

---

### 2. Inflation

**Formule generale (v4.1) — courbe ANCREE :**
```
Inflation = (1 - Inertie) x (Tendancielle + Pente x Output gap) + Inertie x Inflation precedente + Passage TVA
```
Le gap est DANS l'ancrage : pour un gap constant, le point fixe vaut exactement `Tendancielle + Pente x gap`.

**Decomposition :**
- **Tendancielle (point fixe)** : 1,6%, cible sur le **deflateur du PIB** France a moyen terme. Chaine sourcee : 2,0% IPCH zone euro (BCE, Survey of Professional Forecasters T3 2026) -> ~1,75% IPC France (RAA 2026, note 6, qui ecrit l'ecart) -> ~1,6% deflateur (INSEE, blog sur les deflateurs, sept. 2022). Depuis la v4.0, la forme `(1-rho) x pi* + rho x pi(t-1)` fait de cette valeur le point de convergence REEL du regime (dans un AR(1), le point fixe est `c/(1-rho)`, pas l'intercept `c`)
<!-- Point FIXE de la courbe de Phillips (constante nommee INFLATION_STRUCTURELLE = 0.016, budget_simulator/constants.py ; formule v4.1 dans engine/inflation.py, fonction point_fixe_phillips_ancree). La constante constants.py INFLATION_BASE = 0.011 (1,1%) est distincte : c'est la graine d'inertie inflation_precedente en annee 0, PAS le point fixe Phillips. BCE_CIBLE_INFLATION = 0.020 et BCE_PLANCHER_ACCOMMODANT = 0.008 : seuils de la regle monetaire du moteur, retiree par la vague de novembre 2026 ; plus aucun calcul ne les lit. -->
<!-- v4.1 (26/08/2026) : 1,5% -> 1,6%. La variable inflation du moteur EST le deflateur du PIB (arbitrage documente) ; l'ancienne valeur melangeait IPC et IPCH. -->


- **Inertie** : 33% de l'inflation precedente (anticipations, indexation ; `INFLATION_INERTIE` = 0,33 depuis la v0.6.3, ce texte ecrivait 50 %). Parametre de VITESSE seulement depuis la v4.1 : il ne deplace plus le niveau du regime etabli
- **Output gap** : **pente de moyen terme 0,33** x (Production - Potentiel), a l'interieur de l'ancrage (estimation France de la DG Trésor, Trésor-Éco n° 233, 2018)
  - Output gap > 0 (surchauffe) -> Inflation en hausse
  - Output gap < 0 (sous-utilisation) -> Inflation en baisse
  - Jusqu'au 18/11/2026, la pente valait 0,20, presentee comme « un choix de calibration encadre, pas une estimation France — il n'en existe aucune » : c'etait faux, l'estimation de la DG Tresor existait. Ecarts de forme declares : l'etude mesure les prix a la consommation, par trimestre ; le moteur mesure le deflateur du PIB, par annee
  - Niveau de depart : **gap initial de +0,2%** sur l'annee de base 2025 (Gouvernement, avis HCFP-2026-5, tableau 17). Ensuite, l'écart se lit en NIVEAU, comme le PIB : `(1 + gap(t)) = (1 + gap(t-1)) x (1 + croissance) / (1 + potentiel)` ; c'est la croissance qui rappelle chaque année 20 % de l'écart vers le potentiel (`croissance = potentiel - 0,2 x gap(t-1) + effets de demande`), depuis la v0.6.7. L'ancienne règle, `gap(t) = 0,8 x gap(t-1) + 0,2 x (croissance - potentiel)`, effaçait chaque année 20 % d'un écart réel : elle est retirée (METHODOLOGIE, « Output gap en NIVEAU »)
- **Effort budgetaire** : aucun effet direct sur l'inflation. Le terme `-0,12 x effort` (consolidation) / `+0,08 x |effort|` (expansion) est RETIRE au lot 1 (15/11/2026) : non source (aucun modele institutionnel, Mesange, ThreeME ni modeles du SEBC, n'en a), asymetrique, en double compte avec l'output gap, et il faisait deriver le niveau des prix sans fin. Le budget agit sur les prix par l'output gap et par le passage de la TVA. Limite declaree : une etude de la BCE (Checherita-Westphal & Pesso, WP 2996, 2024) trouve une reponse des prix aux relances amplifiee quand la dette est haute ; le moteur ne la modelise pas, ce qui sous-estime probablement l'inflation des relances
- **Garde-fous BCE (haut a 2,0 %, bas a 0,8 %) et regimes « deflation » / « tensions » : RETIRES** (vague du moteur de novembre 2026, arbitrages du mainteneur du 18/11/2026, faute de source). La Banque centrale europeenne fixe ses taux d'apres l'inflation de toute la zone euro, ou la France pese environ un cinquieme ; la regle du moteur la faisait reagir a l'inflation francaise. Les regimes multipliaient la courbe par 0,80 ou 1,08 aux deux bords, sans source. L'inflation suit desormais une seule droite, bornee a [-0,3 % ; 3 %] (reglage technique), et l'ecart de chomage n'y entre plus. Detail : METHODOLOGIE, § Inflation et Courbe de Phillips

**Une variable, trois roles (limite explicite)** : `inflation` sert a la fois de deflateur du PIB (denominateur de la dette), d'IPC (pouvoir d'achat) et d'indice d'indexation des prestations. Elle est calee sur le **deflateur**, parce que c'est lui qui commande le ratio de dette (INSEE tranche explicitement). Biais residuel declare de **-0,15 pt/an** sur les deux autres roles. **Ce biais FLATTE les chiffres publies, il n'est pas prudent** (correction du 26/08/2026) : minorer la depense indexee AMELIORE le deficit et la dette, et minorer la perte de pouvoir d'achat embellit cet indicateur — les deux effets jouent dans le sens favorable. Mesure par contre-epreuve, en indexant la depense sur l'IPC (l'indice que suit l'indexation legale des pensions) : **la dette 2035 passerait de 158,85 a environ 164,4 % du PIB, soit ~5,5 points de plus** (4,6 points à la re-mesure de la vague du moteur de novembre 2026, pente du taux du 24/11/2026 comprise ; 4,9 avant elle), et le deficit 2035 de -10,68 a environ -11,9 % (contre-epreuve mesuree le 26/08/2026 sur l'etat v0.6.1 — l'ordre de grandeur, seul message de ce paragraphe, est inchange par la passe v0.6.3).

**Point de convergence :**
```
Inflation long terme ~ 1,6% (point fixe Phillips)
Inflation statu quo effective ~ 1,5-1,6% (output gap legerement positif depuis la vague de novembre 2026 ; ~1,2-1,5 % avant, output gap negatif)
```

**Influences SUR l'inflation :**
- Output gap en hausse -> Inflation en hausse
- Chomage en baisse -> Inflation en hausse
- TVA en hausse -> Inflation en hausse : une seule règle, celle du pouvoir d'achat (1,0 d'une hausse, 0,5 d'une baisse, sans plafond), et la TVA n'est comptée qu'une fois : un saut du niveau des prix, l'année qui SUIT l'entrée en vigueur (la macro de l'année est calculée avant les mesures de l'année), sans prolongement les années suivantes ; dans les prix à la consommation, par le coin fiscal, l'année même (vague du moteur de novembre 2026 ; METHODOLOGIE, « TVA dans les prix »)
- Effort budgetaire : aucun effet direct (terme retiré au lot 1, ci-dessus)

**Influences DE l'inflation :**
- Inflation -> Pouvoir d'achat en baisse
- Inflation -> PIB nominal en hausse
- Inflation -> Taux d'interet en hausse (implicitement)

---

### 3. Chomage

**Loi d'Okun :**
```
dChomage = -0,35 x (Croissance - Croissance potentielle)
```

**Interpretation :**
- Si croissance > potentiel -> Chomage baisse
- Coefficient -0,35 : 1% de croissance supplementaire = -0,35 pt de chomage
- NAIRU : 7,5% (taux de chomage structurel)

**Influences SUR le chomage :**
- Croissance en hausse -> Chomage en baisse
- SMIC en hausse -> Chomage en hausse (elasticite -0,1 par 10% de hausse)
- Cotisations patronales en baisse -> Chomage en baisse (elasticite +0,08 par point)

**Influences DU chomage :**
- Chomage -> Inflation (via output gap)
- Chomage -> Depenses sociales en hausse (allocations)
- Chomage -> Recettes fiscales en baisse (assiette reduite)

**Correction v3.0** : Le parametre `chomage_gap_weight` a ete mis a 0,0 (etait +0,40). L'ancien coefficient positif signifiait "chomage eleve = plus de croissance", ce qui est economiquement faux. Le canal chomage->croissance est deja capture par l'output_gap via Okun.

---

## Finances Publiques

### 1. Recettes Fiscales

**Formule generale (v4.0) :**
```
n(t) = (1 + Croissance) x (1 + Inflation) - 1        [croissance nominale CONTEMPORAINE, composee]
Recettes (t) = Recettes (t-1) x (1 + n(t) x 1,0) + dMesures
```

**Elasticite des recettes au PIB** : exactement 1,0 (`ELASTICITE_PO_PIB`)
- PIB nominal +1% -> Recettes +1%
- Source : HCFP note 2023-01 (series 2002-2022) — elasticite observee 1,01-1,07, non significativement differente de 1 ; convention CBO/OBR/DG Tresor a politique inchangee
- Consequence : en statu quo, le ratio recettes/PIB est STABLE par construction (~52,2%) — c'est la definition d'un scenario a politique inchangee

**Supprimes par la v4.0** : elasticite differenciee par regime de croissance (1,00/1,06/1,08/1,12), erosion fiscale forfaitaire (0,2%/an, qui rendait l'elasticite de facto ~0,93), rustines de transition 2026 (plancher 1,06, erosion nulle). Une erosion reelle se modelise PAR TAXE, en mesure explicite.

**Composantes principales (2025) :**
- TVA : ~140 Md EUR (20% de 700 Md EUR consommation)
- IR : ~85 Md EUR
- IS : ~60 Md EUR
- CSG : ~150 Md EUR
- Cotisations sociales : ~400 Md EUR
- Total : ~1 562 Md EUR (recettes APU realisees 2025, INSEE)

**Influences :**
- PIB nominal en hausse -> Recettes en hausse
- Taux fiscaux en hausse -> Recettes en hausse
- Chomage en hausse -> Recettes en baisse (assiette reduite)

**Recettes écrites en montant (v0.8.0).** Quatre curseurs permettent d'écrire une recette en milliards
d'euros quand un programme la donne ainsi : droits de succession, TVA sur les produits à taux réduit,
taxes sur les carburants et l'énergie, mesure ciblée d'impôt sur le revenu, et une recette d'une seule
année. Le simulateur prend le montant tel quel, le même chaque année, et calcule ses effets sur la
croissance comme pour tout impôt. Une hausse de TVA sur les produits à taux réduit se répercute aussi
dans les prix l'année suivante, comme une hausse du taux normal du même montant ; une hausse progressive se
répercute marche par marche, et une hausse retirée fait redescendre les prix d'autant. Le curseur des cotisations salariales va jusqu'à leur suppression
totale (138 milliards d'euros en 2025), hors CSG et CRDS, qui ont leur propre curseur ; un point y vaut 1 % de la
masse salariale brute (11,6 milliards d'euros en 2025, Insee, puis davantage chaque année, comme les salaires), si
bien que la suppression totale vaut 11,9 points, le taux moyen réel de ces cotisations. Un programme qui annonce sa
baisse en milliards d'euros est compté en milliards, le même montant chaque année.

**Impôts écrits en taux (v0.8.0).** Quand un programme écrit un taux d'impôt, le simulateur ne recopie
pas le montant annoncé : il calcule la recette à partir d'une assiette sourcée, puis retire la part que
les contribuables visés feraient disparaître en réagissant (départ, optimisation, baisse des dividendes
versés, des volumes échangés ou de la facturation en France). Cette réaction est un réglage visible, avec
sa source, que chacun peut modifier ; pour l'impôt plancher sur les très grands patrimoines, 35 % par
défaut, milieu de la fourchette publiée (15 % à 55 % environ). Elle ne contient que la réaction des
contribuables : l'effet de l'impôt sur l'activité et l'emploi est calculé par ailleurs, une seule fois,
par le moteur. Quand une source ne donne qu'un montant, sans taux, ce montant est utilisé tel quel.
Un point du taux normal de TVA (20 %) rapporte 7,5 milliards d'euros en 2025 : c'est le chiffre de la
direction générale du Trésor, une fois retirée la TVA que les administrations paient sur leurs propres achats.
Jusqu'à cette correction, le simulateur comptait près du double, comme si le taux normal s'appliquait aussi aux
produits à taux réduit (alimentation, transports, travaux).
La recette d'un impôt écrit en taux grandit avec l'économie : son assiette suit la richesse produite
(le PIB en euros courants). Cela vaut aussi pour le curseur des impôts sur le patrimoine (IFI, droits de
succession et de donation, taxe foncière) : une hausse de 10 % de ces impôts rapporte 10 % d'une recette
qui augmente chaque année, et non une somme figée. L'IFI que remplacerait un ISF suit la même règle.

---

### 2. Depenses Publiques

**Formule generale (v4.0 — recurrence unique chainee) :**
```
Depenses(t) = Depenses(t-1) x (1 + g_vol) x (1 + pi_idx)
```

- `g_vol` : croissance en VOLUME — moyenne des taux reels par categorie (tableau ci-dessous), ponderee par les parts courantes. Les facteurs par categorie servent de CLE DE REPARTITION ; ils ne portent plus le niveau (porte par le chainage)
- `pi_idx` : indexation mixte des prix — 54% de la depense suit l'inflation PASSEE (pensions et prestations revalorisees sur l'inflation N-1 ; constante `INDEXATION_DEPENSES_INFLATION_PASSEE`), 46% le deflateur contemporain, salaires publics compris (le moteur suppose que l'Etat maintient le pouvoir d'achat de ses agents en un an environ, ce qu'aucun texte n'impose : limite declaree). Le partage 54 / 46 est une calibration, pas un chiffre d'une source

La recurrence s'applique des l'annee 1 : plus de regime special 2026 (« bridging year ») ni de taux d'amorcage exogene (pratique CBO/OBR/DG Tresor : l'annee 1 se distingue par ses donnees, jamais par sa mecanique).

**Ce que la base contient (version 0.10.0).** Une depense votee est gardee pour sa duree votee ; un programme s'applique en difference avec le vote ; apres la duree votee, ce qui suit est une hypothese du simulateur. Pour prolonger ce qui n'est pas vote, trois familles : les droits ouverts (retraites, soins, allocations) suivent une prevision officielle a droit constant ; les enveloppes (investissements, credits, dotations) suivent les prix seuls ; les salaires suivent l'anciennete, les embauches et les hausses decidees. Dans le moteur : treize lignes, sommes de cases des comptes nationaux (montants de 2025 deduits des comptes de 2024 : limite), dont une ligne nouvelle « handicap, invalidite, arrets maladie » ; la ligne « collectivites » supprimee (les dotations passent d'une administration a une autre) ; les salaires des hopitaux comptes dans la sante, ceux des militaires dans la defense, les autres dans les salaires publics (0,3 % hors prix, COR) ; retraites 1,6 % hors prix jusqu'en 2030 puis 0,9 %, sante et handicap 1,9 %, personnes agees 2,1 %, aides sociales 0,7 %, enveloppes (investissements, education hors salaires, environnement, aides aux entreprises, autres) 0 % ; la loi de programmation militaire n° 2026-791 jusqu'en 2030 (2026 à l'exécuté, 57,8 Md€ ; volume stable ensuite, hypothese), la contribution europeenne (28,44 Md€ votes en 2026, 30,9 prevus en 2027, puis les prix) et la loi de programmation de la recherche n° 2020-1674 jusqu'en 2030 (lue comme le texte, 2026 au budget voté, en dépense seulement ; volume stable ensuite) dans la base ; curseurs defense et recherche publique lus en ecart au vote (58 Md€ = suivre la loi militaire ; 10 = suivre la loi de la recherche) ; supplements dates, facteur de conjoncture et regle de la transition retires ; effort de sante vote fige ; gel des pensions sur les pensions fixees par la loi (301,8 Md€). En attente d'une decision : assiettes du rabot uniforme et de la desindexation des aides sociales. Limite generale : apres 2030, la base ne prolonge que le vote, plus bas que les previsions officielles qui anticipent des besoins non votes. Tableau complet et sources : METHODOLOGIE, § « Ce que la base contient ».

**Âge de la retraite : le point zéro est l'âge d'aujourd'hui** (vague du moteur de novembre 2026, décisions du
mainteneur du 23/11/2026). Sans âge choisi, le simulateur demande chaque année l'âge légal d'aujourd'hui, 62 ans et
9 mois ; l'âge effectivement compté n'y arrive qu'en 2032 (il monte d'abord à 63 ans et des poussières en 2029 et
2030, par la montée en charge décrite plus bas). La loi actuelle le porte à 64 ans pour les personnes nées à partir de 1969, qui atteignent cet âge
en 2033 : un programme qui applique la loi le dit, et son âge suit alors ce calendrier (63 ans en 2028, 63 ans et
3 mois en 2029, 63 ans et 6 mois en 2030, 63 ans et 9 mois en 2031 et 2032, 64 ans dès 2033 ; la loi fixe l'âge par
année de naissance, le simulateur retient l'âge de la dernière génération qui atteint son âge légal dans l'année).
Un autre âge (60, 62, 65 ans…) ouvre son écart à la loi la première année du programme, et le simulateur n'en compte
que 20 % en 2028, puis 40 %, 60 %, 80 %, et 100 % en 2032 : sans rythme écrit par le programme, rien ne s'applique en
entier la première année. Cette montée sur cinq ans est une hypothèse commune à tous les programmes qui n'écrivent
aucun rythme ; pour un âge changé d'un coup, les sources ne
disent pas toutes la même chose : un effet presque complet en un à deux ans pour la Cour des comptes (un trimestre)
et la DG Trésor, une montée plus lente vers le long terme pour l'I-MIP et l'OFCE (COR, séance du 26/03/2026 ;
chiffres des trois équipes : METHODOLOGIE, limite 36 b). Un programme qui écrit un autre rythme le garde (décision du
mainteneur du 26/11/2026), pour un début jusqu'en 2028 : un retour « immédiat » à un âge plus bas compte en entier dès
la première année (source : la Cour des comptes, février 2025, annexe n° 3, chiffre un trimestre retiré d'un coup à
plus d'un milliard d'euros dès la première année ; et, quand l'âge baisse d'un coup, tous ceux qui sont entre les deux
âges peuvent partir aussitôt) ; une montée écrite sur un autre nombre d'années (quatre, dix…) atteint son plein effet
en ce nombre d'années. Une hausse
« d'un coup » n'a pas de règle (les sources ne disent pas la même chose, aucun programme ne l'écrit). Le curseur du
simulateur garde la montée de cinq ans, sans bouton en plus. La dépense « si rien ne change » porte la loi : rester à
62 ans et 9 mois est donc compté comme un coût, appliquer la loi comme un gain par rapport au point zéro. Exception
assumée : 64 ans « selon la loi » monte d'un trimestre par génération, sans écart à la loi, alors que 64 ans et
3 mois ouvre dès la première année un écart à la loi de l'année (compté à 20 % la première année) ; le passage de
l'un à l'autre n'est pas régulier. Limites (un seul âge et une seule durée par
programme, hausse « d'un coup » non modélisée, durée de référence de 42,5 ans, loi de financement de la sécurité
sociale pour 2027 en discussion) : METHODOLOGIE, § Retraites et limite 36.

**Taux de croissance reels par categorie (historique, v3.0 ; remplace par le tableau de METHODOLOGIE) :**

| Categorie | Croissance reelle | Source |
|-----------|-------------------|--------|
| Retraites | +1,2%/an | COR 2025 (vieillissement + indexation) |
| Sante | +1,8%/an | ONDAM tendanciel |
| Dependance | +2,5%/an | Baby-boomers 85+ |
| Defense equipement | +3,0%/an | LPM 2024-2030 (lissee) |
| Transition eco | +2,5%/an | MaPrimeRenov post-montee en charge |
| Investissements | +1,0%/an | France 2030, rythme stabilise |
| Chomage | -0,3%/an | Reforme assurance chomage |
| Autres | +0,2 a +0,5%/an | Categories residuelles |

**Correction v3.0** : Defense corrigee de 5,5% a 3,0%/an, transition_eco de 4,0% a 2,5%/an.

**Total depenses base 2025** : ~1 714 Md EUR (dont 64,7 Md EUR charges d'interet) — realise INSEE 2025

---

### 3. Deficit Budgetaire

**Formule simple :**
```
Deficit = Depenses - Recettes
```

**Calibration baseline — statu quo NU, mesure sur l'etat livre, mode sans annee de debut (re-mesure de la vague du moteur de novembre 2026, pente du taux du 24/11/2026 et croissance potentielle de 2025-2026 a 1,2 % du 26/11/2026 comprises ; avant cette derniere : -5,65 / 131,58 / -8,05 / 151,86 ; avant la vague : -5,30 / 129,23 / -9,06 / 151,32) :**
- Deficit 2026 : -5,59% du PIB
- Dette 2030 : 131,18% du PIB (HCFP : >125% sans ajustement ; mission de juillet 2026 : 130,5, que le moteur depasse desormais)
- Deficit 2035 : -7,95% du PIB
- Dette 2035 : 151,11% du PIB

> **Deux objets a ne pas confondre.** Ci-dessus, le **statu quo NU** : le moteur
> sans aucune mesure. Ce n'est PAS ce que le site sert : le point de depart du
> simulateur est le scenario **« Budget 2026 vote, reajuste sur l'execution 2026 »**, qui encode la loi de
> finances reajustee sur l'execution 2026, avec la loi des retraites, et rend -5,52 % de deficit 2026, 131,18 % de
> dette 2030 et 150,37 % en 2035, en mode historique (depuis la v0.8.1, la surtaxe d'IS votee pour 2026 seulement
> n'y est plus comptee, et ce mode l'applique des 2026 ; le site part de l'atterrissage 2026, -5,5 %). Jusqu'au 26/08/2026 cette page publiait -5,05 / ~129,5 / ~150 % —
> des valeurs d'avant les lots 8 et 9, perimees de 10 a 12 points. Une garde de
> la suite moteur (`tests/test_chiffres_publies_v061.py`) recalcule desormais
> ces chiffres a chaque execution.

---

## Dynamique de la Dette

### 1. Dette Nominale

**Accumulation simple :**
```
Dette (t) = Dette (t-1) + Deficit (t)
```

**Exemple :**
- Dette 2025 : ~3 460 Md EUR (115,7% du PIB de 2 991 Md EUR)
- Deficit 2026 : ~-150 Md EUR
- **Dette 2026 : ~3 610 Md EUR**

---

### 2. Ratio Dette/PIB

**Formule cruciale :**
```
d(Dette/PIB) = Deficit/PIB - (Croissance + Inflation) x Dette/PIB
```

**Decomposition :**
- **Numerateur** : Deficit augmente la dette
- **Denominateur** : Croissance + Inflation erodent le ratio

**Exemple chiffre (regime statu quo du moteur) :**
- Deficit/PIB : 5%
- Croissance + Inflation : 2,1% (~1% reel + ~1,1% inflation effective)
- Dette/PIB initial : 115%
- **d(Dette/PIB) = 5% - 2,1% x 1,15 = 5% - 2,42% = +2,6%**
- Ratio monte a **117,6%**

---

### 3. Condition de Stabilisation

**Pour stabiliser la dette/PIB :**
```
Deficit/PIB < (Croissance + Inflation) x Dette/PIB
```

**Application numerique :**
Avec dette 115%, croissance 1%, inflation 1,6% (tendancielle du moteur) :
```
Deficit max = 2,5% x 115% = 2,9% du PIB
```

**Conclusion** : A 115% de dette, il faut un deficit inferieur a ~3% du PIB pour stabiliser le ratio (et moins encore avec l'inflation statu quo effective ~1,2-1,5%).

---

## Pouvoir d'Achat

**Définition (v0.6.8, celle de l'INSEE)** : revenu disponible brut (RDB) des ménages, déflaté
par le prix de leur consommation, par unité de consommation, base 100 en 2025
(`engine/rdb.py`). Formule exacte, sources et tableau avant/après : METHODOLOGIE,
§ Indice de pouvoir d'achat.

```
RDB(t)  = part privée × PIB nominal(t)          (salaires privés, indépendants, patrimoine)
        + part publique × volume tendanciel(t) × déflateur(t)   (rémunérations publiques nettes)
        + euros des mesures de l'année           (prestations − impôts directs + ...)
Prix(t) = [déflateur(t) / F(t)] × (1 + TVA/accises répercutées / consommation)
          F(t) = part de la TVA dans le prix du PIB (colonne Part_TVA_Prix_PIB, 1 sans changement de TVA)
PA(t)   = 100 × RDB réel(t) / RDB(2025) / UC(t)
```

**Mécanisme :**
- La croissance agit sur la part privée du revenu (salaires, revenus d'activité et du
  patrimoine) : c'est par elle que passent les impôts sur les entreprises, l'investissement
  public et la plus grande part des embauches publiques ; les postes rendus dans un service
  individuel (éducation, santé : 38,2 % des postes) entrent, eux, comme une hausse de salaire
  (règle unique de la paie publique, METHODOLOGIE § Fonction Publique).
- Les mesures qui touchent DIRECTEMENT les ménages entrent en euros : prestations en espèces
  (pensions, allocations, minima, AAH ; la santé et l'APA sont des transferts en nature, hors
  revenu disponible), impôts directs (IR, CSG, cotisations salariales, part ménages de la taxe
  foncière), rémunérations des agents en place (point d'indice, à 0,535 € net par € de coût),
  salaires d'une hausse du SMIC (revenu disponible publié par le Trésor). La TVA et les accises passent par les prix, pour leur part payée par les
  ménages (hausse répercutée en entier, baisse à moitié).
- Indice de NIVEAU : chaque année ne lit que les montants de l'année ; une mesure permanente
  pèse son niveau, chaque année, sans se composer.

**Exemple (statu quo)** : +0,64 %/an par UC en moyenne 2026-2035 (INSEE : +0,4 à +0,5 %/an
sur longue période) → indice 106,6 en 2035.

**Jusqu'en v0.6.7** : indice SYNTHÉTIQUE, `PA × (1 + croissance réelle + Σ coefficients
forfaitaires)`, coefficients atténués de moitié après l'an 1 — vingt coefficients non sourcés,
ajoutés à la croissance que les mêmes dépenses produisaient déjà.

---

## Inégalités (indice de Gini)

**Ce que mesure l'indice.** L'indice de Gini du niveau de vie, celui que publie l'INSEE : 0 si
tout le monde avait le même niveau de vie, 1 si une seule personne avait tout. Il valait 0,302 en
2024 (INSEE, série publiée le 09/07/2026) ; c'est le point de départ du simulateur. Le niveau de
vie est le revenu disponible du ménage (salaires, pensions, allocations, revenus du patrimoine,
moins l'impôt sur le revenu, la CSG et les autres impôts directs) divisé par le nombre d'unités
de consommation.

**Une seule règle pour toutes les mesures.** Un euro donné ou retiré change l'indice
selon la place, dans l'échelle des niveaux de vie, de ceux qui le reçoivent ou le paient : plus
ils sont loin du milieu, plus l'effet est fort. L'INSEE publie, pour chaque dixième de la
population rangée par niveau de vie, la part de chaque revenu, prestation ou impôt (*Revenus et
patrimoine des ménages*) : le simulateur en tire un effet par milliard d'euros, le même pour tous
les programmes.

```
Effet sur l'indice = coefficient de l'instrument × milliards d'euros de la mesure
```

Exemples d'ordres de grandeur, avant la lente diffusion décrite plus bas : 10 Md€ de prestations
ciblées (allocations familiales, aides au logement, minima sociaux, prime d'activité) en plus
baissent l'indice d'environ 0,005 ; 10 Md€ d'IFI en plus, d'environ 0,004 ; 10 Md€ de CSG en
plus, d'environ 0,001.

**Une limite qu'aucune mesure ne peut dépasser.** Même un impôt payé uniquement par la personne la
plus aisée ne baisserait pas l'indice de plus d'environ 0,0005 par milliard ; même une allocation
versée uniquement à la plus modeste, pas de plus d'environ 0,0009. Le simulateur vérifie
automatiquement que chaque mesure, sur toute sa plage de réglage, reste sous cette limite.

**Ce qui ne compte pas, et pourquoi.** Ce qui n'entre pas dans le revenu disponible ne change pas
l'indice de l'INSEE, donc pas celui du simulateur : les droits de succession, la taxe foncière, la
TVA et les autres taxes sur la consommation (elles jouent sur les prix, pas sur le revenu), les
remboursements de soins, les aides aux travaux de rénovation, les impôts des entreprises. Ce n'est
pas un oubli : c'est la définition de l'indicateur.

**Quand les sources donnent une fourchette.** Pour les pensions de retraite, les revenus du capital,
l'abattement des retraités et le SMIC, plusieurs études publiées (INSEE, Institut des politiques
publiques, groupe d'experts sur le SMIC) donnent chacune une estimation. Le simulateur retient le
milieu de la fourchette (pour les revenus du capital, le bas, seul chiffre publié), et la
méthodologie publie la fourchette entière.

**Sans source, zéro, et on le dit.** Pour quelques mesures, aucune source consultée ne chiffre
l'effet sur l'indice : l'âge de départ à la retraite, la CSG progressive, une baisse d'impôt sur le
revenu dont la mesure ne dit pas comment elle s'applique, les rémunérations des agents publics. Le
simulateur ne leur donne aucun effet, plutôt qu'un chiffre inventé, et la méthodologie dit dans quel
sens cela joue (par exemple : reculer l'âge de départ accroît probablement les inégalités ; cet
effet n'est pas compté).

**Le temps.** Une mesure déplace le niveau des inégalités une fois, l'année où elle s'applique,
et l'indice affiché suit le calendrier de chaque programme. Aucune source ne décrit un délai de
diffusion : le simulateur n'en invente pas. Conséquence à connaître : un programme qui concentre de
fortes mesures sur sa première année fait bouger l'indice plus vite que ce que l'INSEE a observé
d'une année sur l'autre (rarement plus de 0,01, au plus 0,014 entre 2012 et 2013) ; le niveau
atteint, lui, n'en dépend pas.

---

## Boucles de Retroaction

### Boucle 1 : Spirale Dette-Taux (NÉGATIVE)

```
Dette/PIB en hausse
  -> Prime de taux en hausse (taux des emprunts nouveaux)
  -> Charge d'intérêts en hausse
  -> Déficit en hausse
  -> Dette en hausse
  -> Répétition...
```

**Effet** : la dette élevée s'auto-entretient par les intérêts (effet « boule de neige »)
**Calibration** : écart de taux selon la dette (2 points de base, ou pb, c'est-à-dire 2 centièmes de point de pourcentage,
par point de dette sous 90 %, 3 pb au-delà, à tout niveau) et prime d'effort de
20 pb par point de PIB, remise plafonnée à 40 pb (mission IGF, encadré 4) ; détail : METHODOLOGIE, § Taux d'Intérêt
**Ce qui n'y est plus** : la dette ne freine plus directement la croissance (traînée de dette retirée le
23/11/2026, faute de coefficient établi dans les études)

---

### Boucle 2 : Stabilisateur Inflation-PA

```
Inflation en hausse
  -> Pouvoir d'achat en baisse
  -> Consommation en baisse
  -> Output gap en baisse
  -> Inflation en baisse
```

**Effet** : Auto-regulation partielle de l'inflation

---

### Boucle 3 : Courbe de Phillips (via Output Gap)

```
Chomage en baisse
  -> Output gap en hausse
  -> Inflation en hausse
  -> Pouvoir d'achat en baisse
  -> Demande en baisse
  -> Production en baisse
  -> Chomage en hausse
```

**Effet** : Arbitrage fondamental chomage/inflation
**Calibration** : 0,35 x output_gap (Phillips augmentee, coefficient unique)

---

## Multiplicateurs Keynesiens

### Definition

Le multiplicateur mesure l'impact sur le PIB d'une variation des depenses ou recettes publiques.

### Architecture : Weighted Blend par Mesure (v3.0)

**ANCIEN modele (v2.0)** : Un multiplicateur global calcule a partir de la composition agregee.

**Modele v3.0 a v0.6.6** : Moyenne ponderee des multiplicateurs per-measure. Chaque mesure appelle `get_multiplier` avec son propre `measure_id` et sa propre composition, puis les multiplicateurs sont ponderes par le poids budgetaire de chaque mesure.

**Modèle v0.6.7 (audit externe Codex 10/2026)** : la moyenne ci-dessus mêlait des multiplicateurs de signes opposés, pondérés par l'effort BRUT et appliqués à l'effort NET — un programme équilibré n'avait aucun effet keynésien et une consolidation nette pouvait compter comme une relance ; et une seule impulsion était stockée par scénario (son niveau de première année). Désormais chaque flux de chaque levier (recettes, dépenses) est multiplié séparément, sur la VARIATION annuelle de son effort en % du PIB, avec le profil de son levier : `effet(t) = Σ −k × Δe(t − âge) × profil(âge)`. Le sens (consolidation/expansion) suit le niveau du flux par rapport au statu quo. Détail et tests : METHODOLOGIE § Multiplicateurs.

### Valeurs du Modele

Coefficients d'impact `k` v0.6.7, calés pour que l'effet de NIVEAU sur le PIB réel 4 ans après une impulsion permanente de 1 % du PIB, mesuré dans le moteur complet, tombe sur la valeur centrale de la littérature (entre parenthèses ; détail et sources : METHODOLOGIE § Table des Multiplicateurs de Base). Recalés au lot 6 (v0.9.0) : le budget agissant désormais des son annee, les coefficients sont releves pour retrouver le meme effet a 4 ans (valeurs d'avant entre crochets).

| Type de mesure | Multiplicateur | Source |
|----------------|----------------|--------|
| **Consolidation** | | |
| Hausse impots | **-0,674** (effet 0,65) [-0,615] | Gechert 2015 (méta-analyse, 104 études) |
| Coupes depenses generiques | **-0,811** (effet 0,8) [-0,74] | Ramey 2019 (« 0.6 to 1 ») |
| Coupe d'investissement public | **-1,31** [-1,20] | symetrique de la hausse |
| **Expansion** | | |
| Investissement public | **1,31** (demande seule 1,28 ; avec l'effet de capacite d'un equipement public, 1,54 : le tableau du FMI) [1,20] | FMI WEO oct. 2014 (chemin de 0,46 a 1,54 en quatre ans) |
| Depense courante (defense, la moitie des dotations des collectivites, postes, credits, sante) | **0,811** (effet 0,8), meme coefficient que la coupe (lot 5) [0,74] | convention : pas d'asymetrie de signe retenue (meme instrument, meme coefficient) |
| Coupes de prestations en especes du rabot uniforme (pensions, chomage, minima) | **0,785** (effet 0,65), comme un transfert (lot 5e) [0,688] | SEC 2010 (D.62) |
| Dotation des collectivites, la moitie d'une variation (coupe du rabot comprise) | **1,31** (effet 1,54 avec l'effet de capacite), comme l'investissement public, dans les deux sens (lot 5c) [1,20] | Caisse des Depots 2015, Cour des comptes 2018 |
| Transferts sociaux | **0,785** (effet 0,65), meme coefficient pour une coupe [0,688] | Gechert 2015 |
| Remuneration des agents publics a effectifs constants (point d'indice, revalorisation des enseignants) | **0,785** (effet 0,65), comme un transfert, dans les deux sens (lot 5b) [0,688] | comptabilite nationale (effet prix) et Mesange 2017 ; niveau encadre par e-mod.fr (OFCE 2017) et QUEST (2010) |
| Baisses impots | **0,674** (effet 0,65, comme la hausse) [0,615] | aucune asymetrie de signe etablie (v0.6.7) |
| SMIC : paie publique et baisse des prestations | **0,785**, comme un transfert ; cotisations, impot sur le revenu et allegements au coefficient des impots, **0,674** (lot SMIC) [0,15 sur le solde, sans source] | DG Tresor, groupe d'experts 2017, tableau 9 |
| **Cas special** | | |
| Fraude fiscale | **-0,40** | Enforcement, pas nouvelle taxe |

**Flux hors de la demande intérieure (v0.8.0).** Les multiplicateurs mesurent l'effet d'un euro dépensé,
ou prélevé, sur la demande des agents résidents. Un versement dont la contrepartie directe est non
résidente (contribution au budget de l'Union, aide extérieure) ne passe pas par cette demande : son
multiplicateur intérieur est nul. Le moteur n'enregistre donc aucune impulsion pour le curseur
`transferts_etranger` (`MESURES_HORS_DEMANDE_INTERIEURE`). Les deux autres effets de demande qui
lisaient l'effort budgétaire (terme d'inflation, cicatrice d'austérité) sont retirés au lot 1, et l'effort
intérieur, net de ce flux, avec eux. Le flux garde ses effets de financement : solde, dette, prime de taux
(l'éviction d'une hausse est retirée au lot 1, la traînée de dette sur la croissance le 23/11/2026).

**Prestations en montant (v0.8.0).** Le curseur `prestations_menages` prend le multiplicateur des
transferts sociaux dans les deux sens, comme les règles d'indexation, l'assurance chômage et les
retraites.

**Hausse de salaire des agents publics : comme un transfert (lot 5b, 16/11/2026, v0.9.0).** Augmenter
le point d'indice ou revaloriser les enseignants déjà en poste ne fait pas travailler plus d'agents : c'est
un revenu en plus pour ceux qui sont là, comme une prestation. Le moteur le traite donc désormais comme un
transfert (0,65 point de PIB au bout de 4 ans pour un point de PIB), dans les deux sens ; jusqu'ici, le point
d'indice comptait comme une dépense courante (0,79) et la revalorisation des enseignants comme un
investissement (1,41). Les embauches, les suppressions de postes et le reste du budget de l'éducation ne
changeaient pas à ce lot ; depuis, la règle unique de la paie publique range chaque poste selon le service qu'il
rend (METHODOLOGIE § Fonction Publique, « Paie publique : la règle unique »). Deux modèles publiés encadrent ce choix : celui de l'OFCE met les salaires publics au niveau des
prestations sociales, celui de la Commission européenne un peu plus bas. Dans ces modèles, l'effet arrive plus
lentement que dans le moteur, qui le fait jouer surtout la première année : c'est une limite déclarée.
Les sept programmes publiés qui relèvent ces salaires voient leur dette 2032 monter de 0,16 à 0,59 point en mode
cadre (METHODOLOGIE, encadré du lot 5b). Depuis le lot SMIC, la part de la hausse du SMIC versée aux agents
publics suit la même règle.

**Hausse de salaire des agents publics : le PIB en valeur monte d'autant (lot 5d, 16/11/2026, v0.9.0).** En
comptabilité nationale, ce que produisent les administrations est compté à son coût, salaires compris : augmenter
le point d'indice relève donc le PIB en euros, et ses prix, sans rien changer aux quantités produites (l'Insee l'a
constaté en 2022). Le moteur l'ajoute désormais au PIB publié, qui sert à calculer la dette et le déficit en part
du PIB. La dette et le déficit en euros ne changent pas : c'est le PIB en valeur, au dénominateur, qui est relevé.
La dette rapportée au PIB de 2032 baisse donc d'environ 1,6 point pour les deux programmes qui relèvent
fortement le point d'indice, de 0,1 à 0,3 point pour trois des quatre qui revalorisent les enseignants ; elle monte de
0,3 point pour le dernier, dont les postes supprimés pèsent plus que la revalorisation ; la part de la hausse
du SMIC versée aux agents publics compte aussi (jusqu'à 0,1 point pour un programme). Les recettes et les dépenses
rapportées au PIB bougent de même, sans que les montants en euros bougent. Les prix à la consommation, la
croissance, le chômage et le pouvoir d'achat ne changent pas ; la colonne « déflateur du PIB » du simulateur, elle,
suit le PIB en valeur (METHODOLOGIE, encadré du lot 5d).

**Coupes de pensions et d'allocations du rabot : comme des transferts (lot 5e, 16/11/2026, v0.9.0).** Le rabot
uniforme baisse aussi des pensions, des allocations chômage et des minima sociaux, environ un tiers de ce qu'il
économise. Ce sont des prestations versées en argent, que le moteur traite déjà comme des transferts quand elles
passent par les curseurs des retraites ou du chômage. Elles le sont désormais aussi dans le rabot, au lieu d'être
comptées comme une dépense courante : la dette 2032 du programme qui l'utilise baisse de 0,65 point. Le reste du rabot
ne change pas ; on ne sait pas si sa coupe de masse salariale est un gel des salaires ou une baisse d'effectifs, et
le moteur la traite comme des effectifs (METHODOLOGIE, limite 10).

**Dotation des collectivités : pour moitié de l'investissement (lot 5c, 16/11/2026, v0.9.0).** Quand l'État
baisse ce qu'il verse aux communes, aux départements et aux régions, ceux-ci réduisent surtout leurs travaux et
leurs équipements : environ 0,2 € d'investissement en moins par euro la première année, 0,4 à 0,6 € quand la
baisse dure (Caisse des Dépôts 2015, Cour des comptes 2018). Le moteur compte donc la moitié d'une variation de
dotation comme de l'investissement public et l'autre moitié comme une dépense courante, dans les deux sens, y
compris quand la baisse vient du rabot uniforme : une
baisse durable de 10 Md€ alourdit la dette 2032 de 0,25 point de plus qu'avant. Le budget 2026 voté place déjà
la dotation 3,4 Md€ sous la valeur de base du moteur, si bien que toute simulation en mode cadre bouge un peu
(+0,15 point de dette 2032 pour la référence). Pour l'effet sur la capacité de production, le moteur part de la
dotation du budget voté, afin de ne pas prêter au statu quo un effet qu'il n'a pas ; le mode historique, qui
n'applique pas ce budget, ne compte donc pas cet effet (METHODOLOGIE, encadré du lot 5c).

**Indemnités journalières : limite déclarée (16/11/2026).** Les indemnités versées pendant un arrêt maladie ou
après un accident du travail, des prestations en argent qui font environ 7 % du curseur de l'assurance maladie,
restent comptées comme une dépense courante, car ce curseur ne les sépare pas des soins : l'écart serait d'au plus
0,003 point de dette 2032 (METHODOLOGIE, limite 11 de « Limites et Precautions »).

**Subventions et aides en capital : limite déclarée (16/11/2026).** Les subventions aux entreprises et les aides
en capital versées aux ménages gardent le traitement d'une dépense courante : aucune étude consultée ne chiffre
l'effet d'une subvention durable, et ce traitement est probablement trop fort. L'écart reste petit : un dixième
de point de dette 2032 au plus selon le programme (METHODOLOGIE, limite 9 de « Limites et Precautions »).

**Dépense courante, même effet dans les deux sens (lot 5, 15/11/2026, v0.9.0).** Jusqu'ici, une
dépense qui n'est ni de l'investissement ni une prestation (défense, dotations des collectivités,
postes, crédits des ministères, santé) n'avait pas le même effet selon qu'on l'augmentait ou qu'on la
réduisait : un point de PIB de moins coûtait 0,79 point de PIB au bout de 4 ans, un point de PIB de
plus n'en rapportait que 0,74, parce que la hausse prenait le coefficient des prestations. Le moteur
applique désormais à la hausse le coefficient de la baisse, comme il le fait déjà pour les impôts, les
prestations et l'investissement : 0,79 dans les deux sens. C'est une convention (même instrument, même
coefficient), pas un résultat établi : une étude américaine qui sépare les deux sens trouve qu'une baisse de
dépense publique pèse plus sur l'activité qu'une hausse ne la soutient, ce que le moteur ne représente pas ;
l'ancien écart ne le représentait pas non plus, il venait d'un oubli de classement. Tous les programmes publiés sont concernés,
parce que tous relèvent la défense ; en mode cadre, leur dette 2032 baisse de 0,09 à 0,61 point (METHODOLOGIE,
encadré « Dépense courante symétrique en signe »).

### Profil Temporel (DECAY_PROFILE Differencie v3.1)

Les effets des multiplicateurs se dissipent dans le temps selon **3 profils differencies** (v3.1) ; depuis la v0.6.7, chaque impulsion porte le profil de son levier (plus de mélange à l'échelle du programme) :

**Profil TAXES** (mesures fiscales : TVA, IS, IR, CSG, etc.) :
```
TAXES = (0.90, 0.50, 0.30, 0.15, 0.10, 0.05)  — somme = 2.00
```

| Annee | Coefficient | Interpretation |
|-------|-------------|----------------|
| 0 (impact) | 0,90 | Quasi-totalite de l'effet |
| 1 | 0,50 | Moitie de l'effet initial |
| 2 | 0,30 | Decroissance rapide |
| 3 | 0,15 | Effet residuel |
| 4 | 0,10 | Tres faible |
| 5 | 0,05 | Quasi-nul |

**Profil TRANSFERS** (transferts sociaux : retraites, allocations, dépense d'une hausse du SMIC ; ses recettes prennent le profil des impôts) :
```
TRANSFERS = (0.90, 0.50, 0.20, 0.10, 0.05, 0.02)  — somme = 1.77
```
Effet total plus faible (somme 1,77 vs 2,00) car les transferts sont partiellement epargnes par les menages.

**Profil INVEST** (investissements productifs : education, transition ecologique, recherche) :
```
INVEST = (0.3718, 0.3152, 0.3487, 0.3495, 0.2201, 0.06)  — somme = 1.6653
```
Depuis le lot 6 (decision du mainteneur), ce profil suit l'estimation publiee du FMI. Pour un point de PIB d'investissement public, le FMI mesure +0,46 % de PIB l'annee meme, puis +0,76, +1,04, +1,39 et +1,54 % quatre ans apres (Perspectives de l'economie mondiale, octobre 2014, chapitre 3, tableau 3.4, colonne 1, page 95 ; 17 pays avances, 1985-2013 ; ecart-type de 0,15 a 0,44 point selon l'annee, soit, a 90 % de confiance, environ plus ou moins 0,24 a 0,73 point). Ce chiffre compte tout l'effet : la demande (chantiers, emplois) et le gain de capacite de production des equipements. Le moteur le reproduit annee par annee pour un investissement en equipements publics (transition ecologique, investissement des collectivites), en additionnant sa demande et son effet sur la capacite de production : exactement dans le banc de calage (mode historique, investissement de 1 % du PIB), a 0,02 point pres dans le mode du site. C'est un calage, pas une verification : le profil a ete choisi pour retrouver ces cinq chiffres. Une depense rangee dans l'investissement mais sans effet de capacite dans les quatre ans (education, recherche) n'en garde que la demande : environ 1,3 % au lieu de 1,5 % quatre ans apres. L'estimation du FMI s'arrete quatre ans apres le choc (le chapitre presente aussi des simulations de modele a plus long terme, qui ne servent pas a ce calage) : au-dela, le moteur garde sa decroissance d'avant. Il ne dit pas non plus combien de temps l'investissement supplementaire dure, ni la part de la demande et celle de la capacite de production. Le modele francais Mesange donne un autre rythme (+1,31 % des la premiere annee, +0,93 % cinq ans apres, effet de demande seul, pour un investissement qui dure, quand le FMI mesure une surprise d'une annee) : le moteur suit l'estimation mesuree du FMI. Jusqu'au lot 6, le profil etait (0.45, 0.65, 0.45, 0.25, 0.12, 0.06), avec un pic la deuxieme annee choisi par convention. La sante et la reforme de l'Etat, qui sont des depenses courantes (soins, fonctionnement), ne suivent pas ce profil : elles ont le coefficient et le rythme de toute depense courante (option du lot 6 ; jusque-la, elles avaient le rythme de l'investissement, sans source).

**Melange pondere** : Le profil effectif est un blend des 3 profils, pondere par la composition budgetaire des mesures actives pour l'annee en cours.

**Sources** : profil INVEST, FMI 2014 (tableau 3.4, lot 6) ; profils TAXES et TRANSFERS, convention de la v3.1, citee jusque-la avec IMF 2014, Blanchard & Leigh 2013, Auerbach & Gorodnichenko 2012 et Ramey 2019 sans calage a une valeur de ces sources.

**Cap par mesure** : L'effort est plafonne a 2% du PIB par impulsion (contraintes d'offre, rendements decroissants).

**Pourquoi les dettes des programmes sont proches en 2032 (décision du mainteneur du 24/11/2026 : aucun
multiplicateur changé).** Une économie budgétaire freine l'activité et les prix : le PIB en euros, dénominateur du
ratio de dette, baisse alors presque autant que la dette en euros (avec une dette d'environ 140 % du PIB, chaque point
de PIB perdu ajoute 1,4 point au ratio). La première année, le ratio monte dès que la perte d'activité, par point de
PIB d'économie, dépasse 1 / (dette + recettes), la forme d'Eyraud et Weber (FMI, 2013). Dans le simulateur, cet effet
dure plusieurs années, entre ceux des deux modèles de référence pour la France (Mésange de l'Insee et de la direction
générale du Trésor, e-mod.fr de l'OFCE) ;
il s'estompe ensuite, et les trajectoires s'écartent. L'ordre de 2032 dépend du réglage des multiplicateurs ; celui
de 2035 en dépend peu, mais il dépend de la pente de la courbe des prix et de la vitesse du retour vers le potentiel :
au haut de l'étendue publiée de l'une, ou avec un retour deux fois plus lent, au moins 9 des dix rangs de 2035 changent. Chiffres, comparaison aux sources et sensibilité : METHODOLOGIE, § « Pourquoi les dettes des
programmes sont proches en 2032 » et limites 49 à 52.

### Ajustements Contextuels

| Contexte | Coefficient | Condition |
|----------|-------------|-----------|
| ~~Récession~~ | ~~x1,15~~ | Retiré le 23/11/2026 (arbitrage du mainteneur), avec l'expansion : voir ci-dessous |
| ~~Expansion~~ | ~~x0,85~~ | Retiré le 23/11/2026 |
| Dette elevee | x0,95 | Ratio > 110% — calibration prudente du moteur, pas une valeur citee (voir ci-dessous) |
| ~~Confiance~~ | ~~/1,10~~ | Retire en v0.6.7 : absorbe par la calibration sur l'effet a 4 ans et contredit par la table par famille (METHODOLOGIE § Multiplicateurs) |
| ZLB | x1,30 | Taux < 2% et output gap < -2% |

**Coefficient « dette elevee » (x0,95 au-dela de 110 %)** : le SENS est celui de la litterature
— des multiplicateurs plus faibles quand la position budgetaire est degradee (Huidrom, Kose, Lim &
Ohnsorge, « Why do fiscal multipliers depend on fiscal positions? », *Journal of Monetary Economics*
114, 2020, p. 109-125 : canaux ricardien et de taux ; Ilzetzki, Mendoza & Vegh, « How big (small?)
are fiscal multipliers? », *Journal of Monetary Economics* 60(2), 2013, p. 239-254 : multiplicateurs
negatifs dans les pays tres endettes). Le SEUIL (110 %) et l'AMPLITUDE (-5 %) sont des choix du
moteur, qu'aucune de ces deux sources ne fournit : elles decrivent un effet plus fort (multiplicateur
de long terme nul ou negatif en position faible), d'ou le qualificatif de calibration prudente. **Mesure
(lot 1, 15/11/2026)** : dans tout le domaine publie (dix scenarios, deux modes, banc de calibrage), la dette
lue depasse 110 % a chaque appel ; le facteur s'applique donc partout et il est absorbe par la calibration
des coefficients, calee a 4 ans facteur compris. Il ne differencie aucun scenario publie : aucune reduction
des multiplicateurs liee au niveau de dette n'est modelisee dans ce domaine, ou la dette agit par la prime de
taux et la charge d'intérêts (plus par la croissance depuis le retrait de la traînée de dette, le 23/11/2026). Il reste une marche a 110 %, inerte dans ce domaine (dette de
modele declaree, gardee par un test qui rougit le jour ou un scenario publie lit une dette sous le seuil).

**Multiplicateurs sans conjoncture (arbitrage du mainteneur du 23/11/2026).** Jusque-là, les multiplicateurs étaient
majorés de 15 % en récession et réduits de 15 % en expansion. Une même mesure a désormais le même effet sur l'activité
en haut et en bas du cycle. La littérature est partagée : Auerbach & Gorodnichenko (2012) trouvent de grands écarts
entre récession et expansion, Ramey & Zubairy (2018) n'en trouvent pas ; les deux portent sur la dépense publique
américaine, et aucune ne donne de facteur commun à tous les instruments. Limite déclarée, symétrique : si les
multiplicateurs sont plus forts en récession, le moteur sous-estime l'effet d'une consolidation comme celui d'une
relance faite en bas de cycle.

### Mecanismes Supprimes (v3.0)

Les mecanismes suivants ont ete retires car sans base empirique suffisante :

- ~~Bonus elasticite investissement (+10% sur toutes les recettes)~~ -- SUPPRIME
- ~~Bonus synergie (consolidation+investissement -> +0,4% croissance)~~ -- SUPPRIME
- ~~Bonus qualite (education+transition -> +0,2%/an)~~ -- SUPPRIME

---

## Mecanismes de Second Ordre

### 1. Cicatrice d'Austerite (Austerity Scarring) — RETIREE (lot 1, 15/11/2026)

**Ce qu'elle faisait jusqu'a v0.8.1** : au-dela d'un effort de consolidation de 3 % du PIB, la croissance perdait chaque annee 0,10 point par point de PIB d'effort supplementaire, plafonne a 0,3 point par an. Aucun pendant pour une relance.

**Pourquoi elle est retiree** : les deux sources citees (DeLong & Summers 2012, Fatas & Summers 2018) ne contiennent ni seuil, ni plafond, ni sens unique ; elles decrivent un effet de niveau sur le potentiel, proportionnel a l'impulsion budgetaire et propre aux economies deprimees a la borne zero des taux. Le seuil de 3 % avait ete choisi pour que l'utilisateur trouve toujours une solution viable. La cicatrice doublait en outre les multiplicateurs, deja cales sur l'effet mesure a 4 ans. Une hysterese symetrique fondee sur l'ecart de production serait un autre modele, a instruire a part (METHODOLOGIE, « Mecanismes de second ordre »).

---

### 2. Effet Confiance Alesina (caps reduits)

**Source** : Alesina & Ardagna 2010, conteste par IMF 2012, Guajardo et al. 2014

**Conditions** : Effort >1,5% PIB, part depenses >50%, dette >110%

| Periode | Multiplicateur confiance | Cap |
|---------|--------------------------|-----|
| Annees 1-2 | 0,10 | +0,20% max |
| Annees 3-4 | 0,08 | +0,15% max |
| Annees 5+ | 0,02 | +0,04% max |

**Note v3.0** : Caps divises par deux par rapport a la v2.0 pour refleter le scepticisme empirique.

---

### 3. Crowding-Out Differencie — RETIRE (lot 1, 15/11/2026)

**Ce qu'il faisait jusqu'a v0.8.1** : quand le budget de l'annee precedente etait une relance nette et que la dette depassait 100 % du PIB, la croissance perdait de 0,002 (relance 100 % investissement productif) a 0,008 (sans investissement productif) point par point de PIB de relance. Aucun effet pour une consolidation. Coefficients sans source publiee.

**Pourquoi il est retire** : arbitrage du mainteneur du 21/10/2026 (« option C »), applique au lot 1. Les etudes lues (Huidrom et al. 2020, Ilzetzki et al. 2013, Nickel & Tudyka 2014) trouvent un multiplicateur plus faible quand la dette est haute, avec des modeles lineaires dans le signe du choc ; aucune etude lue ne reserve l'effet aux relances. Le moteur garde la reduction symetrique de 5 % des multiplicateurs au-dela de 110 % de dette ; mais comme la dette depasse ce seuil dans tout le domaine publie, cette reduction est absorbee par la calibration et ne differencie aucun scenario : la dette agit par la prime de taux (la traînée sur le potentiel est retirée depuis le 23/11/2026). Couper ou augmenter les transferts d'un point de PIB a desormais le meme effet, a 0,1 % pres (4 % d'ecart avant). Detail : METHODOLOGIE, « Mecanismes de second ordre ».

---

### 4. Croissance Potentielle Supply-Side (v3.1, échelle en v0.8.0)

**Sources** : Bom & Ligthart 2014 (élasticité du PIB au capital public), INSEE comptes de patrimoine 2025
(stock), FMI 2015 (efficience), Fieldhouse & Mertens 2024 (R&D publique), DG Trésor ThreeME 2026
(rénovation), Insee, comptes de patrimoine 2025 (stock et usure de la recherche), Jones & Summers 2020 (délai de
la recherche), FMI 2015/2020 (délais et dépréciations des autres canaux).

**Mecanisme** : Les depenses d'investissement productif augmentent la croissance potentielle de maniere
dynamique, avec des parametres differencies par canal. **v0.8.0** : la pente est dérivée d'une élasticité
du PIB au STOCK de capital divisée par ce stock — un flux Δ soutenu accroît le stock de Δ par an, donc la
croissance potentielle de ε × Δ / K par an.

| Canal | Pente : bonus par Md€/an d'écart au défaut | Délai | Dépréciation/an | Source de la pente |
|---|---|---|---|---|
| **Recherche publique** | +0,045 pt par Md€ ajouté à la réserve de connaissances en 2025 pour les petits montants, un peu moins ensuite et à mesure que le PIB grandit ; hors du plafond | 6,5 ans entre la dépense et la productivité | 20 % par an de la réserve | Fieldhouse & Mertens 2024 (0,06) ; Insee : réserve de recherche des administrations de 133,81 Md€ fin 2025 ; Jones & Summers 2020 (délai) |
| **Transition écologique (investissement)** | +0,005 pt | 3 ans | 5 % | Bom & Ligthart 2014 (0,106) ; FMI 2015 (efficience 87 %) ; INSEE 2025 (1 855 Md€ hors terrains) |
| **Transition écologique (rénovation)** | **0** | 2 ans | 3 % | DG Trésor, Trésor-Éco n° 394 (2026), ThreeME : effet de demande seul |
| **Éducation** | +0,0025 pt | 15 ans (hors horizon) | 5 % | convention v3.1 (moitié du capital public) |
| **Investissement des collectivités** | +0,005 pt | 3 ans | 5 % | capital public, mêmes sources que l'investissement de l'État |

**Rendements decroissants** : pour la recherche, chaque milliard de plus rapporte un peu moins que le précédent
(lot 2, ci-dessous). Pour les autres canaux, la somme de leurs contributions est saturée en douceur vers le
plafond,
`bonus = 0,20 pt × tanh(Σ / 0,20 pt)` — proportionnelle aux petits montants (1 Md€ vaut un dixième de
10 Md€), mi-plafond vers 22 Md€/an de capital public, 90 % du plafond vers 60 Md€/an. Jusqu'à la v0.8.0,
la forme `coeff × log2(1 + x)` atteignait le plafond dès 1 Md€ : 1 Md€ et 50 Md€ recevaient la même
prime (corrigé, cf. METHODOLOGIE). (Cette page écrivait `ln(1 + x)` ; le code calculait `log2`.)

**Plafond** : ±0,20 pt (convention, sans source), approché sans jamais être atteint par la somme des canaux autres
que la recherche. Depuis le lot 2, la recherche en est sortie : plus la réserve de connaissances est grande, moins
un milliard de plus la fait progresser en proportion, si bien que chaque milliard rapporte un peu moins que le
précédent, sans plafond fixe ; c'est la règle que l'étude de la Réserve fédérale de Dallas propose pour un modèle.
Une baisse du budget pèse plus qu'une hausse du même montant : à long terme, rapporté à la réserve de 2025, 47 % de
plus pour la plus forte baisse possible (10 Md€ par an), 4 % de plus pour 1 Md€ ; l'écart se réduit à mesure que la
réserve grandit avec le PIB. Deux variantes (délai prudent de 10 ans ; 30 % d'une hausse absorbés par les salaires des
chercheurs) sont mesurées dans METHODOLOGIE, en sensibilité seulement.

**Recherche publique (lot 2, 15/11/2026 ; vague du moteur, 23/11/2026)** : le moteur compte les connaissances que
la recherche accumule, une réserve que l'Insee publie : 133,81 Md€ pour les administrations fin 2025. Chaque année,
20 % de ce qui a été accumulé s'use (chiffre de l'Insee), et l'argent dépensé en plus s'y ajoute. Sans programme,
la réserve suit le PIB en valeur du budget voté : sa part dans le PIB est stable depuis 2010. Le gain de croissance
dépend de ce qu'un programme ajoute à cette réserve : 0,045 point par milliard d'euros en 2025 pour les premiers
milliards, un peu moins ensuite. **L'argent dépensé améliore la productivité 6,5 ans plus tard** (arbitrage du
mainteneur du 23/11/2026) : c'est le délai « middle-of-the-road » de Jones & Summers (2020), qui est la moyenne de
toute la recherche américaine (développement de produits 3 ans, recherche appliquée 6 ans, recherche fondamentale
20 ans). La recherche des administrations françaises étant pour moitié de la recherche fondamentale (ministère de la
Recherche, 2022), un délai plus long serait défendable : c'est une limite déclarée. Une dépense faite une seule année
donne un gain 6 et 7 ans plus tard, qui s'estompe ensuite ; une baisse du budget retire, au même délai, ce qu'une
hausse du même montant ajoute. Détail : METHODOLOGIE, encadré « Recherche publique depuis la vague de novembre 2026 ».

**La loi de programmation de la recherche est dans la base** (arbitrage du mainteneur du 23/11/2026) : la loi de
2020 a voté des hausses de crédits jusqu'en 2030 ; le simulateur les compte dans la dépense « si rien ne change »,
lues comme le texte, 2026 au budget voté. Le curseur « recherche publique » se lit en écart à ce voté : à 10, un
programme suit la loi ; chaque milliard au-dessus s'y ajoute. Seul cet écart passe par le calcul du délai : l'effet
de la loi elle-même est déjà dans la réserve de référence. Détail : METHODOLOGIE, « Ce que la base contient ».

**Pendant le mandat, une hausse de recherche agit comme une dépense.** Pour un programme qui commence en 2028, le
premier gain de productivité arrive en 2034 : jusqu'en 2032, la hausse coûte et soutient l'activité comme une
dépense, sans encore relever la productivité. Jusqu'au 23/11/2026, le moteur faisait jouer l'effet dès l'année qui
suivait la dépense, si bien qu'une hausse « se remboursait » avant la fin du mandat ; ce n'est plus le cas. Mais
l'étude dont vient la force de l'effet est américaine, son calendrier est une hypothèse, et le plus gros programme
publié ajoute une part de la réserve bien au-delà des hausses que l'étude observe. Détail et chiffres : METHODOLOGIE.
Mesure du moteur actuel (budget voté, 5 Md€ de plus par an dès 2028) : la dette 2032 est plus haute de 14 Md€ en
euros et le solde 2032 dégradé, mais la dette en part du PIB est un peu plus basse (−0,07 point) par l'activité et
les prix que la dépense entraîne ; en 2035, une fois la productivité arrivée, −0,43 point.

**Investissement : une part de l'effet est comptée deux fois.** L'effet sur l'activité d'un euro investi est réglé
sur une mesure du FMI qui comprend déjà le surcroît de capacité de production ; le moteur y ajoute son propre effet
de long terme. Résultat : quatre ans après le début, un euro investi chaque année par l'État ou les collectivités
donne un peu plus d'activité que la mesure du FMI (environ 1,7 € au lieu de 1,5 €). C'est la raison pour laquelle
le plafond de ces canaux est conservé ; la correction demande un réglage d'ensemble, qui reste à faire.

**Depreciation progressive** (autres canaux) : Si les depenses sont reduites par rapport au niveau par defaut, le bonus acquis ne disparait pas instantanement. Il se deprecie graduellement au taux propre a chaque canal. La recherche publique (20 %/an, Insee) se deprecie plus vite que la renovation (3%/an), refletant la peremption plus rapide du capital connaissance vs le capital physique.

**Bugs corriges (v3.1)** :
- **Bug abs()** : Les coupes budgetaires (valeurs negatives) etaient prises en valeur absolue et traitees comme des investissements. Corrige : seules les depenses positives au-dessus du defaut generent un bonus.
- **Bug decay loop** : La boucle de decroissance des impulsions passees etait imbriquee dans le gate d'effort courant. Quand l'effort courant etait nul, les impulsions des annees precedentes disparaissaient au lieu de continuer leur decroissance naturelle. Corrige : les impulsions passees decroissent independamment.

---

### 5. Retour Fiscal de la Transition Ecologique — RETIRE (lot 2, 16/11/2026)

**Ce qu'il faisait** : le levier de transition ajoutait a ses recettes 0 %, puis 5 %, puis 8 % de sa depense
d'investissement et de renovation (impots et cotisations de l'activite induite).

**Pourquoi il est retire** (arbitrage du mainteneur du 15/11/2026) : les recettes du moteur suivent deja le PIB
(elasticite 1,0), qui porte justement les impots de l'activite induite : le meme euro etait compte deux fois, et
pour ce seul levier. Les deux references citees (OCDE « Getting Infrastructure Right », Cour des comptes 2023) ne
contiennent pas ce chiffre ou sont introuvables. Desormais, un euro investi par l'Etat ou par les collectivites a
le meme effet. Le levier n'est pas autofinance : tire seul, il alourdit la dette et le deficit en euros chaque
annee ; si le ratio de dette baisse un peu pour les petits montants, c'est parce que le PIB grossit, pas parce que
la depense se rembourse. Detail : METHODOLOGIE, « Investissements verts ».

---

## Contraintes Macro-economiques

### 1. Regles Europeennes (Pacte de Stabilite)

**Objectifs officiels :**
- Deficit public < 3% du PIB
- Dette publique < 60% du PIB (ou reduction significative)

**Situation France 2025 :**
- Deficit : ~5% PIB -> **NON CONFORME**
- Dette : 115,70% PIB -> **NON CONFORME**

**Sanctions possibles :**
- Procedure pour deficit excessif (PDE)
- Astreintes financieres (0,2% PIB = ~6 Md EUR)
- Surveillance renforcee Commission europeenne

---

### 2. Soutenabilite de la Dette

**Critere r-g (taux d'interet - croissance) :**
```
Si r > g : Dette insoutenable a long terme
Si r < g : Dette stabilisable meme avec deficit primaire
```

**Hypotheses modele (v4.0) :**
- Taux implicite dette : ~2,0 % a l'amorce 2026 (taux moyen pondere du stock, recale v0.6.0 sur le taux apparent 2,2 % toutes APU de la mission IGF 07/2026), remontant vers ~3,1 % en 2030 au fil du refinancement au taux marginal de marche (~3,47 %, AFT)
- Croissance nominale : ~2,0-2,1% (~1% reel + ~1,1% inflation statu quo effective)
- **r - g ~ -0,2%** en debut de periode -> marge tres faible ; devient POSITIF en fin d'horizon quand le taux apparent remonte et que la croissance potentielle passe de 1,2 % à 1,0 % (à partir de 2029) : dynamique boule de neige

---

### 3. Contrainte de Credibilite

**Prime de risque :**
- Dette > 100% PIB : +0,1 a +0,3 pt de taux
- Dette > 130% PIB : +0,5 a +1,0 pt de taux (seuil critique)

**Impact sur charge d'interet :**
- Dette 3 460 Md EUR x +0,1 pt = +3,5 Md EUR/an

---

### 4. Effet d'Eviction

**Mecanisme :**
```
Endettement Etat en hausse -> Taux marche en hausse -> Investissement prive en baisse
```

**Calibration** : jusqu'a v0.8.1, modelise via le crowding-out differencie, retire au lot 1 (15/11/2026). Le canal des taux passe par la prime d'effort sur le taux de la dette ; la dette n'agit plus sur la croissance (traînée sur le potentiel retirée le 23/11/2026, faute de coefficient établi). La reduction de 5 % des multiplicateurs au-dela de 110 % du PIB est absorbee par la calibration dans le domaine publie (dette toujours au-dessus du seuil) : elle n'y differencie aucun scenario.

---

## Exemples Numeriques

### Scenario 1 : Statut Quo 2025-2035

**Parametres initiaux (2025) :**
- PIB nominal : 2 991 Md EUR
- Dette : 3 461 Md EUR (115,7% PIB)
- Deficit : ~-150 Md EUR (-5%)
- Chomage : 7,6%
- Pouvoir d'achat : 100

**Trajectoire baseline — statu quo NU, mode sans année de début, mesurée le 26/11/2026 (version 0.10.0) :**

| Variable | 2025 | 2030 | 2035 |
|----------|------|------|------|
| Croissance | 0,80% | 0,98% | 0,99% |
| Inflation | 1,10% | 1,63% | 1,61% |
| Chomage | 7,60% | 7,61% | 7,59% |
| Dette/PIB | 115,70% | 131,18% | 151,11% |
| Deficit/PIB | -5,08% | -6,96% | -7,95% |

Les lignes Inflation de ce tableau affichaient ~1,1% en 2030 comme en 2035
jusqu'au 26/08/2026 — c'est-a-dire precisement la variable que le recalage de
la courbe de Phillips existe pour corriger, laissee a sa valeur d'avant. Tableau
re-mesure en entier le 07/10/2026 (v0.6.7) : ses lignes croissance, inflation,
chomage et deficit 2030 etaient encore celles d'etats anterieurs. Dette et deficit
re-mesures le 08/11/2026 (v0.7.2 : dette de depart recalee a 115,7 %). Tableau re-mesuré en entier le 26/11/2026,
sur le moteur de la vague de novembre 2026 (il valait jusque-là, mesuré le 26/08/2026 : dette 129,23 % en 2030 et
151,32 % en 2035, déficit 2035 −9,06 %).

**Analyse :**
- La dette monte a 151,11% d'ici 2035 sans aucune mesure (131,18% des 2030 — HCFP : >125% sans ajustement)
- Le deficit se creuse sous l'effet des depenses (vieillissement, defense, sante) et de la boule de neige des interets
- La croissance suit le potentiel (1,0 % par an à partir de 2029 ; la traînée de dette, qui l'érodait jusqu'au 23/11/2026, est retirée)
- L'inflation effective est au point fixe de 1,6 % ou juste au-dessus (1,63 % en 2030, 1,61 % en 2035 : écart de production légèrement positif)
- Avant la v4.0, la meme baseline affichait ~132% de dette en 2035 : l'ecart venait d'un « assainissement implicite gratuit » (~24 Md EUR/an) cree par l'ancienne mecanique d'assemblage, pas d'hypotheses economiques

---

### Scenario 2 : Reforme Structurelle

**Mesures appliquees :**
- Reforme fonction publique : -10 Md EUR/an
- Efficience sante : -15 Md EUR/an
- Lutte fraude : +20 Md EUR/an
- Taxe superprofits : +10 Md EUR/an (temporaire)

**Impact budgetaire :**
- Deficit reduit de ~55 Md EUR des 2028
- Deficit/PIB passe de 5% a ~3,5%

**Impact sur trajectoire :**
- Trajectoire de dette très en dessous du statu quo NU (151,11 % en 2035 dans ce tableau), donc charge d'intérêts et prime de taux plus basses ; jusqu'au 23/11/2026, la « traînée de dette », retirée depuis, ajoutait un gain de croissance
- Croissance maintenue a ~1,0%
- PA legerement inferieur au statu quo a court terme (effort budgetaire), ecart resorbe ensuite

---

### Scenario 3 : Programme NFP

**Mesures principales :**
- ISF climatique : +12 Md EUR
- Taxe superprofits : +15 Md EUR
- SMIC : cinq postes de finances publiques du Tresor, chacun selon sa nature (METHODOLOGIE, § SMIC)
- TVA energie 5,5% : -17 Md EUR
- Retraite 60 ans : -44 Md EUR/an a plein regime (16 Md EUR x 2,75 annees, montee en charge 5 ans)

**Impacts macro :**
- Pouvoir d'achat : hausse (SMIC, TVA energie, transferts) — chiffres a jour : METHODOLOGIE
- Gini : en baisse (reduction des inegalites) — chiffres a jour : METHODOLOGIE
- Competitivite : -1% (ISF, charges)

**Trade-off** : Gains sociaux immediats vs soutenabilite long terme

---

### Scenario 4 : Programme LR

**Mesures principales :**
- ASU plafonnee : +12 Md EUR (economies)
- FP -100k postes : +6 Md EUR
- Fusion agences : +8 Md EUR
- Gel prestations : +4 Md EUR

**Impacts macro :**
- Pouvoir d'achat : baisse (gel prestations) — chiffres a jour : METHODOLOGIE
- Gini : en hausse (inegalites) — chiffres a jour : METHODOLOGIE
- Competitivite : +0,5% (baisse charges)

**Trade-off** : Rigueur budgetaire vs acceptabilite sociale

---

## Conclusion

### Le Trilemme Fondamental

Avec une dette a 115,7% du PIB, la France fait face a un trilemme impossible :

1. **Maintenir le pouvoir d'achat** (croissance > inflation)
2. **Stabiliser la dette** (deficit < ~3% PIB au regime nominal v4.0)
3. **Eviter les reformes structurelles**

**IL FAUT CHOISIR :**
- Accepter un PA qui stagne (~+0,3 pt/an en statu quo : croissance faible, gains quasi nuls en fin d'horizon)
- OU reformer (fiscal, structurel)
- OU laisser filer la dette (insoutenable : 131,18 % dès 2030, 151,11 % en 2035 sans aucune mesure)

### Points Cles du Modele v4.0

1. **Dette et croissance** : aucun lien direct depuis le 23/11/2026 (la « traînée de dette », −0,005 point par point de dette au-delà de 90 %, est retirée faute de coefficient établi) ; la dette pèse par la prime de taux et la charge d'intérêts
2. **Multiplicateurs per-measure** : Weighted blend par mesure, pas de multiplicateur global
3. **DECAY_PROFILE differencie** : 3 profils — TAXES (somme 2,00), TRANSFERS (somme 1,77), INVEST (somme 1,67, cale sur le tableau du FMI depuis le lot 6 ; jusque-la somme 1,98, pic decale Y2). Melange pondere par composition des mesures
4. **Cicatrice austerite** : RETIREE au lot 1 (15/11/2026) — sans source pour son seuil de 3 % ni pour son sens unique
5. **Crowding-out differencie** : RETIRE au lot 1 (15/11/2026, option C du 21/10/2026) — sans source et a sens unique ; la dette agit par la prime de taux (la reduction de 5 % des multiplicateurs au-dela de 110 % est absorbee par la calibration dans le domaine publie) ; multiplicateurs sans facteur de conjoncture depuis le 23/11/2026
6. **Supply-side dynamique** : Croissance potentielle augmentee par canal (v0.8.0 : transition +0,005 pt, renovation 0, education +0,0025 pt — elasticites sourcees divisees par les stocks), delais et depreciation differencies, saturation douce vers le plafond ±0,20 pt ; lot 2 : recherche en forme stock logarithmique, hors du plafond ; vague de novembre 2026 : réserve et usure de l'Insee (133,81 Md€, 20 %), réserve de référence qui suit le PIB, productivité 6,5 ans après la dépense, loi de programmation de la recherche dans la base
7. **Retour fiscal transition** : RETIRE au lot 2 (16/11/2026) — double compte avec l'elasticite des recettes au PIB, references sans ce chiffre
8. **Contraintes europeennes** : Deficit < 3%, dette < 60%
9. **Assemblage temporel (v4.0)** : recurrences chainees uniques des l'annee 1 (depenses : g_vol + indexation mixte 54/46 ; recettes : elasticite 1,0 au PIB nominal contemporain), boucle annuelle macro -> PIB -> chomage -> flux -> mesures, Phillips en point fixe (le garde-fou BCE a 2,0 % de la v4.0 est retiré par la vague de novembre 2026)
10. **Phillips ancree (v4.1)** : `(1-rho) x (pi* + 0,33 x gap) + rho x pi(t-1)`, point fixe 1,6% cale sur le deflateur du PIB, gap initial de +0,2% (avis HCFP-2026-5, tableau 17)
11. **Inégalités** : une seule règle, coefficient × milliards d'euros, coefficients tirés de l'INSEE et bornés par l'arithmétique ; base 0,302 (INSEE, 2024) ; ce qui sort du revenu disponible ne compte pas

### Validation

Le simulateur a ete calibre avec l'assistance d'un agent economiste expert. Les trajectoires baseline sont coherentes :
- Croissance reelle des depenses primaires : +0,8 a +1,4%/an de 2026 a 2030 (tendanciel officiel +1,0-1,2%) ; apres 2030, la base ne prolonge que le vote, et les valeurs mesurees sont figees par une photo
- Elasticite recettes / PIB nominal : 1,00 (ratio recettes/PIB stable ~52,2%)
- Deficit 2026 : -5,59% PIB en statu quo NU ; **-5,52% pour le scenario de reference** « Budget 2026 vote, reajuste sur l'execution 2026 », qui est ce que le site sert (loi votee : -5,0%)
- Dette 2030 : 131,18% PIB en statu quo NU comme pour le scenario de reference (HCFP : >125% sans ajustement)
- Dette 2035 : 151,11% PIB en statu quo NU ; 150,37% pour le scenario de reference, desormais en dessous du statu quo (il etait au-dessus avant la vague du moteur de novembre 2026). Deficit 2035 : -7,95% / -7,72% (mode sans annee de debut ; avant la croissance potentielle de 2025-2026 a 1,2 % du 26/11/2026 : -5,65 / -5,58 ; 131,58 ; 151,86 / 151,12 ; -8,05 / -7,82)
- Croissance potentielle : tendanciel de 1,2 % en 2026 (comme en 2025), 1,2 % en 2027 et 2028, 1,0 % à partir de 2029 (prévision du Gouvernement, avis du HCFP n° 2026-3 et 2026-5, reprise par la mission IGF 07/2026, prolongée comme elle) ; potentiel total du statu quo = tendanciel ; extensible avec investissement soutenu
- Chomage NAIRU : ~7,5%
- Inflation : point fixe 1,6% (`INFLATION_STRUCTURELLE`, deflateur du PIB), pente de moyen terme 0,33 (`PHILLIPS_PENTE_MT`), gap initial de +0,2% (`OUTPUT_GAP_INITIAL`), effective statu quo ~1,5-1,6% (ecart de production legerement positif ; ~1,2-1,5 % avant la vague de novembre 2026) ; cible BCE 2,0% : plus lue par le moteur (garde-fou de surchauffe retire par la vague de novembre 2026)

Ces proprietes du statu quo sont verifiees en continu par `tests/test_baseline_properties.py` (croissance reelle des depenses chaque annee, absence de marche du ratio primaire, elasticite apparente 1,00 +/- 0,02, jump-off INSEE, non-regression des deltas mesure-vs-baseline).

---

*Document participatif - Vos retours et corrections sont les bienvenus*
*Contact : contact@francebudget.fr*
