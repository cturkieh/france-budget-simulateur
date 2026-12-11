"""Montants annoncés sans détail par mesure, rangés par nous faute de partage écrit (règle d'encodage n° 5 de
METHODOLOGIE, « montant et objet écrits, partage inconnu ») : ce que change un autre rangement est recalculé ici et
cherché tel quel dans `docs/SCENARIOS_POLITIQUES.md` (une phrase par montant, le même gabarit pour tous) et dans la
limite 54 de METHODOLOGIE (nombre de montants, fourchettes, rangs).

Protocole, le même pour chaque montant : contrat du site (dix ans, début 2028, calendriers du scénario), les neuf autres
scénarios tels qu'encodés ; le montant porté EN ENTIER sur chacun des autres postes que l'objet écrit par la source
laisse possibles ; dette : colonne publiée `Dette/PIB %`, écarts = différences des valeurs publiées, rang 1 = la dette
la plus basse (ex aequo quand deux valeurs publiées sont égales). Un poste qui ne peut pas porter le montant entier dans
le simulateur (assiette ou curseur trop petits) est dit impossible, sans mesure ; un montant dont l'objet ne laisse
qu'un poste porte « pas d'autre poste nommé par la source ». Sans le fichier des scénarios du site, le module est sauté
(comme tests/test_dettes_proches_2032.py).
"""
import copy
import json
import os
import pathlib

import pytest

from budget_simulator.simulator import BudgetSimulatorV45

_RACINE = pathlib.Path(__file__).resolve().parent.parent
SCENARIOS_POLITIQUES = _RACINE / 'docs' / 'SCENARIOS_POLITIQUES.md'
METHODO = _RACINE / 'docs' / 'METHODOLOGIE.md'
DEBUT = 2028
MANDAT = [2028, 2029, 2030, 2031, 2032]


def rampe_en_valeurs(montant, ajout):
    """Calendrier « valeurs » d'un montant monté d'un cinquième par an de 2028 à 2032 (calendrier « rampe », référence
    nulle), plus `ajout` {année: Md€} : sert à porter un autre montant sur le même curseur sans changer la rampe
    (contrôle au bit : test_la_rampe_reecrite_en_valeurs_rend_le_scenario)."""
    return {'forme': 'valeurs', 'valeurs': {str(a): round(montant * (i + 1) / 5 + ajout.get(a, 0.0), 10)
                                            for i, a in enumerate(MANDAT)}}


ECO_RN = {2028: -15.0, 2029: -29.0, 2030: -29.0, 2031: -29.0, 2032: -29.0}
# Crédits du programme du RN, montant fixé pour chaque année par la fiche (Outre-mer, octroi de mer, pompiers :
# calendrier « valeurs » du site depuis le 11/12/2026) ; l'autre rangement y ajoute les économies, année par année.
PROGRAMME_RN = {2028: 3.0, 2029: 3.8, 2030: 4.6, 2031: 5.4, 2032: 6.0}
CREDITS_RN = {'forme': 'valeurs', 'valeurs': {str(a): round(PROGRAMME_RN[a] + ECO_RN[a], 10) for a in MANDAT}}
CREDITS_PS = rampe_en_valeurs(-7.5, {a: 2.6 for a in MANDAT})
# Renaissance (fiche du 11/12/2026) : crédits, dotation, pensions et prestations de solidarité en calendrier « valeurs » ;
# l'autre rangement des collectivités porte, chaque année, la baisse de la dotation sous le droit (116,6 Md€) sur les
# crédits ; ceux du frein aux prestations sociales (16 Md€, à parts égales : 8 sur chaque poste) le portent en entier
# sur un seul poste, chaque année le double de la part de la fiche.
DOTATION_DROIT = 116.6
CREDITS_REN = {2028: -19.3077, 2029: -24.8077, 2030: -30.3077, 2031: -35.8077, 2032: -41.3077}
DOTATION_REN = {2028: 111.6, 2029: 108.6, 2030: 105.6, 2031: 102.6, 2032: 99.6}
FREIN_REN = {str(a): v for a, v in zip(MANDAT, (0.0, -2.0, -4.0, -6.0, -8.0))}
FREIN_REN_TOUT = {'forme': 'valeurs', 'valeurs': {a: 2 * v for a, v in FREIN_REN.items()}}
CREDITS_REN_TOUT = {'forme': 'valeurs', 'valeurs': {
    str(a): round(CREDITS_REN[a] - (DOTATION_DROIT - DOTATION_REN[a]), 4) for a in MANDAT}}

# Un montant rangé par nous : scénario, nom sur la fiche, objet (mots de la source), rangement retenu, autres
# rangements. Un autre rangement : (libellé, paramètres changés {(levier, paramètre): valeur, None = retiré},
# calendriers changés {clé: profil, None = retiré}, raison quand le simulateur ne peut pas porter le montant entier).
CAS = [
    dict(sid='rn_2027', nom='RN',
         objet="économies « immigration et priorité nationale », 15 Md€ en 2028 puis 29 Md€ par an",
         poste='en baisse des prestations de solidarité versées aux ménages',
         autres=[
             ("tout en crédits des ministères et des opérateurs",
              {('depenses_publiques', 'credits_etat'): CREDITS_RN['valeurs']['2032'],
               ('prestations_menages', 'solidarite'): None},
              {'depenses_publiques.credits_etat': CREDITS_RN, 'prestations_menages.solidarite': None}, None),
         ]),
    dict(sid='horizons_2027', nom='Horizons',
         objet="50 Md€ d'« aides publiques improductives » en moins",
         poste="en niches fiscales et subventions des grandes entreprises, au prorata de ce que le simulateur compte "
               "de chacune (57 et 33 Md€)",
         autres=[
             ("tout en niches fiscales", {('niches_fiscales_tge', 'montant'): 7.0, ('subventions_tge', 'montant'): None},
              {'subventions_tge.montant': None}, None),
             ("tout en subventions", None, None, "le simulateur ne compte que 33 Md€ de subventions"),
         ]),
    dict(sid='lfi_2027', nom='LFI',
         objet="22 Md€ d'exonérations supprimées",
         poste="en niches fiscales et niches sociales des grandes entreprises, au prorata de ce que le simulateur "
               "compte de chacune (57 et 68 Md€)",
         autres=[
             ("tout en niches fiscales", {('niches_fiscales_tge', 'montant'): 35.0,
                                          ('niches_sociales_tge', 'montant'): None}, {}, None),
             ("tout en niches sociales", {('niches_fiscales_tge', 'montant'): None,
                                          ('niches_sociales_tge', 'montant'): 46.0}, {}, None),
         ]),
    # Renaissance, livret « Prenons un temps d'avance » du 02/12/2026 (fiche du 11/12/2026) : quatre montants rangés.
    dict(sid='renaissance_2027', nom='Renaissance',
         objet="« maîtrise de la dépense publique locale », 5 Md€, et « fin des doublons administratifs et "
               "simplification du mille-feuille territorial », 12 Md€, soit 17 Md€ en 2032",
         poste='en dotations aux collectivités',
         autres=[
             # La baisse de la dotation (5 Md€ en 2028, puis 3 de plus par an) passe, année par année, sur les crédits
             # du programme, eux-mêmes en calendrier « valeurs » (contrôle : test_les_postes_de_renaissance_...).
             ("tout en crédits des ministères et des opérateurs",
              {('collectivites', 'dotation'): DOTATION_DROIT,
               ('depenses_publiques', 'credits_etat'): CREDITS_REN_TOUT['valeurs']['2032']},
              {'collectivites.dotation': None, 'depenses_publiques.credits_etat': CREDITS_REN_TOUT}, None),
         ]),
    dict(sid='renaissance_2027', nom='Renaissance',
         objet="« frein à la progression des dépenses sociales et des prestations sociales », 16 Md€",
         poste='à parts égales, 8 Md€ de pensions de retraite et 8 Md€ de prestations de solidarité versées aux '
               'ménages',
         autres=[
             ("tout en prestations de solidarité",
              {('prestations_menages', 'solidarite'): -16.0, ('prestations_menages', 'pensions'): None},
              {'prestations_menages.solidarite': FREIN_REN_TOUT, 'prestations_menages.pensions': None}, None),
             ("tout en pensions de retraite",
              {('prestations_menages', 'solidarite'): None, ('prestations_menages', 'pensions'): -16.0},
              {'prestations_menages.solidarite': None, 'prestations_menages.pensions': FREIN_REN_TOUT}, None),
         ]),
    dict(sid='renaissance_2027', nom='Renaissance',
         objet="« améliorer l'efficacité de la dépense de santé », 5 Md€ dès 2028 puis 15 Md€, soit 20 Md€ en 2032",
         poste="en efficience de l'hôpital, des soins de ville, de la prévention et de l'organisation des soins",
         autres=[
             ("tout en dépenses d'assurance maladie", None, None,
              "le curseur des dépenses d'assurance maladie s'arrête à 10 Md€ d'économies par an, dont 6 déjà comptés"),
         ]),
    dict(sid='renaissance_2027', nom='Renaissance',
         objet="« lutter contre les fraudes sociales et fiscales », 8 Md€",
         poste='à parts égales, 4 Md€ de fraude fiscale et 4 Md€ de fraude sociale',
         autres=[
             # Rendement du simulateur : 30 Md€ × 0,68 par point d'effort sur la fraude fiscale, 3 × 8,75 Md€ × 0,70
             # sur la fraude sociale (mêmes coefficients que la fiche) ; base : efforts du budget voté.
             ("tout en fraude fiscale", {('fraude_fiscale', 'effort'): 0.5322, ('fraude_sociale', 'effort'): 0.1},
              {}, None),
             ("tout en fraude sociale", {('fraude_fiscale', 'effort'): 0.14, ('fraude_sociale', 'effort'): 0.5354},
              {}, None),
         ]),
    dict(sid='ps_2027', nom='PS',
         objet="« plus de 7,5 Mds € » d'économies par la suppression des doublons entre l'État et les collectivités, "
               "lus comme 7,5 Md€ par an",
         poste='en dotations aux collectivités',
         autres=[
             # La baisse de la dotation monte d'un cinquième par an (calendrier « rampe ») ; portée sur les crédits,
             # elle garde ce rythme, à côté des 2,6 Md€ de crédits du programme comptés chaque année.
             ("tout en crédits des ministères et des opérateurs",
              {('collectivites', 'dotation'): 116.6,
               ('depenses_publiques', 'credits_etat'): CREDITS_PS['valeurs']['2032']},
              {'collectivites.dotation': None, 'depenses_publiques.credits_etat': CREDITS_PS}, None),
         ]),
    dict(sid='ps_2027', nom='PS',
         objet="200 Md€ d'argent public « sur la durée du quinquennat », soit 40 Md€ par an",
         poste="pour moitié en prestations de solidarité versées aux ménages, pour moitié en investissement de la "
               "transition écologique",
         autres=[
             ("tout en investissement de la transition écologique",
              {('transition_ecologique', 'investissement'): 40.0, ('prestations_menages', 'solidarite'): None},
              {}, None),
             ("tout en prestations de solidarité", None, None,
              "le curseur des prestations de solidarité s'arrête à 30 Md€ par an"),
         ]),
]
NOMBRES = {0: 'aucun', 1: 'un', 2: 'deux', 3: 'trois', 4: 'quatre', 5: 'cinq', 6: 'six', 7: 'sept', 8: 'huit',
           9: 'neuf'}


def scenarios_du_site():
    env = (os.environ.get('BUDGETLAB_SCENARIOS_JSON') or '').strip()
    for chemin in ([pathlib.Path(env)] if env else []) + [
            _RACINE / '..' / '..' / 'frontend-react' / 'src' / 'data' / 'scenarios.json']:
        if chemin.exists():
            return json.loads(chemin.read_text(encoding='utf-8'))
    return None


def variante(sc, mesures, profils):
    sc = copy.deepcopy(sc)
    m, p = sc['apiMeasures'], sc.setdefault('profils', {})
    for (levier, param), valeur in mesures.items():
        if valeur is None:
            m[levier].pop(param)
            if not m[levier]:
                m.pop(levier)
        else:
            m.setdefault(levier, {})[param] = valeur
    for cle, profil in profils.items():
        if profil is None:
            p.pop(cle, None)
        else:
            p[cle] = profil
    return sc


def simuler(sc):
    kw = dict(periods=10, mesures=copy.deepcopy(sc['apiMeasures']), annee_debut=DEBUT)
    if sc.get('profils'):
        kw['profils'] = copy.deepcopy(sc['profils'])
    df, _, rep = BudgetSimulatorV45(**kw).simulate()
    d = df.set_index('Année')
    return dict(publiee={a: float(d.loc[a, 'Dette/PIB %']) for a in (2032, 2035)},
                deficit32=float(d.loc[2032, 'Déficit/PIB %']), valid=bool(rep.get('valid')),
                corrections=rep.get('corrections') or [], ecretes=rep.get('leviers_ecretes') or [],
                brut=df.to_json())


def rang(resultats, sid, r, an=2032):
    """(rang, ex aequo) du résultat `r` mis à la place de `sid` parmi les dix, sur la dette publiée."""
    autres = [x['publiee'][an] for s, x in resultats.items() if s != sid]
    return 1 + sum(1 for v in autres if v < r['publiee'][an]), r['publiee'][an] in autres


def fr(x, d=2, signe=False):
    t = f'{x:+.{d}f}' if signe else f'{x:.{d}f}'
    return t.replace('-', '−').replace('.', ',')


def rang_texte(rg):
    r, ex_aequo = rg
    return ('1ᵉʳ' if r == 1 else f'{r}ᵉ') + (' ex aequo' if ex_aequo else '')


def mesures_des_rangements(scenarios):
    """Résultats des dix scénarios et, par cas, [(libellé, résultat ou None, raison)]."""
    base = {sid: simuler(sc) for sid, sc in scenarios.items()}
    out = {}
    for i, cas in enumerate(CAS):
        out[i] = [(libelle, None if raison else simuler(variante(scenarios[cas['sid']], mesures, profils)), raison)
                  for libelle, mesures, profils, raison in cas['autres']]
    return base, out


def phrase(cas, base, lignes):
    """Phrase-gabarit de la fiche, la même pour tous les montants."""
    tete = (f"- **{cas['nom']}** : montant annoncé sans détail par mesure ({cas['objet']}) ; rangé, faute de "
            f"précision, {cas['poste']} ; ")
    if not lignes:
        return tete + "pas d'autre poste nommé par la source."
    b = base[cas['sid']]
    r0 = rang(base, cas['sid'], b)
    morceaux = []
    for libelle, r, raison in lignes:
        if raison:
            morceaux.append(f"avec un autre rangement ({libelle}), impossible dans le simulateur ({raison})")
            continue
        rv = rang(base, cas['sid'], r)
        classement = rang_texte(rv) + (f" au lieu de {rang_texte(r0)}" if rv != r0 else ", inchangé")
        # Valeurs publiées égales : « inchangée », jamais « 141,11 au lieu de 141,11 » (relecture du 11/12/2026).
        dette = (f"dette 2032 inchangée, {fr(b['publiee'][2032])}" if fr(r['publiee'][2032]) == fr(b['publiee'][2032])
                 else f"dette 2032 {fr(r['publiee'][2032])} au lieu de {fr(b['publiee'][2032])}")
        morceaux.append(f"avec un autre rangement ({libelle}), {dette} ({classement})")
    return tete + ' ; '.join(morceaux) + '.'


def limite_54(base, mesures):
    """Fragments de la limite 54 : nombre de montants, fourchettes des écarts (valeurs publiées), rangs."""
    ecarts = {2032: [], 2035: []}
    places, sans_autre_poste, impossibles = [], 0, 0
    for i, cas in enumerate(CAS):
        b = base[cas['sid']]
        r0 = rang(base, cas['sid'], b)[0]
        if not mesures[i]:
            sans_autre_poste += 1
        bouge = 0
        for _, r, raison in mesures[i]:
            if raison:
                impossibles += 1
                continue
            for an in (2032, 2035):
                ecarts[an].append(round(r['publiee'][an] - b['publiee'][an], 2))
            bouge = max(bouge, abs(rang(base, cas['sid'], r)[0] - r0))
        if bouge:
            places.append(bouge)
    frag = [f"{NOMBRES[len(CAS)]} montants",
            f"de {fr(min(ecarts[2032]), 2, True)} à {fr(max(ecarts[2032]), 2, True)} point en 2032",
            f"de {fr(min(ecarts[2035]), 2, True)} à {fr(max(ecarts[2035]), 2, True)} point en 2035",
            f"le rang de dette 2032 change pour {NOMBRES[len(places)]} d'entre eux, "
            + (f"d'{NOMBRES[min(places)]} à {NOMBRES[max(places)]} places" if len(set(places)) > 1
               else f"de {NOMBRES[places[0]]} place" + ('s' if places[0] > 1 else '')),
            f"pour {NOMBRES[impossibles]}, porter le montant entier sur un autre poste est impossible dans le simulateur"]
    if sans_autre_poste:
        frag.append(f"pour {NOMBRES[sans_autre_poste]}, la source ne nomme pas d'autre poste")
    return frag


@pytest.fixture(scope='module')
def scenarios():
    sc = scenarios_du_site()
    if sc is None:
        pytest.skip('scenarios.json introuvable (fork moteur public seul)')
    return sc


@pytest.fixture(scope='module')
def mesures(scenarios):
    return mesures_des_rangements(scenarios)


def test_les_credits_du_rn_sont_ceux_de_la_fiche(scenarios):
    """Contrôle du calendrier « valeurs » du RN ci-dessus : les crédits auxquels l'autre rangement ajoute les
    économies sont, année par année, ceux que le site encode (sinon la variante changerait aussi le programme)."""
    sc = scenarios['rn_2027']
    assert sc['apiMeasures']['depenses_publiques']['credits_etat'] == PROGRAMME_RN[2032]
    assert sc['profils']['depenses_publiques.credits_etat'] == {
        'forme': 'valeurs', 'valeurs': {str(a): PROGRAMME_RN[a] for a in MANDAT}}


def test_les_postes_de_renaissance_sont_ceux_de_la_fiche(scenarios):
    """Contrôle des calendriers « valeurs » de Renaissance ci-dessus : crédits, dotation, pensions, prestations de
    solidarité et efforts contre la fraude sont, année par année, ceux que le site encode, et la dotation du droit est celle du budget
    voté (sinon un autre rangement changerait aussi le reste du programme)."""
    sc, plf = scenarios['renaissance_2027'], scenarios['plf_2026']['apiMeasures']
    assert plf['collectivites']['dotation'] == DOTATION_DROIT
    m, p = sc['apiMeasures'], sc['profils']
    assert m['depenses_publiques']['credits_etat'] == CREDITS_REN[2032]
    assert p['depenses_publiques.credits_etat'] == {'forme': 'valeurs', 'valeurs': {str(a): CREDITS_REN[a] for a in MANDAT}}
    assert m['collectivites']['dotation'] == DOTATION_REN[2032]
    assert p['collectivites.dotation'] == {'forme': 'valeurs', 'valeurs': {str(a): DOTATION_REN[a] for a in MANDAT}}
    assert m['prestations_menages'] == {'solidarite': -8, 'pensions': -8}
    for poste in ('solidarite', 'pensions'):
        assert p[f'prestations_menages.{poste}'] == {'forme': 'valeurs', 'valeurs': FREIN_REN}
    assert (plf['fraude_fiscale']['effort'], plf['fraude_sociale']['effort']) == (0.14, 0.1)
    assert m['fraude_fiscale']['effort'] == round(0.14 + 4 / (30 * 0.68), 4)
    assert m['fraude_sociale']['effort'] == round(0.1 + 4 / (3 * 8.75 * 0.70), 4)
    assert round(0.14 + 8 / (30 * 0.68), 4) == 0.5322 and round(0.1 + 8 / (3 * 8.75 * 0.70), 4) == 0.5354
    assert m['depenses_publiques']['ondam'] == -6


def test_la_rampe_reecrite_en_valeurs_rend_le_scenario(scenarios):
    """Contrôle du calendrier « valeurs » du PS ci-dessus : le scénario réécrit sans changer de montant est identique
    au bit (les 2,6 Md€ de crédits comptés chaque année)."""
    sc = scenarios['ps_2027']
    assert sc['apiMeasures']['depenses_publiques']['credits_etat'] == 2.6
    reecrit = variante(sc, {}, {'depenses_publiques.credits_etat': rampe_en_valeurs(0.0, {a: 2.6 for a in MANDAT})})
    assert simuler(reecrit)['brut'] == simuler(sc)['brut']


def test_chaque_rangement_mesure_est_valide(mesures):
    """Chaque autre rangement mesuré est un résultat valide, sans correction ni levier écrêté : le montant tient en
    entier sur le poste (sinon il est dit impossible, sans mesure)."""
    _, out = mesures
    for i, lignes in out.items():
        for libelle, r, raison in lignes:
            if not raison:
                assert r['valid'] and not r['corrections'] and not r['ecretes'], (CAS[i]['sid'], libelle, r)


def test_phrases_des_fiches_publiees(mesures):
    base, out = mesures
    texte = ' '.join(SCENARIOS_POLITIQUES.read_text(encoding='utf-8').split())
    absentes = [p for p in (phrase(cas, base, out[i]) for i, cas in enumerate(CAS)) if ' '.join(p.split()) not in texte]
    assert not absentes, 'SCENARIOS_POLITIQUES ne publie plus la mesure :\n' + '\n'.join(absentes)


def test_limite_54_publiee(mesures):
    base, out = mesures
    texte = ' '.join(METHODO.read_text(encoding='utf-8').split())
    debut = texte.index('54. **Rangement')
    limite = texte[debut:texte.index('55. **', debut)]
    absents = [f for f in limite_54(base, out) if f not in limite]
    assert not absents, 'Limite 54 à réaligner :\n' + '\n'.join(absents)
