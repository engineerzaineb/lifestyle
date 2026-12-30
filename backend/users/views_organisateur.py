from rest_framework import status, permissions
from rest_framework.decorators import api_view, permission_classes
from rest_framework.response import Response
from rest_framework.views import APIView
from rest_framework.generics import ListAPIView
from django.utils import timezone
from django.shortcuts import get_object_or_404
from .models import DemandeOrganisateur, User, HistoriqueDemandeOrganisateur
from .serializers import (
    DemandeOrganisateurCreateSerializer,
    DemandeOrganisateurReadSerializer,
    HistoriqueDemandeSerializer,
)
from events.models import notifier, notifier_admins, notifications_traitees
from .models import historiser_demande, journaliser


# Historique de mes demandes d'organisateur
class MonHistoriqueDemandesView(ListAPIView):
    serializer_class = HistoriqueDemandeSerializer
    permission_classes = [permissions.IsAuthenticated]

    # Historique des demandes de l'utilisateur
    def get_queryset(self):
        return HistoriqueDemandeOrganisateur.objects.filter(user=self.request.user)


# Demande de statut d'organisateur
class DemandeOrganisateurView(APIView):
    permission_classes = [permissions.IsAuthenticated]

    # Renvoie la demande de l'utilisateur
    def get(self, request):
        try:
            demande = DemandeOrganisateur.objects.get(user=request.user)
            serializer = DemandeOrganisateurReadSerializer(demande)
            return Response(serializer.data)
        except DemandeOrganisateur.DoesNotExist:
            return Response({'detail': 'Aucune demande trouvée'}, status=status.HTTP_404_NOT_FOUND)

    # Envoie une demande et prévient les administrateurs
    def post(self, request):
        if DemandeOrganisateur.objects.filter(user=request.user).exists():
            return Response(
                {'detail': 'Vous avez déjà une demande en cours'},
                status=status.HTTP_400_BAD_REQUEST
            )

        if request.user.is_organisateur:
            return Response(
                {'detail': 'Vous êtes déjà organisateur'},
                status=status.HTTP_400_BAD_REQUEST
            )

        serializer = DemandeOrganisateurCreateSerializer(data=request.data)
        if serializer.is_valid():
            serializer.save(user=request.user)
            historiser_demande(
                request.user, 'soumise',
                nom_organisation=serializer.instance.nom_organisation,
            )
            journaliser('organisateur', 'soumis', cible_id=serializer.instance.pk,
                        cible_nom=serializer.instance.nom_organisation,
                        acteur=request.user, concerne=request.user)
            notifier_admins(
                f"Nouvelle demande organisateur de {request.user.prenom} {request.user.nom}.",
                lien="/admin/demandes",
                cible=('demande', serializer.instance.pk),
            )
            return Response(
                DemandeOrganisateurReadSerializer(serializer.instance).data,
                status=status.HTTP_201_CREATED
            )
        return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)

    # Retire une demande en attente ou refusée
    def delete(self, request):
        try:
            demande = DemandeOrganisateur.objects.get(user=request.user)
            if demande.statut not in ('en_attente', 'refuse'):
                return Response(
                    {'detail': "Vous ne pouvez pas supprimer une demande déjà validée."},
                    status=status.HTTP_400_BAD_REQUEST
                )
            nom_org = demande.nom_organisation
            notifications_traitees('demande', demande.pk)
            demande.delete()
            historiser_demande(request.user, 'annulee', nom_organisation=nom_org)
            notifier_admins(
                f"La demande organisateur de {request.user.prenom} {request.user.nom} a été annulée.",
                lien="/admin",
            )
            return Response({'detail': 'Demande supprimée'}, status=status.HTTP_200_OK)
        except DemandeOrganisateur.DoesNotExist:
            return Response({'detail': 'Aucune demande'}, status=status.HTTP_404_NOT_FOUND)


# Permission : réservée aux administrateurs
class IsAdmin(permissions.BasePermission):
    # Vérifie que l'utilisateur est un administrateur
    def has_permission(self, request, view):
        return request.user.is_authenticated and request.user.role == 'admin'


# Admin : liste des demandes d'organisateur
class AdminDemandesListView(ListAPIView):
    serializer_class = DemandeOrganisateurReadSerializer
    permission_classes = [IsAdmin]

    # Liste des demandes (filtre par statut)
    def get_queryset(self):
        statut = self.request.query_params.get('statut')
        qs = DemandeOrganisateur.objects.select_related('user', 'traite_par') \
                                       .prefetch_related('categories_prevues')
        if statut:
            qs = qs.filter(statut=statut)
        return qs


# Admin : détail d'une demande
class AdminDemandeDetailView(APIView):
    permission_classes = [IsAdmin]

    # Détail de la demande avec les brouillons du demandeur
    def get(self, request, pk):
        demande = get_object_or_404(DemandeOrganisateur, pk=pk)
        serializer = DemandeOrganisateurReadSerializer(demande)
        
        from events.models import Event
        brouillons = Event.objects.filter(
            organisateur=demande.user,
            statut='brouillon'
        ).values('id', 'titre', 'description', 'categorie__nom', 'ville')
        
        data = serializer.data
        data['brouillons'] = list(brouillons)
        return Response(data)


# Admin : accepter une demande
class AdminValiderDemandeView(APIView):
    permission_classes = [IsAdmin]

    # Accepte la demande : l'utilisateur devient organisateur et reçoit le pack gratuit
    def post(self, request, pk):
        demande = get_object_or_404(DemandeOrganisateur, pk=pk)
        
        if demande.statut != 'en_attente':
            return Response(
                {'detail': 'Cette demande a déjà été traitée'},
                status=status.HTTP_400_BAD_REQUEST
            )

        demande.statut = 'valide'
        demande.date_traitement = timezone.now()
        demande.traite_par = request.user
        demande.save()

        demande.user.is_organisateur = True
        demande.user.save()

        historiser_demande(demande.user, 'acceptee', nom_organisation=demande.nom_organisation)
        notifications_traitees('demande', demande.pk)
        journaliser('organisateur', 'valide', cible_id=demande.pk, cible_nom=demande.nom_organisation,
                    acteur=request.user, concerne=demande.user,
                    details={'type_organisation': demande.type_organisation})

        notifier(
            demande.user,
            "Votre demande pour devenir organisateur a été acceptée ! Vous pouvez désormais créer des événements.",
            lien="/devenir-organisateur",
        )

        return Response({
            'detail': 'Demande validée. L\'utilisateur est maintenant organisateur.',
            'demande': DemandeOrganisateurReadSerializer(demande).data
        })


# Admin : refuser une demande
class AdminRefuserDemandeView(APIView):
    permission_classes = [IsAdmin]

    # Refuse la demande avec un motif obligatoire et prévient l'utilisateur
    def post(self, request, pk):
        demande = get_object_or_404(DemandeOrganisateur, pk=pk)
        motif = request.data.get('motif', '').strip()

        if not motif:
            return Response(
                {'detail': 'Le motif est obligatoire'},
                status=status.HTTP_400_BAD_REQUEST
            )

        if demande.statut != 'en_attente':
            return Response(
                {'detail': 'Cette demande a déjà été traitée'},
                status=status.HTTP_400_BAD_REQUEST
            )

        demande.statut = 'refuse'
        demande.motif_refus = motif
        demande.date_traitement = timezone.now()
        demande.traite_par = request.user
        demande.save()

        historiser_demande(demande.user, 'refusee', motif=motif, nom_organisation=demande.nom_organisation)
        notifications_traitees('demande', demande.pk)
        journaliser('organisateur', 'refuse', cible_id=demande.pk, cible_nom=demande.nom_organisation,
                    acteur=request.user, concerne=demande.user, motif=motif)

        notifier(
            demande.user,
            f"Votre demande pour devenir organisateur a été refusée. Motif : {motif}",
            lien="/demande-organisateur",
        )

        return Response({
            'detail': 'Demande refusée.',
            'demande': DemandeOrganisateurReadSerializer(demande).data
        })
