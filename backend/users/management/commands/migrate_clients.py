from django.core.management.base import BaseCommand
from django.utils import timezone
from users.models import User, DemandeOrganisateur
from events.models import Categorie


# Commande : transforme les anciens clients en organisateurs
class Command(BaseCommand):
    help = "Migre les anciens 'client' vers 'organisateur' avec une demande validée"

    # Crée une demande validée pour chaque ancien client qui a des événements
    def handle(self, *args, **options):
        from events.models import Event
        
        organisateurs_ids = Event.objects.values_list('organisateur_id', flat=True).distinct()
        users = User.objects.filter(id__in=organisateurs_ids)

        admin_user = User.objects.filter(role='admin').first()

        for user in users:
            user.is_organisateur = True
            if user.role != 'admin':
                user.role = 'utilisateur'
            user.save()

            if not hasattr(user, 'demande_organisateur'):
                DemandeOrganisateur.objects.create(
                    user=user,
                    nom_organisation=f"{user.prenom} {user.nom}",
                    type_organisation='independant',
                    matricule_fiscal='MIGRATED',
                    adresse='Tunisie',
                    telephone_pro=user.telephone or 'N/A',
                    description='Compte migré depuis l\'ancien système',
                    statut='valide',
                    date_traitement=timezone.now(),
                    traite_par=admin_user,
                )

            self.stdout.write(self.style.SUCCESS(
                f"✅ Migré : {user.email}"
            ))

        self.stdout.write(self.style.SUCCESS(
            f"\n🎉 {users.count()} utilisateur(s) migré(s) avec succès"
        ))
        
