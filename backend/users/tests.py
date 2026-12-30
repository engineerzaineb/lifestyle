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


class SuppressionDuCompte(Base):
    URL = '/api/auth/me/supprimer/'

    def evenement(self, jours, organisateur=None, statut='publie'):
        from datetime import timedelta
        from decimal import Decimal
        from django.utils import timezone
        from events.models import Event, TypeBillet
        orga = organisateur or User.objects.create_user(
            f'orga{jours}@test.tn', MDP, prenom='O', nom='O', is_organisateur=True)
        e = Event.objects.create(
            titre='Concert', description='Test', lieu='Salle', ville='Tunis', statut=statut,
            is_valide=True, organisateur=orga, date_evenement=timezone.now() + timedelta(days=jours))
        TypeBillet.objects.create(event=e, nom='Standard', prix=Decimal('0'), capacite=10)
        return e

    def reserver(self, event, user=None):
        from events.models import Reservation
        return Reservation.objects.create(user=user or self.user, event=event,
                                          statut='confirmee', total_prix=0)

    def test_mauvais_mot_de_passe_refuse(self):
        self.client.force_authenticate(self.user)
        r = self.client.post(self.URL, {'mot_de_passe': 'faux'}, format='json')
        self.assertEqual(r.status_code, 400)
        self.assertTrue(User.objects.get(pk=self.user.pk).is_active)

    def test_suppression_efface_les_donnees_et_garde_l_historique(self):
        from events.models import Favori, Reservation
        passe = self.evenement(-5)
        resa = self.reserver(passe)
        Favori.objects.create(user=self.user, event=self.evenement(20))
        self.client.force_authenticate(self.user)
        r = self.client.post(self.URL, {'mot_de_passe': MDP}, format='json')
        self.assertEqual(r.status_code, 200, r.data)
        u = User.objects.get(pk=self.user.pk)
        self.assertFalse(u.is_active)
        self.assertEqual(u.email, f'supprime-{u.pk}@eventu.invalid')
        self.assertEqual((u.prenom, u.telephone, u.ville), ('Compte', '', ''))
        self.assertFalse(u.has_usable_password())
        self.assertFalse(Favori.objects.filter(user=u).exists())
        self.assertTrue(Reservation.objects.filter(pk=resa.pk).exists())
        # L'e-mail est de nouveau libre pour une inscription
        r = self.client.post('/api/auth/register/', {
            'email': 'user@test.tn', 'password': MDP, 'nom': 'N', 'prenom': 'P'}, format='json')
        self.assertEqual(r.status_code, 201, r.data)

    def test_connexion_et_sessions_bloquees_apres_suppression(self):
        r = self.client.post('/api/auth/login/', {'email': 'user@test.tn', 'password': MDP}, format='json')
        refresh = r.data['refresh']
        self.client.credentials(HTTP_AUTHORIZATION=f"Bearer {r.data['access']}")
        self.assertEqual(self.client.post(self.URL, {'mot_de_passe': MDP}, format='json').status_code, 200)
        self.client.credentials()
        r = self.client.post('/api/auth/token/refresh/', {'refresh': refresh}, format='json')
        self.assertEqual(r.status_code, 401)
        r = self.client.post('/api/auth/login/', {'email': 'user@test.tn', 'password': MDP}, format='json')
        self.assertEqual(r.status_code, 401)

    def test_reservation_a_venir_empeche_la_suppression(self):
        self.reserver(self.evenement(10))
        self.client.force_authenticate(self.user)
        r = self.client.post(self.URL, {'mot_de_passe': MDP}, format='json')
        self.assertEqual(r.status_code, 400)
        self.assertIn('réservation', r.data['detail'])
        self.assertTrue(User.objects.get(pk=self.user.pk).is_active)

    def test_evenement_a_venir_empeche_la_suppression(self):
        orga = User.objects.create_user('o@test.tn', MDP, prenom='O', nom='O', is_organisateur=True)
        self.evenement(10, organisateur=orga)
        self.client.force_authenticate(orga)
        r = self.client.post(self.URL, {'mot_de_passe': MDP}, format='json')
        self.assertEqual(r.status_code, 400)
        self.assertIn('événement', r.data['detail'])

    def test_compte_google_confirme_avec_supprimer(self):
        u = User.objects.create_user('google@test.tn', None, prenom='G', nom='G')
        u.set_unusable_password(); u.save()
        self.client.force_authenticate(u)
        self.assertEqual(self.client.post(self.URL, {}, format='json').status_code, 400)
        r = self.client.post(self.URL, {'confirmation': 'supprimer'}, format='json')
        self.assertEqual(r.status_code, 200, r.data)

    def test_admin_ne_peut_pas_supprimer_son_compte(self):
        admin = User.objects.create_user('a@test.tn', MDP, prenom='A', nom='A', role='admin')
        self.client.force_authenticate(admin)
        r = self.client.post(self.URL, {'mot_de_passe': MDP}, format='json')
        self.assertEqual(r.status_code, 403)

    def test_admin_supprime_un_compte_avec_motif(self):
        from .models import JournalActivite
        admin = User.objects.create_user('a@test.tn', MDP, prenom='A', nom='A', role='admin')
        self.client.force_authenticate(admin)
        url = f'/api/auth/admin/users/{self.user.pk}/supprimer/'
        r = self.client.post(url, {'motif': 'Demande par e-mail'}, format='json')
        self.assertEqual(r.status_code, 200, r.data)
        self.assertTrue(r.data['est_supprime'])
        self.assertFalse(r.data['is_active'])
        log = JournalActivite.objects.get(action='supprime', concerne=self.user)
        self.assertEqual((log.acteur, log.motif), (admin, 'Demande par e-mail'))
        # Déjà supprimé, et ne peut plus être réactivé
        self.assertEqual(self.client.post(url, {}, format='json').status_code, 400)
        r = self.client.post(f'/api/auth/admin/users/{self.user.pk}/toggle-active/', {}, format='json')
        self.assertEqual(r.status_code, 400)

    def test_comptes_supprimes_caches_de_la_liste_admin(self):
        admin = User.objects.create_user('a@test.tn', MDP, prenom='A', nom='A', role='admin')
        self.client.force_authenticate(admin)
        self.client.post(f'/api/auth/admin/users/{self.user.pk}/supprimer/', {}, format='json')

        def ids(params):
            data = self.client.get('/api/auth/admin/users/', params).data
            return [u['id'] for u in (data['results'] if isinstance(data, dict) else data)]
        # Ni dans « Tous », ni dans « Désactivés » : seulement dans l'onglet « Supprimés »
        self.assertNotIn(self.user.pk, ids({}))
        self.assertNotIn(self.user.pk, ids({'is_active': 'false'}))
        self.assertEqual(ids({'supprimes': 'true'}), [self.user.pk])

    def test_admin_ne_supprime_ni_admin_ni_lui_meme_ni_compte_avec_reservation(self):
        admin = User.objects.create_user('a@test.tn', MDP, prenom='A', nom='A', role='admin')
        autre_admin = User.objects.create_user('b@test.tn', MDP, prenom='B', nom='B', role='admin')
        self.reserver(self.evenement(10))
        self.client.force_authenticate(admin)
        for cible in (admin, autre_admin, self.user):
            r = self.client.post(f'/api/auth/admin/users/{cible.pk}/supprimer/', {}, format='json')
            self.assertEqual(r.status_code, 400, cible.email)
        self.assertTrue(User.objects.get(pk=self.user.pk).is_active)

    def test_utilisateur_simple_ne_peut_pas_supprimer_un_autre_compte(self):
        autre = User.objects.create_user('autre@test.tn', MDP, prenom='X', nom='X')
        self.client.force_authenticate(self.user)
        r = self.client.post(f'/api/auth/admin/users/{autre.pk}/supprimer/', {}, format='json')
        self.assertEqual(r.status_code, 403)
