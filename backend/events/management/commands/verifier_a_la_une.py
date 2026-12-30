from django.core.management.base import BaseCommand
from django.utils import timezone

from events.mises_en_avant import (
    mises_en_avant_actives, organisateurs_avec_mise_en_avant, quota_mises_en_avant,
)
from events.models import Event


# Explique pourquoi un événement est (ou n'est pas) « À la une » sur la page d'accueil
# Exemple : python manage.py verifier_a_la_une "soirée music"
class Command(BaseCommand):
    help = "Vérifie les conditions « À la une » d'un événement (recherche par une partie du titre)."

    def add_arguments(self, parser):
        parser.add_argument('titre', help="Une partie du titre de l'événement")

    def handle(self, *args, **options):
        event = (Event.objects.filter(titre__icontains=options['titre'])
                 .select_related('organisateur').order_by('-created_at').first())
        if not event:
            self.stdout.write(self.style.ERROR(f"Aucun événement dont le titre contient « {options['titre']} »."))
            return

        orga = event.organisateur
        maintenant = timezone.now()
        bloque = False

        # Affiche une condition : [OK] ou [X] avec ce qu'il faut faire
        def ligne(ok, texte, conseil=''):
            nonlocal bloque
            if ok:
                self.stdout.write(self.style.SUCCESS(f"[OK] {texte}"))
            else:
                bloque = True
                self.stdout.write(self.style.ERROR(f"[X]  {texte}"))
                if conseil:
                    self.stdout.write(f"     -> {conseil}")

        self.stdout.write(f"\nÉvénement : « {event.titre} » (n° {event.pk})")
        self.stdout.write(f"Organisateur : {orga.prenom} {orga.nom}\n" if orga else "Organisateur : aucun\n")

        # 1. Validé par l'admin
        ligne(event.statut == 'publie' and event.is_valide,
              f"Publié et validé par l'admin (statut actuel : {event.get_statut_display()})",
              "Un admin doit valider l'événement (Admin > Événements > Valider).")

        # 2. À venir
        a_venir = bool(event.date_evenement and event.date_evenement >= maintenant)
        date = timezone.localtime(event.date_evenement).strftime('%d/%m/%Y %H:%M') if event.date_evenement else 'aucune'
        ligne(a_venir, f"Date à venir ({date})", "Choisissez une date future dans « Modifier ».")

        # 3. Pack avec l'option « mise en avant »
        quota = quota_mises_en_avant(orga) if orga else {'pack': None, 'limite': 0, 'restantes': 0, 'utilisees': 0}
        abonnement = getattr(orga, 'abonnement', None) if orga else None
        etat = (f"pack {abonnement.pack.nom}, statut {abonnement.statut}"
                + (", expiré" if abonnement.est_expire else "")) if abonnement else "aucun abonnement"
        ligne(bool(orga) and orga.pk in set(organisateurs_avec_mise_en_avant()),
              f"Abonnement actif avec l'option « Mise en avant » ({etat})",
              "Le pack doit avoir l'option « Mise en avant » cochée (Admin > Packs), "
              "et l'abonnement doit être actif (paiement terminé).")

        # 4. Mise à la une demandée par l'organisateur
        mise = mises_en_avant_actives().filter(event=event).order_by('-debut').first()
        if mise:
            ligne(True, f"Mis à la une jusqu'au {timezone.localtime(mise.fin):%d/%m/%Y %H:%M}")
        elif quota['limite'] == 0:
            ligne(False, "Mis à la une par l'organisateur",
                  "Impossible tant que le pack n'a pas l'option « Mise en avant ».")
        else:
            ligne(False, "Mis à la une par l'organisateur",
                  f"Dans « Mes événements », menu ⋮ de l'événement > « Mettre à la une » "
                  f"(il reste {quota['restantes']} mise(s) en avant sur {quota['limite']} ce mois-ci).")

        if bloque:
            self.stdout.write(self.style.WARNING("\nRésultat : l'événement n'est PAS à la une. Corrigez les points [X]."))
            return

        # 5. Place parmi les 2 événements « À la une » (le plus récemment mis en avant d'abord, 1 par organisateur)
        actives = (mises_en_avant_actives()
                   .filter(organisateur_id__in=organisateurs_avec_mise_en_avant(),
                           event__statut='publie', event__is_valide=True, event__date_evenement__gte=maintenant)
                   .order_by('-debut').select_related('event'))
        retenus, organisateurs = [], set()
        for m in actives:
            if m.organisateur_id in organisateurs or m.event_id in retenus:
                continue
            organisateurs.add(m.organisateur_id)
            retenus.append(m.event_id)
            if len(retenus) == 2:
                break
        if event.pk in retenus:
            self.stdout.write(self.style.SUCCESS(
                f"\nRésultat : l'événement EST à la une (place {retenus.index(event.pk) + 1} sur 2). "
                "Rechargez la page d'accueil."))
        else:
            self.stdout.write(self.style.WARNING(
                "\nRésultat : toutes les conditions sont remplies, mais les 2 places « À la une » sont prises "
                "par des événements mis en avant plus récemment (ou un autre de vos événements)."))
