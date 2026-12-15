"""Ajoute de nouveaux événements à venir, chacun avec une image (affiche).

    python manage.py seed_nouveaux_events
    python manage.py seed_nouveaux_events --completer-images
    python manage.py seed_nouveaux_events --organisateur moi@exemple.tn --dossier-images C:\\photos

- Les dates sont calculées à partir d'aujourd'hui (de 6 à 45 jours plus tard).
- L'image est générée aux couleurs de la catégorie, avec une icône (sans texte : l'application
  affiche déjà le titre par-dessus). Avec --dossier-images, une photo
  nommée comme l'événement (ex. soiree-jazz-au-vieux-port-de-bizerte.jpg) est utilisée à la place.
- --completer-images ajoute aussi une affiche aux événements existants qui n'ont pas d'image.
- Un événement dont le titre existe déjà n'est pas recréé.
"""
import io
import os
import random
from datetime import timedelta
from decimal import Decimal

from django.core.files.base import ContentFile
from django.core.management.base import BaseCommand, CommandError
from django.utils import timezone
from django.utils.text import slugify
from PIL import Image, ImageDraw, ImageFilter

from events.models import Categorie, Event, Tag, TypeBillet
from users.models import User

COORDS = {
    "Tunis": (36.806495, 10.181530), "La Marsa": (36.879780, 10.323890),
    "Sidi Bou Saïd": (36.872350, 10.348880), "Carthage": (36.852540, 10.323320),
    "Hammamet": (36.400000, 10.616667), "Sousse": (35.825603, 10.636904),
    "Monastir": (35.777500, 10.826111), "Sfax": (34.740556, 10.760278),
    "Djerba": (33.808888, 10.845833), "Nabeul": (36.451111, 10.735556),
    "Bizerte": (37.274420, 9.873910), "Tozeur": (33.919683, 8.133470),
    "Douz": (33.466667, 9.016667), "Kairouan": (35.678102, 10.096333),
    "El Jem": (35.296389, 10.706944), "Testour": (36.551111, 9.443611),
}

CATEGORIES = {
    "Musique": ("Music", "#EC4899"), "Food": ("Utensils", "#F97316"), "Art": ("Palette", "#84CC16"),
    "Sport": ("Trophy", "#06B6D4"), "Théâtre": ("Drama", "#A855F7"), "Cinéma": ("Film", "#6366F1"),
    "Tech": ("Cpu", "#0891B2"), "Nightlife": ("Moon", "#7C3AED"), "Bien-être": ("Heart", "#16A34A"),
    "Famille": ("Users", "#F59E0B"),
}

# (titre, catégorie, ville, lieu, jours, heure, description, tags, billets, public (enfants, jeunes, adultes))
EVENTS = [
    ("Concert de musique andalouse : malouf et nouba", "Musique", "Testour", "Dar El Malouf", 8, 19,
     "Une soirée consacrée au malouf, la musique andalouse tunisienne, avec un ensemble de musiciens "
     "et de chanteurs de la région.", ["malouf", "andalou", "concert"],
     [("Standard", 25, 150), ("Premier rang", 60, 30)], (False, True, True)),
    ("Soirée jazz au Vieux Port de Bizerte", "Musique", "Bizerte", "Terrasse du Vieux Port", 12, 20,
     "Un quartet de jazz joue sur la terrasse du Vieux Port, face aux bateaux de pêche.",
     ["jazz", "soirée", "port"], [("Standard", 40, 120), ("VIP", 90, 20)], (False, True, True)),
    ("Rap tunisien : la nouvelle scène en live", "Musique", "Tunis", "Salle Le Rio", 19, 20,
     "Cinq jeunes artistes de la scène rap tunisienne se succèdent sur scène le temps d'une soirée.",
     ["rap", "live", "jeunes talents"], [("Fosse", 35, 400)], (False, True, True)),
    ("Nuit électro aux portes du désert", "Nightlife", "Tozeur", "Oasis de Tozeur", 26, 21,
     "Une nuit de musique électronique au milieu des palmiers, avec trois DJ et un spectacle de lumières.",
     ["électro", "désert", "dj"], [("Standard", 70, 300), ("VIP", 150, 40)], (False, True, True)),
    ("Festival des saveurs de Nabeul", "Food", "Nabeul", "Place du marché", 10, 11,
     "Producteurs et chefs du Cap Bon présentent harissa, poteries culinaires et spécialités locales.",
     ["gastronomie", "terroir", "cap bon"], [("Entrée libre", 0, 500), ("Dégustation", 20, 150)],
     (True, True, True)),
    ("Atelier cuisine tunisienne : couscous et brik", "Food", "Sousse", "Atelier Dar Zmen", 15, 10,
     "Un chef vous apprend à rouler le couscous et à plier la brik, puis vous dégustez vos plats.",
     ["cuisine", "atelier", "tradition"], [("Atelier", 45, 16, 60)], (False, True, True)),
    ("Brunch du dimanche face à la mer", "Food", "La Marsa", "Café de la Corniche", 9, 11,
     "Un brunch tunisien et méditerranéen servi en terrasse, avec vue sur la mer.",
     ["brunch", "mer", "dimanche"], [("Formule brunch", 55, 60)], (True, True, True)),
    ("Exposition photo : la Tunisie vue du ciel", "Art", "Tunis", "Cité de la Culture", 6, 10,
     "Une exposition de photographies aériennes des côtes, des oasis et des villes tunisiennes.",
     ["photographie", "exposition", "paysages"], [("Entrée libre", 0, 400)], (True, True, True)),
    ("Atelier mosaïque romaine", "Art", "El Jem", "Maison de l'artisanat", 21, 14,
     "Initiez-vous à la mosaïque romaine et repartez avec votre propre création.",
     ["mosaïque", "atelier", "patrimoine"], [("Atelier", 35, 20)], (True, True, True)),
    ("Semi-marathon de Sousse", "Sport", "Sousse", "Corniche de Boujaafar", 30, 8,
     "Un parcours de 21 km le long de la corniche, ouvert aux coureurs amateurs et confirmés.",
     ["course", "semi-marathon", "running"], [("Dossard 10 km", 30, 400), ("Dossard 21 km", 45, 600)],
     (False, True, True)),
    ("Tournoi de padel amateur", "Sport", "Hammamet", "Club Padel Yasmine", 17, 9,
     "Un tournoi en double pour joueurs débutants et intermédiaires, avec remise de prix.",
     ["padel", "tournoi", "amateur"], [("Inscription par joueur", 25, 64)], (False, True, True)),
    ("Randonnée dans les gorges de Selja", "Sport", "Tozeur", "Gare de Métlaoui (départ)", 33, 7,
     "Une randonnée guidée de 12 km dans les gorges de Selja, déjeuner compris.",
     ["randonnée", "nature", "sud"], [("Randonnée", 60, 40)], (False, True, True)),
    ("Théâtre : une comédie en dialecte tunisien", "Théâtre", "Tunis", "Théâtre municipal de Tunis", 14, 19,
     "Une comédie familiale jouée en dialecte tunisien par une troupe de la capitale.",
     ["comédie", "théâtre", "dialecte"], [("Balcon", 30, 200), ("Orchestre", 50, 150)], (False, True, True)),
    ("Stand-up : soirée des jeunes humoristes", "Théâtre", "Sfax", "Espace culturel de Sfax", 11, 20,
     "Six jeunes humoristes testent leurs nouveaux textes devant le public.",
     ["humour", "stand-up", "soirée"], [("Standard", 20, 180, 25)], (False, True, True)),
    ("Ciné-club : classiques du cinéma tunisien", "Cinéma", "Tunis", "Cinéma Le Colisée", 7, 18,
     "Projection d'un grand classique du cinéma tunisien, suivie d'un débat avec un critique.",
     ["cinéma", "classiques", "débat"], [("Séance", 10, 150)], (False, True, True)),
    ("Courts métrages de jeunes réalisateurs", "Cinéma", "Sousse", "Maison de la culture", 24, 18,
     "Une sélection de courts métrages tunisiens présentés par leurs réalisateurs.",
     ["court métrage", "jeunes talents", "projection"], [("Séance", 15, 120)], (False, True, True)),
    ("Conférence : l'intelligence artificielle au service des PME", "Tech", "Sfax", "Technopole de Sfax", 16, 9,
     "Des chefs d'entreprise et des chercheurs montrent comment l'IA aide les PME au quotidien.",
     ["intelligence artificielle", "PME", "conférence"], [("Entrée libre", 0, 250)], (False, True, True)),
    ("Hackathon Green Tech", "Tech", "Tunis", "Pôle El Ghazala", 28, 9,
     "48 heures pour imaginer des solutions numériques au service de l'environnement.",
     ["hackathon", "environnement", "innovation"], [("Participant", 0, 120)], (False, True, True)),
    ("Retraite bien-être et hammam traditionnel", "Bien-être", "Djerba", "Dar Djerba", 35, 10,
     "Deux jours de détente : hammam traditionnel, massages et ateliers de respiration.",
     ["bien-être", "hammam", "détente"], [("Formule journée", 120, 30)], (False, False, True)),
    ("Yoga au lever du soleil", "Bien-être", "Sidi Bou Saïd", "Jardin du Café des Délices", 13, 7,
     "Une séance de yoga d'une heure pour tous les niveaux, face à la baie de Tunis.",
     ["yoga", "matin", "détente"], [("Séance", 20, 30, 30)], (False, True, True)),
    ("Atelier sciences pour enfants : les volcans", "Famille", "Tunis", "Cité des sciences", 20, 10,
     "Les enfants fabriquent un volcan et découvrent, en s'amusant, comment fonctionne la Terre.",
     ["enfants", "sciences", "atelier"], [("Enfant", 15, 40)], (True, False, False)),
    ("Journée des familles au parc du Belvédère", "Famille", "Tunis", "Parc du Belvédère", 22, 10,
     "Jeux, contes et ateliers créatifs pour toute la famille, au cœur du parc.",
     ["famille", "jeux", "plein air"], [("Entrée", 5, 600)], (True, True, True)),
    ("Soirée saharienne : musique et contes", "Musique", "Douz", "Place Hnich", 40, 18,
     "Musique bédouine, contes du désert et thé à la menthe autour du feu.",
     ["désert", "contes", "musique"], [("Standard", 50, 200)], (True, True, True)),
    ("Salon du livre jeunesse", "Famille", "Kairouan", "Maison de la culture de Kairouan", 45, 9,
     "Auteurs, illustrateurs et ateliers de lecture pour les enfants et les adolescents.",
     ["livres", "jeunesse", "lecture"], [("Entrée libre", 0, 800)], (True, True, False)),
]


# ----------------------------------------------------------------------------- affiches
# Image sans texte : l'application affiche déjà le titre et la catégorie par-dessus.
def _rgb(hexa):
    hexa = hexa.lstrip('#')
    return tuple(int(hexa[i:i + 2], 16) for i in (0, 2, 4))


def _melange(a, b, t):
    return tuple(int(a[i] + (b[i] - a[i]) * t) for i in range(3))


def _icone(d, categorie, cx, cy, s, c):
    """Icône simple dessinée au centre (s = demi-taille), couleur c (RGBA)."""
    w = max(6, s // 9)
    if categorie == 'Musique':
        d.ellipse([cx - s * .9, cy + s * .35, cx - s * .25, cy + s * .85], fill=c)
        d.ellipse([cx + s * .2, cy + s * .2, cx + s * .85, cy + s * .7], fill=c)
        d.rectangle([cx - s * .32, cy - s * .7, cx - s * .2, cy + s * .6], fill=c)
        d.rectangle([cx + s * .73, cy - s * .85, cx + s * .85, cy + s * .45], fill=c)
        d.polygon([(cx - s * .32, cy - s * .7), (cx + s * .85, cy - s * .85), (cx + s * .85, cy - s * .6),
                   (cx - s * .32, cy - s * .45)], fill=c)
    elif categorie == 'Food':
        d.ellipse([cx - s * .7, cy - s * .7, cx + s * .7, cy + s * .7], outline=c, width=w)
        d.ellipse([cx - s * .45, cy - s * .45, cx + s * .45, cy + s * .45], outline=c, width=max(3, w // 2))
        for k in (-1, 0, 1):
            d.rectangle([cx - s * 1.05 + k * s * .09, cy - s * .8, cx - s * 1.0 + k * s * .09, cy - s * .35], fill=c)
        d.rectangle([cx - s * 1.08, cy - s * .4, cx - s * .88, cy - s * .3], fill=c)
        d.rectangle([cx - s * 1.0, cy - s * .35, cx - s * .94, cy + s * .8], fill=c)
        d.ellipse([cx + s * .88, cy - s * .8, cx + s * 1.08, cy + s * .05], fill=c)
        d.rectangle([cx + s * .95, cy - s * .1, cx + s * 1.01, cy + s * .8], fill=c)
    elif categorie == 'Art':
        d.ellipse([cx - s, cy - s * .75, cx + s, cy + s * .75], fill=c)
        trou = (0, 0, 0, 0)
        d.ellipse([cx + s * .25, cy + s * .15, cx + s * .6, cy + s * .5], fill=trou)
        for (dx, dy) in ((-.55, -.25), (-.15, -.45), (.3, -.35), (-.6, .25)):
            d.ellipse([cx + s * dx - s * .14, cy + s * dy - s * .14, cx + s * dx + s * .14, cy + s * dy + s * .14],
                      fill=trou)
    elif categorie == 'Sport':
        d.pieslice([cx - s * .6, cy - s * 1.05, cx + s * .6, cy + s * .25], 0, 180, fill=c)
        d.rectangle([cx - s * .6, cy - s * .75, cx + s * .6, cy - s * .4], fill=c)
        d.arc([cx - s * .95, cy - s * .7, cx - s * .35, cy - s * .05], 90, 270, fill=c, width=w)
        d.arc([cx + s * .35, cy - s * .7, cx + s * .95, cy - s * .05], 270, 90, fill=c, width=w)
        d.rectangle([cx - s * .1, cy + s * .2, cx + s * .1, cy + s * .55], fill=c)
        d.rounded_rectangle([cx - s * .5, cy + s * .55, cx + s * .5, cy + s * .8], radius=s // 12, fill=c)
    elif categorie == 'Théâtre':
        for (dx, sourire) in ((-.45, True), (.45, False)):
            x0 = cx + s * dx
            d.ellipse([x0 - s * .5, cy - s * .7, x0 + s * .5, cy + s * .7], outline=c, width=w)
            d.ellipse([x0 - s * .28, cy - s * .3, x0 - s * .08, cy - s * .12], fill=c)
            d.ellipse([x0 + s * .08, cy - s * .3, x0 + s * .28, cy - s * .12], fill=c)
            if sourire:
                d.arc([x0 - s * .28, cy - s * .05, x0 + s * .28, cy + s * .4], 20, 160, fill=c, width=w)
            else:
                d.arc([x0 - s * .28, cy + s * .2, x0 + s * .28, cy + s * .6], 200, 340, fill=c, width=w)
    elif categorie == 'Cinéma':
        d.rounded_rectangle([cx - s, cy - s * .35, cx + s, cy + s * .75], radius=s // 10, fill=c)
        d.polygon([(cx - s, cy - s * .45), (cx + s * .95, cy - s * .85), (cx + s, cy - s * .6),
                   (cx - s * .95, cy - s * .2)], fill=c)
        for k in range(4):
            x = cx - s * .7 + k * s * .45
            d.polygon([(x, cy - s * .4), (x + s * .18, cy - s * .44), (x + s * .3, cy - s * .2), (x + s * .12, cy - s * .16)],
                      fill=(0, 0, 0, 0))
    elif categorie == 'Tech':
        d.rounded_rectangle([cx - s * .6, cy - s * .6, cx + s * .6, cy + s * .6], radius=s // 8, outline=c, width=w)
        d.rounded_rectangle([cx - s * .28, cy - s * .28, cx + s * .28, cy + s * .28], radius=s // 16, fill=c)
        for k in range(4):
            o = -s * .4 + k * s * .27
            d.rectangle([cx + o - w / 2, cy - s * .95, cx + o + w / 2, cy - s * .6], fill=c)
            d.rectangle([cx + o - w / 2, cy + s * .6, cx + o + w / 2, cy + s * .95], fill=c)
            d.rectangle([cx - s * .95, cy + o - w / 2, cx - s * .6, cy + o + w / 2], fill=c)
            d.rectangle([cx + s * .6, cy + o - w / 2, cx + s * .95, cy + o + w / 2], fill=c)
    elif categorie == 'Nightlife':
        d.ellipse([cx - s * .8, cy - s * .8, cx + s * .8, cy + s * .8], fill=c)
        d.ellipse([cx - s * .4, cy - s * 1.0, cx + s * 1.0, cy + s * .45], fill=(0, 0, 0, 0))
        for (dx, dy, r) in ((.95, -.55, .08), (1.2, -.05, .06), (.85, .4, .05)):
            d.ellipse([cx + s * dx - s * r, cy + s * dy - s * r, cx + s * dx + s * r, cy + s * dy + s * r], fill=c)
    elif categorie == 'Bien-être':
        d.ellipse([cx - s * .85, cy - s * .7, cx + s * .05, cy + s * .15], fill=c)
        d.ellipse([cx - s * .05, cy - s * .7, cx + s * .85, cy + s * .15], fill=c)
        d.polygon([(cx - s * .82, cy - s * .12), (cx + s * .82, cy - s * .12), (cx, cy + s * .85)], fill=c)
    else:  # Famille et autres : ballons
        for (dx, dy, r) in ((-.5, -.25, .38), (.05, -.5, .42), (.55, -.2, .36)):
            x0, y0 = cx + s * dx, cy + s * dy
            d.ellipse([x0 - s * r, y0 - s * r * 1.2, x0 + s * r, y0 + s * r * 1.2], fill=c)
            d.line([(x0, y0 + s * r * 1.2), (cx, cy + s * .95)], fill=c, width=max(3, w // 3))


def generer_affiche(titre, categorie, couleur):
    """Image 1200 x 675 : dégradé aux couleurs de la catégorie, formes décoratives, icône centrale."""
    W, H = 1200, 675
    rnd = random.Random(titre)
    base = _rgb(couleur)
    sombre = _melange(base, (15, 15, 35), 0.6)
    clair = _melange(base, (255, 255, 255), 0.2)
    img = Image.new('RGB', (W, H))
    px = img.load()
    for y in range(H):
        for x in range(0, W, 4):
            c = _melange(clair, sombre, min(1, (x / W) * 0.5 + (y / H) * 0.5))
            for k in range(4):
                if x + k < W:
                    px[x + k, y] = c
    deco = Image.new('RGBA', (W, H), (255, 255, 255, 0))  # fond blanc transparent : le flou ne noircit pas les bords
    d = ImageDraw.Draw(deco)
    for _ in range(8):
        r = rnd.randint(80, 320)
        cx, cy = rnd.randint(-80, W + 80), rnd.randint(-80, H + 80)
        d.ellipse([cx - r, cy - r, cx + r, cy + r], fill=(255, 255, 255, rnd.randint(14, 34)))
    for _ in range(3):
        r = rnd.randint(120, 260)
        cx, cy = rnd.randint(0, W), rnd.randint(0, H)
        d.ellipse([cx - r, cy - r, cx + r, cy + r], outline=(255, 255, 255, 60), width=3)
    deco = deco.filter(ImageFilter.GaussianBlur(1.5))
    img = Image.alpha_composite(img.convert('RGBA'), deco)
    # icône centrale avec une légère ombre (reste visible quand l'image est recadrée)
    # dessinée en grand puis réduite : bords lisses
    K = 3
    grand = Image.new('RGBA', (W * K, H * K), (0, 0, 0, 0))
    _icone(ImageDraw.Draw(grand), categorie, W * K // 2, H * K // 2, 120 * K, (255, 255, 255, 225))
    ic = grand.resize((W, H), Image.LANCZOS)
    ombre = Image.new('RGBA', (W, H), (0, 0, 0, 0))
    ombre.putalpha(ic.getchannel('A').point(lambda a: a * 0.35))
    ombre = ombre.filter(ImageFilter.GaussianBlur(10))
    img = Image.alpha_composite(img, ombre.transform((W, H), Image.AFFINE, (1, 0, -6, 0, 1, -8)))
    img = Image.alpha_composite(img, ic)
    buf = io.BytesIO()
    img.convert('RGB').save(buf, 'JPEG', quality=88, optimize=True)
    return buf.getvalue()


def image_pour(event, dossier=None):
    """Photo du dossier si elle existe (nommée comme l'événement), sinon affiche générée."""
    slug = slugify(event.titre)[:80]
    if dossier:
        for ext in ('.jpg', '.jpeg', '.png', '.webp'):
            chemin = os.path.join(dossier, slug + ext)
            if os.path.exists(chemin):
                with open(chemin, 'rb') as f:
                    return slug + ext, f.read()
    cat = event.categorie
    couleur = (cat.couleur if cat and getattr(cat, 'couleur', '') else '#4F46E5')
    return slug + '.jpg', generer_affiche(event.titre, cat.nom if cat else 'Événement', couleur)


# ----------------------------------------------------------------------------- commande
class Command(BaseCommand):
    help = "Ajoute de nouveaux événements à venir, avec une image (affiche) pour chacun."

    def add_arguments(self, parser):
        parser.add_argument('--organisateur', help="E-mail de l'organisateur des nouveaux événements.")
        parser.add_argument('--dossier-images', help="Dossier de photos nommées comme les événements.")
        parser.add_argument('--completer-images', action='store_true',
                            help="Ajoute aussi une affiche aux événements existants sans image.")

    def handle(self, *args, **opts):
        dossier = opts.get('dossier_images')
        if dossier and not os.path.isdir(dossier):
            raise CommandError(f"Dossier introuvable : {dossier}")

        # organisateur : celui demandé, sinon le premier organisateur, sinon un compte de test
        if opts.get('organisateur'):
            orga = User.objects.filter(email__iexact=opts['organisateur']).first()
            if orga is None:
                raise CommandError(f"Aucun compte avec l'e-mail {opts['organisateur']}.")
        else:
            orga = (User.objects.filter(is_organisateur=True).exclude(role='admin').order_by('id').first()
                    or User.objects.filter(email='organisateur@eventu.tn').first())
            if orga is None:
                orga = User.objects.create_user('organisateur@eventu.tn', 'Organisateur123!',
                                                nom='Eventu', prenom='Officiel')
                self.stdout.write(self.style.WARNING(
                    "Compte créé : organisateur@eventu.tn / Organisateur123! (changez ce mot de passe)"))
        if not orga.is_organisateur:
            orga.is_organisateur = True
            orga.save(update_fields=['is_organisateur'])
        self.stdout.write(f"Organisateur : {orga.email}")

        categories = {}
        for nom, (icone, couleur) in CATEGORIES.items():
            cat, _ = Categorie.objects.get_or_create(
                nom=nom, defaults={'icone': icone, 'couleur': couleur, 'is_validee': True})
            categories[nom] = cat

        maintenant = timezone.localtime()
        crees = ignores = 0
        for (titre, cat, ville, lieu, jours, heure, desc, tags, billets, public) in EVENTS:
            if Event.objects.filter(titre=titre).exists():
                ignores += 1
                continue
            date = (maintenant + timedelta(days=jours)).replace(hour=heure, minute=0, second=0, microsecond=0)
            lat, lng = COORDS.get(ville, (None, None))
            e = Event.objects.create(
                titre=titre, description=desc, date_evenement=date, lieu=lieu, ville=ville,
                latitude=Decimal(str(lat)) if lat else None, longitude=Decimal(str(lng)) if lng else None,
                categorie=categories[cat], organisateur=orga, statut='publie', is_valide=True,
                public_enfants=public[0], public_jeunes=public[1], public_adultes=public[2])
            for t in tags:
                tag, _ = Tag.objects.get_or_create(slug=slugify(t), defaults={'nom': t})
                e.tags.add(tag)
            for i, b in enumerate(billets):
                nom, prix, capacite = b[:3]
                prix_original = b[3] if len(b) > 3 else None
                TypeBillet.objects.create(
                    event=e, nom=nom, prix=Decimal(str(prix)), capacite=capacite, ordre=i,
                    is_bon_plan=prix_original is not None,
                    prix_original=Decimal(str(prix_original)) if prix_original else None)
            e.update_capacite_et_prix()
            nom_fichier, contenu = image_pour(e, dossier)
            e.image.save(nom_fichier, ContentFile(contenu), save=True)
            crees += 1
            self.stdout.write(self.style.SUCCESS(f"  + {date:%d/%m} | {cat:9} | {ville:13} | {titre}"))

        completes = 0
        if opts.get('completer_images'):
            for e in Event.objects.filter(image='').select_related('categorie'):
                nom_fichier, contenu = image_pour(e, dossier)
                e.image.save(nom_fichier, ContentFile(contenu), save=True)
                completes += 1

        self.stdout.write(self.style.SUCCESS(
            f"\nTerminé : {crees} événements créés avec image, {ignores} déjà présents"
            + (f", {completes} événements existants complétés avec une affiche." if opts.get('completer_images')
               else ".")))
