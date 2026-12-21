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
from events.models import notifier, notifier_admins
from .models import historiser_demande, journaliser


class MonHistoriqueDemandesView(ListAPIView):
    serializer_class = HistoriqueDemandeSerializer
    permission_classes = [permissions.IsAuthenticated]

    def get_queryset(self):
        return HistoriqueDemandeOrganisateur.objects.filter(user=self.request.user)


class DemandeOrganisateurView(APIView):
    permission_classes = [permissions.IsAuthenticated]

    def get(self, request):
        try:
            demande = DemandeOrganisateur.objects.get(user=request.user)
            serializer = DemandeOrganisateurReadSerializer(demande)
            return Response(serializer.data)
        except DemandeOrganisateur.DoesNotExist:
            return Response({'detail': 'Aucune demande trouvée'}, status=status.HTTP_404_NOT_FOUND)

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
                lien="/admin",
            )
            return Response(
                DemandeOrganisateurReadSerializer(serializer.instance).data,
                status=status.HTTP_201_CREATED
            )
        return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)

    def delete(self, request):
        try:
            demande = DemandeOrganisateur.objects.get(user=request.user)
            if demande.statut not in ('en_attente', 'refuse'):
                return Response(
                    {'detail': "Vous ne pouvez pas supprimer une demande déjà validée."},
                    status=status.HTTP_400_BAD_REQUEST
                )
            nom_org = demande.nom_organisation
            demande.delete()
            historiser_demande(request.user, 'annulee', nom_organisation=nom_org)
            notifier_admins(
                f"La demande organisateur de {request.user.prenom} {request.user.nom} a été annulée.",
                lien="/admin",
            )
            return Response({'detail': 'Demande supprimée'}, status=status.HTTP_200_OK)
        except DemandeOrganisateur.DoesNotExist:
            return Response({'detail': 'Aucune demande'}, status=status.HTTP_404_NOT_FOUND)


class IsAdmin(permissions.BasePermission):
    def has_permission(self, request, view):
        return request.user.is_authenticated and request.user.role == 'admin'


class AdminDemandesListView(ListAPIView):
    serializer_class = DemandeOrganisateurReadSerializer
    permission_classes = [IsAdmin]

    def get_queryset(self):
        statut = self.request.query_params.get('statut')
        qs = DemandeOrganisateur.objects.select_related('user', 'traite_par') \
                                       .prefetch_related('categories_prevues')
        if statut:
            qs = qs.filter(statut=statut)
        return qs


class AdminDemandeDetailView(APIView):
    permission_classes = [IsAdmin]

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


class AdminValiderDemandeView(APIView):
    permission_classes = [IsAdmin]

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


class AdminRefuserDemandeView(APIView):
    permission_classes = [IsAdmin]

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
