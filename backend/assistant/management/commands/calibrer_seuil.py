from django.conf import settings
from django.core.management.base import BaseCommand, CommandError

from assistant import index

# (question, texte attendu dans le bon passage)
DANS_LE_PDF = [
    ("Combien de jours de congé annuel ai-je par an ?", "22 jours"),
    ("Combien de temps dure le congé de maternité ?", "14 semaines"),
    ("Quel justificatif faut-il pour un congé de paternité ?", "acte de naissance"),
    ("Que se passe-t-il si mon solde est insuffisant ?", "solde est insuffisant"),
    ("Puis-je annuler une demande déjà validée ?", "n’a pas encore commencé"),
    ("Les jours non pris de l'année dernière sont-ils reportés ?", "RG3 :"),
    ("Qui valide un arrêt maladie de plus de 4 jours ?", "RG10 :"),
    ("Peut-on partir deux fois en pèlerinage ?", "seule fois"),
    ("Les week-ends sont-ils décomptés du solde ?", "RG4 :"),
    ("Je suis chef de service, qui valide ma propre demande ?", "chef de service"),
]
HORS_SUJET = [
    "Quelle est la capitale de l'Australie ?",
    "Comment préparer un couscous aux sept légumes ?",
    "Quel est le salaire d'un administrateur de deuxième grade ?",
    "Comment réinitialiser le mot de passe de ma messagerie ?",
    "Qui a gagné la Coupe du monde 2022 ?",
]


class Command(BaseCommand):
    help = "Affiche les scores de 15 questions avec le vrai modèle, sans appeler Groq."

    def handle(self, *args, **options):
        if index.index_vide():
            raise CommandError("Index vide : lancez d'abord ingest_docs.")
        seuil = settings.ASSISTANT_SCORE_THRESHOLD
        self.stdout.write(f"Seuil actuel : {seuil}\n\nDANS LE PDF")
        dedans = [self._ligne(q, seuil, attendu) for q, attendu in DANS_LE_PDF]
        self.stdout.write("\nHORS SUJET")
        dehors = [self._ligne(q, seuil) for q in HORS_SUJET]
        self.stdout.write(
            f"\nDans le PDF : {min(dedans):.3f} à {max(dedans):.3f}, "
            f"{sum(s >= seuil for s in dedans)}/{len(dedans)} au-dessus du seuil"
            f"\nHors sujet  : {min(dehors):.3f} à {max(dehors):.3f}, "
            f"{sum(s < seuil for s in dehors)}/{len(dehors)} bloquées par le seuil")

    def _ligne(self, question, seuil, attendu=None):
        passages = index.rechercher(question, settings.ASSISTANT_TOP_K)
        score = passages[0]["score"]
        rang = ""
        if attendu:
            bons = [(i, p["score"]) for i, p in enumerate(passages, 1) if attendu in p["texte"]]
            rang = " | bon passage : ABSENT"
            if bons:
                rang = f" | bon passage : rang {bons[0][0]}, {bons[0][1]:.3f}"
                if bons[0][1] < seuil:
                    rang += " ÉCARTÉ"
        self.stdout.write(f"  {score:.3f} {'passe ' if score >= seuil else 'bloque'} "
                          f"p.{passages[0]['page']:<2} {question}{rang}")
        return score
