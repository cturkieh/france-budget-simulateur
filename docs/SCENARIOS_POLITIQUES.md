# Scénarios politiques

**Date** : 2026-07-07
**Statut** : document canonique unique (remplace les anciens `PARAMETRES_SCENARIOS_POLITIQUES.md` et `SCENARIOS_POLITIQUES_SYNTHESE.md`)

> **Source unique.** Les paramètres injectés présentés plus bas sont générés automatiquement depuis le moteur (`frontend-react/src/data/scenarios.json`) — ils reflètent exactement ce que simule l'outil. La prose ci-dessous est volontairement **qualitative** : elle décrit l'orientation des scénarios sans réénoncer aucune valeur chiffrée d'un paramètre injecté, afin qu'aucune divergence ne puisse réapparaître entre le texte et le moteur.

---

## Avertissement

Cet outil est un simulateur citoyen indépendant, sans affiliation gouvernementale ni partisane. Les scénarios sont une interprétation des programmes et documents officiels disponibles, destinée à comparer des orientations budgétaires. Ils peuvent évoluer à mesure que les programmes sont précisés. Pour signaler une imprécision, contactez : contact@francebudget.fr.

---

## Les 10 scénarios

Le simulateur propose **10 scénarios** : le **budget 2026 voté** (scénario de référence), **8 programmes de candidats** et **1 scénario de think tank** produit par l'Institut Montaigne. Chaque scénario fixe l'ensemble des paramètres d'entrée du moteur ; le détail chiffré exact figure dans la section générée « Paramètres injectés ». Les montants annoncés sans détail par mesure et rangés par nous, pour tous les programmes, et ce que change un autre rangement : section « Montants rangés par nous faute de partage écrit ».

### Budget 2026 voté, réajusté sur l'exécution 2026
<!-- scenario:plf_2026 -->

- **Source** : LF 2026 (loi 2026-103 du 19 fév 2026)
- **Orientation** : consolidation budgétaire modérée, dans la continuité, avec préservation des acquis sociaux après amendements parlementaires. Trajectoire de réduction graduelle du déficit sans rupture fiscale ni sociale ; effort de maîtrise réparti sur les enveloppes ministérielles, hausse marquée de l'effort de défense, et fiscalité des grandes entreprises mobilisée à titre exceptionnel. C'est le scénario de référence « politique votée ».

#### Périmètre couvert : ce que ce scénario n'encode pas, et pourquoi

Ce scénario est **le point de départ du simulateur et le comparateur implicite de tous les
programmes de parti**. À ce titre, ce qu'il omet compte autant que ce qu'il pose : une mesure
votée mais non représentée déplace mécaniquement l'écart affiché de chaque programme. Le
périmètre est donc déclaré ici, dans les deux sens.

**Ne sont paramétrées que les mesures représentables par un levier existant du simulateur**, sans
lui faire dire autre chose que ce qu'il calcule. La décomposition mesure par mesure de référence
est le **Tableau 4 de l'OFCE, *Policy brief* n° 154 du 26 février 2026** (« Budget 2026 : un
déficit de compromis », Madec, Plane *et al.*) — la seule décomposition chiffrée de la loi
**votée** (et non du projet de loi) que la collecte de sources ait trouvée.

Mesures votées **non encodées**, avec leur montant 2026 tel que publié par l'OFCE et le motif :

| Mesure votée (LF / LFSS 2026) | Md€ 2026 | Sens sur le solde | Pourquoi elle n'est pas encodée |
|---|---:|---|---|
| Hausse du taux de cotisation **CNRACL** | 1,7 | recette | Le levier de cotisations du moteur porte sur la **masse salariale privée** et emporte un canal emploi et compétitivité calibré sur les entreprises. La CNRACL est le régime des agents des collectivités : l'encoder injecterait un choc d'emploi privé que la loi n'a pas voté. |
| Sortie du **bouclier tarifaire TICFE** | 1,0 | recette | La TICFE est une **accise**, le levier disponible est un **taux de TVA** sur l'énergie, déjà à son niveau plein. |
| **Taxe exceptionnelle sur les complémentaires santé** (2,05 %) | 1,0 | recette | Votée **pour la seule année 2026**. Tous les leviers du simulateur décrivent des flux permanents : l'encoder créerait une recette perpétuelle que la loi n'a pas votée. |
| Prorogation de la **CDHR** (contribution différentielle sur les hauts revenus) | 0,7 | recette | Même motif : une **prorogation d'un an** encodée dans un levier permanent reproduirait, en sens inverse, le biais que cette version corrige. |
| Renforcement du **malus écologique automobile** | 0,6 | recette | Aucun levier de fiscalité des véhicules n'existe dans le simulateur. |
| **PSR-UE** (contribution au budget de l'Union) | 5,7 | dépense | **Représentée depuis la vague du moteur de novembre 2026** : la contribution votée (28,44 Md€ en 2026, loi n° 2026-103, art. 143) est dans la dépense de base de tous les scénarios, puis la prévision de 2027 (30,9 Md€) et les prix (METHODOLOGIE, « Ce que la base contient »). Jusque-là, aucun levier ne la représentait : c'était la plus grosse ligne non représentée, et elle jouait CONTRE le scénario de référence. |
| Hausse de la **prime d'activité** | 0,7 | dépense | Le levier de prestations du simulateur porte sur l'**indexation**, pas sur le barème d'une prestation isolée. |
| **Aide publique au développement** | 0,8 | dépense | Aucun levier d'APD. |

Sont en revanche **encodées** : la hausse de CSG sur les revenus financiers et la *flat tax*, et
l'effort demandé aux collectivités locales (dont Dilico). Deux réserves d'interprétation, à dire
plutôt qu'à taire : le levier CSG porte un **taux global**, la valeur posée est donc celle qui
produit le rendement voté sur l'assiette du levier, et l'effet sur le pouvoir d'achat s'y répartit
sur **tous** les ménages là où la loi ne vise que les revenus du capital — l'indicateur de pouvoir
d'achat du scénario de référence est donc, sur ce point, **pessimiste** ; le levier
« collectivités » est libellé en **dotations**, alors que l'effort voté transite en partie par
d'autres canaux.

Enfin, **la charge d'intérêts** (+5,8 Md€ en 2026) n'est pas un paramètre : elle est produite par
le bloc dette du moteur, à partir du stock et du taux apparent.

#### Ce que les paramètres encodés supposent

Les mesures ci-dessus sont celles que le scénario **n'encode pas**. Celles qu'il encode portent,
elles aussi, des choix de **périmètre** ou d'**hypothèse** — justifiés, mais qui ne se lisent pas
dans le chiffre. Les taire reviendrait à présenter comme des données ce qui est, en partie, une
convention. Aucune des six lignes ci-dessous ne change une valeur : elles la qualifient.

| Paramètre | Ce qu'il suppose, et qui ne se voit pas dans le chiffre |
|---|---|
| `fonction_publique.effectifs = -3 119` | C'est le **« total général » du tableau des schémas d'emplois** annexé au budget 2026 : périmètre ministères + opérateurs **+ caisses de sécurité sociale**, hors effet de la réforme de la formation des enseignants. **Sur le seul périmètre État, la loi crée +6 724 ETP** (ministères +8 381, opérateurs −1 728). Le chiffre retenu est donc celui de l'affichage gouvernemental, et non celui de l'État employeur. Effet sur le solde : **+0,19 Md€/an** — l'enjeu est **éditorial, pas numérique**, et il est dit ici pour cette raison. |
| `sante` (15 / 20 / 10) | Calé sur l'**année 1**, prudent face aux 4,1 Md€ d'économies Sécurité sociale votées. Depuis la vague du moteur de novembre 2026 (arbitrage du mainteneur du 22/11/2026, « effort voté figé »), le moteur garde cet effort **au niveau de la première année, chaque année : 1,61 Md€/an**, franchises réajustées à 120 % comprises (mesure du moteur, vague de novembre 2026). Il ne le fait plus monter en charge : jusque-là, il en faisait un effort **structurel permanent de 4,98 Md€/an** à partir de 2030. **La persistance reste une hypothèse**, et une hypothèse discutable : une LFSS est **annuelle**, et son paquet d'économies est passé de **10,4** à **4,1** Md€ au cours du débat parlementaire. C'est le deuxième contributeur de l'effort résiduel du scénario de référence. |
| `niches_sociales_tge = 68` | Proxy de la réforme des **allègements généraux de cotisations** (Sénat, rapport général n° 139 t. II : **3,9** Md€ bruts / **3,1** Md€ nets en 2026). **L'assiette réelle est celle des rémunérations inférieures à 3 SMIC, tous employeurs** — et non les grandes entreprises que le nom du levier désigne. Les 2 Md€ encodés restent en deçà du chiffrage : conservateur, mais sur une assiette qui n'est pas celle du libellé. |
| `defense = 58` (57,3 votés sur l'échelle du curseur) | 57,15 Md€ hors CAS Pensions est un montant **nominal**, et **nominal ≠ structurel** : l'OFCE (*Policy brief* n° 154) chiffre la dépense structurelle supplémentaire à **5,3** Md€ et non 6,7. **Depuis la vague du moteur de novembre 2026, le sens du curseur change** : la loi de programmation militaire n° 2026-791 est dans la dépense de base (57,1 / 63,3 / 69,5 / 72,6 / 75,7 Md€ de 2026 à 2030), et le curseur se lit en écart à la loi : 58 veut dire « suivre la loi », sans rien ajouter. Les marches de la LPM sont donc représentées. Jusque-là, le curseur ajoutait +7 Md€ **constants** sur tout l'horizon, ce qui **sous-représentait les marches de la LPM** au-delà de 2027. Depuis le 23/11/2026, la trajectoire porte en 2026 l'**exécuté**, 57,8 Md€ (les 57,1 de la loi plus 0,7 Md€ de crédits ouverts par le projet de loi de finances de fin de gestion n° 3434) : 58 suit cette trajectoire, et le voté de 2026 vaut 57,3 sur la même échelle (57,1 − 57,8 + 58). L'avis du HCFP n° HCFP-2026-6 arrondit l'exécution à 58 Md€. |
| `recherche_publique = 10` | Depuis la vague du moteur de novembre 2026 (arbitrage du mainteneur du 23/11/2026), la **loi de programmation de la recherche** n° 2020-1674 est dans la dépense de base, lue comme le texte (10,83 Md€ en 2026 au budget voté, puis 12,02 / 12,62 / 13,22 / 13,82 Md€ de 2027 à 2030, volume stable ensuite), et le curseur se lit en écart au voté : 10 veut dire « suivre la loi », sans rien ajouter. Un programme qui écrit un budget de recherche plus élevé s'ajoute à la loi ; s'il l'écrit en part du PIB, le montant encodé est l'écart entre son objectif et ce que la dépense de base porte déjà, loi comprise (la loi n'est pas comptée deux fois). Limites : montants votés, pas exécutés ; retour à la cible de la loi dès 2027 (+1,19 Md€ entre 2026 et 2027, dont 0,69 de rattrapage). |
| `is_exceptionnel_tge = 0` (contribution due pour 2026) | Contribution exceptionnelle sur les bénéfices des grandes entreprises : le moteur la compte pour **6,8 Md€ en 2026** (réajustement sur l'exécution 2026, après la révision de −0,5 Md€ relevée par le HCFP, avis HCFP-2026-6 § 33c). Votée pour les deux premiers exercices clos à compter du 31 décembre 2025 (loi 2026-103, art. 12), elle n'est pas reconduite : 0 à partir de 2027, tant qu'aucune loi de finances pour 2027 n'est votée. Le projet de loi de finances pour 2027, qui la prorogeait, a été considéré comme rejeté par l'Assemblée nationale le 4 novembre 2026 (T.A. n° 362). Dans le moteur, c'est une valeur datée du droit en vigueur ; le scénario porte la valeur de 2028, premier budget du mandat. |

**Réajustement sur l'exécution 2026 (08/11/2026, v0.7.2).** Le scénario porte le budget voté
RÉAJUSTÉ, égal au point de départ du mode cadre : défense 58 (57,3 votés sur l'échelle du curseur : 57,1 Md€ de la loi, 57,8 exécutés), franchises médicales
120 % (100 % votés) ; la surtaxe d'impôt sur les sociétés, comptée pour 6,8 Md€ en 2026,
s'arrête dès 2027 (valeur datée du droit en vigueur, moteur v0.8.1). Sources et montants :
`budget_simulator/data/atterrissage_observe.json` (bloc `reajustements_droit_en_vigueur`) ; garde :
`tests/test_cadre_v070_mesures_annee.py`. Les lignes ci-dessus décrivent les montants votés.

**Garde permanente.** Une loi de finances est annuelle. Le scénario peut porter l'effort chiffré
pour son année et faire l'hypothèse, déclarée, que les mesures structurelles persistent ; il ne
peut pas **accélérer**. Un test-propriété du moteur
(`tests/test_scenario_plf2026_v061.py::test_gouvernance_effort_2030_ne_derive_pas_au_dela_de_lannee_votee`)
borne à 0,5 point de PIB la dérive de l'effort encodé entre l'année votée et 2030 — sans quoi le
scénario de référence voterait, silencieusement, un ajustement que le législateur n'a pas voté.

### Programme RN Le Pen 2027
<!-- scenario:rn_2027 -->

- **Source** : Conférence de presse du 6 octobre 2026 (M. Le Pen, trajectoire financière 2027-2032 ; J. Bardella, contre-budget 2027), vidéos publiées sur rassemblementnational.fr, transcrites et relues le 12/11/2026
- **Orientation** : trajectoire financière 2027-2032 et contre-budget 2027 présentés le 6 octobre 2026 : objectif affiché d'économies nettes en 2032, annoncées sur l'immigration, les retraites et la Sécurité sociale sans ventilation par mesure ; baisse d'impôts de production, retour du prélèvement forfaitaire unique à son taux d'avant 2026, contribution à l'Union européenne réduite, effort de recherche publique accru et enveloppe pour les outre-mer. Le paramétrage encode les mesures chiffrées par nature qui ont un levier dans le simulateur ; les enveloppes d'économies sans ventilation sont affichées dans la fiche du programme, non comptées, et les cibles de déficit et de dette annoncées sont des résultats, pas des paramètres. Depuis le 24/11/2026 : TVA de l'énergie à 5,5 % (tract officiel « Une énergie moins chère »), économies « immigration et priorité nationale » (15 Md€ la première année, 29 Md€ ensuite) et baisse des impôts de production de 20 Md€ (au lieu des 17 Md€ du contre-budget 2027), écrites sur le site de campagne, comptées.

### Programme LFI Mélenchon 2027
<!-- scenario:lfi_2027 -->

- **Source** : L'Avenir en commun, édition 2027, et document « Comment nous allons remettre de l’ordre dans les comptes publics » du 14/10/2026 (melenchon2027.fr), lus le 11/11/2026
- **Orientation** : rupture économique et relance massive. Forte hausse des dépenses publiques (éducation, services publics, transition écologique planifiée), retour sur la réforme des retraites, revalorisation du salaire minimum et des rémunérations publiques, financée par une progressivité fiscale fortement accrue et le rétablissement d'une fiscalité du patrimoine.

### Programme Renaissance Attal 2027
<!-- scenario:renaissance_2027 -->

- **Source** : Programme de G. Attal (Renaissance) : livret « Prenons un temps d'avance » du 02/12/2026, lu le 11/12/2026 ; fiches-mesures d'attalpresident.fr et lettre aux Français du 15/10/2026, lues le 11/11/2026
- **Orientation** : redressement des comptes par la dépense plutôt que par l'impôt. Le livret « Prenons un temps d'avance » du 02/12/2026 vise un déficit « sous les 3 % » avant 2032 et l'équilibre en 2037 ; il détaille un plan de 150 Md€ d'économies ligne par ligne, en trois étapes (frein d'urgence dès l'été 2027, budget 2028, réformes structurelles de 2029 à 2032), supprime la CSG sur les salaires inférieurs à 3 000 € bruts (environ 40 Md€, « financée par des économies »), finance un plan pour l'IA (200 Md€ « d'ici 2040 », moitié publics) et revalorise les enseignants, hausse « entièrement financés » par la baisse du nombre d'élèves (4 Md€ d'économies, crédités dans la limite du coût compté, comme pour LR). Le paramétrage compte chaque ligne chiffrée du plan sur le réglage de même nature, au niveau atteint en 2032 pour la troisième étape (lecture écrite sur la fiche) ; deux lignes (durée effective de travail et retour au travail, 5 Md€ chacune), économies attendues d'un changement de comportement que le modèle calcule lui-même, ne sont pas comptées. Les cibles de déficit sont des résultats, calculés par le moteur, pas des paramètres.

### Programme Horizons Philippe 2027
<!-- scenario:horizons_2027 -->

- **Source** : Programme d'É. Philippe (Horizons), pages thématiques de edouardphilippe.fr/programme mises à jour le 18/11/2026, et annonces de « l’Heure de vérité » du 08/10/2026, lus le 24/11/2026
- **Orientation** : compétitivité et maîtrise affichée des comptes : « pacte fiscal » avec les entreprises (forte baisse de la fiscalité de production intégralement compensée par la réduction des aides et niches, à somme nulle pour l'État), durcissement de l'assurance chômage (12 mois d'indemnisation maximum pour les moins de 50 ans, encodé au paramètre annoncé — le modèle applique la durée à tous les allocataires, donc chiffre en borne haute), fin de la surtaxe provisoire sur les grandes entreprises, et, depuis la réforme des retraites présentée le 29 septembre 2026, un relèvement de l'âge légal et de la durée de cotisation au-delà de la réforme de 2023 (encodés aux paramètres annoncés ; les départs anticipés et le pilier de capitalisation ne sont pas modélisés). Depuis la réécriture de la page de priorités (consultée le 2 novembre 2026), le non-remplacement d'un départ en retraite sur trois dans la fonction publique est encodé au nombre de postes annoncé par le candidat (montée en charge linéaire 2027-2032, même règle que les autres programmes), et la réforme des agences, dont l'intensité était jusque-là une hypothèse de modélisation, revient au droit en vigueur (même vivier de départs : la garder serait compter deux fois). La revalorisation des enseignants annoncée le 23 octobre 2026 est encodée à son coût brut : le financement « par la baisse démographique » affirmé par le candidat n'est pas crédité (règle d'encodage, point 3). La cible de déficit à 2 % du PIB en fin de quinquennat est un résultat annoncé, non une mesure : seules les mesures publiquement chiffrées sont paramétrées, l'écart entre la cible et la trajectoire calculée mesurant la part non ventilée du programme.

### Programme LR Retailleau 2027
<!-- scenario:lr_2027 -->

- **Source** : Livret « Rétablir l'ordre dans les comptes publics » (15 fiches, octobre 2026) et projet de B. Retailleau sur avecretailleau.fr, lus le 11/11/2026
- **Orientation** : programme d'économies d'ampleur sans hausse d'impôts, publié mesure par mesure sur le site de campagne avec une ligne de financement par mesure, puis ventilé ligne à ligne par le livret « Rétablir l'ordre dans les comptes publics » (octobre 2026) : réforme structurelle de l'État (non-remplacement massif des départs en retraite, encodé au nombre de postes du livret, montée en charge linéaire 2027-2032), refonte des aides sociales autour d'un compte social unique plafonné, durcissement de l'assurance chômage (durée maximale encodée au paramètre du livret), aide médicale d'État réduite aux soins essentiels, lutte contre la fraude fiscale et sociale, effort de fonctionnement des collectivités et fin de certaines subventions (encodés aux montants du livret là où un levier du simulateur correspond), report de l'âge du taux plein complété d'un pilier par capitalisation, et baisse des prélèvements sur le travail et la production, partagée entre entreprises (cotisations patronales, impôts de production) et salariés (cotisations salariales). Le paramétrage encode le coût de ces baisses tel que chiffré par le candidat ; les lignes du livret sans levier dans le simulateur (réserves des retraites, alignement des régimes, cotisation de capitalisation comptée en économie, arrêts maladie, jours de carence, revue des interventions de l'État, gestion de la Sécurité sociale, etc.) ne sont pas encodées et sont listées dans la fiche du programme.

### Programme PS 2027
<!-- scenario:ps_2027 -->

- **Source** : Livret « Révolution écologique » (glucks2027.fr, 09/11/2026), Projet socialiste (projet-socialiste.fr) et communiqué du Parti socialiste sur les salaires, lus le 11/11/2026
- **Orientation** : social-démocratie d'équilibre, en position médiane entre la gauche de rupture et la majorité sortante. Abrogation partielle de la réforme des retraites, revalorisation du salaire minimum, investissement dans l'éducation et la transition, financés par une progressivité fiscale accrue et une fiscalité du patrimoine des plus hauts patrimoines (référence à la taxe Zucman). Recherche d'un équilibre entre justice sociale et soutenabilité budgétaire.

### Programme Les Écologistes Tondelier 2027
<!-- scenario:ecologistes_2027 -->

- **Source** : « Pour une prospérité écologique », programme des Écologistes daté de juillet 2026 (lesecologistes.fr), lu le 11/11/2026
- **Orientation** : prospérité écologique par la refonte fiscale et l'investissement social : forte revalorisation du travail (salaire minimum à 2 000 € brut, rémunérations publiques), retour de l'âge minimum de départ à 62 ans, « garantie d'autonomie » remplaçant le RSA dès 18 ans, rénovation énergétique massive et adaptation climatique (7 Md€/an), financées par une refonte de la fiscalité du capital et des hauts revenus (ISF climatique, imposition minimale des très hauts patrimoines, tranche supérieure d'IR, CSG progressive relevée, imposition renforcée des grandes entreprises). Programme adopté en juillet 2026 ; la candidature reste suspendue aux discussions d'union à gauche — le paramétrage encode le programme adopté, indépendamment de l'issue.

### Programme Nouvelle Énergie Lisnard 2027
<!-- scenario:nouvelle_energie_2027 -->

- **Source** : Programme D. Lisnard (Nouvelle Énergie) — pages « Notre programme » et « Questions » de unenouvelleenergie.fr, entretien du 27/10/2026 publié le 28/10/2026 et « Livre noir de la bureaucratie », consultés le 11/11/2026
- **Orientation** : réduction de la dépense publique présentée comme préalable à la baisse des prélèvements, avec une répartition annoncée entre salaire net des actifs, impôts de production (en commençant par la suppression de la C3S) et désendettement ; suppressions de postes publics et redéploiement d'agents vers le terrain ; condition de résidence pour les allocations non contributives ; remplacement de l'aide médicale d'État par une aide d'urgence ; revalorisation des rémunérations des enseignants, conditionnée à une réorganisation. Le paramétrage encode les mesures chiffrées qui ont un levier dans le simulateur ; l'enveloppe globale d'économies, non ventilée, est affichée dans la fiche du programme, non comptée. Depuis le 24/11/2026 : les baisses de cotisations et d'impôts de production sont comptées selon la règle de partage écrite par le parti (60 % et 20 % des économies), appliquée aux seules économies détaillées en mesures (METHODOLOGIE, règle d'encodage n° 8) ; retraite à 65 ans avec 43,5 ans de cotisation (orientation présentée le 22/11/2026, réforme à détailler en décembre ou en janvier).

### Institut Montaigne — Rabot -8%
<!-- scenario:im_rabot_2029 -->

- **Source** : Institut Montaigne — Budget Base Zéro (Nov 2025)
- **Orientation** : scénario illustratif de think tank appliquant une réduction uniforme des dépenses publiques, hors postes que la note juge incompressibles (charge de la dette, défense, contribution européenne). Selon ses auteurs, cette approche, « en plus de cristalliser les résistances, traduirait une logique d’austérité sans cap plutôt qu’une stratégie cohérente de redressement ».

---

## Montants rangés par nous faute de partage écrit

Règle d'encodage n° 5 de METHODOLOGIE (« montant et objet écrits, partage inconnu », décision du mainteneur du
26/11/2026) : un montant qu'un programme annonce en disant sur quoi il porte, sans le détailler par mesure, est compté ;
le poste où il est rangé est notre choix, remplacé par le détail dès que le programme le publie. Le même protocole pour
chacun (mesure du 26/11/2026, refaite pour tous le 11/12/2026 : l'encodage du RN et de LFI a reçu des mesures écrites,
celui de Renaissance son livret du 02/12/2026 ; contrat du site, les neuf autres scénarios tels qu'encodés ; dette publiée, en % du PIB ;
rang 1 = la dette la plus basse, ex aequo quand deux dettes publiées sont égales) : le montant est porté en entier sur
chacun des autres postes que son objet laisse possibles ; quand le simulateur ne peut pas l'y porter en entier, c'est
dit. Résumé : limite 54 de METHODOLOGIE ; calcul et garde : `tests/test_rangements_publies.py`.

- **RN** : montant annoncé sans détail par mesure (économies « immigration et priorité nationale », 15 Md€ en 2028 puis 29 Md€ par an) ; rangé, faute de précision, en baisse des prestations de solidarité versées aux ménages ; avec un autre rangement (tout en crédits des ministères et des opérateurs), dette 2032 141,33 au lieu de 140,91 (10ᵉ au lieu de 8ᵉ).
- **LFI** : montant annoncé sans détail par mesure (22 Md€ d'exonérations supprimées) ; rangé, faute de précision, en niches fiscales et niches sociales des grandes entreprises, au prorata de ce que le simulateur compte de chacune (57 et 68 Md€) ; avec un autre rangement (tout en niches fiscales), dette 2032 141,27 au lieu de 141,10 (10ᵉ au lieu de 9ᵉ) ; avec un autre rangement (tout en niches sociales), dette 2032 140,96 au lieu de 141,10 (9ᵉ, inchangé).
- **Renaissance** : montant annoncé sans détail par mesure (« maîtrise de la dépense publique locale », 5 Md€, et « fin des doublons administratifs et simplification du mille-feuille territorial », 12 Md€, soit 17 Md€ en 2032) ; rangé, faute de précision, en dotations aux collectivités ; avec un autre rangement (tout en crédits des ministères et des opérateurs), dette 2032 140,95 au lieu de 141,11 (9ᵉ au lieu de 10ᵉ).
- **Renaissance** : montant annoncé sans détail par mesure (« frein à la progression des dépenses sociales et des prestations sociales », 16 Md€) ; rangé, faute de précision, à parts égales, 8 Md€ de pensions de retraite et 8 Md€ de prestations de solidarité versées aux ménages ; avec un autre rangement (tout en prestations de solidarité), dette 2032 141,12 au lieu de 141,11 (10ᵉ, inchangé) ; avec un autre rangement (tout en pensions de retraite), dette 2032 inchangée, 141,11 (10ᵉ, inchangé). La note globale, elle, bouge : 4,0 avec le rangement retenu, 3,9 tout en prestations de solidarité, 4,1 tout en pensions de retraite (note des inégalités 2,8, 2,2 et 3,5 ; barème de notation du site, mesuré le 11/12/2026).
- **Renaissance** : montant annoncé sans détail par mesure (« améliorer l'efficacité de la dépense de santé », 5 Md€ dès 2028 puis 15 Md€, soit 20 Md€ en 2032) ; rangé, faute de précision, en efficience de l'hôpital, des soins de ville, de la prévention et de l'organisation des soins ; avec un autre rangement (tout en dépenses d'assurance maladie), impossible dans le simulateur (le curseur des dépenses d'assurance maladie s'arrête à 10 Md€ d'économies par an, dont 6 déjà comptés).
- **Renaissance** : montant annoncé sans détail par mesure (« lutter contre les fraudes sociales et fiscales », 8 Md€) ; rangé, faute de précision, à parts égales, 4 Md€ de fraude fiscale et 4 Md€ de fraude sociale ; avec un autre rangement (tout en fraude fiscale), dette 2032 140,95 au lieu de 141,11 (9ᵉ au lieu de 10ᵉ) ; avec un autre rangement (tout en fraude sociale), dette 2032 141,26 au lieu de 141,11 (10ᵉ, inchangé).
- **Horizons** : montant annoncé sans détail par mesure (50 Md€ d'« aides publiques improductives » en moins) ; rangé, faute de précision, en niches fiscales et subventions des grandes entreprises, au prorata de ce que le simulateur compte de chacune (57 et 33 Md€) ; avec un autre rangement (tout en niches fiscales), dette 2032 139,10 au lieu de 139,35 (1ᵉʳ au lieu de 2ᵉ) ; avec un autre rangement (tout en subventions), impossible dans le simulateur (le simulateur ne compte que 33 Md€ de subventions).
- **PS** : montant annoncé sans détail par mesure (« plus de 7,5 Mds € » d'économies par la suppression des doublons entre l'État et les collectivités, lus comme 7,5 Md€ par an) ; rangé, faute de précision, en dotations aux collectivités ; avec un autre rangement (tout en crédits des ministères et des opérateurs), dette 2032 140,19 au lieu de 140,24 (5ᵉ ex aequo au lieu de 6ᵉ).
- **PS** : montant annoncé sans détail par mesure (200 Md€ d'argent public « sur la durée du quinquennat », soit 40 Md€ par an) ; rangé, faute de précision, pour moitié en prestations de solidarité versées aux ménages, pour moitié en investissement de la transition écologique ; avec un autre rangement (tout en investissement de la transition écologique), dette 2032 139,03 au lieu de 140,24 (1ᵉʳ au lieu de 6ᵉ) ; avec un autre rangement (tout en prestations de solidarité), impossible dans le simulateur (le curseur des prestations de solidarité s'arrête à 30 Md€ par an).

Les autres scénarios (budget voté, LR, Écologistes, Nouvelle Énergie, Institut Montaigne) n'ont aucun montant rangé
par nous. Pour Nouvelle Énergie, la clé de partage des économies comptées (60 % aux actifs, 20 % aux impôts de
production) est écrite par le parti ; la partie des 200 Md€ d'économies annoncés qui n'est pas détaillée en mesures
n'est pas comptée : elle est annoncée comme une baisse de la dépense publique, sans dire quel type de dépense (notre
lecture : un total sans objet au sens de la règle n° 5).

## Âge de la retraite : ce que chaque scénario encode (vague du moteur de novembre 2026)

Mêmes règles pour tous (décisions du mainteneur des 23 et 26/11/2026 ; METHODOLOGIE, § Retraites, « le point zéro et
la loi » et « Le rythme qu'écrit un programme ») : le point zéro est l'âge en vigueur aujourd'hui, 62 ans et 9 mois ;
un scénario qui applique la loi porte la clé `age_suit_la_loi` (64 ans en 2033, un trimestre par génération), et c'est
le cas des deux scénarios qui n'écrivent aucun âge chiffrable ; un scénario qui écrit un âge le porte dès son année de
début, et l'écart à la loi se compte par cinquièmes (en entier la cinquième année, 2032), sauf si le programme écrit
un autre rythme : il le garde, et la lecture retenue quand le texte donne une date ou une durée sans forme est écrite
sur sa ligne. Ce que le moteur ne sait pas représenter (un seul âge et une seule durée par scénario) est dit ligne par
ligne.

| Scénario | Ce que la source écrit | Encodé | Non représentable ou non encodé |
|---|---|---|---|
| Budget 2026 voté | la loi en vigueur | la loi | — |
| RN | « l'âge légal à 62 ans avec 42 annuités » pour le cas général ; 60 à 61,5 ans et 40 à 41,5 annuités selon l'âge du premier emploi ; abrogation de la réforme de 2023 au 1er janvier 2028, réforme « progressive », « pleinement opérationnelle en 2032 » (conférence de presse du 17/11/2026 ; citation tirée de la transcription automatique de la vidéo officielle du 17/11/2026) | 62 ans, 42 annuités ; écart compté par cinquièmes, en entier en 2032 (règle commune : elle finit l'année que le programme écrit) | âges et durées selon le premier emploi ; forme de la montée, non écrite |
| LFI | « nous abrogerons la réforme Borne […] Cette abrogation immédiate sera un premier pas vers le retour à la retraite à 60 ans avec 40 annuités, objectif sur un mandat » (document du 14/10/2026, p. 11) | 60 ans, 40 annuités ; 62 ans comptés en entier dès 2028, puis la baisse jusqu'à 60 ans par cinquièmes, en entier en 2032. Notre lecture : le passage n'écrit ni « 62 ans » (l'âge d'avant la réforme de 2023) ni « 2028 » (« dès l'année prochaine ») | rythme de 62 à 60 ans, non écrit |
| Renaissance | suppression de l'âge légal, durée de cotisation avec décote et surcote, aucun chiffre | la loi (décision du mainteneur du 26/11/2026) | suppression de l'âge légal |
| Horizons | « Porter progressivement l'âge de départ à 65 ans et la durée de cotisation à 45 ans, en moins de dix ans » | 65 ans, 45 ans, montés en dix ans à partir de 2028, un dixième de l'écart par an, atteints en 2037. Notre lecture : dix ans (« en moins de dix ans » admet moins), et l'année où la montée commence, qui n'est pas écrite | — |
| LR | taux plein à 65 ans, départ dès 63 ans avec décote ; « Pour un départ en 2027, le droit actuel s'applique. Ensuite, l'écart entre la pension calculée selon l'ancien système et celle calculée selon le nouveau est plafonné […] à 3 % en 2028, 6 % en 2029 et 12 % en 2030, avant le plein régime en 2031 » (mesure n° 108) | 65 ans, monté en quatre ans, un quart de l'écart par an, en entier en 2031 ; 42,5 ans. Notre traduction : le texte plafonne l'écart de pension, il ne fait pas monter l'âge par paliers | départ avec décote ; durée écrite (43 ans) encodée à la référence |
| PS | 62 ans ; « une durée de cotisation fixée à 43 annuités » | 62 ans, écart compté par cinquièmes, en entier en 2032 (rythme non écrit : règle commune) ; 42,5 ans | durée écrite (43 annuités) encodée à la référence : c'est la durée que la loi demande déjà aux personnes nées à partir de 1966, sans économie à compter |
| Écologistes | « Abroger l’âge légal de départ à la retraite à 64 ans (réforme Borne) pour revenir immédiatement à un âge minimum à 62 ans » (programme de juillet 2026) | 62 ans, compté en entier dès 2028. Notre lecture : « immédiatement » ne donne pas d'année, 2028 est la première année du programme | « viser une retraite à 60 ans », sans date ni public clair |
| Institut Montaigne (rabot) | aucun âge pour le scénario du rabot | la loi (décision du mainteneur du 26/11/2026) | — |
| Nouvelle Énergie | « Il propose de porter l'âge légal de départ à 65 ans, avec 43 années et demie de cotisation » (compte rendu de l'émission du 22/11/2026 sur le site du parti ; réforme à détailler « en décembre ou en janvier ») | 65 ans, 43,5 ans, écart compté par cinquièmes, en entier en 2032 (rythme non écrit : règle commune) | forme de la montée, non écrite |

**Durée de cotisation écrite à 43 ans.** Deux programmes écrivent 43 ans (LR, PS) ; c'est la durée que la loi demande
déjà aux personnes nées à partir de 1966. Le simulateur compte la durée contre une référence de 42,5 ans (limite 36 d
de METHODOLOGIE) : encodés à 43, ils recevraient une économie pour la loi elle-même. Les deux sont encodés à la
référence, sans économie. Pour le PS (mesure du 26/11/2026, contrat du site) : dette 2032 140,24 % du PIB au lieu de
140,23 encodé à 43 ans, 2035 154,35 au lieu de 154,25, déficit 2032 −8,02 au lieu de −7,99 ; aucun rang ne change.

**Égalité au centième** (limite 55 de METHODOLOGIE). En 2032, LR (139,77 % du PIB) et le budget voté (139,78) sont
séparés d'un centième de point (mesure du 26/11/2026, contrat du site) : égalité de fait, leur ordre ne se lit
pas.

---

## Paramètres injectés (généré — ne pas éditer à la main)

> Tableau produit automatiquement par `scripts/generate_scenario_params.py` depuis `frontend-react/src/data/scenarios.json`. Toute modification manuelle entre les marqueurs sera écrasée. Ce tableau fait foi : en cas de doute, c'est lui qui décrit ce que simule l'outil.

<!-- SCENARIO_PARAMS:START -->
| Mesure | Paramètre | Budget 2026 voté, réajusté sur l'exécution 2026 | Programme RN Le Pen 2027 | Programme LFI Mélenchon 2027 | Programme Renaissance Attal 2027 | Programme Horizons Philippe 2027 | Programme LR Retailleau 2027 | Programme PS 2027 | Programme Les Écologistes Tondelier 2027 | Institut Montaigne — Rabot -8% | Programme Nouvelle Énergie Lisnard 2027 |
|--------|-----------|-------------------------------------------------|--------------------------|------------------------------|----------------------------------|----------------------------------|------------------------------|-------------------|------------------------------------------|--------------------------------|-----------------------------------------|
| abattement_retraites | reforme_active | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 1 | 0 | 0 |
| asu | asu_activation | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| asu | asu_plafonnement | 0.65 | 0.65 | 0.65 | 0.65 | 0.65 | 0.65 | 0.65 | 0.65 | 0.65 | 0.65 |
| chomage_alloc | degressivite | false | false | false | false | false | false | false | false | false | false |
| chomage_alloc | duree | 18 | 18 | 18 | 15 | 12 | 15 | 18 | 18 | 18 | 18 |
| chomage_alloc | montant | — | — | 39.6 | 25.1459 | — | 24.85 | — | — | — | — |
| chomage_alloc | taux_remplacement | 0.6 | 0.6 | — | — | 0.6 | — | 0.6 | 0.6 | 0.6 | 0.6 |
| collectivites | dotation | 116.6 | 116.6 | 116.6 | 99.6 | 116.6 | 104.6277 | 109.1 | 116.6 | 116.6 | 116.6 |
| collectivites | investissement | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| cotisations_patronales | taux | 0.27 | 0.27 | 0.27 | 0.27 | 0.27 | 0.2538 | 0.27 | 0.28 | 0.27 | 0.27 |
| cotisations_salariales | baisse_points | 0 | 0 | 0 | — | 0 | — | 0 | 0 | 0 | — |
| cotisations_salariales | montant_md | — | — | — | 40 | — | 15 | — | — | — | 27.03 |
| csg | progressive | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| csg | taux | 0.098039 | 0.098039 | 0.098039 | 0.098039 | 0.098039 | 0.098039 | 0.085523 | 0.108039 | 0.098039 | 0.098039 |
| defense | budget | 58 | 58 | 58 | 58 | 58 | 58.1 | 58 | 58 | 58 | 58 |
| depenses_publiques | credits_etat | — | 6 | 27.19 | -41.3077 | — | -55.9112 | 2.6 | 3 | — | — |
| depenses_publiques | ondam | — | — | 2.4 | -6 | — | -5.9861 | 9.6 | — | — | 0.75 |
| depenses_publiques | transferts_capital | — | — | — | 0.66 | — | — | — | — | — | — |
| droits_succession | variation | — | — | 20 | — | — | — | 25 | — | — | — |
| education | budget | 65 | 65 | 72.1 | 61 | 65 | 62.8 | 65 | 65 | 65 | 65 |
| education | enseignants | 0 | 0 | 10000 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| education | salaires | 0 | 0 | 0 | 6.5 | 20 | 4.4 | 16 | 5 | 0 | 20 |
| elargissement_ir | taux_contribuables_cible | 0.45 | 0.45 | 0.45 | 0.45 | 0.45 | 0.45 | 0.45 | 0.45 | 0.45 | 0.45 |
| exonerations_salaires | intensite | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| fiscalite_capital | prelevements_sociaux_capital | 0.186 | 0.172 | — | 0.186 | 0.186 | 0.186 | 0.186 | 0.206 | 0.186 | 0.186 |
| fiscalite_capital | rendement_md | — | — | 9 | — | — | — | — | — | — | — |
| fiscalite_capital | taux_ir_forfaitaire | 0.128 | 0.128 | — | 0.128 | 0.128 | 0.128 | 0.128 | 0.128 | 0.128 | 0.128 |
| fiscalite_patrimoine | intensite | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| fonction_publique | effectifs | -3119 | -3119 | 140000 | -97000 | -250000 | -400000 | 10000 | 21700 | -3119 | -400000 |
| fonction_publique | point_indice | 0 | 0 | 10 | 0 | 0 | 0 | 0 | 10 | 0 | 0 |
| fonction_publique_reforme | digitalisation | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| fonction_publique_reforme | fusion_agences | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| fraude_fiscale | effort | 0.14 | 0.14 | 0.24 | 0.3361 | 0.14 | 0.4068 | 0.14 | 0.14 | 0.14 | 0.14 |
| fraude_sociale | effort | 0.1 | 0.1 | 0.1 | 0.3177 | 0.1 | 0.3369 | 0.1 | 0.1 | 0.1 | 0.1 |
| immigration | ame | 1.2 | 1.2 | 1.2 | 1.2 | 1.2 | 0.4597 | 1.2 | 1.2 | 1.2 | 0.45 |
| immigration | integration | 0.8 | 0.8 | 0.8 | 0.8 | 0.8 | 0.8 | 0.8 | 0.8 | 0.8 | 0.8 |
| impot_plancher_patrimoine | taux | — | — | 0.02 | — | — | — | 0.02 | 0.02 | — | — |
| impot_revenu | decote | 1 | 1 | 1 | 1 | 1 | 1 | 1 | 1 | 1 | 1 |
| impot_revenu | taux_superieur | 0.45 | 0.45 | 0.45 | 0.45 | 0.45 | 0.45 | 0.45 | 0.6 | 0.45 | 0.45 |
| impot_revenu_cible | montant | — | — | — | — | -3 | — | — | — | — | — |
| impot_societes | niches | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| impot_societes | taux | 0.25 | 0.25 | 0.2639 | 0.25 | 0.25 | 0.25 | 0.25 | 0.25 | 0.25 | 0.25 |
| impots_production | montant | 97 | 77 | 100 | 92.89 | 47 | 82 | 97 | 97 | 97 | 87.99 |
| is_exceptionnel_tge | montant | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| isf_climatique | intensite | 0 | 0 | 1 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| multinationales | benefices_recuperes | — | — | 5 | — | — | — | — | — | — | — |
| multinationales | rendement_tsn_md | — | — | 3.9 | — | — | — | — | — | — | — |
| multinationales | taux_tsn | 0.03 | 0.03 | — | 0.03 | 0.03 | 0.03 | 0.03 | 0.05 | 0.03 | 0.03 |
| niches_fiscales_tge | montant | 57 | 57 | 46.97 | 57 | 25.33 | 51.6669 | 57 | 57 | 57 | 57 |
| niches_sociales_tge | montant | 68 | 68 | 56.03 | 68 | 68 | 68 | 57 | 68 | 68 | 68 |
| operations_financieres | crypto_actifs | — | — | 1 | — | — | — | — | — | — | — |
| operations_financieres | rachats_actions | 0 | 0 | 2.5 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| operations_financieres | rendement_ttf_md | — | — | 5 | — | — | — | — | — | — | — |
| operations_financieres | taux_ttf | 0.004 | 0.004 | — | 0.004 | 0.004 | 0.004 | 0.004 | 0.007 | 0.004 | 0.004 |
| optimisation_dette | intensite | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| prestations_indexation | taux_indexation | 1 | 1 | 1 | 0 | 1 | 1 | 1 | 1 | 1 | 1 |
| prestations_menages | pensions | — | — | — | -8 | — | -13.2783 | — | — | — | — |
| prestations_menages | solidarite | — | -29 | 22.8 | -8 | — | -16.5289 | 20 | 8.89 | — | -8 |
| rabot_uniforme | exclure_defense | — | — | — | — | — | — | — | — | 1 | — |
| rabot_uniforme | exclure_dette | — | — | — | — | — | — | — | — | 1 | — |
| rabot_uniforme | exclure_ue | — | — | — | — | — | — | — | — | 1 | — |
| rabot_uniforme | taux_reduction | — | — | — | — | — | — | — | — | 0.08 | — |
| recette_exceptionnelle | montant | — | — | 5 | — | — | — | 50 | — | — | — |
| recherche_publique | budget | 10 | 20.15 | 36.16 | 10 | 10 | 10 | 18.37 | 10 | 10 | 10 |
| retraites | age_annees_montee | — | — | — | — | 10 | 4 | — | — | — | — |
| retraites | age_depart | — | 62 | 60 | — | 65 | 65 | 62 | 62 | — | 65 |
| retraites | age_immediat | — | — | 62 | — | — | — | — | 62 | — | — |
| retraites | age_suit_la_loi | 1 | — | — | 1 | — | — | — | — | 1 | — |
| retraites | duree_annees_montee | — | — | — | — | 10 | — | — | — | — | — |
| retraites | duree_cotisation | 42.5 | 42 | 40 | 42.5 | 45 | 42.5 | 42.5 | 42.5 | 42.5 | 43.5 |
| retraites | indexation | 1 | 1 | 1 | 0 | 1 | 1 | 1 | 1 | 1 | 1 |
| sante | effort_ambu | 20 | 20 | 20 | 86.6667 | 20 | 20 | 20 | 20 | 20 | 20 |
| sante | effort_hopital | 15 | 15 | 15 | 81.6667 | 15 | 15 | 15 | 15 | 15 | 15 |
| sante | effort_prev_org | 10 | 10 | 10 | 76.6667 | 10 | 10 | 10 | 10 | 10 | 10 |
| sante | franchise_participation_taux | 120 | 120 | 0 | 120 | 120 | 120 | 120 | 0 | 120 | 120 |
| sante | prevention_budget | 7.5 | 7.5 | 7.5 | 7.5 | 7.5 | 7.5 | 11.2 | 7.5 | 7.5 | 7.5 |
| smic | montant_brut | 1867.02 | 1867.02 | 2147.55 | 1867.02 | 1867.02 | 1867.02 | 2040.65 | 2000 | 1867.02 | 1867.02 |
| subventions_tge | montant | 33 | 33 | 33 | 33 | 14.67 | 28.6464 | 33 | 33 | 33 | 33 |
| taxe_superprofits | intensite | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| transferts_etranger | montant | — | -9 | 10.13 | — | — | -3.8094 | 10.13 | 10.13 | — | — |
| transition_ecologique | investissement | 0 | 0 | 8.1 | 0 | 1.02 | 0 | 20 | 7 | 0 | 0 |
| transition_ecologique | renovation | 0 | 0 | 7.05 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| transition_ecologique | taxe_carbone | 44.6 | 44.6 | 44.6 | 44.6 | 44.6 | 44.6 | 44.6 | 44.6 | 44.6 | 44.6 |
| tva_energie | taux | 0.2 | 0.055 | 0.2 | 0.2 | 0.2 | 0.2 | 0.2 | 0.2 | 0.2 | 0.2 |
| tva_rate | taux | 0.2 | 0.2 | 0.2 | 0.2 | 0.2 | 0.2 | 0.2 | 0.2 | 0.2 | 0.2 |

- Calendrier, Programme RN Le Pen 2027, `depenses_publiques.credits_etat` : montant fixé pour chaque année, 2028 : 3, 2029 : 3.8, 2030 : 4.6, 2031 : 5.4, 2032 : 6 (valeurs)
- Calendrier, Programme RN Le Pen 2027, `prestations_menages.solidarite` : montant fixé pour chaque année, 2028 : -15, 2029 : -29, 2030 : -29, 2031 : -29, 2032 : -29 (valeurs)
- Calendrier, Programme RN Le Pen 2027, `recherche_publique.budget` : montant fixé pour chaque année, 2028 : 11.87, 2029 : 14.3, 2030 : 16.75, 2031 : 19.61, 2032 : 20.15 (valeurs)
- Calendrier, Programme LFI Mélenchon 2027, `depenses_publiques.credits_etat` : montant fixé pour chaque année, 2028 : 17.12, 2029 : 19.64, 2030 : 22.15, 2031 : 24.67, 2032 : 27.19 (valeurs)
- Calendrier, Programme LFI Mélenchon 2027, `recette_exceptionnelle.montant` : une seule année, 2028 (annee)
- Calendrier, Programme LFI Mélenchon 2027, `recherche_publique.budget` : montant fixé pour chaque année, 2028 : 14.61, 2029 : 19.77, 2030 : 24.95, 2031 : 30.55, 2032 : 36.16 (valeurs)
- Calendrier, Programme LFI Mélenchon 2027, `transferts_etranger.montant` : montant fixé pour chaque année, 2028 : 2.03, 2029 : 4.05, 2030 : 6.08, 2031 : 8.1, 2032 : 10.13 (valeurs)
- Calendrier, Programme Renaissance Attal 2027, `chomage_alloc.montant` : montée progressive jusqu'à la fin du mandat (rampe)
- Calendrier, Programme Renaissance Attal 2027, `collectivites.dotation` : montant fixé pour chaque année, 2028 : 111.6, 2029 : 108.6, 2030 : 105.6, 2031 : 102.6, 2032 : 99.6 (valeurs)
- Calendrier, Programme Renaissance Attal 2027, `depenses_publiques.credits_etat` : montant fixé pour chaque année, 2028 : -19.3077, 2029 : -24.8077, 2030 : -30.3077, 2031 : -35.8077, 2032 : -41.3077 (valeurs)
- Calendrier, Programme Renaissance Attal 2027, `education.budget` : montée progressive jusqu'à la fin du mandat (rampe)
- Calendrier, Programme Renaissance Attal 2027, `impots_production.montant` : montée progressive jusqu'à la fin du mandat (rampe)
- Calendrier, Programme Renaissance Attal 2027, `prestations_indexation.taux_indexation` : une seule année, 2028 (annee)
- Calendrier, Programme Renaissance Attal 2027, `prestations_menages.pensions` : montant fixé pour chaque année, 2028 : 0, 2029 : -2, 2030 : -4, 2031 : -6, 2032 : -8 (valeurs)
- Calendrier, Programme Renaissance Attal 2027, `prestations_menages.solidarite` : montant fixé pour chaque année, 2028 : 0, 2029 : -2, 2030 : -4, 2031 : -6, 2032 : -8 (valeurs)
- Calendrier, Programme Renaissance Attal 2027, `retraites.indexation` : une seule année, 2028 (annee)
- Calendrier, Programme Horizons Philippe 2027, `education.salaires` : montée progressive jusqu'à la fin du mandat (rampe)
- Calendrier, Programme Horizons Philippe 2027, `impots_production.montant` : montée progressive jusqu'à la fin du mandat (rampe)
- Calendrier, Programme Horizons Philippe 2027, `niches_fiscales_tge.montant` : montée progressive jusqu'à la fin du mandat (rampe)
- Calendrier, Programme Horizons Philippe 2027, `subventions_tge.montant` : montée progressive jusqu'à la fin du mandat (rampe)
- Calendrier, Programme LR Retailleau 2027, `chomage_alloc.montant` : montée progressive jusqu'à la fin du mandat (rampe)
- Calendrier, Programme LR Retailleau 2027, `collectivites.dotation` : montée progressive jusqu'à la fin du mandat (rampe)
- Calendrier, Programme LR Retailleau 2027, `cotisations_patronales.taux` : valeur fixée pour chaque année, 2028 : 0.261576, 2029 : 0.259632, 2030 : 0.257688, 2031 : 0.255744, 2032 : 0.2538 (valeurs)
- Calendrier, Programme LR Retailleau 2027, `cotisations_salariales.montant_md` : montant fixé pour chaque année, 2028 : 3, 2029 : 6, 2030 : 9, 2031 : 12, 2032 : 15 (valeurs)
- Calendrier, Programme LR Retailleau 2027, `depenses_publiques.credits_etat` : montée progressive jusqu'à la fin du mandat (rampe)
- Calendrier, Programme LR Retailleau 2027, `depenses_publiques.ondam` : montée progressive jusqu'à la fin du mandat (rampe)
- Calendrier, Programme LR Retailleau 2027, `education.budget` : montée progressive jusqu'à la fin du mandat (rampe)
- Calendrier, Programme LR Retailleau 2027, `impots_production.montant` : montant fixé pour chaque année, 2028 : 94, 2029 : 91, 2030 : 88, 2031 : 85, 2032 : 82 (valeurs)
- Calendrier, Programme LR Retailleau 2027, `niches_fiscales_tge.montant` : montée progressive jusqu'à la fin du mandat (rampe)
- Calendrier, Programme LR Retailleau 2027, `prestations_menages.pensions` : montée progressive jusqu'à la fin du mandat (rampe)
- Calendrier, Programme LR Retailleau 2027, `prestations_menages.solidarite` : montée progressive jusqu'à la fin du mandat (rampe)
- Calendrier, Programme LR Retailleau 2027, `subventions_tge.montant` : montée progressive jusqu'à la fin du mandat (rampe)
- Calendrier, Programme LR Retailleau 2027, `transferts_etranger.montant` : montée progressive jusqu'à la fin du mandat (rampe)
- Calendrier, Programme PS 2027, `collectivites.dotation` : montée progressive jusqu'à la fin du mandat (rampe)
- Calendrier, Programme PS 2027, `depenses_publiques.ondam` : montée progressive jusqu'à la fin du mandat (rampe)
- Calendrier, Programme PS 2027, `recette_exceptionnelle.montant` : une seule année, 2028 (annee)
- Calendrier, Programme PS 2027, `recherche_publique.budget` : montant fixé pour chaque année, 2028 : 12.09, 2029 : 14.74, 2030 : 17.4, 2031 : 17.87, 2032 : 18.37 (valeurs)
- Calendrier, Programme PS 2027, `sante.prevention_budget` : montée progressive jusqu'à la fin du mandat (rampe)
- Calendrier, Programme PS 2027, `transferts_etranger.montant` : montant fixé pour chaque année, 2028 : 2.03, 2029 : 4.05, 2030 : 6.08, 2031 : 8.1, 2032 : 10.13 (valeurs)
- Calendrier, Programme Les Écologistes Tondelier 2027, `cotisations_patronales.taux` : montée progressive jusqu'à la fin du mandat (rampe)
- Calendrier, Programme Les Écologistes Tondelier 2027, `depenses_publiques.credits_etat` : montée progressive jusqu'à la fin du mandat (rampe)
- Calendrier, Programme Les Écologistes Tondelier 2027, `education.salaires` : montée progressive jusqu'à la fin du mandat (rampe)
- Calendrier, Programme Les Écologistes Tondelier 2027, `prestations_menages.solidarite` : montée progressive jusqu'à la fin du mandat (rampe)
- Calendrier, Programme Les Écologistes Tondelier 2027, `transferts_etranger.montant` : montant fixé pour chaque année, 2028 : 2.03, 2029 : 4.05, 2030 : 6.08, 2031 : 8.1, 2032 : 10.13 (valeurs)
- Calendrier, Programme Les Écologistes Tondelier 2027, `transition_ecologique.investissement` : montée progressive jusqu'à la fin du mandat (rampe)
- Calendrier, Programme Nouvelle Énergie Lisnard 2027, `cotisations_salariales.montant_md` : montant fixé pour chaque année, 2028 : 5.76, 2029 : 11.26, 2030 : 16.44, 2031 : 21.45, 2032 : 27.03 (valeurs)
- Calendrier, Programme Nouvelle Énergie Lisnard 2027, `education.salaires` : montée progressive jusqu'à la fin du mandat (rampe)
- Calendrier, Programme Nouvelle Énergie Lisnard 2027, `impots_production.montant` : montant fixé pour chaque année, 2028 : 95.08, 2029 : 93.25, 2030 : 91.52, 2031 : 89.85, 2032 : 87.99 (valeurs)
- Calendrier, Programme Nouvelle Énergie Lisnard 2027, `prestations_menages.solidarite` : montée progressive jusqu'à la fin du mandat (rampe)
<!-- SCENARIO_PARAMS:END -->

---

## Note méthodologique

Le simulateur repose sur une chaîne déterministe **53 curseurs (sliders) → 36 mesures → 33 handlers** : les réglages de l'interface sont convertis en mesures normalisées, elles-mêmes appliquées par des handlers de calcul qui produisent la trajectoire budgétaire 2025-2035. Le registre exhaustif de cette chaîne (dimension sliders incluse) est documenté dans [`docs/MEASURE_REGISTRY.md`](MEASURE_REGISTRY.md).

Le moteur applique des multiplicateurs budgétaires différenciés par mesure (investissement, transferts, prélèvements, coupes de dépenses) et un profil temporel de décroissance lui-même différencié, ainsi que des effets d'offre dynamiques de l'investissement productif (le retour fiscal propre de la transition a été retiré au lot 2 : il comptait deux fois les recettes de l'activité induite). Le détail des calibrations et des sources académiques sous-jacentes relève de la documentation technique du moteur ; ce document ne porte que sur les scénarios et leurs paramètres d'entrée.

---

*Outil citoyen indépendant — document évolutif. Contact : contact@francebudget.fr*
