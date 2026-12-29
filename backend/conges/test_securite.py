"""Tests de sécurité : un utilisateur ne peut pas dépasser les droits de son rôle."""
from datetime import date, timedelta

import pytest
from django.contrib.auth import get_user_model
from django.core.cache import cache
from rest_framework.test import APIClient

from conges.models import CorrectionSolde, DemandeConge, EtapeValidation, SoldeConge, TypeConge
from organisation.models import Division, Service

pytestmark = pytest.mark.django_db
User = get_user_model()
FUTUR = date.today() + timedelta(days=30)


def client(utilisateur):
    c = APIClient()
    c.force_authenticate(user=utilisateur)
    return c


@pytest.fixture
def m():
    """Petit organigramme : un service technique, un service RH et un admin."""
    class Monde:
        pass
    m = Monde()
    m.division = Division.objects.create(nom="Division A")
    m.service = Service.objects.create(nom="Technique", code="TECH", division=m.division)
    m.service_rh = Service.objects.create(nom="Ressources humaines", code="RH", division=m.division)

    def creer(nom, role, service):
        u = User.objects.create_user(nom, email=f"{nom}@test.local", password="Ancien-mdp-1",
                                     role=role, service=service)
        SoldeConge.objects.create(utilisateur=u, annee=date.today().year)
        return u
    m.employe = creer("employe", "EMPLOYE", m.service)
    m.collegue = creer("collegue", "EMPLOYE", m.service)
    m.chef = creer("chef", "CHEF_SERVICE", m.service)
    m.agent_rh = creer("agentrh", "RH", m.service_rh)
    m.rh = creer("rh", "CHEF_SERVICE", m.service_rh)
    m.admin = creer("admin", "ADMIN", None)
    m.service_rh.chef = m.rh
    m.service_rh.save()
    m.type = TypeConge.objects.create(libelle="Congé Exceptionnel")

    def demande(auteur, statut="EN_ATTENTE_CHEF"):
        return DemandeConge.objects.create(
            utilisateur=auteur, type_conge=m.type, date_debut=FUTUR, date_fin=FUTUR,
            nombre_jours=1, motif="Test", statut=statut)
    m.demande = demande
    return m


# --- Comptes ---------------------------------------------------------------

def test_un_employe_ne_peut_pas_devenir_admin(m):
    r = client(m.employe).patch("/api/users/me/", {
        "role": "ADMIN", "service": m.service_rh.id, "solde_conge": 300,
        "pelerinage_utilise": True, "password": "Autre-mdp-1", "first_name": "Nouveau"}, format="json")
    assert r.status_code == 200
    m.employe.refresh_from_db()
    assert m.employe.first_name == "Nouveau"          # le profil reste modifiable
    assert m.employe.role == "EMPLOYE" and m.employe.service == m.service
    assert not m.employe.pelerinage_utilise
    assert m.employe.check_password("Ancien-mdp-1")   # passe par changer-mot-de-passe
    assert m.employe.soldes.get().droits_acquis == 22


@pytest.mark.parametrize("qui", ["employe", "chef", "agent_rh"])
def test_seul_l_admin_gere_les_comptes(m, qui):
    c = client(getattr(m, qui))
    cible = f"/api/users/{getattr(m, qui).id}/"
    assert c.patch(cible, {"role": "ADMIN"}, format="json").status_code == 403
    assert c.patch(f"/api/users/{m.collegue.id}/", {"password": "Pirate-mdp-1"},
                   format="json").status_code in (403, 404)
    assert c.delete(cible).status_code == 403
    assert c.post("/api/users/", {"email": "x@test.local", "role": "ADMIN"},
                  format="json").status_code == 403


def test_l_admin_gere_les_comptes(m):
    c = client(m.admin)
    r = c.post("/api/users/", {"email": "nouveau@test.local", "password": "Mdp-nouveau-1",
                               "first_name": "A", "last_name": "B", "role": "EMPLOYE",
                               "service": m.service.id}, format="json")
    assert r.status_code == 201
    assert c.patch(f"/api/users/{m.employe.id}/", {"role": "CHEF_SERVICE"},
                   format="json").status_code == 200


def test_nouveau_mot_de_passe_controle(m):
    url = "/api/users/changer-mot-de-passe/"
    c = client(m.employe)
    assert c.post(url, {"old_password": "Ancien-mdp-1", "new_password": "12345"}).status_code == 400
    assert c.post(url, {"old_password": "Ancien-mdp-1", "new_password": "Nouveau-mdp-2"}).status_code == 200


def test_essais_de_connexion_limites(m):
    cache.clear()
    url = "/api/users/auth/login/"
    codes = [APIClient().post(url, {"email": "chef@test.local", "password": "faux"}).status_code
             for _ in range(11)]
    assert codes[:10] == [401] * 10 and codes[10] == 429
    ok = APIClient().post(url, {"email": "rh@test.local", "password": "Ancien-mdp-1"})
    assert ok.status_code == 200   # les autres comptes ne sont pas bloqués
    cache.clear()


# --- Soldes ----------------------------------------------------------------

@pytest.mark.parametrize("qui", ["employe", "chef", "agent_rh"])
def test_solde_non_modifiable_directement(m, qui):
    u = getattr(m, qui)
    solde = u.soldes.get()
    r = client(u).patch(f"/api/soldes/{solde.id}/", {"droits_acquis": 300}, format="json")
    assert r.status_code == 403
    solde.refresh_from_db()
    assert solde.droits_acquis == 22


def test_le_rh_general_modifie_un_solde(m):
    solde = m.employe.soldes.get()
    r = client(m.rh).patch(f"/api/soldes/{solde.id}/", {"droits_acquis": 25}, format="json")
    assert r.status_code == 200


def corriger(utilisateur, cible, valeur=30):
    solde = cible.soldes.get()
    r = client(utilisateur).post("/api/corrections-solde/", {
        "utilisateur": cible.id, "solde_conge": solde.id, "annee": solde.annee,
        "nouveau_solde": valeur, "motif": "Test"}, format="json")
    solde.refresh_from_db()
    return r.status_code, solde.solde_actuel


def test_correction_de_solde(m):
    assert corriger(m.employe, m.employe) == (403, 22)    # employé : jamais
    assert corriger(m.agent_rh, m.agent_rh) == (403, 22)
    assert corriger(m.chef, m.agent_rh) == (403, 22)      # chef : pas un autre service
    assert corriger(m.chef, m.chef) == (403, 22)          # ni son propre solde
    assert corriger(m.chef, m.employe) == (201, 30)       # chef : son service
    assert corriger(m.rh, m.collegue) == (201, 30)        # RH général : tout le monde


def test_correction_incoherente_refusee(m):
    """Le solde visé doit appartenir à l'agent indiqué."""
    r = client(m.chef).post("/api/corrections-solde/", {
        "utilisateur": m.employe.id, "solde_conge": m.agent_rh.soldes.get().id,
        "annee": date.today().year, "nouveau_solde": 99, "motif": "Test"}, format="json")
    assert r.status_code == 400
    assert m.agent_rh.soldes.get().solde_actuel == 22


def test_historique_des_corrections_non_modifiable(m):
    corriger(m.chef, m.employe)
    c = CorrectionSolde.objects.get()
    assert client(m.chef).delete(f"/api/corrections-solde/{c.id}/").status_code == 405
    assert client(m.collegue).get("/api/corrections-solde/").json() == []


# --- Demandes et étapes ----------------------------------------------------

def test_demande_traitee_non_modifiable(m):
    d = m.demande(m.employe, "VALIDEE")
    c = client(m.employe)
    r = c.patch(f"/api/demandes/{d.id}/", {"date_fin": FUTUR + timedelta(days=5)}, format="json")
    assert r.status_code == 405
    assert c.delete(f"/api/demandes/{d.id}/").status_code == 405   # on annule, on n'efface pas
    assert DemandeConge.objects.filter(pk=d.pk).exists()


def test_etapes_en_lecture_seule_et_limitees(m):
    d = m.demande(m.employe)
    e = EtapeValidation.objects.create(demande=d, validateur=m.chef, role_validateur="CHEF",
                                       decision="ACCORDE")
    url = "/api/etapes-validation/"
    assert client(m.employe).post(url, {"demande": d.id, "role_validateur": "RH_GENERAL",
                                        "decision": "ACCORDE"}, format="json").status_code == 405
    assert client(m.employe).delete(f"{url}{e.id}/").status_code == 405
    assert len(client(m.employe).get(url).json()) == 1
    assert client(m.collegue).get(url).json() == []


@pytest.mark.parametrize("motif", ["", "   ", None])
def test_rg7_motif_de_refus_obligatoire(m, motif):
    d = m.demande(m.employe)
    r = client(m.chef).post(f"/api/demandes/{d.id}/refuser/", {"commentaire": motif}, format="json")
    d.refresh_from_db()
    assert r.status_code == 400 and d.statut == "EN_ATTENTE_CHEF"


def test_refus_avec_motif(m):
    d = m.demande(m.employe)
    r = client(m.chef).post(f"/api/demandes/{d.id}/refuser/", {"commentaire": "Effectif"}, format="json")
    d.refresh_from_db()
    assert r.status_code == 200 and d.statut == "REFUSEE_CHEF"
    assert d.etapes.get().commentaire == "Effectif"


# --- Organisation ----------------------------------------------------------

def test_structure_reservee_a_l_admin(m):
    url = f"/api/organisation/services/{m.service_rh.id}/"
    assert client(m.employe).patch(url, {"chef": m.employe.id}, format="json").status_code == 403
    assert client(m.employe).get("/api/organisation/services/").status_code == 200
    assert client(m.admin).patch(url, {"nom": "RH"}, format="json").status_code == 200
