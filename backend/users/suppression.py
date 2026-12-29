from django.db import transaction
from django.utils import timezone
from rest_framework_simplejwt.token_blacklist.models import BlacklistedToken, OutstandingToken

from .models import journaliser

# Fin de l'e-mail d'un compte supprimé (adresse qui ne peut pas exister)
SUFFIXE_COMPTE_SUPPRIME = '@eventu.invalid'


# Vrai si le compte a déjà été supprimé
def est_supprime(user):
    return user.email.endswith(SUFFIXE_COMPTE_SUPPRIME)


# Raison d'empêcher la suppression du compte (réservations ou événements à venir), sinon None
def raison_de_garder_compte(user, pour_admin=False):
    from events.models import Event, Reservation

    maintenant = timezone.now()
    nb_reservations = Reservation.objects.filter(
        user=user, statut='confirmee', event__date_evenement__gte=maintenant,
    ).count()
    if nb_reservations:
        if pour_admin:
            return (f"Cet utilisateur a {nb_reservations} réservation(s) à venir. "
                    "Elles doivent d'abord être annulées.")
        return (f"Vous avez {nb_reservations} réservation(s) à venir. "
                "Annulez-les avant de supprimer votre compte.")

    nb_evenements = Event.objects.filter(
        organisateur=user, statut__in=['en_attente', 'publie'], date_evenement__gte=maintenant,
    ).count()
    if nb_evenements:
        if pour_admin:
            return (f"Cet utilisateur a {nb_evenements} événement(s) à venir. "
                    "Ils doivent d'abord être annulés.")
        return (f"Vous avez {nb_evenements} événement(s) à venir. "
                "Annulez-les avant de supprimer votre compte.")
    return None


# Supprime le compte : efface les données personnelles et bloque la connexion.
# Les réservations passées et les paiements restent (comptabilité), sans nom ni e-mail.
# acteur : l'administrateur qui supprime (sinon l'utilisateur lui-même)
def supprimer_compte(user, acteur=None, motif=''):
    from events.models import Event, EventView, Reservation
    from events.reservations import annuler_reservation
    from paiements.models import Paiement
    from paiements.services import annuler_paiement_en_cours

    # Étape 1 : annule les paiements et réservations pas encore payés
    for p in Paiement.objects.filter(user=user, statut='en_attente'):
        annuler_paiement_en_cours(p)
    for r in Reservation.objects.filter(user=user, statut='en_attente_paiement'):
        annuler_reservation(r, motif="Compte supprimé.")

    with transaction.atomic():
        # Étape 2 : supprime les brouillons, favoris, notifications, recherches et positions
        Event.objects.filter(organisateur=user, statut='brouillon', reservations__isnull=True).delete()
        user.favoris.all().delete()
        user.notifications.all().delete()
        user.search_history.all().delete()
        user.locations.all().delete()
        user.historique_demandes.all().delete()
        if hasattr(user, 'demande_organisateur'):
            user.demande_organisateur.delete()
        user.interets.clear()
        EventView.objects.filter(user=user).update(user=None)

        # Étape 3 : efface les données personnelles et désactive le compte
        user.email = f"supprime-{user.pk}{SUFFIXE_COMPTE_SUPPRIME}"
        user.prenom = "Compte"
        user.nom = "supprimé"
        user.telephone = ''
        user.ville = ''
        user.date_naissance = None
        user.genre = ''
        user.current_latitude = None
        user.current_longitude = None
        user.last_location_update = None
        user.is_active = False
        user.is_organisateur = False
        user.set_unusable_password()
        user.save()

        # Étape 4 : invalide toutes les sessions ouvertes
        for jeton in OutstandingToken.objects.filter(user=user):
            BlacklistedToken.objects.get_or_create(token=jeton)

        journaliser('utilisateur', 'supprime', cible=user, acteur=acteur or user, concerne=user,
                    motif=motif, cible_nom=f"Compte n°{user.pk}")
