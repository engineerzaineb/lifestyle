"""Tests de sécurité : comptes, rôles, pages d'administration, limite de tentatives,
connexion Google et Facebook."""
from unittest import mock

from django.core.cache import cache
from django.test import override_settings
from rest_framework.test import APITestCase

from .models import User

MDP = 'MotDePasse!2026'
GOOGLE_ID = 'client-eventu.apps.googleusercontent.com'
CONFIG_SOCIALE = {
    'google': {'APP': {'client_id': GOOGLE_ID, 'secret': ''}},
    'facebook': {'APP': {'client_id': '111', 'secret': 'cle-secrete-test'}},
}


class Reponse:
    def __init__(self, code, donnees): self.status_code = code; self._d = donnees
    def json(self): return self._d


class Base(APITestCase):
    def setUp(self):
        cache.clear()
        self.user = User.objects.create_user('user@test.tn', MDP, prenom='Ines', nom='User')


class RolesEtProfil(Base):

    def test_inscription_force_le_role_utilisateur(self):
        r = self.client.post('/api/auth/register/', {
            'email': 'pirate@test.tn', 'password': MDP, 'nom': 'P', 'prenom': 'P',
            'role': 'admin', 'is_organisateur': True}, format='json')
        self.assertEqual(r.status_code, 201, r.data)
        u = User.objects.get(email='pirate@test.tn')
        self.assertEqual(u.role, 'utilisateur')
        self.assertFalse(u.is_organisateur)

    def test_profil_ne_change_pas_le_role(self):
        self.client.force_authenticate(self.user)
        r = self.client.patch('/api/auth/me/', {'role': 'admin', 'is_organisateur': True,
                                                'prenom': 'Inès'}, format='json')
        self.assertEqual(r.status_code, 200)
        self.user.refresh_from_db()
        self.assertEqual(self.user.prenom, 'Inès')
        self.assertEqual(self.user.role, 'utilisateur')
        self.assertFalse(self.user.is_organisateur)

    def test_pages_admin_refusees(self):
        pages = ['/api/auth/admin/users/', '/api/auth/admin/stats/', '/api/auth/admin/journal/',
                 '/api/auth/admin/packs/', '/api/auth/admin/demandes-organisateur/']
        for page in pages:
            self.assertEqual(self.client.get(page).status_code, 401, page)
        self.client.force_authenticate(self.user)
        for page in pages:
            self.assertEqual(self.client.get(page).status_code, 403, page)
        self.assertEqual(self.client.post(f'/api/auth/admin/users/{self.user.id}/toggle-organisateur/')
                         .status_code, 403)


class LimiteDeTentatives(Base):

    def test_connexion_bloquee_apres_10_essais(self):
        for _ in range(10):
            r = self.client.post('/api/auth/login/', {'email': 'user@test.tn', 'password': 'faux'},
                                 format='json')
            self.assertEqual(r.status_code, 401)
        r = self.client.post('/api/auth/login/', {'email': 'user@test.tn', 'password': MDP}, format='json')
        self.assertEqual(r.status_code, 429)

    def test_connexion_normale(self):
        r = self.client.post('/api/auth/login/', {'email': 'user@test.tn', 'password': MDP}, format='json')
        self.assertEqual(r.status_code, 200)
        self.assertIn('access', r.data)


@override_settings(SOCIALACCOUNT_PROVIDERS=CONFIG_SOCIALE)
class ConnexionGoogle(Base):

    def faux_google(self, aud=GOOGLE_ID):
        def get(url, params=None, headers=None, timeout=None):
            if 'tokeninfo' in url:
                return Reponse(200, {'aud': aud, 'azp': aud, 'email': 'g@test.tn',
                                     'given_name': 'G', 'family_name': 'User'})
            return Reponse(200, {'email': 'g@test.tn', 'email_verified': True,
                                 'given_name': 'G', 'family_name': 'User'})
        return get

    def test_jeton_de_notre_application_accepte(self):
        with mock.patch('users.views_social.requests.get', side_effect=self.faux_google()):
            r = self.client.post('/api/auth/social/google/', {'token': 'x', 'type': 'access_token'},
                                 format='json')
        self.assertEqual(r.status_code, 200)
        self.assertIn('access', r.data)

    def test_jeton_dune_autre_application_refuse(self):
        with mock.patch('users.views_social.requests.get', side_effect=self.faux_google(aud='autre-app')):
            for corps in ({'token': 'x', 'type': 'access_token'}, {'token': 'x'}):
                r = self.client.post('/api/auth/social/google/', corps, format='json')
                self.assertEqual(r.status_code, 401, corps)
        self.assertFalse(User.objects.filter(email='g@test.tn').exists())

    @override_settings(SOCIALACCOUNT_PROVIDERS={'google': {'APP': {'client_id': ''}}})
    def test_refus_si_google_non_configure(self):
        with mock.patch('users.views_social.requests.get', side_effect=self.faux_google(aud='autre-app')):
            r = self.client.post('/api/auth/social/google/', {'token': 'x'}, format='json')
        self.assertEqual(r.status_code, 503)


@override_settings(SOCIALACCOUNT_PROVIDERS=CONFIG_SOCIALE)
class ConnexionFacebook(Base):

    def faux_facebook(self, app_id='111'):
        def get(url, params=None, headers=None, timeout=None):
            if 'debug_token' in url:
                return Reponse(200, {'data': {'is_valid': True, 'app_id': app_id}})
            return Reponse(200, {'id': '1', 'email': 'f@test.tn', 'first_name': 'F', 'last_name': 'User'})
        return get

    def test_jeton_de_notre_application_accepte(self):
        with mock.patch('users.views_social.requests.get', side_effect=self.faux_facebook()):
            r = self.client.post('/api/auth/social/facebook/', {'token': 'x'}, format='json')
        self.assertEqual(r.status_code, 200)

    def test_jeton_dune_autre_application_refuse(self):
        with mock.patch('users.views_social.requests.get', side_effect=self.faux_facebook(app_id='999')):
            r = self.client.post('/api/auth/social/facebook/', {'token': 'x'}, format='json')
        self.assertEqual(r.status_code, 401)
        self.assertFalse(User.objects.filter(email='f@test.tn').exists())

    @override_settings(SOCIALACCOUNT_PROVIDERS={'facebook': {'APP': {'client_id': '111', 'secret': ''}}})
    def test_refus_sans_cle_secrete(self):
        with mock.patch('users.views_social.requests.get', side_effect=self.faux_facebook(app_id='999')):
            r = self.client.post('/api/auth/social/facebook/', {'token': 'x'}, format='json')
        self.assertEqual(r.status_code, 503)
        self.assertFalse(User.objects.filter(email='f@test.tn').exists())
