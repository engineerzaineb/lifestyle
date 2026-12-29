import requests
from django.conf import settings
from rest_framework.views import APIView
from rest_framework.response import Response
from rest_framework.throttling import ScopedRateThrottle
from rest_framework import status, permissions
from rest_framework_simplejwt.tokens import RefreshToken

from .models import User
from .serializers import UserSerializer


# Jetons JWT et profil pour la connexion sociale
def _jwt_response_for(user):
    refresh = RefreshToken.for_user(user)
    return {
        'access': str(refresh.access_token),
        'refresh': str(refresh),
        'user': UserSerializer(user).data,
        # Vrai si le compte vient d'être créé (inscription avec Google ou Facebook)
        'nouveau': getattr(user, 'est_nouveau', False),
    }


# Retrouve le compte par e-mail ou le crée
def _get_or_create_user(email, prenom='', nom=''):
    email = (email or '').lower().strip()
    user = User.objects.filter(email=email).first()
    if user:
        return user
    user = User(email=email, prenom=prenom or '', nom=nom or '')
    user.set_unusable_password()
    user.save()
    user.est_nouveau = True
    return user


# Vérifie le jeton Google et renvoie les informations du compte
def _google_access_token(token, expected_client_id):
    try:
        info = requests.get(
            'https://oauth2.googleapis.com/tokeninfo',
            params={'access_token': token},
            timeout=10,
        )
    except requests.RequestException:
        return None, Response({'detail': 'Impossible de contacter Google.'},
                              status=status.HTTP_502_BAD_GATEWAY)
    if info.status_code != 200:
        return None, Response({'detail': 'Token Google invalide.'},
                              status=status.HTTP_401_UNAUTHORIZED)
    info = info.json()

    if not expected_client_id or expected_client_id not in (info.get('aud'), info.get('azp')):
        return None, Response({'detail': "Ce token n'a pas été émis pour cette application."},
                              status=status.HTTP_401_UNAUTHORIZED)

    try:
        profil = requests.get(
            'https://openidconnect.googleapis.com/v1/userinfo',
            headers={'Authorization': f'Bearer {token}'},
            timeout=10,
        )
    except requests.RequestException:
        return None, Response({'detail': 'Impossible de contacter Google.'},
                              status=status.HTTP_502_BAD_GATEWAY)
    if profil.status_code != 200:
        return None, Response({'detail': 'Token Google invalide.'},
                              status=status.HTTP_401_UNAUTHORIZED)
    data = profil.json()
    if str(data.get('email_verified')).lower() != 'true':
        return None, Response({'detail': "L'adresse e-mail Google n'est pas vérifiée."},
                              status=status.HTTP_400_BAD_REQUEST)
    return data, None


# Connexion avec Google
class GoogleLoginView(APIView):
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = 'connexion'
    permission_classes = [permissions.AllowAny]

    # Vérifie le jeton Google puis connecte ou inscrit l'utilisateur
    def post(self, request):
        token = request.data.get('token')
        if not token:
            return Response({'detail': 'Token Google manquant.'},
                            status=status.HTTP_400_BAD_REQUEST)

        google_cfg = settings.SOCIALACCOUNT_PROVIDERS.get('google', {}).get('APP', {})
        expected_client_id = google_cfg.get('client_id')
        if not expected_client_id:
            return Response({'detail': "La connexion Google n'est pas configurée sur le serveur "
                                       "(GOOGLE_CLIENT_ID manquant)."},
                            status=status.HTTP_503_SERVICE_UNAVAILABLE)

        if request.data.get('type') == 'access_token':
            data, erreur = _google_access_token(token, expected_client_id)
            if erreur:
                return erreur
            if not data.get('email'):
                return Response({'detail': 'Email introuvable dans le compte Google.'},
                                status=status.HTTP_400_BAD_REQUEST)
            user = _get_or_create_user(
                email=data['email'],
                prenom=data.get('given_name', ''),
                nom=data.get('family_name', ''),
            )
            return Response(_jwt_response_for(user), status=status.HTTP_200_OK)

        try:
            resp = requests.get(
                'https://oauth2.googleapis.com/tokeninfo',
                params={'id_token': token},
                timeout=10,
            )
        except requests.RequestException:
            return Response({'detail': 'Impossible de contacter Google.'},
                            status=status.HTTP_502_BAD_GATEWAY)

        if resp.status_code != 200:
            return Response({'detail': 'Token Google invalide.'},
                            status=status.HTTP_401_UNAUTHORIZED)

        data = resp.json()

        if data.get('aud') != expected_client_id:
            return Response({'detail': "Ce token n'a pas été émis pour cette application."},
                            status=status.HTTP_401_UNAUTHORIZED)

        email = data.get('email')
        if not email:
            return Response({'detail': 'Email introuvable dans le token Google.'},
                            status=status.HTTP_400_BAD_REQUEST)

        user = _get_or_create_user(
            email=email,
            prenom=data.get('given_name', ''),
            nom=data.get('family_name', ''),
        )
        return Response(_jwt_response_for(user), status=status.HTTP_200_OK)


# Connexion avec Facebook
class FacebookLoginView(APIView):
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = 'connexion'
    permission_classes = [permissions.AllowAny]

    # Vérifie le jeton Facebook puis connecte ou inscrit l'utilisateur
    def post(self, request):
        token = request.data.get('token')
        if not token:
            return Response({'detail': 'Token Facebook manquant.'},
                            status=status.HTTP_400_BAD_REQUEST)

        fb_cfg = settings.SOCIALACCOUNT_PROVIDERS.get('facebook', {}).get('APP', {})
        app_id, app_secret = fb_cfg.get('client_id'), fb_cfg.get('secret')
        if not (app_id and app_secret):
            return Response({'detail': "La connexion Facebook n'est pas configurée sur le serveur "
                                       "(FACEBOOK_APP_ID ou FACEBOOK_APP_SECRET manquant)."},
                            status=status.HTTP_503_SERVICE_UNAVAILABLE)
        try:
            verif = requests.get(
                'https://graph.facebook.com/debug_token',
                params={'input_token': token, 'access_token': f'{app_id}|{app_secret}'},
                timeout=10,
            ).json().get('data', {})
        except (requests.RequestException, ValueError):
            return Response({'detail': 'Impossible de contacter Facebook.'},
                            status=status.HTTP_502_BAD_GATEWAY)
        if not verif.get('is_valid') or str(verif.get('app_id')) != str(app_id):
            return Response({'detail': 'Token Facebook invalide pour cette application.'},
                            status=status.HTTP_401_UNAUTHORIZED)

        try:
            resp = requests.get(
                'https://graph.facebook.com/me',
                params={'fields': 'id,email,first_name,last_name', 'access_token': token},
                timeout=10,
            )
        except requests.RequestException:
            return Response({'detail': 'Impossible de contacter Facebook.'},
                            status=status.HTTP_502_BAD_GATEWAY)

        if resp.status_code != 200:
            return Response({'detail': 'Token Facebook invalide.'},
                            status=status.HTTP_401_UNAUTHORIZED)

        data = resp.json()
        email = data.get('email')
        if not email:
            return Response(
                {'detail': "Facebook n'a pas fourni d'email. Autorisez le partage de l'email."},
                status=status.HTTP_400_BAD_REQUEST)

        user = _get_or_create_user(
            email=email,
            prenom=data.get('first_name', ''),
            nom=data.get('last_name', ''),
        )
        return Response(_jwt_response_for(user), status=status.HTTP_200_OK)
