from decimal import Decimal, ROUND_HALF_UP

import stripe
from django.conf import settings

DEVISES_3_DECIMALES = {'tnd', 'bhd', 'jod', 'kwd', 'omr'}


# Erreur : paiement en ligne indisponible
class PaiementIndisponible(Exception):
    pass


# Indique si la clé Stripe est configurée
def est_configure():
    return bool(getattr(settings, 'STRIPE_SECRET_KEY', ''))


# Client Stripe avec la clé secrète
def _client():
    if not est_configure():
        raise PaiementIndisponible(
            "Le paiement en ligne n'est pas configuré : ajoutez STRIPE_SECRET_KEY dans le fichier .env du backend."
        )
    stripe.api_key = settings.STRIPE_SECRET_KEY
    return stripe


# Devise utilisée pour les paiements
def devise():
    return (getattr(settings, 'STRIPE_DEVISE', 'tnd') or 'tnd').lower()


# Convertit un montant en dinars au format attendu par Stripe
def montant_stripe(montant_dt):
    montant_dt = Decimal(str(montant_dt))
    d = devise()
    if d in DEVISES_3_DECIMALES:
        millimes = int((montant_dt * 1000).quantize(Decimal('1'), rounding=ROUND_HALF_UP))
        return int((Decimal(millimes) / 10).quantize(Decimal('1'), rounding=ROUND_HALF_UP)) * 10
    taux = Decimal(str(getattr(settings, 'STRIPE_TAUX_CONVERSION', 1)))
    return int((montant_dt * taux * 100).quantize(Decimal('1'), rounding=ROUND_HALF_UP))


# Crée une session de paiement Stripe Checkout
def creer_session(paiement, libelle, description, success_url, cancel_url):
    s = _client()
    metadata = {'paiement_id': str(paiement.pk), 'type': paiement.type}
    try:
        session = s.checkout.Session.create(
            mode='payment',
            line_items=[{
                'quantity': 1,
                'price_data': {
                    'currency': devise(),
                    'unit_amount': montant_stripe(paiement.montant),
                    'product_data': {'name': libelle, 'description': description[:500] or libelle},
                },
            }],
            customer_email=paiement.user.email,
            client_reference_id=str(paiement.pk),
            metadata=metadata,
            payment_intent_data={'metadata': metadata},
            success_url=success_url,
            cancel_url=cancel_url,
            expires_at=int(paiement.expire_le.timestamp()),
            locale='fr',
        )
    except stripe.StripeError as e:
        raise PaiementIndisponible(f"Stripe a refusé la demande de paiement : {e.user_message or e}") from e
    return session.id, session.url


# Récupère une session Stripe
def recuperer_session(session_id):
    return _client().checkout.Session.retrieve(session_id)


# Ferme une session Stripe abandonnée
def expirer_session(session_id):
    try:
        _client().checkout.Session.expire(session_id)
    except stripe.StripeError:
        pass


# Demande un remboursement à Stripe
def rembourser(payment_intent):
    try:
        return _client().Refund.create(payment_intent=payment_intent)
    except stripe.StripeError as e:
        raise PaiementIndisponible(f"Remboursement refusé par Stripe : {e.user_message or e}") from e


# Vérifie la signature du webhook Stripe et lit l'événement
def lire_webhook(payload, signature):
    secret = getattr(settings, 'STRIPE_WEBHOOK_SECRET', '')
    if not secret:
        raise ValueError("STRIPE_WEBHOOK_SECRET manquant dans le fichier .env.")
    return stripe.Webhook.construct_event(payload, signature, secret)
