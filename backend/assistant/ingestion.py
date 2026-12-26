"""Extraction des PDF et découpage en morceaux avec métadonnées (fichier, page).

Adapté de rag-eniad/src/ingest.py. Différence principale : les tableaux sont lus
cellule par cellule, et une ligne de tableau (ex. RG13) n'est jamais mélangée
avec une autre.
"""
import re
import unicodedata
from dataclasses import dataclass, field
from pathlib import Path

import pymupdf

TAILLE_MORCEAU = 800   # caractères max par morceau
CHEVAUCHEMENT = 150    # caractères repris du morceau précédent
MIN_CARACTERES = 80    # morceaux de texte plus courts ignorés (titres seuls...)
MARGE = 0.06           # en-tête et pied de page : 6 % en haut et en bas de page

# Sections sans rapport avec les règles de congé, ou contenant des noms de personnes.
SECTIONS_EXCLUES = ("Organisation du stage",)

NUMERO_SECTION_RE = re.compile(r"^(\d+(?:\.\d+)+)\s*(.*)$")
LEGENDE_RE = re.compile(r"^(?:Table|Tableau)\s+\d+(?:\.\d+)*\s*[–—:-]\s*(.+)$")


@dataclass
class ResultatPdf:
    morceaux: list[dict] = field(default_factory=list)
    nb_pages: int = 0
    pages_vides: list[int] = field(default_factory=list)
    regles: dict[str, str] = field(default_factory=dict)  # "RG13" -> "RG13 : texte"

    @property
    def est_scanne(self) -> bool:
        return self.nb_pages > 0 and len(self.pages_vides) == self.nb_pages


# --- Nettoyage et découpage -------------------------------------------------

def nettoyer(texte: str) -> str:
    """Nettoie le texte brut sorti du PDF."""
    # Accents LaTeX séparés de la lettre : "´e" -> "é", "`e" -> "è"
    texte = re.sub(r"´\s?([aeiouyAEIOU])",
                   lambda m: unicodedata.normalize("NFC", m.group(1) + "\u0301"), texte)
    texte = re.sub(r"`\s?([aeiouAEIOU])",
                   lambda m: unicodedata.normalize("NFC", m.group(1) + "\u0300"), texte)
    texte = texte.replace("\u00ad", "").replace("\u00a0", " ")
    texte = re.sub(r"[.…]{4,}", " ", texte)                      # points de suite
    texte = re.sub(r"-\n(?=(?:mêmes?|ci|là)\b)", "-", texte)     # "lui-\nmême"
    texte = re.sub(r"(?<=\w)-\n(?=[^\W\d_])", "", texte)         # mot coupé en fin de ligne
    texte = re.sub(r"(?<!\n)\n(?!\n)", " ", texte)               # saut de ligne simple
    texte = re.sub(r"[ \t]+", " ", texte)
    texte = re.sub(r"\n{3,}", "\n\n", texte)
    return texte.strip()


def decouper_phrases(texte: str) -> list[str]:
    # "1. L'employé ouvre..." : on ne coupe pas après le numéro d'une étape.
    parties = re.split(r"(?<=[.!?])(?<!\b\d\.)\s+|\n\n", texte)
    return [p.strip() for p in parties if p.strip()]


def _regrouper(unites: list[str], taille: int, chevauchement: int, sep: str) -> list[str]:
    """Regroupe des unités entières jusqu'à `taille`, avec reprise des dernières."""
    morceaux: list[str] = []
    courant: list[str] = []
    for unite in unites:
        if courant and len(sep.join([*courant, unite])) > taille:
            morceaux.append(sep.join(courant))
            reprise: list[str] = []
            for precedente in reversed(courant):
                if len(sep.join([precedente, *reprise])) > chevauchement:
                    break
                reprise.insert(0, precedente)
            # La reprise ne doit jamais faire dépasser la taille maximale.
            while reprise and len(sep.join([*reprise, unite])) > taille:
                reprise.pop(0)
            courant = reprise
        courant.append(unite)
    if courant:
        morceaux.append(sep.join(courant))
    return morceaux


def decouper_texte(texte: str, taille: int = TAILLE_MORCEAU,
                   chevauchement: int = CHEVAUCHEMENT) -> list[str]:
    """Découpe un texte en morceaux de phrases entières."""
    unites: list[str] = []
    for phrase in decouper_phrases(texte):
        while len(phrase) > taille:   # phrase trop longue : coupe forcée sur un espace
            coupe = phrase.rfind(" ", 1, taille + 1)
            coupe = coupe if coupe > 0 else taille
            unites.append(phrase[:coupe].strip())
            phrase = phrase[coupe:].strip()
        if phrase:
            unites.append(phrase)
    return _regrouper(unites, taille, chevauchement, " ")


def decouper_tableau(lignes: list[tuple[str, str]], titre: str = "",
                     taille: int = TAILLE_MORCEAU,
                     chevauchement: int = CHEVAUCHEMENT) -> list[str]:
    """Regroupe des lignes de tableau (libellé, contenu) sans jamais les couper.

    Seule une ligne plus longue que `taille` est coupée, entre deux phrases, et son
    libellé est alors répété.
    """
    prefixe = f"{titre}\n" if titre else ""
    place = taille - len(prefixe)
    unites: list[str] = []
    for libelle, contenu in lignes:
        unite = f"{libelle} : {contenu}" if libelle else contenu
        if len(unite) <= place:
            unites.append(unite)
            continue
        suite = f"{libelle} (suite) : " if libelle else ""
        debut = f"{libelle} : " if libelle else ""
        for i, partie in enumerate(decouper_texte(contenu, place - len(suite), 0)):
            unites.append((suite if i else debut) + partie)
    return [prefixe + m for m in _regrouper(unites, place, chevauchement, "\n")]


# --- Lecture d'une page -----------------------------------------------------

def _lire_tableaux(page) -> list[dict]:
    tableaux = []
    for tableau in page.find_tables().tables:
        if tableau.row_count < 2 or tableau.col_count < 2:
            continue
        lignes = []
        for ligne in tableau.rows:
            # Lecture par zone : garde "EN_ATTENTE_RH", que extract() casse.
            cellules = [nettoyer(page.get_text("text", clip=c)) if c else ""
                        for c in ligne.cells]
            if any(cellules):
                lignes.append(cellules)
        # PyMuPDF détecte parfois une colonne fantôme, vide sur toutes les lignes.
        utiles = [i for i in range(tableau.col_count) if any(ln[i] for ln in lignes)]
        lignes = [[ln[i] for i in utiles] for ln in lignes]
        if len(lignes) >= 2 and len(utiles) >= 2:
            tableaux.append({"zone": pymupdf.Rect(tableau.bbox), "lignes": lignes})
    return tableaux


def _formater_lignes(lignes: list[list[str]]) -> list[tuple[str, str]]:
    """Transforme les lignes (sans l'en-tête) en couples (libellé, contenu)."""
    entete, *corps = lignes
    resultat = []
    for cellules in corps:
        if len(cellules) == 2:
            contenu = cellules[1]
        else:
            contenu = " ".join(
                f"{titre} : {valeur}." if titre else f"{valeur}."
                for titre, valeur in zip(entete[1:], (c.rstrip(". ") for c in cellules[1:]))
                if valeur
            )
        if cellules[0] or contenu:
            resultat.append((cellules[0], contenu))
    return resultat


def _lire_lignes_texte(page, zones: list) -> list[str]:
    """Lignes de texte hors tableaux, en-tête et pied de page."""
    hauteur = page.rect.height
    lignes = []
    for bloc in page.get_text("dict")["blocks"]:
        for ligne in bloc.get("lines", []):
            zone = pymupdf.Rect(ligne["bbox"])
            if zone.y1 <= hauteur * MARGE or zone.y0 >= hauteur * (1 - MARGE):
                continue
            centre = pymupdf.Point((zone.x0 + zone.x1) / 2, (zone.y0 + zone.y1) / 2)
            if any(centre in z for z in zones):
                continue
            texte = "".join(s["text"] for s in ligne["spans"]).strip()
            if texte:
                lignes.append(texte)
    return lignes


def _extraire_legendes(lignes: list[str]) -> tuple[list[str], list[str]]:
    """Sépare les légendes « Table 2.3 – ... » du reste du texte."""
    texte, legendes, i = [], [], 0
    while i < len(lignes):
        trouve = LEGENDE_RE.match(lignes[i])
        if trouve:
            legende = trouve.group(1)
            # Légende sur deux lignes : guillemet ouvert mais pas refermé.
            if legende.count("«") > legende.count("»") and i + 1 < len(lignes):
                i += 1
                legende += " " + lignes[i]
            legendes.append(nettoyer(legende))
        else:
            texte.append(lignes[i])
        i += 1
    return texte, legendes


def _structurer(lignes: list[str], section_exclue: str | None) -> tuple[str, str | None]:
    """Sépare titres et puces en paragraphes, et retire les sections exclues.

    `section_exclue` est le numéro de la section en cours d'exclusion (ex. "1.7"),
    transmis d'une page à la suivante.
    """
    sortie: list[str] = []
    i = 0
    while i < len(lignes):
        ligne = lignes[i]
        trouve = NUMERO_SECTION_RE.match(ligne)
        if trouve:
            numero, titre = trouve.groups()
            if not titre and i + 1 < len(lignes):   # numéro et titre sur deux lignes
                i += 1
                titre = lignes[i]
            if section_exclue and not numero.startswith(section_exclue + "."):
                section_exclue = None
            if not section_exclue and any(s.lower() in titre.lower() for s in SECTIONS_EXCLUES):
                section_exclue = numero
            if not section_exclue:
                sortie.append(f"\n\n{titre.strip()}\n\n")
        elif not section_exclue:
            sortie.append(("\n\n" if re.match(r"^[—–•▪-]\s", ligne) else "") + ligne + "\n")
        i += 1
    return nettoyer("".join(sortie)), section_exclue


# --- PDF complet ------------------------------------------------------------

def traiter_pdf(chemin: Path) -> ResultatPdf:
    chemin = Path(chemin)
    resultat = ResultatPdf()
    section_exclue = None
    dernier_tableau = {"entete": None, "titre": ""}

    with pymupdf.open(chemin) as doc:
        resultat.nb_pages = doc.page_count
        for numero, page in enumerate(doc, start=1):
            if not page.get_text().strip():
                resultat.pages_vides.append(numero)
                continue

            tableaux = _lire_tableaux(page)
            lignes = _lire_lignes_texte(page, [t["zone"] for t in tableaux])
            lignes, legendes = _extraire_legendes(lignes)
            texte, section_exclue = _structurer(lignes, section_exclue)

            morceaux = [m for m in decouper_texte(texte) if len(m) >= MIN_CARACTERES]

            for i, tableau in enumerate(tableaux):
                entete = tableau["lignes"][0]
                if i < len(legendes):
                    titre = legendes[i]
                elif entete == dernier_tableau["entete"]:   # suite d'un tableau
                    titre = dernier_tableau["titre"]
                else:
                    titre = ""
                dernier_tableau = {"entete": entete, "titre": titre}
                couples = _formater_lignes(tableau["lignes"])
                for libelle, contenu in couples:
                    if re.fullmatch(r"RG\d+", libelle):
                        resultat.regles[libelle] = f"{libelle} : {contenu}"
                morceaux.extend(decouper_tableau(couples, titre))

            for i, morceau in enumerate(morceaux):
                resultat.morceaux.append({
                    "id": f"{chemin.stem}_p{numero}_c{i}",
                    "texte": morceau,
                    "source": chemin.name,
                    "page": numero,
                    "index": i,
                })
    return resultat


def regles_coupees(resultat: ResultatPdf) -> list[str]:
    """Références dont le texte complet ne se trouve dans aucun morceau."""
    return [ref for ref, texte in resultat.regles.items()
            if not any(texte in m["texte"] for m in resultat.morceaux)]


def regles_manquantes(references) -> list[str]:
    """Trous dans la numérotation (ex. RG1, RG3 -> RG2)."""
    numeros = {int(r[2:]) for r in references}
    return [f"RG{n}" for n in range(1, max(numeros, default=0) + 1) if n not in numeros]
