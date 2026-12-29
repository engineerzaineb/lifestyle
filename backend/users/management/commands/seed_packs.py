from django.core.management.base import BaseCommand
from users.models import Pack


# Commande : crée les packs par défaut (Gratuit, Pro, Premium)
class Command(BaseCommand):
    help = "Seed la base de données avec les packs organisateurs par défaut (Gratuit, Pro, Premium)"

    # Crée ou met à jour chaque pack
    def handle(self, *args, **options):
        packs = [
            {
                "nom": "Gratuit",
                "description": "Pour démarrer et tester Eventu.",
                "prix": 0,
                "duree": "mensuel",
                "limite_evenements": 3,
                "commission_pct": 10,
                "avantages": "3 événements actifs\nBilletterie en ligne\nStatistiques de base",
                "ordre": 1,
                "max_billets_par_event": 200,
                "max_types_billets": 2,
                "couleur": "#6B7280",
            },
            {
                "nom": "Pro",
                "description": "Pour les organisateurs réguliers.",
                "prix": 49,
                "duree": "mensuel",
                "limite_evenements": 15,
                "commission_pct": 7,
                "avantages": "15 événements actifs\nCommission réduite à 7 %\nStatistiques détaillées\nSupport prioritaire",
                "ordre": 2,
                "stats_avancees": True,
                "support_prioritaire": True,
                "max_billets_par_event": 1000,
                "max_types_billets": 5,
                "mises_en_avant_mois": 2,
                "couleur": "#4F46E5",
                "etiquette": "Populaire",
                "prix_barre": 59,
                "essai_jours": 14,
            },
            {
                "nom": "Premium",
                "description": "Pour les professionnels de l'événementiel.",
                "prix": 99,
                "duree": "mensuel",
                "limite_evenements": None,
                "commission_pct": 5,
                "avantages": "Événements illimités\nCommission réduite à 5 %\nMise en avant des événements\nSupport dédié",
                "ordre": 3,
                "mise_en_avant": True,
                "stats_avancees": True,
                "support_prioritaire": True,
                "badge_verifie": True,
                "mises_en_avant_mois": 10,
                "couleur": "#EC4899",
                "etiquette": "Meilleure offre",
            },
        ]

        created_count = 0
        for data in packs:
            nom = data.pop("nom")
            _, created = Pack.objects.get_or_create(nom=nom, defaults=data)
            if created:
                created_count += 1
                self.stdout.write(self.style.SUCCESS(f"  ✓ Créé : {nom}"))
            else:
                self.stdout.write(f"  - Existe déjà : {nom}")

        self.stdout.write(self.style.SUCCESS(f"\n{created_count} pack(s) créé(s)."))
