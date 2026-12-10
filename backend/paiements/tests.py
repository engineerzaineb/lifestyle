"""Tests de sécurité : webhook Stripe et accès aux paiements."""
from decimal import Decimal

from django.core.cache import cache
from django.test import override_settings
from rest_framework.test import APITestCase

from users.models import User
from .models import Paiement

MDP = 'MotDePasse!2026'


class WebhookStripe(APITestCase):

    @override_settings(STRIPE_WEBHOOK_SECRET='whsec_test')
    def test_webhook_sans_signature_refuse(self):
        r = self.client.post('/api/paiements/stripe/webhook/', '{"type": "checkout.session.completed"}',
                             content_type='application/json')
        self.assertEqual(r.status_code, 400)

    @override_settings(STRIPE_WEBHOOK_SECRET='whsec_test')
    def test_webhook_avec_fausse_signature_refuse(self):
        r = self.client.post('/api/paiements/stripe/webhook/', '{"type": "checkout.session.completed"}',
                             content_type='application/json', HTTP_STRIPE_SIGNATURE='t=1,v1=fausse')
        self.assertEqual(r.status_code, 400)

    @override_settings(STRIPE_WEBHOOK_SECRET='')
    def test_webhook_refuse_si_secret_absent(self):
        r = self.client.post('/api/paiements/stripe/webhook/', '{}', content_type='application/json')
        self.assertEqual(r.status_code, 400)


class AccesAuxPaiements(APITestCase):

    def setUp(self):
        cache.clear()
        self.user = User.objects.create_user('user@test.tn', MDP, prenom='Ines', nom='User')
        self.user2 = User.objects.create_user('user2@test.tn', MDP, prenom='Sami', nom='User')
        self.p = Paiement.objects.create(user=self.user, type='reservation', montant=Decimal('10'),
                                         stripe_session_id='cs_test_eventu')

    def test_session_dautrui_invisible(self):
        self.client.force_authenticate(self.user2)
        self.assertEqual(self.client.get('/api/paiements/session/cs_test_eventu/').status_code, 404)
        self.assertEqual(self.client.post('/api/paiements/session/cs_test_eventu/annuler/').status_code, 404)
        r = self.client.get('/api/paiements/')
        self.assertEqual(r.status_code, 200)
        self.assertNotIn('cs_test_eventu', str(r.data))

    def test_participant_ne_paie_pas_un_pack(self):
        self.client.force_authenticate(self.user)
        self.assertEqual(self.client.post('/api/paiements/pack/', {'pack_id': 1}, format='json').status_code,
                         403)
