from datetime import timedelta

from django.conf import settings
from django.db import transaction
from django.utils import timezone

from events.models import Reservation, notifier, notifier_admins
from events.reservations import annuler_reservation, confirmer_reservation, delai_paiement
from users.models import Abonnement, journaliser, resume_abonnement

from . import stripe_service
from .models import Paiement
from .stripe_service import PaiementIndisponible


# Lit une valeur dans un objet Stripe ou un dictionnaire
def _get(obj, cle, defaut=None):
    try:
        valeur = obj[cle]
    except (KeyError, TypeError, AttributeError):
        valeur = getattr(obj, cle, defaut)
    return defaut if valeur is None else valeur


# Adresses de retour après le paiement (succès et annulation)
def _urls_retour():
    front = settings.FRONTEND_URL.rstrip('/')
    return (
        f"{front}/paiement/succes?session_id={{CHECKOUT_SESSION_ID}}",
        f"{front}/paiement/annule?session_id={{CHECKOUT_SESSION_ID}}",
    )


# Nom de ce qui est payé (réservation ou pack)
def _cible(p):
    return f"Réservation {p.reservation.code_reference}" if p.reservation_id else f"Pack {p.pack.nom}"


# Écrit l'action du paiement dans le journal d'activité
def _journal(p, action, acteur=None, motif=''):
    journaliser(
        'paiement', action, cible_id=p.pk, cible_nom=_cible(p),
        acteur=acteur, concerne=p.user, motif=motif,
        details={
            'montant': f"{p.montant} DT",
            'reference_stripe': p.stripe_payment_intent or p.stripe_session_id or '',
        },
    )


# Crée la session Stripe Checkout et renvoie son lien
def _demarrer(paiement, libelle, description):
    succes, annule = _urls_retour()
    try:
        sid, url = stripe_service.creer_session(paiement, libelle, description, succes, annule)
    except PaiementIndisponible as e:
        paiement.statut = 'echoue'
        paiement.erreur = str(e)
        paiement.save(update_fields=['statut', 'erreur', 'updated_at'])
        raise
    paiement.stripe_session_id = sid
    paiement.checkout_url = url
    paiement.save(update_fields=['stripe_session_id', 'checkout_url', 'updated_at'])
    return paiement


# Lance le paiement en ligne d'une réservation
def demarrer_paiement_reservation(reservation):
    expire = reservation.expire_le or (timezone.now() + delai_paiement())
    paiement = Paiement.objects.create(
        user=reservation.user, type='reservation', reservation=reservation,
        montant=reservation.total_prix, devise=stripe_service.devise(), expire_le=expire,
    )
    items = reservation.items.select_related('type_billet')
    detail = ", ".join(f"{i.quantite}x {i.type_billet.nom}" for i in items)
    return _demarrer(
        paiement,
        libelle=f"{reservation.event.titre} — {reservation.total_places} billet(s)",
        description=f"{detail} · Réf {reservation.code_reference}",
    )


# Lance le paiement en ligne d'un pack
def demarrer_paiement_pack(user, pack):
    paiement = Paiement.objects.create(
        user=user, type='pack', pack=pack, montant=pack.prix,
        devise=stripe_service.devise(), expire_le=timezone.now() + delai_paiement(),
    )
    duree = "1 an" if pack.duree == 'annuel' else "1 mois"
    return _demarrer(
        paiement,
        libelle=f"Pack {pack.nom} — {duree}",
        description=pack.description or f"Abonnement organisateur, pack {pack.nom}",
    )


# Retrouve le paiement correspondant à une session Stripe
def _paiement_depuis_session(session):
    p = Paiement.objects.filter(stripe_session_id=_get(session, 'id')).first()
    if p is None:
        pid = _get(_get(session, 'metadata', {}), 'paiement_id') or _get(session, 'client_reference_id')
        if pid and str(pid).isdigit():
            p = Paiement.objects.filter(pk=int(pid)).first()
    return p


# Traite le résultat d'une session Stripe (réussi, échoué, expiré)
def traiter_session(session, evenement=None):
    p = _paiement_depuis_session(session)
    if p is None:
        return None
    if _get(session, 'payment_status') in ('paid', 'no_payment_required'):
        return _paiement_reussi(p, _get(session, 'payment_intent', ''))
    if evenement == 'checkout.session.async_payment_failed':
        return _paiement_termine_sans_succes(p, 'echoue', "Paiement refusé.")
    if evenement == 'checkout.session.expired' or _get(session, 'status') == 'expired':
        return _paiement_termine_sans_succes(p, 'expire', "Délai de paiement dépassé.")
    return p


# Paiement réussi : confirme la réservation ou active le pack (une seule fois)
def _paiement_reussi(p, payment_intent):
    # Verrou : le même paiement n'est traité qu'une seule fois
    with transaction.atomic():
        p = Paiement.objects.select_for_update().get(pk=p.pk)
        if p.statut in ('reussi', 'rembourse'):
            return p
        p.statut = 'reussi'
        p.paye_le = timezone.now()
        p.stripe_payment_intent = payment_intent or p.stripe_payment_intent
        p.save(update_fields=['statut', 'paye_le', 'stripe_payment_intent', 'updated_at'])
    _journal(p, 'paye', acteur=p.user)

    # Réservation : confirmation et émission des billets
    if p.type == 'reservation':
        r, _ = confirmer_reservation(p.reservation, via_paiement=True)
        # Paiement arrivé après l'annulation : remboursement automatique
        if r.statut == 'annulee':
            try:
                rembourser_paiement(p, motif="Paiement reçu après l'annulation de la réservation.")
                notifier(p.user, f"Votre paiement pour « {r.event.titre} » est arrivé après l'annulation "
                                 "de la réservation : il vous a été remboursé.", lien="/my-reservations")
            except PaiementIndisponible as e:
                _signaler_remboursement_manuel(p, e)
    # Pack : activation de l'abonnement
    elif p.type == 'pack':
        activer_pack(p)
    return p


# Paiement terminé sans succès : libère les places
def _paiement_termine_sans_succes(p, statut, motif):
    with transaction.atomic():
        p = Paiement.objects.select_for_update().get(pk=p.pk)
        if p.statut != 'en_attente':
            return p
        p.statut = statut
        p.save(update_fields=['statut', 'updated_at'])
    if p.type == 'reservation' and p.reservation.statut == 'en_attente_paiement':
        annuler_reservation(p.reservation, motif=f"Paiement non effectué : {motif.lower()}")
    if statut == 'echoue':
        _journal(p, 'echoue', acteur=p.user, motif=motif)
    return p


# Met à jour le paiement en interrogeant Stripe
def synchroniser(p):
    if p.statut != 'en_attente' or not p.stripe_session_id:
        return p
    try:
        traiter_session(stripe_service.recuperer_session(p.stripe_session_id))
    except Exception:
        return p
    p.refresh_from_db()
    return p


# Annule un paiement en cours (abandon)
def annuler_paiement_en_cours(p):
    if p.statut != 'en_attente':
        return p
    if p.stripe_session_id:
        stripe_service.expirer_session(p.stripe_session_id)
    return _paiement_termine_sans_succes(p, 'annule', "Paiement abandonné.")


# Expire les paiements et réservations dont le délai est dépassé
def expirer_paiements():
    maintenant = timezone.now()
    for p in Paiement.objects.filter(statut='en_attente', expire_le__lte=maintenant):
        _paiement_termine_sans_succes(p, 'expire', "Délai de paiement dépassé.")
    for r in Reservation.objects.filter(statut='en_attente_paiement', expire_le__lte=maintenant):
        annuler_reservation(r, motif="Paiement non effectué dans le délai.")


# Active ou prolonge l'abonnement de l'organisateur après paiement
def activer_pack(p):
    user, pack = p.user, p.pack
    maintenant = timezone.now()
    abo = Abonnement.objects.filter(organisateur=user).select_related('pack').first()
    ancien_pack = abo.pack.nom if abo else None
    debut = maintenant
    if abo and abo.pack_id == pack.id and abo.est_actif and abo.date_fin and abo.date_fin > maintenant:
        debut = abo.date_fin
    date_fin = debut + timedelta(days=pack.nb_jours)
    abo, _ = Abonnement.objects.update_or_create(
        organisateur=user,
        defaults={'pack': pack, 'date_fin': date_fin, 'statut': 'actif', 'assigne_par': None},
    )
    journaliser('abonnement', 'attribue', cible_id=abo.pk, cible_nom=pack.nom,
                acteur=user, concerne=user,
                details={**resume_abonnement(abo), 'ancien_pack': ancien_pack, 'via': 'Paiement en ligne'})
    notifier(user, f"Paiement reçu : votre pack « {pack.nom} » est actif jusqu'au "
                   f"{timezone.localtime(date_fin):%d/%m/%Y}.", lien="/organizer/abonnement")
    notifier_admins(f"{user.prenom} {user.nom} a souscrit au pack « {pack.nom} » ({p.montant} DT).",
                    lien="/admin/users")
    return abo


# Rembourse un paiement avec Stripe
def rembourser_paiement(p, motif='', acteur=None):
    if p.statut == 'rembourse':
        return p
    if p.statut != 'reussi' or not p.stripe_payment_intent:
        raise PaiementIndisponible("Aucun paiement réussi à rembourser.")
    stripe_service.rembourser(p.stripe_payment_intent)
    p.statut = 'rembourse'
    p.rembourse_le = timezone.now()
    p.save(update_fields=['statut', 'rembourse_le', 'updated_at'])
    _journal(p, 'rembourse', acteur=acteur, motif=motif)
    return p


# Prévient les admins quand un remboursement doit être fait à la main
def _signaler_remboursement_manuel(p, erreur):
    p.erreur = str(erreur)
    p.save(update_fields=['erreur', 'updated_at'])
    notifier_admins(f"Remboursement à faire manuellement : paiement #{p.pk} ({_cible(p)}, "
                    f"{p.montant} DT). Raison : {erreur}", lien="/admin/journal")


# Annule une réservation et rembourse son paiement si besoin
def annuler_reservation_avec_paiement(r, motif='', acteur=None, forcer_remboursement=False):
    if r.statut == 'en_attente_paiement':
        for p in r.paiements.filter(statut='en_attente'):
            annuler_paiement_en_cours(p)
        annuler_reservation(r, motif)
        return 'avant_paiement'
    paye = r.paiements.filter(statut='reussi').first()
    if paye:
        if not (forcer_remboursement or getattr(settings, 'REMBOURSEMENT_AUTORISE', True)):
            raise PaiementIndisponible("Les billets payés ne sont pas remboursables.")
        rembourser_paiement(paye, motif=motif or "Annulation de la réservation", acteur=acteur)
        annuler_reservation(r, motif)
        return 'rembourse'
    annuler_reservation(r, motif)
    return 'gratuite'


# Annule et rembourse toutes les réservations d'un événement annulé
def annuler_reservations_evenement(event, motif='', acteur=None):
    resultat = {'annulees': 0, 'remboursees': 0, 'a_rembourser': 0}
    for r in Reservation.objects.filter(event=event, statut__in=('confirmee', 'en_attente_paiement')):
        try:
            issue = annuler_reservation_avec_paiement(
                r, motif=f"Événement annulé. {motif}".strip(), acteur=acteur, forcer_remboursement=True)
            resultat['annulees'] += 1
            resultat['remboursees'] += issue == 'rembourse'
        except PaiementIndisponible as e:
            resultat['a_rembourser'] += 1
            paye = r.paiements.filter(statut='reussi').first()
            if paye:
                _signaler_remboursement_manuel(paye, e)
    return resultat
