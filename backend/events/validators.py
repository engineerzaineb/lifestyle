from rest_framework import serializers

TAILLE_MAX_IMAGE_MO = 5


# Refuse une image trop lourde
def verifier_taille_image(fichier, max_mo=TAILLE_MAX_IMAGE_MO):
    if fichier and fichier.size > max_mo * 1024 * 1024:
        raise serializers.ValidationError(f"L'image ne doit pas dépasser {max_mo} Mo.")
    return fichier
