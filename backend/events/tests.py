from datetime import timedelta
from decimal import Decimal

from django.core.cache import cache
from django.core.files.uploadedfile import SimpleUploadedFile
from django.utils import timezone
from rest_framework import serializers
from rest_framework.test import APITestCase

from users.models import User
from .models import Billet, Categorie, Event, Notification, Reservation, ReservationItem, TypeBillet
from .reservations import generer_code_billet
from .serializers import EventDetailSerializer
from .validators import verifier_taille_image

MDP = 'MotDePasse!2026'


class DonneesDeTest(APITestCase):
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
    def test_categorie_refusee_mais_utilisee_nest_plus_en_attente(self):
        prop = Categorie.objects.create(nom='Cirque', is_validee=False, proposee_par=self.orga)
        self.publie.categorie = prop
        self.publie.save(update_fields=['categorie'])
        self.client.force_authenticate(self.admin)
        stats = lambda: self.client.get('/api/auth/admin/stats/').data['categories']['en_attente']
        self.assertEqual(stats(), 1)
        r = self.client.post(f'/api/categories/{prop.id}/refuser/', {'motif': 'Doublon'}, format='json')
        self.assertEqual(r.status_code, 200)
        self.assertFalse(r.data['deleted'])
        self.assertEqual(stats(), 0)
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
        self.assertIn("annuler", messages['orga'])
        self.assertNotIn("annuler", messages['admin'])

    def test_organisateur_supprime_son_evenement_sans_notification(self):
        self.client.force_authenticate(self.orga)
        self.assertEqual(self.client.delete(f'/api/events/{self.brouillon.id}/').status_code, 204)
        self.assertFalse(Notification.objects.filter(user=self.orga).exists())


class RechercheParJourEtMois(DonneesDeTest):
    # Prochain jour de la semaine (0 = lundi) à 20 h, heure de Tunis
    def prochain(self, jour_semaine):
        from datetime import datetime, time
        aujourd_hui = timezone.localdate()
        ecart = (jour_semaine - aujourd_hui.weekday()) % 7 or 7
        return timezone.make_aware(datetime.combine(aujourd_hui + timedelta(days=ecart), time(20, 0)))

    def titres(self, q):
        r = self.client.get('/api/events/', {'q': q})
        self.assertEqual(r.status_code, 200)
        return [e['titre'] for e in r.data['results']]

    def test_jour_abrege_trouve_la_date_puis_le_mot(self):
        self.evenement('Soirée du mercredi', 'publie', True, self.prochain(2))
        self.evenement('Vue sur mer', 'publie', True, self.prochain(0))
        titres = self.titres('mer')
        self.assertEqual(titres[0], 'Soirée du mercredi')
        self.assertIn('Vue sur mer', titres)
        self.assertNotIn('Concert publié', titres)

    def test_jour_en_entier_et_date_complete_comme_sur_les_cartes(self):
        mardi = self.prochain(1)
        self.evenement('Atelier du mardi', 'publie', True, mardi)
        self.evenement('Atelier du jeudi', 'publie', True, self.prochain(3))
        self.assertEqual(self.titres('mardi'), ['Atelier du mardi'])
        mois = ['janv.', 'févr.', 'mars', 'avr.', 'mai', 'juin', 'juil.', 'août',
                'sept.', 'oct.', 'nov.', 'déc.'][mardi.month - 1]
        self.assertEqual(self.titres(f'mar. {mardi.day} {mois}'), ['Atelier du mardi'])


class TriPlusPopulaire(DonneesDeTest):
    def test_tri_par_reservations_favoris_et_vues(self):
        from .models import EventView, Favori
        dans = timezone.now() + timedelta(days=5)
        grand = self.evenement('Grand festival vide', 'publie', True, dans)
        TypeBillet.objects.filter(event=grand).update(capacite=2000)
        reserve = self.evenement('Concert réservé', 'publie', True, dans)
        vu = self.evenement('Expo très vue', 'publie', True, dans)
        favori = self.evenement('Atelier en favori', 'publie', True, dans)
        self.reservation(self.user, reserve)
        self.reservation(self.user2, reserve)
        annulee, _ = self.reservation(self.user, grand)
        annulee.statut = 'annulee'; annulee.save()
        for _ in range(3):
            EventView.objects.create(event=vu, user=self.user)
        Favori.objects.create(user=self.user, event=favori)

        r = self.client.get('/api/events/', {'sort': 'popular'})
        titres = [e['titre'] for e in r.data['results']]
        # 2 réservations = 6 points, 3 vues = 3 points, 1 favori = 2 points, réservation annulée = 0
        self.assertEqual(titres[:3], ['Concert réservé', 'Expo très vue', 'Atelier en favori'])
        self.assertGreater(titres.index('Grand festival vide'), 2)

        r = self.client.get('/api/events/populaires/')
        self.assertEqual(r.data['results'][0]['titre'], 'Concert réservé')


class EvenementsIncontournables(DonneesDeTest):
    def test_a_la_une_puis_bons_plans_puis_populaires(self):
        from users.models import Abonnement, Pack
        from .models import EventView
        dans = timezone.now() + timedelta(days=5)
        pack = Pack.objects.create(nom='Pro', prix=Decimal('50'), mise_en_avant=True)
        Abonnement.objects.create(organisateur=self.orga2, pack=pack, statut='actif',
                                  date_fin=timezone.now() + timedelta(days=30))
        une_1 = self.evenement('Pack A', 'publie', True, dans)
        une_2 = self.evenement('Pack B', 'publie', True, dans)
        Event.objects.filter(pk__in=[une_1.pk, une_2.pk]).update(organisateur=self.orga2)
        from .models import MiseEnAvant
        for e in (une_1, une_2):
            MiseEnAvant.objects.create(event=e, organisateur=self.orga2)
        promo = self.evenement('Promo', 'publie', True, dans)
        TypeBillet.objects.create(event=promo, nom='Promo', prix=Decimal('10'),
                                  prix_original=Decimal('20'), is_bon_plan=True, capacite=5)
        populaire = self.evenement('Très vu', 'publie', True, dans)
        for _ in range(5):
            EventView.objects.create(event=populaire, user=self.user)

        r = self.client.get('/api/events/incontournables/')
        self.assertEqual(r.status_code, 200)
        res = [(e['titre'], e['raison']) for e in r.data['results']]
        # Un seul événement par organisateur abonné, puis le bon plan, puis le plus populaire
        self.assertEqual(res[0][1], 'a_la_une')
        self.assertEqual([raison for _, raison in res].count('a_la_une'), 1)
        self.assertIn(('Promo', 'bon_plan'), res)
        self.assertEqual(res[2], ('Très vu', 'populaire'))
        self.assertLessEqual(len(res), 6)
        titres = [t for t, _ in res]
        self.assertNotIn('Brouillon', titres)
        self.assertNotIn('En attente', titres)

    def test_abonnement_expire_ne_met_pas_a_la_une(self):
        from users.models import Abonnement, Pack
        from .models import MiseEnAvant
        pack = Pack.objects.create(nom='Pro', prix=Decimal('50'), mise_en_avant=True)
        Abonnement.objects.create(organisateur=self.orga, pack=pack, statut='actif',
                                  date_fin=timezone.now() - timedelta(days=1))
        MiseEnAvant.objects.create(event=self.publie, organisateur=self.orga)
        r = self.client.get('/api/events/incontournables/')
        self.assertNotIn('a_la_une', [e['raison'] for e in r.data['results']])


class QuotaMisesEnAvant(DonneesDeTest):
    URL = '/api/events/{}/mettre-en-avant/'

    def abonner(self, quota, mise_en_avant=True):
        from users.models import Abonnement, Pack
        pack = Pack.objects.create(nom=f'Pack {quota}', prix=Decimal('99'),
                                   mise_en_avant=mise_en_avant, mises_en_avant_mois=quota)
        Abonnement.objects.update_or_create(organisateur=self.orga, defaults={
            'pack': pack, 'statut': 'actif', 'date_fin': timezone.now() + timedelta(days=30)})

    def test_quota_du_mois_respecte(self):
        self.abonner(2)
        autres = [self.evenement(f'Concert {i}', 'publie', True, timezone.now() + timedelta(days=4 + i))
                  for i in range(2)]
        self.client.force_authenticate(self.orga)
        r = self.client.post(self.URL.format(self.publie.pk))
        self.assertEqual(r.status_code, 201, r.data)
        self.assertEqual(r.data['quota']['restantes'], 1)
        # Déjà à la une : refusé, sans consommer le quota
        self.assertEqual(self.client.post(self.URL.format(self.publie.pk)).status_code, 400)
        self.assertEqual(self.client.post(self.URL.format(autres[0].pk)).status_code, 201)
        r = self.client.post(self.URL.format(autres[1].pk))
        self.assertEqual(r.status_code, 400)
        self.assertIn('2 mises en avant', r.data['detail'])
        r = self.client.get('/api/events/mises-en-avant/')
        self.assertEqual((r.data['quota']['utilisees'], len(r.data['actives'])), (2, 2))

    def test_pack_sans_mise_en_avant_refuse(self):
        self.abonner(2, mise_en_avant=False)
        self.client.force_authenticate(self.orga)
        self.assertEqual(self.client.post(self.URL.format(self.publie.pk)).status_code, 403)

    def test_seul_l_organisateur_et_un_evenement_publie(self):
        self.abonner(10)
        self.client.force_authenticate(self.orga2)
        self.assertEqual(self.client.post(self.URL.format(self.publie.pk)).status_code, 403)
        self.client.force_authenticate(self.orga)
        self.assertEqual(self.client.post(self.URL.format(self.brouillon.pk)).status_code, 400)

    def test_mise_en_avant_finie_apres_7_jours(self):
        from .models import MiseEnAvant
        self.abonner(10)
        il_y_a_8_jours = timezone.now() - timedelta(days=8)
        MiseEnAvant.objects.create(event=self.publie, organisateur=self.orga, debut=il_y_a_8_jours)
        r = self.client.get('/api/events/incontournables/')
        self.assertNotIn('a_la_une', [e['raison'] for e in r.data['results']])


class CommandeDeDemonstration(APITestCase):
    # Photo en ligne simulée : la commande garde le lien Unsplash
    def test_photos_en_ligne_et_donnees_presentables(self):
        from unittest import mock
        from django.core.management import call_command
        from io import StringIO
        from users.models import Pack

        for nom, mise_en_avant in (('Gratuit', False), ('Pro', False), ('Premium', True)):
            Pack.objects.create(nom=nom, prix=Decimal('0'), mise_en_avant=mise_en_avant,
                                mises_en_avant_mois=10 if mise_en_avant else 0)
        reponse = mock.Mock(status_code=200, headers={'Content-Type': 'image/jpeg'})
        with mock.patch('events.management.commands.preparer_demo.requests.get', return_value=reponse):
            call_command('preparer_demo', stdout=StringIO())

        demo = Event.objects.filter(organisateur__email__endswith='@eventu.test')
        self.assertEqual(demo.count(), 18)
        self.assertFalse(demo.filter(image_url='').exists())
        self.assertTrue(all(e.image_url.startswith('https://images.unsplash.com/') for e in demo))
        r = self.client.get('/api/events/incontournables/')
        raisons = [e['raison'] for e in r.data['results']]
        self.assertEqual(raisons.count('a_la_une'), 2)
        self.assertIn('bon_plan', raisons)
        # Relancer ne crée pas de doublons
        with mock.patch('events.management.commands.preparer_demo.requests.get', return_value=reponse):
            call_command('preparer_demo', stdout=StringIO())
        self.assertEqual(demo.count(), 18)


class VilleLaPlusProche(DonneesDeTest):
    def test_ville_sans_evenement_propose_la_plus_proche(self):
        dans = timezone.now() + timedelta(days=5)
        hammamet = self.evenement('Concert à Hammamet', 'publie', True, dans)
        sfax = self.evenement('Concert à Sfax', 'publie', True, dans)
        Event.objects.filter(pk=hammamet.pk).update(ville='Hammamet')
        Event.objects.filter(pk=sfax.pk).update(ville='Sfax')
        Event.objects.filter(pk=self.publie.pk).update(ville='Sfax')

        r = self.client.get('/api/events/', {'ville': 'Nabeul'})
        self.assertEqual(r.data['ville_proche']['proposee'], 'Hammamet')
        self.assertEqual([e['titre'] for e in r.data['results']], ['Concert à Hammamet'])
        # Même chose quand la ville est écrite dans la recherche, sans accent
        r = self.client.get('/api/events/', {'q': 'gabes'})
        self.assertEqual(r.data['ville_proche']['demandee'], 'Gabès')
        # Une ville qui a des événements, ou un mot qui n'est pas une ville : pas de proposition
        self.assertNotIn('ville_proche', self.client.get('/api/events/', {'ville': 'Sfax'}).data)
        self.assertNotIn('ville_proche', self.client.get('/api/events/', {'q': 'paris'}).data)


class BrouillonSansDate(DonneesDeTest):
    def test_l_organisateur_ouvre_et_modifie_son_brouillon_sans_date(self):
        brouillon = Event.objects.create(titre='Brouillon sans date', statut='brouillon', organisateur=self.orga)
        url = f'/api/events/{brouillon.pk}/'
        self.client.force_authenticate(self.orga)
        self.assertEqual(self.client.get(url, {'edit': 'true'}).status_code, 200)
        r = self.client.patch(url, {'titre': 'Brouillon complété', 'is_draft': True}, format='json')
        self.assertEqual(r.status_code, 200, r.data)
        # Les autres ne le voient toujours pas
        self.client.force_authenticate(self.orga2)
        self.assertEqual(self.client.get(url).status_code, 404)
        self.client.force_authenticate(None)
        self.assertEqual(self.client.get(url).status_code, 404)
        # Et il n'apparaît pas dans la liste publique
        self.assertNotIn(brouillon.pk, [e['id'] for e in self.client.get('/api/events/').data['results']])


class NotificationsAdminTraitees(DonneesDeTest):
    def non_lues(self, admin):
        return Notification.objects.filter(user=admin, lue=False).count()

    def test_valider_ou_refuser_marque_les_notifications_comme_lues(self):
        admin2 = User.objects.create_user('admin2@test.tn', MDP, prenom='B', nom='Admin', role='admin')
        # Un organisateur soumet un événement : les deux admins sont prévenus
        from .models import notifier_admins
        notifier_admins("Nouvel événement à valider", lien="/admin/events", cible=('evenement', self.en_attente.pk))
        notifier_admins("Information sans élément à traiter", lien="/admin")
        self.assertEqual((self.non_lues(self.admin), self.non_lues(admin2)), (2, 2))
        # Un admin valide l'événement : la notification liée est lue pour les deux admins
        self.client.force_authenticate(self.admin)
        self.assertEqual(self.client.post(f'/api/events/{self.en_attente.pk}/valider/').status_code, 200)
        self.assertEqual((self.non_lues(self.admin), self.non_lues(admin2)), (1, 1))
        restante = Notification.objects.get(user=admin2, lue=False)
        self.assertEqual(restante.titre, "Information sans élément à traiter")

    def test_demande_organisateur_traitee(self):
        from users.models import DemandeOrganisateur
        self.client.force_authenticate(self.user)
        r = self.client.post('/api/auth/demande-organisateur/', {
            'nom_organisation': 'Asso test', 'type_organisation': 'association',
            'matricule_fiscal': '1234567/A/M/000', 'adresse': 'Tunis', 'telephone_pro': '+216 71 000 000',
            'description': 'Une description de test', 'categories_prevues': [self.cat.pk]}, format='json')
        self.assertIn(r.status_code, (200, 201), r.data)
        self.assertEqual(self.non_lues(self.admin), 1)
        demande = DemandeOrganisateur.objects.get(user=self.user)
        self.client.force_authenticate(self.admin)
        r = self.client.post(f'/api/auth/admin/demandes-organisateur/{demande.pk}/refuser/', {'motif': 'Incomplet'}, format='json')
        self.assertEqual(r.status_code, 200, r.data)
        self.assertEqual(self.non_lues(self.admin), 0)


class PlusieursCategories(DonneesDeTest):
    def setUp(self):
        super().setUp()
        self.sport = Categorie.objects.create(nom='Sport', is_validee=True)
        self.food = Categorie.objects.create(nom='Food', is_validee=True)
        self.tech = Categorie.objects.create(nom='Tech', is_validee=True)

    def test_creer_avec_trois_categories_au_plus(self):
        self.client.force_authenticate(self.orga)
        r = self.client.post('/api/events/', {
            'titre': 'Course gourmande', 'is_draft': True,
            'categorie_slug': self.sport.slug,
            # La principale répétée et une 4e catégorie sont ignorées
            'autres_categories_slugs': [self.sport.slug, self.food.slug, self.cat.slug, self.tech.slug],
        }, format='json')
        self.assertEqual(r.status_code, 201, r.data)
        event = Event.objects.get(pk=r.data['id'])
        self.assertEqual(event.categorie, self.sport)
        self.assertEqual(set(event.autres_categories.values_list('slug', flat=True)), {self.food.slug, self.cat.slug})

    def test_modifier_les_autres_categories(self):
        self.client.force_authenticate(self.orga)
        url = f'/api/events/{self.publie.pk}/'
        r = self.client.patch(url, {'autres_categories_slugs': [self.food.slug]}, format='json')
        self.assertEqual(r.status_code, 200, r.data)
        self.assertEqual([c['slug'] for c in r.data['autres_categories']], [self.food.slug])
        # Liste vide : on retire les autres catégories
        r = self.client.patch(url, {'autres_categories_slugs': []}, format='json')
        self.assertEqual(r.data['autres_categories'], [])

    def test_le_filtre_trouve_l_evenement_par_une_autre_categorie(self):
        self.publie.autres_categories.add(self.food)
        trouves = self.client.get('/api/events/', {'categorie': self.food.slug}).data['results']
        self.assertEqual([e['id'] for e in trouves], [self.publie.pk])
        # Filtre sur la principale et l'autre catégorie : l'événement n'apparaît qu'une fois
        trouves = self.client.get('/api/events/', {'categorie': f'{self.cat.slug},{self.food.slug}'}).data['results']
        self.assertEqual([e['id'] for e in trouves].count(self.publie.pk), 1)
        # La recherche par mot trouve aussi l'autre catégorie
        trouves = self.client.get('/api/events/', {'q': 'food'}).data['results']
        self.assertIn(self.publie.pk, [e['id'] for e in trouves])

    def test_categorie_utilisee_comme_autre_ne_peut_pas_etre_supprimee(self):
        self.publie.autres_categories.add(self.food)
        self.client.force_authenticate(self.admin)
        r = self.client.delete(f'/api/categories/{self.food.pk}/')
        self.assertEqual(r.status_code, 400)
        self.assertTrue(Categorie.objects.filter(pk=self.food.pk).exists())

    def test_la_page_de_l_evenement_donne_la_carte_de_l_organisateur(self):
        info = self.client.get(f'/api/events/{self.publie.pk}/').data['organisateur_info']
        self.assertEqual(info['nom'], 'Olfa Orga')
        self.assertFalse(info['verifie'])
        self.assertEqual(info['events_count'], Event.objects.filter(
            organisateur=self.orga, statut='publie', is_valide=True).count())


class CreationEtModificationDesBillets(DonneesDeTest):
    def test_l_heure_et_les_tags_sont_enregistres(self):
        self.client.force_authenticate(self.orga)
        r = self.client.post('/api/events/', {
            'titre': 'Soirée', 'is_draft': True, 'categorie_slug': self.cat.slug,
            'date_evenement': '2027-02-20T20:30', 'tags_list': ['jazz', 'live'],
            'types_billets_data': [{'nom': 'Standard', 'prix': 35, 'capacite': 150}],
        }, format='json')
        self.assertEqual(r.status_code, 201, r.data)
        event = Event.objects.get(pk=r.data['id'])
        self.assertEqual(timezone.localtime(event.date_evenement).strftime('%H:%M'), '20:30')
        self.assertEqual(sorted(event.tags.values_list('nom', flat=True)), ['jazz', 'live'])
        self.assertEqual((event.capacite, event.prix), (150, Decimal('35')))

    def test_modifier_les_billets_garde_ceux_deja_reserves(self):
        tb = self.publie.types_billets.first()
        self.reservation(self.user, self.publie)
        ReservationItem.objects.create(reservation=self.publie.reservations.first(), type_billet=tb,
                                       quantite=1, prix_unitaire=0)
        self.client.force_authenticate(self.orga)
        url = f'/api/events/{self.publie.pk}/'
        # Capacité augmentée et un nouveau billet ajouté : le billet réservé est modifié, pas recréé
        r = self.client.patch(url, {'types_billets_data': [
            {'id': tb.id, 'nom': 'Standard', 'prix': 0, 'capacite': 80},
            {'nom': 'VIP', 'prix': 50, 'capacite': 20},
        ]}, format='json')
        self.assertEqual(r.status_code, 200, r.data)
        self.assertTrue(TypeBillet.objects.filter(pk=tb.pk, capacite=80).exists())
        self.assertEqual(self.publie.types_billets.count(), 2)
        self.assertEqual(Event.objects.get(pk=self.publie.pk).capacite, 100)
        # Retirer le billet réservé : refusé, et rien n'est changé
        r = self.client.patch(url, {'titre': 'Nouveau titre', 'types_billets_data': [
            {'nom': 'VIP', 'prix': 50, 'capacite': 20}]}, format='json')
        self.assertEqual(r.status_code, 400)
        self.assertTrue(TypeBillet.objects.filter(pk=tb.pk).exists())
        self.assertNotEqual(Event.objects.get(pk=self.publie.pk).titre, 'Nouveau titre')
        # Capacité plus petite que les places réservées : refusé
        r = self.client.patch(url, {'types_billets_data': [
            {'id': tb.id, 'nom': 'Standard', 'prix': 0, 'capacite': 0}]}, format='json')
        self.assertEqual(r.status_code, 400)


class CommandeVerifierALaUne(DonneesDeTest):
    def test_explique_ce_qui_manque(self):
        from io import StringIO
        from django.core.management import call_command
        sortie = StringIO()
        call_command('verifier_a_la_une', 'Concert publié', stdout=sortie)
        texte = sortie.getvalue()
        self.assertIn("[OK] Publié et validé par l'admin", texte)
        self.assertIn("[X]  Abonnement actif avec l'option « Mise en avant »", texte)
        self.assertIn("n'est PAS à la une", texte)
