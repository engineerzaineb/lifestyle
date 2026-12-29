from rest_framework import generics, permissions, status
from rest_framework.response import Response
from rest_framework.throttling import ScopedRateThrottle
from rest_framework.views import APIView
from rest_framework_simplejwt.tokens import RefreshToken
from rest_framework_simplejwt.views import TokenObtainPairView
from rest_framework_simplejwt.serializers import TokenObtainPairSerializer
from rest_framework import viewsets

from .models import User, UserLocation, Interet
from events.models import Categorie
from .serializers import (
    RegisterSerializer,
    UserSerializer,
    UserLocationSerializer,
    UpdateLocationSerializer,
    InteretSerializer,
    UpdateInteretsSerializer,
    AuthResponseSerializer,
    UserUpdateSerializer,
    ChangePasswordSerializer,
    PasswordResetRequestSerializer,
    PasswordResetConfirmSerializer,
)
from .emails import send_password_reset_email, send_password_changed_email

# Inscription (nombre d'essais limité)
class RegisterView(generics.CreateAPIView):
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = 'inscription'
    queryset = User.objects.all()
    serializer_class = RegisterSerializer
    permission_classes = [permissions.AllowAny]

    # Crée le compte et renvoie les jetons de connexion
    def create(self, request, *args, **kwargs):
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        user = serializer.save()

        response_data = AuthResponseSerializer.get_response_data(user)
        return Response(response_data, status=status.HTTP_201_CREATED)


# Connexion par e-mail et mot de passe
class CustomTokenObtainPairSerializer(TokenObtainPairSerializer):
    username_field = User.USERNAME_FIELD

    # Vérifie les identifiants et ajoute le profil à la réponse
    def validate(self, attrs):
        if 'email' in attrs:
            attrs['email'] = attrs['email'].lower()

        data = super().validate(attrs)
        data['user'] = UserSerializer(self.user).data
        return data


# Connexion (nombre d'essais limité)
class CustomTokenObtainPairView(TokenObtainPairView):
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = 'connexion'
    serializer_class = CustomTokenObtainPairSerializer


# Déconnexion
class LogoutView(APIView):
    permission_classes = [permissions.IsAuthenticated]

    # Invalide le jeton de rafraîchissement
    def post(self, request):
        try:
            refresh_token = request.data["refresh"]
            token = RefreshToken(refresh_token)
            token.blacklist()
            return Response(
                {"message": "Déconnexion réussie"},
                status=status.HTTP_200_OK
            )
        except KeyError:
            return Response(
                {"error": "Le refresh token est requis"},
                status=status.HTTP_400_BAD_REQUEST
            )
        except Exception as e:
            return Response(
                {"error": str(e)},
                status=status.HTTP_400_BAD_REQUEST
            )


# Profil de l'utilisateur connecté
class MeView(generics.RetrieveUpdateAPIView):
    permission_classes = [permissions.IsAuthenticated]
    http_method_names = ['get', 'patch', 'head', 'options']

    # Renvoie l'utilisateur connecté
    def get_object(self):
        return self.request.user

    # Format des données : modification ou lecture
    def get_serializer_class(self):
        if self.request.method in ('PATCH', 'PUT'):
            return UserUpdateSerializer
        return UserSerializer

    # Modifie le profil et renvoie le profil complet
    def update(self, request, *args, **kwargs):
        response = super().update(request, *args, **kwargs)
        return Response(UserSerializer(request.user).data)


# Mettre à jour la position
class UpdateLocationView(APIView):
    permission_classes = [permissions.IsAuthenticated]

    # Enregistre la nouvelle position de l'utilisateur
    def patch(self, request):
        serializer = UpdateLocationSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        user = request.user

        user.update_location(
            latitude=serializer.validated_data['latitude'],
            longitude=serializer.validated_data['longitude'],
            source=serializer.validated_data.get('source', 'login'),
        )

        return Response(UserSerializer(user).data, status=status.HTTP_200_OK)


# Historique des positions
class MyLocationsView(generics.ListAPIView):
    serializer_class = UserLocationSerializer
    permission_classes = [permissions.IsAuthenticated]

    # Les 50 dernières positions de l'utilisateur
    def get_queryset(self):
        return UserLocation.objects.filter(user=self.request.user)[:50]
# Liste des centres d'intérêt officiels
class InteretListView(generics.ListAPIView):
    queryset = (Interet.objects.filter(is_official=True, categorie__is_validee=True)
                .select_related('categorie').order_by('categorie__nom', 'nom'))
    serializer_class = InteretSerializer
    permission_classes = [permissions.AllowAny]
    pagination_class = None


# Modifier ses centres d'intérêt
class UpdateUserInteretsView(APIView):
    permission_classes = [permissions.IsAuthenticated]

    # Enregistre les centres d'intérêt choisis et personnels
    def patch(self, request):
        serializer = UpdateInteretsSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        user = request.user
        interet_ids = serializer.validated_data.get('interet_ids', [])
        custom_interets = serializer.validated_data.get('custom_interets', [])

        if interet_ids:
            interets = Interet.objects.filter(id__in=interet_ids, is_official=True)
            user.interets.set(interets)
        else:
            user.interets.clear()

        for nom_custom in custom_interets:
            nom_custom = nom_custom.strip()
            if not nom_custom:
                continue
            interet = Interet.objects.filter(nom__iexact=nom_custom).first()
            if interet is None:
                interet = Interet.objects.create(nom=nom_custom[:50].title(), is_official=False)
            user.interets.add(interet)

        return Response(UserSerializer(user).data, status=status.HTTP_200_OK)
# Supprimer son compte (mot de passe, ou le mot SUPPRIMER pour un compte Google/Facebook)
class SupprimerCompteView(APIView):
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = 'mot_de_passe'
    permission_classes = [permissions.IsAuthenticated]

    # Vérifie la confirmation et les réservations ou événements à venir, puis supprime
    def post(self, request):
        from .suppression import raison_de_garder_compte, supprimer_compte

        user = request.user
        if user.role == 'admin' or user.is_superuser:
            return Response(
                {'detail': "Un compte administrateur ne peut pas être supprimé depuis le profil."},
                status=status.HTTP_403_FORBIDDEN,
            )

        if user.has_usable_password():
            if not user.check_password(request.data.get('mot_de_passe') or ''):
                return Response({'mot_de_passe': ["Mot de passe incorrect."]},
                                status=status.HTTP_400_BAD_REQUEST)
        elif (request.data.get('confirmation') or '').strip().upper() != 'SUPPRIMER':
            return Response({'confirmation': ["Écrivez SUPPRIMER pour confirmer."]},
                            status=status.HTTP_400_BAD_REQUEST)

        raison = raison_de_garder_compte(user)
        if raison:
            return Response({'detail': raison}, status=status.HTTP_400_BAD_REQUEST)

        supprimer_compte(user)
        return Response({'detail': "Votre compte a été supprimé."})


# Changer de mot de passe
class ChangePasswordView(APIView):
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = 'mot_de_passe'
    permission_classes = [permissions.IsAuthenticated]

    # Vérifie l'ancien mot de passe et enregistre le nouveau
    def post(self, request):
        serializer = ChangePasswordSerializer(
            data=request.data, context={'request': request}
        )
        serializer.is_valid(raise_exception=True)
        serializer.save()
        return Response({'detail': 'Mot de passe modifié avec succès.'})
# Demander la réinitialisation du mot de passe
class PasswordResetRequestView(APIView):
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = 'mot_de_passe'
    permission_classes = [permissions.AllowAny]

    # Envoie l'e-mail de réinitialisation si le compte existe
    def post(self, request):
        serializer = PasswordResetRequestSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        user = serializer.get_user()
        if user:
            try:
                send_password_reset_email(user)
            except Exception as e:
                print(f"[EMAIL] Échec envoi réinitialisation : {e}")

        return Response({
            'detail': "Si un compte existe pour cette adresse, "
                      "un email vient d'être envoyé."
        })


# Choisir un nouveau mot de passe
class PasswordResetConfirmView(APIView):
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = 'mot_de_passe'
    permission_classes = [permissions.AllowAny]

    # Enregistre le nouveau mot de passe et envoie un e-mail de confirmation
    def post(self, request):
        serializer = PasswordResetConfirmSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        user = serializer.save()

        try:
            send_password_changed_email(user)
        except Exception as e:
            print(f"[EMAIL] Échec notification changement : {e}")

        return Response({'detail': 'Mot de passe réinitialisé avec succès.'})
