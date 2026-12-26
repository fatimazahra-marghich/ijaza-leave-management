from pathlib import Path

import pymupdf
import pytest
from django.core.management import CommandError, call_command

from assistant import index, ingestion

VRAI_PDF = Path(__file__).resolve().parent.parent / 'docs' / 'regles_conges_ijaza.pdf'


def test_phrases_entieres_taille_et_chevauchement():
    phrases = [f"Phrase numéro {i} avec un peu de contenu pour le test." for i in range(60)]
    morceaux = ingestion.decouper_texte(" ".join(phrases))
    assert len(morceaux) > 2
    assert all(len(m) <= 800 for m in morceaux)
    assert all(m.startswith("Phrase") and m.endswith("test.") for m in morceaux)
    for precedent, suivant in zip(morceaux, morceaux[1:]):
        premiere = ingestion.decouper_phrases(suivant)[0]
        assert premiere in precedent
    assert all(any(p in m for m in morceaux) for p in phrases)


def test_phrase_trop_longue_coupee_sans_perte():
    texte = " ".join(f"mot{i}" for i in range(400))
    morceaux = ingestion.decouper_texte(texte, chevauchement=0)
    assert all(len(m) <= 800 for m in morceaux)
    assert " ".join(morceaux) == texte


def test_nettoyage():
    assert ingestion.nettoyer("l’orga-\nnisation pour lui-\nmême") == "l’organisation pour lui-même"


def test_ligne_de_tableau_jamais_coupee():
    lignes = [(f"RG{i}", f"Première phrase {i}. " + "Texte de la règle. " * 12) for i in range(1, 19)]
    morceaux = ingestion.decouper_tableau(lignes, "Règles")
    assert all(len(m) <= 800 and m.startswith("Règles\n") for m in morceaux)
    for ref, texte in lignes:
        assert any(f"{ref} : {texte}" in m for m in morceaux)


def test_ligne_de_tableau_trop_longue_repete_le_libelle():
    morceaux = ingestion.decouper_tableau([("RG1", "Une phrase de règle. " * 80)])
    assert len(morceaux) > 1
    assert morceaux[0].startswith("RG1 : ")
    assert all(m.startswith("RG1 (suite) : ") for m in morceaux[1:])


def test_section_exclue_y_compris_sur_la_page_suivante():
    texte, exclue = ingestion._structurer(
        ["1.6", "Cadre", "Règle utile.", "1.7", "Organisation du stage", "Nom privé."], None)
    assert "Règle utile." in texte and "Nom privé" not in texte and exclue == "1.7"
    texte, exclue = ingestion._structurer(
        ["Suite privée.", "1.7.1", "Méthode", "Privé.", "1.8", "Autre", "Visible."], exclue)
    assert texte == "Autre\n\nVisible." and exclue is None


def test_regles_manquantes():
    assert ingestion.regles_manquantes(["RG1", "RG2", "RG4"]) == ["RG3"]


def test_18_regles_extraites_d_un_tableau_pdf(tmp_path, creer_pdf_tableau):
    lignes = [("Réf.", "Règle")] + [
        (f"RG{i}", f"Texte complet de la règle {i}, statut EN_ATTENTE_RH.") for i in range(1, 19)]
    resultat = ingestion.traiter_pdf(creer_pdf_tableau(tmp_path / 'r.pdf', lignes))
    assert list(resultat.regles) == [f"RG{i}" for i in range(1, 19)]
    assert ingestion.regles_coupees(resultat) == []
    assert "RG13 : Texte complet de la règle 13, statut EN_ATTENTE_RH." in resultat.regles["RG13"]


@pytest.mark.skipif(not VRAI_PDF.exists(), reason="PDF non publié, absent de ce clone")
def test_vrai_pdf():
    resultat = ingestion.traiter_pdf(VRAI_PDF)
    texte = "\n".join(m["texte"] for m in resultat.morceaux)
    assert list(resultat.regles) == [f"RG{i}" for i in range(1, 19)]
    assert ingestion.regles_coupees(resultat) == []
    assert "Si le solde est insuffisant, la demande est rejetée." in resultat.regles["RG13"]
    assert resultat.regles["RG18"].endswith("restent annulables selon la RG11.")
    assert "Congé de paternité : Règle principale : 15 jours continus" in texte
    assert "encadrement de" not in texte and "2025 – 2026" not in texte
    assert all(len(m["texte"]) <= 800 for m in resultat.morceaux)


def test_ingestion_repetee_sans_doublon(settings, creer_pdf_tableau, capsys):
    lignes = [("Réf.", "Règle"), ("RG1", "Première règle."), ("RG2", "Deuxième règle.")]
    pdf = creer_pdf_tableau(settings.ASSISTANT_DOCS_DIR / 'a.pdf', lignes)
    autre = creer_pdf_tableau(settings.ASSISTANT_DOCS_DIR / 'b.pdf', lignes)
    call_command('ingest_docs')
    total = index.obtenir_collection().count()
    call_command('ingest_docs')
    assert index.obtenir_collection().count() == total == 2
    autre.unlink()   # un PDF retiré disparaît de l'index
    call_command('ingest_docs')
    metas = index.obtenir_collection().get()["metadatas"]
    assert {m["source"] for m in metas} == {pdf.name} and metas[0]["page"] == 1


def test_pdf_scanne_signale_sans_effacer_l_index(settings, index_rempli, capsys):
    doc = pymupdf.open()
    doc.new_page()
    doc.save(settings.ASSISTANT_DOCS_DIR / 'scan.pdf')
    with pytest.raises(CommandError):
        call_command('ingest_docs')
    assert "PDF scanné sans texte" in capsys.readouterr().out
    assert index.obtenir_collection().count() == 2


def test_aucun_pdf():
    with pytest.raises(CommandError, match="Aucun PDF"):
        call_command('ingest_docs')
