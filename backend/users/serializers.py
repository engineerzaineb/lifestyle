from rest_framework import serializers
from rest_framework_simplejwt.tokens import RefreshToken
from django.contrib.auth.password_validation import validate_password
from events.validators import verifier_taille_image
from .models import User, UserLocation, Interet
from .models import DemandeOrganisateur
from .models import JournalActivite
from django.contrib.auth.tokens import default_token_generator
from django.utils.encoding import force_str
from django.utils.http import urlsafe_base64_decode

from events.models import Categorie


# Vérifie la date de naissance (pas dans le futur, au moins 13 ans)
def valider_date_naissance(value):
    if value is None:
        return value
    from datetime import date
    today = date.today()
    if value > today:
        raise serializers.ValidationError("La date de naissance ne peut pas être dans le futur.")
    age = today.year - value.year - ((today.month, today.day) < (value.month, value.day))
    if age < 13:
        raise serializers.ValidationError("Vous devez avoir au moins 13 ans.")
    return value


# Catégorie d'un centre d'intérêt
class CategorieDInteretSerializer(serializers.ModelSerializer):
    class Meta:
        model = Categorie
        fields = ['id', 'nom', 'icone', 'couleur']


# Données d'un centre d'intérêt
class InteretSerializer(serializers.ModelSerializer):
    categorie = CategorieDInteretSerializer(read_only=True)

    class Meta:
        model = Interet
        fields = ['id', 'nom', 'slug', 'is_official', 'categorie']


# Données d'une position de l'utilisateur
class UserLocationSerializer(serializers.ModelSerializer):
    class Meta:
        model = UserLocation
        fields = [
            'id',
            'latitude',
            'longitude',
            'detected_at',
            'source',
            'ville_detectee',
        ]
        read_only_fields = ['id', 'detected_at']


# Données du profil de l'utilisateur
class UserSerializer(serializers.ModelSerializer):
    has_location = serializers.BooleanField(read_only=True)
    interets = InteretSerializer(many=True, read_only=True)
    # Faux pour un compte créé avec Google ou Facebook (pas de mot de passe)
    a_mot_de_passe = serializers.BooleanField(source='has_usable_password', read_only=True)

    class Meta:
        model = User
        fields = [
            'id',
            'email',
            'nom',
            'prenom',
            'telephone',
            'ville',
            'date_naissance',
            'genre',
            'role',
            'is_organisateur',
            'current_latitude',
            'current_longitude',
            'last_location_update',
            'has_location',
            'interets',
            'is_active',
            'created_at',
            'a_mot_de_passe',
        ]
        read_only_fields = ['id', 'is_active', 'created_at', 'last_location_update']


# Données reçues pour l'inscription
class RegisterSerializer(serializers.ModelSerializer):
    password = serializers.CharField(
        write_only=True,
        required=True,
        validators=[validate_password],
        min_length=8,
    )

    latitude = serializers.DecimalField(
        max_digits=11,
        decimal_places=6,
        required=False,
        allow_null=True,
        write_only=True,
    )
    longitude = serializers.DecimalField(
        max_digits=11,
        decimal_places=6,
        required=False,
        allow_null=True,
        write_only=True,
    )

    class Meta:
        model = User
        fields = [
            'email',
            'nom',
            'prenom',
            'telephone',
            'ville',
            'date_naissance',
            'genre',
            'latitude',
            'longitude',
            'password',
        ]
        extra_kwargs = {
            'telephone': {'required': False, 'allow_blank': True},
            'ville': {'required': False, 'allow_blank': True},
            'date_naissance': {'required': False},
            'genre': {'required': False, 'allow_blank': True},
        }

    # Vérifie la date de naissance
    def validate_date_naissance(self, value):
        return valider_date_naissance(value)

    # Vérifie que l'e-mail n'est pas déjà utilisé
    def validate_email(self, value):
        if User.objects.filter(email=value.lower()).exists():
            raise serializers.ValidationError("Cet email est déjà utilisé.")
        return value.lower()

    # Vérifie la latitude
    def validate_latitude(self, value):
        if value is not None and (value < -90 or value > 90):
            raise serializers.ValidationError("La latitude doit être entre -90 et 90.")
        return value

    # Vérifie la longitude
    def validate_longitude(self, value):
        if value is not None and (value < -180 or value > 180):
            raise serializers.ValidationError("La longitude doit être entre -180 et 180.")
        return value

    # Crée le compte avec le rôle utilisateur
    def create(self, validated_data):
        latitude = validated_data.pop('latitude', None)
        longitude = validated_data.pop('longitude', None)
        password = validated_data.pop('password')

        validated_data['role'] = 'utilisateur'

        user = User.objects.create_user(password=password, **validated_data)

        if latitude is not None and longitude is not None:
            user.update_location(latitude, longitude, source='register')

        return user

    # Vérifie le numéro de téléphone
    def validate_telephone(self, value):
        if not value:
            return value
        cleaned = value.replace(' ', '').replace('-', '')
        if not cleaned.lstrip('+').isdigit():
            raise serializers.ValidationError("Numéro de téléphone invalide : chiffres uniquement.")
        return value.strip()


# Données reçues pour mettre à jour la position
class UpdateLocationSerializer(serializers.Serializer):
    latitude = serializers.DecimalField(max_digits=11, decimal_places=6)
    longitude = serializers.DecimalField(max_digits=11, decimal_places=6)
    source = serializers.ChoiceField(
        choices=['login', 'manual', 'event_view'],
        default='login',
        required=False,
    )

    # Vérifie la latitude
    def validate_latitude(self, value):
        if value < -90 or value > 90:
            raise serializers.ValidationError("La latitude doit être entre -90 et 90.")
        return value

    # Vérifie la longitude
    def validate_longitude(self, value):
        if value < -180 or value > 180:
            raise serializers.ValidationError("La longitude doit être entre -180 et 180.")
        return value


# Données reçues pour modifier les centres d'intérêt
class UpdateInteretsSerializer(serializers.Serializer):
    interet_ids = serializers.ListField(
        child=serializers.IntegerField(),
        required=False,
        default=list,
    )

    custom_interets = serializers.ListField(
        child=serializers.CharField(max_length=50),
        required=False,
        default=list,
    )


# Réponse après connexion : jetons JWT et profil
class AuthResponseSerializer:
    # Crée le jeton d'accès et le jeton de rafraîchissement
    @staticmethod
    def get_response_data(user):
        refresh = RefreshToken.for_user(user)
        return {
            'access': str(refresh.access_token),
            'refresh': str(refresh),
            'user': UserSerializer(user).data,
        }


# Données reçues pour une demande d'organisateur
class DemandeOrganisateurCreateSerializer(serializers.ModelSerializer):
    nouvelles_categories = serializers.ListField(
        child=serializers.CharField(max_length=100),
        required=False, write_only=True,
    )

    class Meta:
        model = DemandeOrganisateur
        fields = [
            'nom_organisation', 'type_organisation', 'matricule_fiscal',
            'adresse', 'telephone_pro', 'description', 'site_web', 'reseaux_sociaux', 'logo',
            'categories_prevues', 'nouvelles_categories',
        ]

    # Vérifie la taille du logo
    def validate_logo(self, value):
        return verifier_taille_image(value)

    # Crée la demande et les nouvelles catégories proposées
    def create(self, validated_data):
        from django.utils.text import slugify
        from events.models import Categorie

        nouvelles = validated_data.pop('nouvelles_categories', [])
        categories = validated_data.pop('categories_prevues', [])

        demande = DemandeOrganisateur.objects.create(**validated_data)

        if categories:
            demande.categories_prevues.set(categories)

        for nom in nouvelles:
            nom = (nom or '').strip()
            if not nom:
                continue
            cat, _ = Categorie.objects.get_or_create(
                slug=slugify(nom),
                defaults={'nom': nom, 'is_validee': False, 'icone': 'FolderPlus'},
            )
            demande.categories_prevues.add(cat)

        return demande


# Données d'une demande d'organisateur
class DemandeOrganisateurReadSerializer(serializers.ModelSerializer):
    user_email = serializers.CharField(source='user.email', read_only=True)
    user_nom = serializers.CharField(source='user.nom', read_only=True)
    user_prenom = serializers.CharField(source='user.prenom', read_only=True)
    categories_prevues_noms = serializers.SerializerMethodField()
    traite_par_email = serializers.CharField(source='traite_par.email', read_only=True)

    class Meta:
        model = DemandeOrganisateur
        fields = [
            'id', 'user_email', 'user_nom', 'user_prenom',
            'nom_organisation', 'type_organisation', 'matricule_fiscal',
            'adresse', 'telephone_pro', 'description', 'site_web', 'reseaux_sociaux', 'logo',
            'categories_prevues', 'categories_prevues_noms',
            'statut', 'motif_refus',
            'date_demande', 'date_traitement', 'traite_par_email',
        ]
        read_only_fields = ['statut', 'motif_refus', 'date_demande', 'date_traitement']

    # Noms des catégories prévues
    def get_categories_prevues_noms(self, obj):
        return [c.nom for c in obj.categories_prevues.all()]


# Données de l'historique des demandes
class HistoriqueDemandeSerializer(serializers.ModelSerializer):
    evenement_label = serializers.CharField(source='get_evenement_display', read_only=True)

    class Meta:
        from .models import HistoriqueDemandeOrganisateur
        model = HistoriqueDemandeOrganisateur
        fields = ['id', 'evenement', 'evenement_label', 'motif', 'nom_organisation', 'created_at']
    

# Données d'un utilisateur dans la liste de l'admin
class AdminUserListSerializer(serializers.ModelSerializer):
    nom_complet = serializers.SerializerMethodField()
    nb_events = serializers.SerializerMethodField()
    nb_reservations = serializers.SerializerMethodField()
    demande_statut = serializers.SerializerMethodField()
    abonnement = serializers.SerializerMethodField()
    est_supprime = serializers.SerializerMethodField()

    class Meta:
        model = User
        fields = [
            'id', 'email', 'nom', 'prenom', 'nom_complet',
            'telephone', 'ville', 'role', 'is_organisateur',
            'is_active', 'created_at',
            'nb_events', 'nb_reservations', 'demande_statut', 'abonnement',
            'est_supprime',
        ]
        read_only_fields = fields

    # Vrai si le compte a été supprimé (par l'utilisateur ou un administrateur)
    def get_est_supprime(self, obj):
        from .suppression import est_supprime
        return est_supprime(obj)

    # Nom complet de l'utilisateur
    def get_nom_complet(self, obj):
        return f"{obj.prenom} {obj.nom}".strip() or obj.email

    # Nombre d'événements organisés
    def get_nb_events(self, obj):
        return obj.evenements_organises.count()

    # Nombre de réservations confirmées
    def get_nb_reservations(self, obj):
        return obj.reservations.filter(statut='confirmee').count()

    # Statut de la demande d'organisateur
    def get_demande_statut(self, obj):
        demande = getattr(obj, 'demande_organisateur', None)
        return demande.statut if demande else None

    # Abonnement de l'organisateur
    def get_abonnement(self, obj):
        if not obj.is_organisateur:
            return None
        abonnement = getattr(obj, 'abonnement', None)
        if not abonnement:
            return None
        from .serializers_packs import AbonnementSerializer
        return AbonnementSerializer(abonnement).data

# Données reçues pour modifier le profil
class UserUpdateSerializer(serializers.ModelSerializer):
    class Meta:
        model = User
        fields = ['nom', 'prenom', 'telephone', 'ville', 'date_naissance', 'genre']
        extra_kwargs = {
            'nom': {'required': False},
            'prenom': {'required': False},
            'telephone': {'required': False, 'allow_blank': True},
            'ville': {'required': False, 'allow_blank': True},
            'date_naissance': {'required': False},
            'genre': {'required': False, 'allow_blank': True},
        }

    # Vérifie la date de naissance
    def validate_date_naissance(self, value):
        return valider_date_naissance(value)

    # Vérifie le nom
    def validate_nom(self, value):
        if value is not None and len(value.strip()) < 2:
            raise serializers.ValidationError("Le nom doit contenir au moins 2 caractères.")
        return value.strip()

    # Vérifie le prénom
    def validate_prenom(self, value):
        if value is not None and len(value.strip()) < 2:
            raise serializers.ValidationError("Le prénom doit contenir au moins 2 caractères.")
        return value.strip()

    # Vérifie le numéro de téléphone
    def validate_telephone(self, value):
        if not value:
            return value
        cleaned = value.replace(' ', '').replace('-', '')
        if not cleaned.lstrip('+').isdigit():
            raise serializers.ValidationError("Numéro de téléphone invalide.")
        return value.strip()


# Données reçues pour changer de mot de passe
class ChangePasswordSerializer(serializers.Serializer):
    old_password = serializers.CharField(write_only=True)
    new_password = serializers.CharField(
        write_only=True,
        min_length=8,
        validators=[validate_password],
    )

    # Vérifie le mot de passe actuel
    def validate_old_password(self, value):
        user = self.context['request'].user
        if not user.check_password(value):
            raise serializers.ValidationError("Mot de passe actuel incorrect.")
        return value

    # Le nouveau mot de passe doit être différent de l'ancien
    def validate(self, attrs):
        if attrs['old_password'] == attrs['new_password']:
            raise serializers.ValidationError({
                'new_password': "Le nouveau mot de passe doit être différent de l'ancien."
            })
        return attrs

    # Enregistre le nouveau mot de passe
    def save(self, **kwargs):
        user = self.context['request'].user
        user.set_password(self.validated_data['new_password'])
        user.save(update_fields=['password'])
        return user

# Données reçues pour demander une réinitialisation
class PasswordResetRequestSerializer(serializers.Serializer):
    email = serializers.EmailField()

    # Compte actif lié à l'e-mail
    def get_user(self):
        return User.objects.filter(
            email__iexact=self.validated_data['email'], is_active=True
        ).first()


# Données reçues pour réinitialiser le mot de passe
class PasswordResetConfirmSerializer(serializers.Serializer):
    uid = serializers.CharField()
    token = serializers.CharField()
    new_password = serializers.CharField(
        write_only=True, min_length=8, validators=[validate_password]
    )

    # Vérifie le lien (uid et jeton)
    def validate(self, attrs):
        try:
            uid = force_str(urlsafe_base64_decode(attrs['uid']))
            user = User.objects.get(pk=uid)
        except (TypeError, ValueError, OverflowError, User.DoesNotExist):
            raise serializers.ValidationError({'uid': "Lien invalide."})

        if not default_token_generator.check_token(user, attrs['token']):
            raise serializers.ValidationError({
                'token': "Ce lien a expiré ou a déjà été utilisé."
            })

        attrs['_user'] = user
        return attrs

    # Enregistre le nouveau mot de passe
    def save(self, **kwargs):
        user = self.validated_data['_user']
        user.set_password(self.validated_data['new_password'])
        user.save(update_fields=['password'])
        return user


# Données d'une ligne du journal d'activité
class JournalActiviteSerializer(serializers.ModelSerializer):
    type_label = serializers.CharField(source='get_type_cible_display', read_only=True)
    action_label = serializers.CharField(source='get_action_display', read_only=True)

    class Meta:
        model = JournalActivite
        fields = [
            'id', 'type_cible', 'type_label', 'action', 'action_label',
            'cible_id', 'cible_nom', 'acteur', 'acteur_nom',
            'concerne', 'concerne_nom', 'motif', 'details', 'created_at',
        ]
        read_only_fields = fields
