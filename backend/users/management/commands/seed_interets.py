from django.core.management.base import BaseCommand
from django.utils.text import slugify

from events.models import Categorie
from users.interets_par_categorie import INTERETS_PAR_CATEGORIE
from users.models import Interet


# Commande : crée les centres d'intérêt officiels par catégorie
class Command(BaseCommand):
    help = "Crée les centres d'intérêt officiels d'Eventu, rangés par catégorie d'événements"

    # Crée chaque centre d'intérêt dans sa catégorie
    def handle(self, *args, **options):
        crees, ignores = 0, []
        for nom_categorie, interets in INTERETS_PAR_CATEGORIE.items():
            categorie = Categorie.objects.filter(nom__iexact=nom_categorie).first()
            if categorie is None:
                ignores.append(nom_categorie)
                continue
            for nom in interets:
                obj, created = Interet.objects.update_or_create(
                    nom=nom,
                    defaults={"categorie": categorie, "is_official": True, "slug": slugify(nom)},
                )
                if created:
                    crees += 1
                    self.stdout.write(self.style.SUCCESS(f"✓ {categorie.nom} › {obj.nom}"))
                else:
                    self.stdout.write(f"  Existe déjà : {categorie.nom} › {obj.nom}")

        self.stdout.write(self.style.SUCCESS(f"\n{crees} centre(s) d'intérêt créé(s)."))
        if ignores:
            self.stdout.write(self.style.WARNING(
                "Catégories introuvables (créez-les d'abord) : " + ", ".join(ignores)))
