"""Tests de sécurité : droits d'accès aux événements, aux réservations et aux billets.
Lancer : python manage.py test events users paiements"""
from datetime import timedelta
from decimal import Decimal

from django.core.cache import cache
from django.core.files.uploadedfile import SimpleUploadedFile
from django.utils import timezone
from rest_framework import serializers
from rest_framework.test import APITestCase

from users.models import User
from .models import Billet, Categorie, Event, Notification, Reservation, TypeBillet
from .reservations import generer_code_billet
from .serializers import EventDetailSerializer
from .validators import verifier_taille_image

MDP = 'MotDePasse!2026'


class DonneesDeTest(APITestCase):
    """Deux organisateurs, deux participants, un administrateur et trois événements."""

    def setUp(self):
        cache.clear()
        self.cat = Categorie.objects.create(nom='Musique', is_validee=True)
        self.orga = User.objects.create_user('orga@test.tn', MDP, prenom='Olfa', nom='Orga', is_organisateur=True)
        self.orga2 = User.objects.create_user('orga2@test.tn', MDP, prenom='Omar', nom='Orga', is_organisateur=True)
        self.user = User.objects.create_user('user@test.tn', MDP, prenom='Ines', nom='User')
        self.user2 = User.objects.create_user('user2@test.tn', MDP, prenom='Sami', nom='User')
        self.admin = User.objects.create_user('admin@test.tn', MDP, prenom='Amel', nom='Admin', role='admin')
        dans_10_jours = timezone.now() + timedelta(days=10)
        self.publie = self.evenement('Concert publié', 'publie', True, dans_10_jours)
        self.brouillon = self.evenement('Brouillon', 'brouillon', False, dans_10_jours)
        self.en_attente = self.evenement('En attente', 'en_attente', False, dans_10_jours)

    def evenement(self, titre, statut, valide, date):
        e = Event.objects.create(
            titre=titre, description='Événement de test', date_evenement=date, lieu='Salle',
            ville='Tunis', statut=statut, is_valide=valide, organisateur=self.orga, categorie=self.cat)
        TypeBillet.objects.create(event=e, nom='Standard', prix=Decimal('0'), capacite=50)
        return e

    def reservation(self, user, event):
        r = Reservation.objects.create(user=user, event=event, statut='confirmee', total_prix=0)
        b = Billet.objects.create(reservation=r, type_billet=event.types_billets.first(),
                                  code=generer_code_billet())
        return r, b

    def reserver(self, event):
        tb = event.types_billets.first()
        return self.client.post('/api/reservations/', {
            'event_id': event.id, 'items': [{'type_billet': tb.id, 'quantite': 1}]}, format='json')


class VisibiliteEtModificationDesEvenements(DonneesDeTest):

    def test_brouillon_dautrui_invisible(self):
        self.assertEqual(self.client.get(f'/api/events/{self.brouillon.id}/').status_code, 404)
        self.client.force_authenticate(self.user2)
        self.assertEqual(self.client.get(f'/api/events/{self.brouillon.id}/').status_code, 404)

    def test_organisateur_ne_modifie_pas_levenement_dautrui(self):
        self.client.force_authenticate(self.orga2)
        r = self.client.patch(f'/api/events/{self.publie.id}/', {'titre': 'Piraté'}, format='json')
        self.assertEqual(r.status_code, 403)
        r = self.client.delete(f'/api/events/{self.publie.id}/')
        self.assertEqual(r.status_code, 403)
        self.publie.refresh_from_db()
        self.assertEqual(self.publie.titre, 'Concert publié')

    def test_participant_ne_cree_pas_devenement(self):
        self.client.force_authenticate(self.user)
        r = self.client.post('/api/events/', {'titre': 'Test', 'is_draft': True}, format='json')
        self.assertEqual(r.status_code, 403)

    def test_statut_non_modifiable_par_lapi(self):
        # Le champ statut est ignoré : seule la modération de l'administrateur publie un événement
        ser = EventDetailSerializer(self.en_attente, data={'statut': 'publie'}, partial=True)
        self.assertTrue(ser.is_valid(), ser.errors)
        self.assertNotIn('statut', ser.validated_data)
        self.client.force_authenticate(self.orga)
        self.client.patch(f'/api/events/{self.en_attente.id}/', {'statut': 'publie'}, format='json')
        self.en_attente.refresh_from_db()
        self.assertEqual(self.en_attente.statut, 'en_attente')
        self.assertFalse(self.en_attente.is_valide)

    def test_validation_reservee_a_ladministrateur(self):
        self.client.force_authenticate(self.orga)
        self.assertEqual(self.client.post(f'/api/events/{self.en_attente.id}/valider/').status_code, 403)
        self.client.force_authenticate(self.admin)
        self.assertEqual(self.client.post(f'/api/events/{self.en_attente.id}/valider/').status_code, 200)
        self.en_attente.refresh_from_db()
        self.assertTrue(self.en_attente.is_valide)


class Reservations(DonneesDeTest):

    def test_reservation_dun_evenement_valide(self):
        self.client.force_authenticate(self.user)
        self.assertEqual(self.reserver(self.publie).status_code, 201)

    def test_reservation_refusee_si_evenement_non_valide(self):
        non_valide = self.evenement('Publié sans validation', 'publie', False,
                                    timezone.now() + timedelta(days=5))
        self.client.force_authenticate(self.user)
        self.assertEqual(self.reserver(non_valide).status_code, 400)
        self.assertEqual(self.reserver(self.en_attente).status_code, 400)

    def test_reservation_refusee_si_evenement_passe(self):
        passe = self.evenement('Déjà passé', 'publie', True, timezone.now() - timedelta(days=1))
        self.client.force_authenticate(self.user)
        self.assertEqual(self.reserver(passe).status_code, 400)

    def test_reservation_dautrui_invisible(self):
        r, _ = self.reservation(self.user, self.publie)
        self.client.force_authenticate(self.user2)
        self.assertEqual(self.client.get(f'/api/reservations/{r.id}/').status_code, 404)
        self.assertEqual(self.client.get(f'/api/reservations/{r.id}/tickets-pdf/').status_code, 404)
        self.assertEqual(self.client.post(f'/api/reservations/{r.id}/cancel/').status_code, 404)
        r.refresh_from_db()
        self.assertEqual(r.statut, 'confirmee')

    def test_pas_de_modification_directe_dune_reservation(self):
        r, _ = self.reservation(self.user, self.publie)
        self.client.force_authenticate(self.user)
        self.assertEqual(self.client.patch(f'/api/reservations/{r.id}/', {'statut': 'confirmee'},
                                           format='json').status_code, 405)


class ControleDesBillets(DonneesDeTest):

    def test_autre_organisateur_refuse(self):
        _, b = self.reservation(self.user, self.publie)
        self.client.force_authenticate(self.orga2)
        self.assertEqual(self.client.get(f'/api/billets/{b.code}/').status_code, 403)
        self.assertEqual(self.client.post(f'/api/billets/{b.code}/valider/').status_code, 403)

    def test_participant_ne_valide_pas_son_billet(self):
        _, b = self.reservation(self.user, self.publie)
        self.client.force_authenticate(self.user)
        self.assertEqual(self.client.post(f'/api/billets/{b.code}/valider/').status_code, 403)

    def test_billet_valide_une_seule_fois(self):
        _, b = self.reservation(self.user, self.publie)
        self.client.force_authenticate(self.orga)
        self.assertEqual(self.client.post(f'/api/billets/{b.code}/valider/').status_code, 200)
        r = self.client.post(f'/api/billets/{b.code}/valider/')
        self.assertEqual(r.status_code, 409)
        self.assertEqual(r.data['verdict'], 'deja_utilise')

    def test_code_inconnu(self):
        self.client.force_authenticate(self.orga)
        self.assertEqual(self.client.get('/api/billets/BLT-INVENTE123/').status_code, 404)


class TailleDesImages(DonneesDeTest):

    def test_image_trop_lourde_refusee(self):
        lourde = SimpleUploadedFile('affiche.png', b'0' * (6 * 1024 * 1024), content_type='image/png')
        with self.assertRaises(serializers.ValidationError):
            verifier_taille_image(lourde)

    def test_image_legere_acceptee(self):
        legere = SimpleUploadedFile('affiche.png', b'0' * 1024, content_type='image/png')
        self.assertIs(verifier_taille_image(legere), legere)


def petite_image_png():
    import io
    from PIL import Image
    buf = io.BytesIO()
    Image.new('RGB', (40, 30), (236, 72, 153)).save(buf, 'PNG')
    return SimpleUploadedFile('affiche.png', buf.getvalue(), content_type='image/png')


class ImagesDesEvenements(DonneesDeTest):
    """Envoi de l'image d'un événement (POST /api/events/<id>/image/) et champ cover."""

    def setUp(self):
        import tempfile
        from django.test import override_settings
        super().setUp()
        self._media = tempfile.mkdtemp()
        self._override = override_settings(MEDIA_ROOT=self._media)
        self._override.enable()

    def tearDown(self):
        import shutil
        self._override.disable()
        shutil.rmtree(self._media, ignore_errors=True)

    def test_proprietaire_envoie_une_image(self):
        self.client.force_authenticate(self.orga)
        r = self.client.post(f'/api/events/{self.publie.id}/image/', {'image': petite_image_png()},
                             format='multipart')
        self.assertEqual(r.status_code, 200, r.data)
        self.publie.refresh_from_db()
        self.assertTrue(self.publie.image)
        self.assertTrue(r.data['cover'].startswith('http'))

    def test_cover_dans_la_liste_et_le_detail(self):
        self.publie.image.save('affiche.png', petite_image_png(), save=True)
        liste = self.client.get('/api/events/').data
        evenements = liste['results'] if isinstance(liste, dict) else liste
        ev = next(e for e in evenements if e['id'] == self.publie.id)
        self.assertIn('/media/events/', ev['cover'])
        self.assertIn('/media/events/', self.client.get(f'/api/events/{self.publie.id}/').data['cover'])

    def test_autre_organisateur_refuse(self):
        self.client.force_authenticate(self.orga2)
        r = self.client.post(f'/api/events/{self.publie.id}/image/', {'image': petite_image_png()},
                             format='multipart')
        self.assertEqual(r.status_code, 403)

    def test_fichier_qui_nest_pas_une_image_refuse(self):
        self.client.force_authenticate(self.orga)
        faux = SimpleUploadedFile('virus.png', b'pas une image', content_type='image/png')
        r = self.client.post(f'/api/events/{self.publie.id}/image/', {'image': faux}, format='multipart')
        self.assertEqual(r.status_code, 400)


class CategoriesEnAttente(DonneesDeTest):
    """Le badge « Catégories » de l'administrateur ne compte que les propositions à traiter."""

    def test_categorie_refusee_mais_utilisee_nest_plus_en_attente(self):
        prop = Categorie.objects.create(nom='Cirque', is_validee=False, proposee_par=self.orga)
        self.publie.categorie = prop
        self.publie.save(update_fields=['categorie'])
        self.client.force_authenticate(self.admin)
        stats = lambda: self.client.get('/api/auth/admin/stats/').data['categories']['en_attente']
        self.assertEqual(stats(), 1)
        r = self.client.post(f'/api/categories/{prop.id}/refuser/', {'motif': 'Doublon'}, format='json')
        self.assertEqual(r.status_code, 200)
        self.assertFalse(r.data['deleted'])            # gardée car un événement l'utilise
        self.assertEqual(stats(), 0)                    # mais plus comptée comme « à traiter »
        noms = [c['nom'] for c in self.client.get('/api/categories/en-attente/').data]
        self.assertNotIn('Cirque', noms)

    def test_proposition_non_traitee_reste_en_attente(self):
        Categorie.objects.create(nom='Cirque', is_validee=False, proposee_par=self.orga)
        self.client.force_authenticate(self.admin)
        self.assertEqual(self.client.get('/api/auth/admin/stats/').data['categories']['en_attente'], 1)


class SuppressionDesEvenements(DonneesDeTest):

    def test_admin_supprime_un_evenement_sans_reservation(self):
        self.client.force_authenticate(self.admin)
        r = self.client.delete(f'/api/events/{self.en_attente.id}/')
        self.assertEqual(r.status_code, 204)
        self.assertFalse(Event.objects.filter(pk=self.en_attente.id).exists())
        # L'organisateur est prévenu que l'administration a supprimé son événement
        self.assertTrue(Notification.objects.filter(
            user=self.orga, titre__contains="supprimé par l'administration").exists())

    def test_suppression_refusee_si_reservations(self):
        self.reservation(self.user, self.publie)
        messages = {}
        for qui in (self.admin, self.orga):
            self.client.force_authenticate(qui)
            r = self.client.delete(f'/api/events/{self.publie.id}/')
            self.assertEqual(r.status_code, 400)
            self.assertIn('réservations', r.data['detail'])
            messages[qui.role if qui == self.admin else 'orga'] = r.data['detail']
        self.assertTrue(Event.objects.filter(pk=self.publie.id).exists())
        # Seul l'organisateur reçoit le conseil d'annuler son événement
        self.assertIn("annuler", messages['orga'])
        self.assertNotIn("annuler", messages['admin'])

    def test_organisateur_supprime_son_evenement_sans_notification(self):
        self.client.force_authenticate(self.orga)
        self.assertEqual(self.client.delete(f'/api/events/{self.brouillon.id}/').status_code, 204)
        self.assertFalse(Notification.objects.filter(user=self.orga).exists())
