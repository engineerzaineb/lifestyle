"""Contrôles communs sur les fichiers envoyés par les utilisateurs."""
from rest_framework import serializers

TAILLE_MAX_IMAGE_MO = 5


def verifier_taille_image(fichier, max_mo=TAILLE_MAX_IMAGE_MO):
    """Refuse une image plus lourde que max_mo mégaoctets.
    (Le type est déjà vérifié par ImageField : seule une vraie image est acceptée.)"""
    if fichier and fichier.size > max_mo * 1024 * 1024:
        raise serializers.ValidationError(f"L'image ne doit pas dépasser {max_mo} Mo.")
    return fichier
