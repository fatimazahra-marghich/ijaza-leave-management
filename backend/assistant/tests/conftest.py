import hashlib
import re
from types import SimpleNamespace

import pymupdf
import pytest
from django.core.cache import cache
from rest_framework.test import APIClient

from assistant import index, rag

URL = '/api/assistant/ask/'


def _vecteur(texte):
    """Faux embedding : sac de mots normalisé, sans modèle ni téléchargement."""
    v = [0.0] * 256
    for mot in re.findall(r"\w{4,}", texte.lower()):
        v[int(hashlib.md5(mot.encode()).hexdigest(), 16) % 256] += 1.0
    norme = sum(x * x for x in v) ** 0.5
    if not norme:
        v[0] = norme = 1.0
    return [x / norme for x in v]


@pytest.fixture(autouse=True)
def isolation(settings, tmp_path, monkeypatch):
    """Index temporaire et embeddings simulés : le vrai index n'est jamais touché."""
    settings.ASSISTANT_CHROMA_DIR = tmp_path / 'chroma'
    settings.ASSISTANT_DOCS_DIR = tmp_path / 'docs'
    settings.ASSISTANT_DOCS_DIR.mkdir()
    monkeypatch.setattr(index, '_client', None)
    cache.clear()   # compteurs de limitation des requêtes

    def interdit():
        raise AssertionError("Le vrai modèle ne doit pas être chargé pendant les tests")
    monkeypatch.setattr(index, 'charger_modele', interdit)
    monkeypatch.setattr(index, 'vectoriser_passages', lambda textes: [_vecteur(t) for t in textes])
    monkeypatch.setattr(index, 'vectoriser_question', _vecteur)


class FauxGroq:
    """Remplace le client Groq et garde une trace de chaque appel."""

    def __init__(self):
        self.appels = []
        self.reponse = "Vous avez 22 jours par an [1]."
        self.erreur = None
        self.chat = SimpleNamespace(completions=SimpleNamespace(create=self._create))

    def _create(self, **kwargs):
        self.appels.append(kwargs)
        if self.erreur:
            raise self.erreur
        return SimpleNamespace(
            choices=[SimpleNamespace(message=SimpleNamespace(content=self.reponse))])


@pytest.fixture
def faux_groq(monkeypatch, settings):
    settings.GROQ_API_KEY = 'cle-de-test'
    client = FauxGroq()
    monkeypatch.setattr(rag, 'creer_client', lambda: client)
    return client


@pytest.fixture
def index_rempli():
    textes = [
        "RG1 : Le système crédite 22 jours de congé administratif annuel.",
        "RG13 : Si le solde est insuffisant, la demande est rejetée.",
    ]
    index.reconstruire([
        {"id": f"doc_p{i}_c0", "texte": t, "source": "regles.pdf", "page": i, "index": 0}
        for i, t in enumerate(textes, start=1)
    ])


@pytest.fixture
def creer_utilisateur(django_user_model):
    def _creer(role='EMPLOYE'):
        return django_user_model.objects.create_user(
            username=f'agent-{role}', password='Secret-Test-1', role=role,
            first_name='Prenomsecret', last_name='Nomsecret', email='adresse@secret.test')
    return _creer


@pytest.fixture
def client_jwt(creer_utilisateur):
    """Client authentifié avec un vrai jeton JWT."""
    from rest_framework_simplejwt.tokens import RefreshToken

    def _client(role='EMPLOYE'):
        client = APIClient()
        jeton = RefreshToken.for_user(creer_utilisateur(role)).access_token
        client.credentials(HTTP_AUTHORIZATION=f'Bearer {jeton}')
        return client
    return _client


@pytest.fixture
def creer_pdf_tableau():
    """Crée un PDF contenant un tableau à bordures de deux colonnes."""
    def _creer(chemin, lignes):
        doc = pymupdf.open()
        page = doc.new_page()
        y = 80
        for ref, texte in lignes:
            for x0, x1, contenu in ((60, 120, ref), (120, 540, texte)):
                zone = pymupdf.Rect(x0, y, x1, y + 40)
                page.draw_rect(zone, color=(0, 0, 0))
                assert page.insert_textbox(zone + (4, 4, -4, -2), contenu, fontsize=9) >= 0
            y += 40
        doc.save(chemin)
        doc.close()
        return chemin
    return _creer
