from django.conf import settings
from django.core.management.base import BaseCommand, CommandError

from assistant import index, ingestion


class Command(BaseCommand):
    help = "Indexe les PDF de assistant/docs pour l'assistant IA (réexécutable sans doublons)."

    def add_arguments(self, parser):
        parser.add_argument('--apercu', action='store_true',
                            help="Affiche les morceaux extraits sans modifier l'index.")

    def handle(self, *args, **options):
        dossier = settings.ASSISTANT_DOCS_DIR
        pdfs = sorted(dossier.glob('*.pdf'))
        if not pdfs:
            raise CommandError(f"Aucun PDF dans {dossier}")

        morceaux = []
        for pdf in pdfs:
            try:
                resultat = ingestion.traiter_pdf(pdf)
            except Exception as e:
                raise CommandError(f"{pdf.name} : lecture impossible ({e})")
            self.stdout.write(f"{pdf.name} : {resultat.nb_pages} pages, "
                              f"{len(resultat.morceaux)} morceaux")
            self._signaler(resultat)
            morceaux.extend(resultat.morceaux)

        if options['apercu']:
            for m in morceaux:
                self.stdout.write(f"\n--- {m['id']} ({len(m['texte'])} car.)\n{m['texte']}")
            return
        if not morceaux:
            raise CommandError("Aucun texte à indexer : l'index existant n'a pas été modifié.")

        self.stdout.write("Calcul des vecteurs...")
        total = index.reconstruire(morceaux)
        self.stdout.write(self.style.SUCCESS(
            f"{total} morceaux indexés. Redémarrez le serveur s'il est déjà lancé."))

    def _signaler(self, resultat):
        if resultat.est_scanne:
            self.stdout.write(self.style.WARNING(
                "  PDF scanné sans texte : ignoré, une reconnaissance de texte (OCR) est nécessaire."))
        elif resultat.pages_vides:
            self.stdout.write(self.style.WARNING(
                f"  Pages sans texte (images ?) : {resultat.pages_vides}"))
        if resultat.regles:
            self.stdout.write(f"  Règles trouvées : {', '.join(resultat.regles)}")
            manquantes = ingestion.regles_manquantes(resultat.regles)
            coupees = ingestion.regles_coupees(resultat)
            if manquantes:
                self.stdout.write(self.style.WARNING(f"  Règles manquantes : {manquantes}"))
            if coupees:
                self.stdout.write(self.style.WARNING(f"  Règles coupées : {coupees}"))
            if not manquantes and not coupees:
                self.stdout.write(self.style.SUCCESS("  Toutes les règles sont entières."))
