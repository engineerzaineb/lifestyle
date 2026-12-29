PALIERS = [
    (15, 'Platinum', 15, '#7C3AED'),
    (7,  'Gold',     10, '#EAB308'),
    (3,  'Silver',   5,  '#94A3B8'),
    (0,  'Membre',   0,  '#64748B'),
]


# Nombre de réservations confirmées de l'utilisateur
def compter_reservations_confirmees(user):
    if not user.is_authenticated:
        return 0
    return user.reservations.filter(statut='confirmee').count()


# Palier de fidélité actuel et palier suivant de l'utilisateur
def get_palier_info(user):
    nb = compter_reservations_confirmees(user)

    for i, (seuil, nom, remise, couleur) in enumerate(PALIERS):
        if nb >= seuil:
            palier_actuel = {'nom': nom, 'remise_pct': remise, 'couleur': couleur, 'seuil': seuil}
            if i > 0:
                seuil_suivant, nom_suivant, remise_suivante, _ = PALIERS[i - 1]
                suivant = {
                    'nom': nom_suivant,
                    'remise_pct': remise_suivante,
                    'seuil': seuil_suivant,
                    'reservations_restantes': seuil_suivant - nb,
                }
            else:
                suivant = None
            return {
                'nb_reservations': nb,
                'palier': palier_actuel,
                'palier_suivant': suivant,
            }

    return {'nb_reservations': nb, 'palier': None, 'palier_suivant': None}


# Pourcentage de remise fidélité de l'utilisateur
def remise_fidelite_pct(user):
    info = get_palier_info(user)
    return info['palier']['remise_pct'] if info['palier'] else 0
