import random
from datetime import date, timedelta
from decimal import Decimal

import requests
from django.core.files.base import ContentFile
from django.core.management.base import BaseCommand
from django.db import transaction
from django.utils import timezone
from django.utils.text import slugify

from events.management.commands.seed_nouveaux_events import COORDS, generer_affiche
from events.models import (
    Billet, Categorie, Event, EventView, Favori, MiseEnAvant, Reservation, ReservationItem, Tag,
    TypeBillet,
)
from events.reservations import generer_code_billet
from users.models import Abonnement, DemandeOrganisateur, Interet, Pack, User

# Comptes de démonstration : adresses qui ne peuvent recevoir aucun e-mail réel
DOMAINE = "eventu.test"
MOT_DE_PASSE = "Demo2026!"

COORDS_EN_PLUS = {
    "La Goulette": (36.818100, 10.305000),
    "Monastir": (35.777500, 10.826111),
    "Sfax": (34.740556, 10.760278),
}

# Organisateurs fictifs (noms d'organisation et de contact inventés)
ORGANISATEURS = {
    "jazz": dict(prenom="Sana", nom="Ben Ali", ville="La Marsa", pack="Premium",
                 organisation="Carthage Jazz Club", type="association", telephone="+216 71 000 101",
                 description="Association qui organise des concerts de jazz et des ateliers de musique "
                             "dans la banlieue nord de Tunis."),
    "medina": dict(prenom="Youssef", nom="Mejri", ville="Tunis", pack="Premium",
                   organisation="Médina Culture", type="association", telephone="+216 71 000 102",
                   description="Collectif culturel : théâtre, expositions et soirées de contes dans la "
                               "médina de Tunis."),
    "saveurs": dict(prenom="Leila", nom="Mzoughi", ville="Tunis", pack="Pro",
                    organisation="Saveurs de Tunisie", type="entreprise", telephone="+216 71 000 103",
                    description="Ateliers de cuisine et événements gourmands autour de la gastronomie "
                                "tunisienne."),
    "running": dict(prenom="Anis", nom="Karray", ville="Sousse", pack="Pro",
                    organisation="Sahel Running", type="association", telephone="+216 73 000 104",
                    description="Club de course et de bien-être du Sahel : courses, yoga et randonnées."),
    "nuits": dict(prenom="Meriem", nom="Chebbi", ville="Hammamet", pack="Gratuit",
                  organisation="Nuits de Hammamet", type="entreprise", telephone="+216 72 000 105",
                  description="Soirées et festivals de musique électronique à Hammamet."),
    "tech": dict(prenom="Omar", nom="Feki", ville="Sfax", pack="Gratuit",
                 organisation="TechHub Sfax", type="entreprise", telephone="+216 74 000 106",
                 description="Espace de rencontre pour les développeurs et les start-up de Sfax."),
}

# Participants fictifs (âges, villes et genres variés pour les statistiques)
PARTICIPANTS = [
    ("Yasmine", "Trabelsi", "femme", "Tunis", 1999), ("Mehdi", "Gharbi", "homme", "Sousse", 1995),
    ("Ines", "Jaziri", "femme", "La Marsa", 2001), ("Karim", "Ayari", "homme", "Sfax", 1988),
    ("Salma", "Ben Youssef", "femme", "Hammamet", 1997), ("Amine", "Chaabane", "homme", "Tunis", 2003),
    ("Nour", "Hamdi", "femme", "Monastir", 1992), ("Walid", "Mansouri", "homme", "Nabeul", 1985),
    ("Rania", "Khelifi", "femme", "Tunis", 1979), ("Hedi", "Riahi", "homme", "Sfax", 2006),
]

# Photos Unsplash proposées pour chaque événement (vérifiées au lancement ; sinon affiche générée)
P = {
    "jazz": "photo-1511192336575-5a79af67a629", "brunch": "photo-1533089860892-a7c6f0a88666",
    "galerie": "photo-1577720580479-7d839d829c73", "course": "photo-1452626038306-9aae5e071dd3",
    "standup": "photo-1585699324551-f6c309eedeca", "festival": "photo-1459749411175-04bf5292ceea",
    "foule": "photo-1501281668745-f7f57925c3b4", "conference": "photo-1511578314322-379afb476865",
}

# (titre, organisateur, catégorie, ville, lieu, dans N jours, heure, minute, description, tags,
#  billets [(nom, prix, places, ancien prix si bon plan)], public (enfants, jeunes, adultes), photos)
EVENEMENTS = [
    ("Nuit du jazz à Carthage", "jazz", "Musique", "Carthage", "Terrasse de la Villa Didon", 6, 21, 0,
     "Un quartet de jazz joue les grands standards face à la baie de Tunis. Accueil en musique dès "
     "20 h 30, boissons et petite restauration sur place.",
     ["jazz", "concert", "live"], [("Standard", 35, 120), ("Carré VIP", 80, 30)],
     (False, True, True), [P["jazz"]]),
    ("Concert sous les étoiles : jazz et soul", "jazz", "Musique", "La Marsa",
     "Jardins du Palais Abdellia", 20, 20, 30,
     "Une grande soirée en plein air avec trois groupes de jazz et de soul. Venez tôt pour profiter "
     "du coucher du soleil dans les jardins.",
     ["jazz", "soul", "plein air"], [("Standard", 40, 300, 55)], (False, True, True), [P["foule"]]),
    ("Atelier d'initiation à la trompette", "jazz", "Musique", "La Marsa",
     "Studio du Carthage Jazz Club", 12, 15, 0,
     "Deux heures pour découvrir la trompette avec un musicien professionnel. Instruments prêtés, "
     "aucune connaissance nécessaire.",
     ["atelier", "musique", "débutant"], [("Participation", 0, 20)], (True, True, True),
     ["photo-1511379938547-c1f69419868d", "photo-1507838153414-b4b713384a76"]),
    ("Stand-up : les rires de la Médina", "medina", "Théâtre", "Tunis", "Théâtre municipal de Tunis",
     9, 20, 0,
     "Cinq humoristes tunisiens se succèdent sur scène pour une soirée de stand-up en darija et en "
     "français. Spectacle déconseillé aux moins de 12 ans.",
     ["stand-up", "humour", "spectacle"], [("Parterre", 30, 400), ("Balcon", 20, 200, 30)],
     (False, True, True), [P["standup"]]),
    ("Vernissage : regards sur la Médina", "medina", "Art", "Tunis", "Galerie de la rue du Pacha", 3, 18,
     30,
     "Exposition de peintures et de photographies de six artistes autour de la médina de Tunis. "
     "Rencontre avec les artistes le soir du vernissage.",
     ["exposition", "peinture", "photographie"], [("Entrée libre", 0, 150)], (True, True, True),
     [P["galerie"]]),
    ("Pièce de théâtre : Le Café des souvenirs", "medina", "Théâtre", "Tunis", "Espace El Teatro", 27,
     19, 30,
     "Une comédie touchante sur trois générations qui se retrouvent dans le vieux café du quartier. "
     "Pièce jouée en arabe tunisien.",
     ["théâtre", "comédie"], [("Standard", 25, 250)], (False, True, True),
     ["photo-1503095396549-807759245b35", "photo-1507676184212-d03ab07a01bf"]),
    ("Nuit des contes pour enfants", "medina", "Famille", "Tunis", "Cité de la Culture", 14, 16, 0,
     "Des conteurs racontent les légendes tunisiennes, accompagnés d'un musicien. Un goûter est offert "
     "aux enfants à la fin du spectacle.",
     ["enfants", "contes", "famille"], [("Enfant", 10, 100), ("Adulte", 15, 100)], (True, False, True),
     ["photo-1481627834876-b7833e8f5570", "photo-1503454537195-1dcabb73ffb9"]),
    ("Ciné-club : grands classiques tunisiens", "medina", "Cinéma", "Tunis", "Cité de la Culture",
     16, 18, 30,
     "Projection d'un grand classique du cinéma tunisien, suivie d'un débat avec un critique de cinéma.",
     ["cinéma", "débat"], [("Standard", 8, 180)], (False, True, True),
     ["photo-1489599849927-2ee91cede3ba", "photo-1517604931442-7e0c8ed2963c"]),
    ("Brunch méditerranéen à Sidi Bou Saïd", "saveurs", "Food", "Sidi Bou Saïd",
     "Terrasse panoramique de Sidi Bou Saïd", 4, 11, 0,
     "Un brunch à volonté avec des produits du terroir : pains maison, fromages, fruits de saison et "
     "pâtisseries tunisiennes, face à la mer.",
     ["brunch", "gastronomie"], [("Formule brunch", 60, 60, 80)], (True, True, True), [P["brunch"]]),
    ("Atelier cuisine : couscous et brik", "saveurs", "Food", "Tunis", "Atelier Saveurs de Tunisie",
     11, 10, 0,
     "Apprenez à préparer un couscous au poisson et des briks maison avec une cheffe. Vous repartez "
     "avec les recettes et dégustez vos plats sur place.",
     ["cuisine", "atelier", "couscous"], [("Atelier", 70, 16)], (False, True, True),
     ["photo-1504674900247-0877df9cc836", "photo-1414235077428-338989a2e8c0"]),
    ("Festival street food de La Goulette", "saveurs", "Food", "La Goulette", "Corniche de La Goulette",
     23, 17, 0,
     "Trente stands de cuisine de rue, des concerts et des animations pour toute la famille le long "
     "de la corniche.",
     ["street food", "festival", "famille"], [("Entrée", 5, 1000), ("Pass dégustation", 25, 300, 35)],
     (True, True, True), ["photo-1555939594-58d7cb561ad1", "photo-1504674900247-0877df9cc836"]),
    ("Semi-marathon de la corniche de Sousse", "running", "Sport", "Sousse", "Départ : plage de Boujaafar", 31, 7, 30,
     "Une course de 10 km ou de 21 km le long de la corniche de Sousse. Dossard, t-shirt et "
     "ravitaillements compris.",
     ["course", "marathon", "sport"], [("10 km", 25, 500), ("Semi-marathon 21 km", 40, 500)],
     (False, True, True), [P["course"]]),
    ("Yoga face à la mer à Monastir", "running", "Bien-être", "Monastir", "Plage de la Falaise", 5, 6, 30,
     "Une séance de yoga d'une heure sur la plage, pour tous les niveaux. Apportez votre tapis et une "
     "bouteille d'eau.",
     ["yoga", "bien-être", "plage"], [("Séance", 15, 40)], (False, True, True),
     ["photo-1544367567-0f2fcb009e0b", "photo-1506126613408-eca07ce68773"]),
    ("Randonnée vélo dans le Sahel", "running", "Sport", "Monastir", "Port de plaisance de Monastir",
     17, 8, 0,
     "Une balade à vélo de 35 km entre oliveraies et bord de mer, encadrée par des guides. Location de "
     "vélo possible.",
     ["vélo", "randonnée", "nature"], [("Participation", 20, 80)], (False, True, True),
     ["photo-1517649763962-0c623066013b"]),
    ("Festival électro de Hammamet", "nuits", "Nightlife", "Hammamet", "Scène de la plage de Yasmine",
     38, 22, 0,
     "Deux nuits de musique électronique avec des DJ tunisiens et internationaux, au bord de la mer.",
     ["électro", "festival", "DJ"], [("Early bird", 45, 300, 60), ("Standard", 60, 700)],
     (False, True, True), [P["festival"]]),
    ("Soirée rooftop : sunset DJ set", "nuits", "Nightlife", "Hammamet", "Rooftop de la médina de Yasmine",
     8, 19, 0,
     "Un DJ set au coucher du soleil sur un toit-terrasse avec vue sur la mer. Tenue correcte exigée.",
     ["rooftop", "DJ", "sunset"], [("Standard", 30, 150)], (False, True, True),
     ["photo-1566737236500-c8ac43014a67", "photo-1514525253161-7a46d19cd819"]),
    ("Conférence : l'IA au service des PME", "tech", "Tech", "Sfax", "Technopole de Sfax", 13, 9, 30,
     "Des chefs d'entreprise et des chercheurs montrent comment l'intelligence artificielle aide les "
     "petites entreprises au quotidien. Entrée libre sur inscription.",
     ["IA", "entreprise", "conférence"], [("Inscription", 0, 200)], (False, True, True),
     [P["conference"]]),
    ("Hackathon Sfax 48 h", "tech", "Tech", "Sfax", "TechHub Sfax", 34, 9, 0,
     "Quarante-huit heures pour créer une application en équipe, avec des mentors et un jury de "
     "professionnels. Repas compris.",
     ["hackathon", "développement", "start-up"], [("Place", 10, 60)], (False, True, True),
     ["photo-1504384308090-c894fdcc538d", "photo-1540575467063-178a50c2df87"]),
]

# Mises en avant actives (organisateurs Premium) : un événement chacun
A_LA_UNE = ["Nuit du jazz à Carthage", "Stand-up : les rires de la Médina"]


# Première photo qui répond vraiment (sinon None)
def photo_disponible(identifiants):
    for ident in identifiants:
        url = f"https://images.unsplash.com/{ident}?w=1200&q=80&auto=format&fit=crop"
        try:
            r = requests.get(url, timeout=8, stream=True, headers={"User-Agent": "Eventu-demo"})
            if r.status_code == 200 and r.headers.get("Content-Type", "").startswith("image/"):
                return url
        except requests.RequestException:
            continue
    return None


# Commande : crée des données de démonstration présentables (organisateurs, événements, réservations)
class Command(BaseCommand):
    help = "Crée des organisateurs, participants et événements de démonstration avec photos."

    # Options : tout recréer, ou ne pas chercher de photos en ligne
    def add_arguments(self, parser):
        parser.add_argument("--reinitialiser", action="store_true",
                            help=f"Supprime d'abord les données de démonstration (comptes @{DOMAINE}).")
        parser.add_argument("--sans-photos", action="store_true",
                            help="N'utilise pas de photos en ligne : affiches générées pour tous.")

    # Crée toutes les données de démonstration
    def handle(self, *args, **opts):
        self.rnd = random.Random(2026)
        if opts["reinitialiser"]:
            self.supprimer_demo()

        organisateurs = self.creer_organisateurs()
        participants = self.creer_participants()
        crees = self.creer_evenements(organisateurs, sans_photos=opts["sans_photos"])
        if crees:
            self.creer_activite(crees, participants)
            self.creer_mises_en_avant(crees)
        self.resume(organisateurs, participants, crees)

    # Supprime les comptes de démonstration et tout ce qui leur appartient
    def supprimer_demo(self):
        demo = User.objects.filter(email__endswith=f"@{DOMAINE}")
        with transaction.atomic():
            evenements = Event.objects.filter(organisateur__in=demo)
            Reservation.objects.filter(event__in=evenements).delete()
            Reservation.objects.filter(user__in=demo).delete()
            nb = evenements.count()
            evenements.delete()
            nb_comptes = demo.count()
            demo.delete()
        self.stdout.write(self.style.WARNING(
            f"Supprimé : {nb} événement(s) et {nb_comptes} compte(s) de démonstration."))

    # Organisateurs, leur demande validée et leur abonnement
    def creer_organisateurs(self):
        packs = {p.nom: p for p in Pack.objects.all()}
        resultat = {}
        for cle, o in ORGANISATEURS.items():
            email = f"{slugify(o['organisation'])}@{DOMAINE}"
            user = User.objects.filter(email=email).first()
            if user is None:
                user = User.objects.create_user(
                    email, MOT_DE_PASSE, prenom=o["prenom"], nom=o["nom"], ville=o["ville"],
                    telephone=o["telephone"], is_organisateur=True)
            DemandeOrganisateur.objects.get_or_create(user=user, defaults=dict(
                nom_organisation=o["organisation"], type_organisation=o["type"],
                matricule_fiscal=f"{1000000 + len(resultat)}/A/M/000", adresse=o["ville"],
                telephone_pro=o["telephone"], description=o["description"], statut="valide",
                date_traitement=timezone.now()))
            pack = packs.get(o["pack"])
            if pack:
                Abonnement.objects.update_or_create(organisateur=user, defaults=dict(
                    pack=pack, statut="actif", date_fin=timezone.now() + timedelta(days=30)))
            resultat[cle] = (user, o)
        return resultat

    # Participants avec profil complet et centres d'intérêt
    def creer_participants(self):
        interets = list(Interet.objects.filter(is_official=True))
        resultat = []
        for prenom, nom, genre, ville, annee in PARTICIPANTS:
            email = f"{slugify(prenom)}.{slugify(nom)}@{DOMAINE}"
            user = User.objects.filter(email=email).first()
            if user is None:
                user = User.objects.create_user(
                    email, MOT_DE_PASSE, prenom=prenom, nom=nom, genre=genre, ville=ville,
                    date_naissance=date(annee, self.rnd.randint(1, 12), self.rnd.randint(1, 28)))
                if interets:
                    user.interets.set(self.rnd.sample(interets, min(4, len(interets))))
            resultat.append(user)
        return resultat

    # Événements publiés avec billets et photo (ou affiche générée)
    def creer_evenements(self, organisateurs, sans_photos=False):
        admin = User.objects.filter(role="admin").order_by("id").first()
        maintenant = timezone.localtime()
        crees = []
        for (titre, cle, cat, ville, lieu, jours, heure, minute, desc, tags, billets, public,
             photos) in EVENEMENTS:
            if Event.objects.filter(titre=titre, organisateur__email__endswith=f"@{DOMAINE}").exists():
                continue
            organisateur = organisateurs[cle][0]
            categorie, _ = Categorie.objects.get_or_create(
                nom=cat, defaults={"icone": "Tag", "couleur": "#4F46E5", "is_validee": True})
            quand = (maintenant + timedelta(days=jours)).replace(
                hour=heure, minute=minute, second=0, microsecond=0)
            lat, lng = {**COORDS, **COORDS_EN_PLUS}.get(ville, (None, None))
            publie_le = timezone.now() - timedelta(days=self.rnd.randint(5, 20))
            e = Event.objects.create(
                titre=titre, description=desc, date_evenement=quand, lieu=lieu, ville=ville,
                latitude=Decimal(str(lat)) if lat else None, longitude=Decimal(str(lng)) if lng else None,
                categorie=categorie, organisateur=organisateur, statut="publie", is_valide=True,
                valide_par=admin, date_soumission=publie_le, date_validation=publie_le,
                date_publication=publie_le,
                public_enfants=public[0], public_jeunes=public[1], public_adultes=public[2])
            for t in tags:
                tag, _ = Tag.objects.get_or_create(slug=slugify(t), defaults={"nom": t})
                e.tags.add(tag)
            for i, b in enumerate(billets):
                nom, prix, places = b[:3]
                ancien = b[3] if len(b) > 3 else None
                TypeBillet.objects.create(
                    event=e, nom=nom, prix=Decimal(str(prix)), capacite=places, ordre=i,
                    is_bon_plan=ancien is not None,
                    prix_original=Decimal(str(ancien)) if ancien else None)
            e.update_capacite_et_prix()

            url = None if sans_photos else photo_disponible(photos)
            if url:
                Event.objects.filter(pk=e.pk).update(image_url=url)
                origine = "photo"
            else:
                e.image.save(f"{slugify(titre)[:80]}.jpg",
                             ContentFile(generer_affiche(titre, cat, categorie.couleur or "#4F46E5")),
                             save=True)
                origine = "affiche"
            crees.append(e)
            self.stdout.write(self.style.SUCCESS(
                f"  + {quand:%d/%m %H:%M} | {cat:9} | {ville:13} | {origine:7} | {titre}"))
        return crees

    # Réservations confirmées, vues et favoris répartis sur les 30 derniers jours
    def creer_activite(self, evenements, participants):
        maintenant = timezone.now()
        for user in participants:
            for e in self.rnd.sample(evenements, self.rnd.randint(2, 4)):
                tb = self.rnd.choice(list(e.types_billets.all()))
                quantite = self.rnd.randint(1, 3)
                r = Reservation.objects.create(
                    user=user, event=e, statut="confirmee", total_prix=tb.prix * quantite,
                    date_confirmation=maintenant)
                ReservationItem.objects.create(reservation=r, type_billet=tb, quantite=quantite,
                                               prix_unitaire=tb.prix)
                for _ in range(quantite):
                    Billet.objects.create(reservation=r, type_billet=tb, code=generer_code_billet())
                Reservation.objects.filter(pk=r.pk).update(
                    date_reservation=maintenant - timedelta(days=self.rnd.randint(0, 25),
                                                            hours=self.rnd.randint(0, 23)))
            for e in self.rnd.sample(evenements, self.rnd.randint(2, 5)):
                Favori.objects.get_or_create(user=user, event=e)

        for e in evenements:
            for _ in range(self.rnd.randint(10, 70)):
                connecte = self.rnd.random() < 0.6
                v = EventView.objects.create(
                    event=e, user=self.rnd.choice(participants) if connecte else None,
                    ip_address=None if connecte else f"10.0.{self.rnd.randint(0, 255)}.{self.rnd.randint(1, 254)}")
                EventView.objects.filter(pk=v.pk).update(
                    viewed_at=maintenant - timedelta(days=self.rnd.randint(0, 29),
                                                     hours=self.rnd.randint(0, 23)))

    # Mises en avant en cours pour les organisateurs Premium
    def creer_mises_en_avant(self, evenements):
        for e in evenements:
            if e.titre in A_LA_UNE:
                MiseEnAvant.objects.create(event=e, organisateur=e.organisateur,
                                           debut=timezone.now() - timedelta(days=1))

    # Affiche les comptes à utiliser pendant la présentation
    def resume(self, organisateurs, participants, crees):
        self.stdout.write(self.style.SUCCESS(
            f"\nTerminé : {len(crees)} événement(s) créé(s). Mot de passe de tous les comptes : {MOT_DE_PASSE}"))
        self.stdout.write("\nOrganisateurs :")
        for user, o in organisateurs.values():
            self.stdout.write(f"  {user.email:38} {o['organisation']:22} pack {o['pack']}")
        self.stdout.write("\nParticipants :")
        for user in participants:
            self.stdout.write(f"  {user.email:38} {user.prenom} {user.nom} ({user.ville})")
