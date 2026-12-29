import re

from rest_framework import serializers
from .models import Pack, Abonnement


# Données d'un pack
class PackSerializer(serializers.ModelSerializer):
    avantages_liste = serializers.ListField(read_only=True)
    est_gratuit = serializers.BooleanField(read_only=True)
    est_illimite = serializers.BooleanField(read_only=True)
    nb_abonnes = serializers.SerializerMethodField()

    class Meta:
        model = Pack
        fields = [
            'id', 'nom', 'description',
            'prix', 'duree',
            'limite_evenements', 'commission_pct',
            'avantages', 'avantages_liste',
            'is_actif', 'ordre',
            'mise_en_avant', 'stats_avancees', 'support_prioritaire', 'badge_verifie',
            'max_billets_par_event', 'max_types_billets', 'mises_en_avant_mois',
            'couleur', 'etiquette', 'prix_barre', 'essai_jours',
            'est_gratuit', 'est_illimite', 'nb_abonnes',
            'created_at', 'updated_at',
        ]
        read_only_fields = ['id', 'created_at', 'updated_at']

    # Nombre d'organisateurs abonnés au pack
    def get_nb_abonnes(self, obj):
        return obj.abonnements.count()

    # Le prix ne peut pas être négatif
    def validate_prix(self, value):
        if value < 0:
            raise serializers.ValidationError("Le prix ne peut pas être négatif.")
        return value

    # La commission doit être entre 0 et 100 %
    def validate_commission_pct(self, value):
        if value < 0 or value > 100:
            raise serializers.ValidationError("La commission doit être comprise entre 0 et 100 %.")
        return value

    # Vérifie le format de la couleur (#RRGGBB)
    def validate_couleur(self, value):
        if not re.fullmatch(r"#[0-9A-Fa-f]{6}", value or ""):
            raise serializers.ValidationError("Couleur invalide (format attendu : #RRGGBB).")
        return value

    # Le prix barré doit être supérieur au prix
    def validate(self, attrs):
        prix = attrs.get('prix', getattr(self.instance, 'prix', 0))
        prix_barre = attrs.get('prix_barre', getattr(self.instance, 'prix_barre', None))
        if prix_barre is not None and prix_barre <= prix:
            raise serializers.ValidationError(
                {'prix_barre': "Le prix barré doit être supérieur au prix du pack."})
        return attrs


# Données d'un abonnement
class AbonnementSerializer(serializers.ModelSerializer):
    pack = PackSerializer(read_only=True)
    pack_id = serializers.PrimaryKeyRelatedField(
        queryset=Pack.objects.all(), source='pack', write_only=True
    )
    organisateur_email = serializers.EmailField(
        source='organisateur.email', read_only=True
    )
    organisateur_nom = serializers.SerializerMethodField()
    events_utilises = serializers.SerializerMethodField()
    events_restants = serializers.SerializerMethodField()
    est_expire = serializers.BooleanField(read_only=True)
    est_actif = serializers.BooleanField(read_only=True)

    class Meta:
        model = Abonnement
        fields = [
            'id', 'organisateur', 'organisateur_email', 'organisateur_nom',
            'pack', 'pack_id',
            'date_debut', 'date_fin', 'statut', 'est_expire', 'est_actif',
            'events_utilises', 'events_restants',
            'created_at', 'updated_at',
        ]
        read_only_fields = [
            'id', 'organisateur', 'date_debut', 'created_at', 'updated_at',
        ]

    # Nom de l'organisateur abonné
    def get_organisateur_nom(self, obj):
        return f"{obj.organisateur.prenom} {obj.organisateur.nom}".strip()

    # Nombre d'événements actifs
    def get_events_utilises(self, obj):
        return obj.events_utilises()

    # Nombre d'événements encore disponibles
    def get_events_restants(self, obj):
        return obj.events_restants()
