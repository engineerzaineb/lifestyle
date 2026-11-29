"""Centres d'intérêt officiels d'Eventu, rangés par catégorie d'événements.

Une catégorie est une famille de classement (Musique, Sport…) ; un centre d'intérêt est un sujet précis
(Jazz, Running…) qui appartient à une catégorie. Cette liste sert à la commande `seed_interets`
et à la migration qui convertit les anciens choix des utilisateurs.
"""

INTERETS_PAR_CATEGORIE = {
    "Musique": ["Jazz", "Rap", "Rock", "Musique classique", "Musique orientale", "Électro"],
    "Spectacle": ["Stand-up", "Magie", "Cirque", "Danse contemporaine"],
    "Théâtre": ["Théâtre classique", "Théâtre contemporain", "Improvisation"],
    "Sport": ["Football", "Running", "Padel", "Arts martiaux"],
    "Bien-être": ["Yoga", "Méditation", "Fitness"],
    "Cinéma": ["Films d'auteur", "Ciné-débat", "Courts métrages"],
    "Tech": ["Intelligence artificielle", "Développement web", "Gaming", "Startups"],
    "Art": ["Peinture", "Photographie", "Calligraphie", "Sculpture"],
    "Culture": ["Lecture", "Histoire", "Science", "Patrimoine"],
    "Food": ["Street food", "Cuisine tunisienne", "Pâtisserie", "Dégustation"],
    "Famille": ["Ateliers enfants", "Sorties nature", "Animaux"],
    "Nightlife": ["Soirées DJ", "Karaoké", "Danse"],
}
