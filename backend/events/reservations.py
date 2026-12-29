import secrets
from datetime import timedelta

from django.conf import settings
from django.db import transaction
from django.utils import timezone

from .models import Billet, Reservation, notifier

ALPHABET_CODE = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"


# Délai pour payer une réservation (entre 31 minutes et 24 heures)
def delai_paiement():
    minutes = int(getattr(settings, 'PAIEMENT_DELAI_MINUTES', 35))
    return timedelta(minutes=min(max(minutes, 31), 24 * 60))


# Génère un code de billet unique et difficile à deviner
def generer_code_billet():
    while True:
        code = "BLT-" + "".join(secrets.choice(ALPHABET_CODE) for _ in range(10))
        if not Billet.objects.filter(code=code).exists():
            return code


# Crée un billet par place réservée
def emettre_billets(reservation):
    if reservation.billets.exists():
        return list(reservation.billets.all())
    billets = [
        Billet(reservation=reservation, type_billet=item.type_billet, code=generer_code_billet())
        for item in reservation.items.select_related('type_billet')
        for _ in range(item.quantite)
    ]
    Billet.objects.bulk_create(billets)
    return billets


# Confirme une réservation et émet ses billets
def confirmer_reservation(reservation, via_paiement=False):
    with transaction.atomic():
        r = Reservation.objects.select_for_update().get(pk=reservation.pk)
        if r.statut != 'en_attente_paiement':
            return r, False
        r.statut = 'confirmee'
        r.expire_le = None
        r.date_confirmation = timezone.now()
        r.save(update_fields=['statut', 'expire_le', 'date_confirmation'])
        emettre_billets(r)

    event, user = r.event, r.user
    detail = ", ".join(f"{i.quantite}x {i.type_billet.nom}" for i in r.items.select_related('type_billet'))
    notifier(
        event.organisateur,
        f"Nouvelle réservation pour « {event.titre} » par {user.prenom} {user.nom} "
        f"({detail}) — total {r.total_prix} DT. Réf : {r.code_reference}.",
        lien=f"/event/{event.id}",
    )
    notifier(
        user,
        (f"Paiement reçu : votre réservation pour « {event.titre} » est confirmée. "
         if via_paiement else
         f"Votre réservation pour « {event.titre} » est confirmée. ")
        + "Vos billets sont disponibles.",
        lien="/my-reservations",
    )
    return r, True


# Annule une réservation et ses billets
def annuler_reservation(reservation, motif=''):
    with transaction.atomic():
        r = Reservation.objects.select_for_update().get(pk=reservation.pk)
        if r.statut == 'annulee':
            return r
        r.statut = 'annulee'
        r.date_annulation = timezone.now()
        r.motif_annulation = motif or r.motif_annulation
        r.expire_le = None
        r.save(update_fields=['statut', 'date_annulation', 'motif_annulation', 'expire_le'])
        r.billets.filter(statut='valide').update(statut='annule')
    return r
