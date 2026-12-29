from django.urls import path

from .views import (
    AnnulerPaiementView, MesPaiementsView, PaiementSessionView, PayerPackView, StripeWebhookView,
)

urlpatterns = [
    # Historique des paiements de l'utilisateur
    path('', MesPaiementsView.as_view(), name='mes-paiements'),
    # Résultat des paiements envoyé par Stripe
    path('stripe/webhook/', StripeWebhookView.as_view(), name='stripe-webhook'),
    # État ou annulation d'un paiement
    path('session/<str:session_id>/', PaiementSessionView.as_view(), name='paiement-session'),
    path('session/<str:session_id>/annuler/', AnnulerPaiementView.as_view(), name='paiement-annuler'),
    # Paiement d'un pack d'abonnement
    path('pack/', PayerPackView.as_view(), name='paiement-pack'),
]
