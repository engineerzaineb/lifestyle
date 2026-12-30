import math

from django.utils.text import slugify

# Coordonnées des villes de Tunisie (latitude, longitude)
COORDONNEES_VILLES = {
    "Tunis": (36.8065, 10.1815), "La Marsa": (36.8782, 10.3247), "Sidi Bou Saïd": (36.8687, 10.3417),
    "Carthage": (36.8528, 10.3233), "La Goulette": (36.8181, 10.3050), "Ariana": (36.8625, 10.1956),
    "Ben Arous": (36.7531, 10.2189), "Manouba": (36.8101, 10.0863), "Zaghouan": (36.4029, 10.1429),
    "Bizerte": (37.2744, 9.8739), "Nabeul": (36.4561, 10.7376), "Hammamet": (36.4000, 10.6167),
    "Sousse": (35.8256, 10.6370), "Monastir": (35.7643, 10.8113), "Mahdia": (35.5047, 11.0622),
    "El Jem": (35.2964, 10.7069), "Sfax": (34.7406, 10.7603), "Kairouan": (35.6781, 10.0963),
    "Gabès": (33.8815, 10.0982), "Djerba": (33.8750, 10.8575), "Zarzis": (33.5036, 11.1122),
    "Medenine": (33.3549, 10.5055), "Tataouine": (32.9297, 10.4518), "Kasserine": (35.1676, 8.8365),
    "Gafsa": (34.4250, 8.7842), "Tozeur": (33.9197, 8.1335), "Kebili": (33.7044, 8.9690),
    "Douz": (33.4667, 9.0167), "Jendouba": (36.5011, 8.7802), "Beja": (36.7256, 9.1817),
    "Siliana": (36.0849, 9.3708), "Kef": (36.1742, 8.7049), "Sidi Bouzid": (35.0382, 9.4849),
    "Testour": (36.5511, 9.4436),
}

# Index sans accents ni majuscules : « beja », « béja » et « Le Kef » trouvent la ville
_INDEX = {slugify(nom): nom for nom in COORDONNEES_VILLES}
_INDEX.update({"le-kef": "Kef", "sidi-bou-said": "Sidi Bou Saïd", "houmt-souk": "Djerba"})


# Nom officiel d'une ville écrite librement (ou None si ce n'est pas une ville connue)
def ville_connue(texte):
    return _INDEX.get(slugify(texte or ""))


# Coordonnées d'une ville (ou None)
def coordonnees(ville):
    nom = ville_connue(ville)
    return COORDONNEES_VILLES.get(nom) if nom else None


# Distance à vol d'oiseau entre deux points, en kilomètres (formule de haversine)
def distance_km(a, b):
    lat1, lon1, lat2, lon2 = map(math.radians, (a[0], a[1], b[0], b[1]))
    h = (math.sin((lat2 - lat1) / 2) ** 2
         + math.cos(lat1) * math.cos(lat2) * math.sin((lon2 - lon1) / 2) ** 2)
    return 6371 * 2 * math.asin(math.sqrt(h))
