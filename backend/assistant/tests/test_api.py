import json

import groq
import httpx
import pytest
from rest_framework.test import APIClient

from assistant import rag

from .conftest import URL

pytestmark = pytest.mark.django_db

QUESTION = "Le système crédite combien de jours de congé administratif annuel ?"
REQUETE = httpx.Request('POST', 'https://groq.test')


def _erreur_http(classe, statut):
    return classe('détail interne', response=httpx.Response(statut, request=REQUETE), body=None)


def test_sans_jwt_refuse(index_rempli, faux_groq):
    assert APIClient().post(URL, {'question': QUESTION}).status_code == 401
    assert faux_groq.appels == []


@pytest.mark.parametrize('role', ['EMPLOYE', 'CHEF_SERVICE', 'RH', 'ADMIN'])
def test_tous_les_roles(role, client_jwt, index_rempli, faux_groq, settings):
    settings.ASSISTANT_SCORE_THRESHOLD = 0.5
    reponse = client_jwt(role).post(URL, {'question': QUESTION})
    assert reponse.status_code == 200
    data = reponse.json()
    assert data['answered'] is True and data['answer'] == faux_groq.reponse
    source, = data['sources']
    assert (source['ref'], source['source'], source['page']) == (1, 'regles.pdf', 1)
    assert source['extrait'].startswith('RG1')


@pytest.mark.parametrize('question', ['', 'ab', '   a   ', 'x' * 501, None])
def test_question_invalide(question, client_jwt, index_rempli, faux_groq):
    reponse = client_jwt().post(URL, {'question': question}, format='json')
    assert reponse.status_code == 400 and 'question' in reponse.json()
    assert faux_groq.appels == []


def test_hors_sujet_sans_appel_au_llm(client_jwt, index_rempli, faux_groq):
    reponse = client_jwt().post(URL, {'question': "Recette du couscous aux légumes ?"})
    assert reponse.status_code == 200
    assert reponse.json() == {
        'answer': "Je n'ai pas trouvé cette information dans les textes",
        'answered': False, 'sources': []}
    assert faux_groq.appels == []


def test_refus_du_llm_sans_sources(client_jwt, index_rempli, faux_groq, settings):
    settings.ASSISTANT_SCORE_THRESHOLD = 0.0
    faux_groq.reponse = "Je n’ai pas trouvé cette information dans les textes."
    data = client_jwt().post(URL, {'question': QUESTION}).json()
    assert data == {'answer': rag.SANS_REPONSE, 'answered': False, 'sources': []}


def test_rien_de_personnel_envoye_a_groq(client_jwt, index_rempli, faux_groq, settings):
    settings.ASSISTANT_SCORE_THRESHOLD = 0.0
    client_jwt('CHEF_SERVICE').post(URL, {'question': QUESTION})
    appel, = faux_groq.appels
    assert set(appel) == {'model', 'messages', 'temperature', 'max_completion_tokens'}
    assert appel['temperature'] == 0
    envoye = json.dumps(appel, ensure_ascii=False).lower()
    assert QUESTION.lower() in envoye
    for prive in ('prenomsecret', 'nomsecret', 'secret.test', 'agent-chef', 'chef_service', 'emp-0'):
        assert prive not in envoye


def test_index_vide(client_jwt, faux_groq):
    reponse = client_jwt().post(URL, {'question': QUESTION})
    assert reponse.status_code == 503 and reponse.json()['code'] == 'index_vide'


def test_cle_absente(client_jwt, index_rempli, settings):
    settings.GROQ_API_KEY = ''
    settings.ASSISTANT_SCORE_THRESHOLD = 0.0
    reponse = client_jwt().post(URL, {'question': QUESTION})
    assert reponse.status_code == 503 and reponse.json()['code'] == 'cle_absente'


@pytest.mark.parametrize('erreur, statut, code', [
    (_erreur_http(groq.RateLimitError, 429), 429, 'limite_atteinte'),
    (_erreur_http(groq.AuthenticationError, 401), 503, 'cle_absente'),
    (_erreur_http(groq.InternalServerError, 500), 502, 'llm_indisponible'),
    (groq.APIConnectionError(request=REQUETE), 502, 'llm_indisponible'),
    (groq.APITimeoutError(request=REQUETE), 502, 'llm_indisponible'),
])
def test_erreurs_groq(erreur, statut, code, client_jwt, index_rempli, faux_groq, settings):
    settings.ASSISTANT_SCORE_THRESHOLD = 0.0
    faux_groq.erreur = erreur
    reponse = client_jwt().post(URL, {'question': QUESTION})
    assert reponse.status_code == statut and reponse.json()['code'] == code
    assert 'détail interne' not in reponse.content.decode()


def test_limite_de_questions_par_utilisateur(client_jwt, index_rempli, faux_groq):
    employe, chef = client_jwt(), client_jwt('CHEF_SERVICE')
    codes = [employe.post(URL, {'question': QUESTION}).status_code for _ in range(11)]
    assert 429 not in codes[:10] and codes[10] == 429
    assert chef.post(URL, {'question': QUESTION}).status_code == 200   # les autres ne sont pas bloqués


def test_citations():
    assert rag.normaliser_reponse("**Oui** 【2†L1】 et [1, 3].") == "Oui [2] et [1] [3]."
    assert rag.citations("a [2] b [9] c [1] [2]", 4) == [1, 2]


def test_rafraichissement_du_jeton(creer_utilisateur):
    from rest_framework_simplejwt.tokens import RefreshToken
    jeton = RefreshToken.for_user(creer_utilisateur())
    reponse = APIClient().post('/api/auth/refresh/', {'refresh': str(jeton)})
    assert reponse.status_code == 200 and reponse.json()['access']
