"""Un justificatif n'est lisible que par l'agent, son chef et le RH général ou l'admin."""
import pytest
from django.core.files.uploadedfile import SimpleUploadedFile
from rest_framework.test import APIClient

from conges.models import DemandeConge

from .test_securite import FUTUR, client, m  # noqa: F401 (m est une fixture)

pytestmark = pytest.mark.django_db
PDF = b'%PDF-1.4 certificat confidentiel'
PNG = b'\x89PNG\r\n\x1a\n' + b'0' * 20


@pytest.fixture(autouse=True)
def dossier_temporaire(settings, tmp_path):
    settings.MEDIA_ROOT = tmp_path


@pytest.fixture
def demande(m):  # noqa: F811
    d = m.demande(m.employe)
    d.piece_jointe.save('certificat.pdf', SimpleUploadedFile('certificat.pdf', PDF))
    return d


def url(d):
    return f'/api/demandes/{d.id}/justificatif/'


@pytest.mark.parametrize('qui, statut', [
    ('employe', 200), ('chef', 200), ('rh', 200), ('admin', 200),
    ('collegue', 404), ('agent_rh', 404),
])
def test_acces_selon_le_role(m, demande, qui, statut):  # noqa: F811
    r = client(getattr(m, qui)).get(url(demande))
    assert r.status_code == statut
    if statut == 200:
        assert b''.join(r.streaming_content) == PDF
        assert r['Content-Type'] == 'application/pdf'
        assert r['X-Content-Type-Options'] == 'nosniff'
        assert 'no-store' in r['Cache-Control']


def test_acces_sans_connexion_refuse(demande):
    assert APIClient().get(url(demande)).status_code == 401
    assert APIClient().get(f'/media/{demande.piece_jointe.name}').status_code == 404


def test_adresse_directe_jamais_affichee(m, demande):  # noqa: F811
    c = client(m.employe)
    data = c.get(f'/api/demandes/{demande.id}/').json()
    assert data['piece_jointe'] == url(demande)
    assert 'media' not in c.get('/api/demandes/').content.decode()


def test_demande_sans_justificatif_ou_fichier_perdu(m, demande):  # noqa: F811
    c = client(m.employe)
    sans = m.demande(m.employe)
    assert c.get(f'/api/demandes/{sans.id}/').json()['piece_jointe'] is None
    assert c.get(url(sans)).status_code == 404
    demande.piece_jointe.storage.delete(demande.piece_jointe.name)
    assert c.get(url(demande)).status_code == 404


@pytest.mark.parametrize('nom, contenu, statut', [
    ('acte.pdf', PDF, 201),
    ('acte.PNG', PNG, 201),
    ('photo.jpeg', b'\xff\xd8\xff\xe0' + b'0' * 20, 201),
    ('photo.webp', b'RIFF0000WEBP' + b'0' * 20, 201),
    ('virus.exe', b'MZ' + b'0' * 20, 400),
    ('page.html', b'<script>alert(1)</script>', 400),
    ('deguise.pdf', b'<script>alert(1)</script>', 400),
    ('deguise.html', PDF, 400),
    ('gros.pdf', PDF + b'0' * (5 * 1024 * 1024), 400),
], ids=lambda v: v if isinstance(v, str) else '')
def test_controle_du_fichier_envoye(m, nom, contenu, statut):  # noqa: F811
    r = client(m.employe).post('/api/demandes/', {
        'type_conge': m.type.id, 'date_debut': FUTUR, 'date_fin': FUTUR, 'motif': 'Mariage',
        'piece_jointe': SimpleUploadedFile(nom, contenu)}, format='multipart')
    assert r.status_code == statut, r.content
    assert DemandeConge.objects.count() == (1 if statut == 201 else 0)
    if statut == 400:
        assert 'piece_jointe' in r.json()
