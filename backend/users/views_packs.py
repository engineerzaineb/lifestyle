from rest_framework import generics, permissions, status
from rest_framework.views import APIView
from rest_framework.response import Response
from django.shortcuts import get_object_or_404
from django.utils import timezone
from datetime import timedelta

from .models import Pack, Abonnement, User, journaliser, resume_abonnement
from .serializers_packs import PackSerializer, AbonnementSerializer
from .views_admin import IsAdminRole
from events.models import notifier


# API : packs disponibles pour les organisateurs
class PackListPublicView(generics.ListAPIView):
    serializer_class = PackSerializer
    permission_classes = [permissions.IsAuthenticated]
    pagination_class = None

    # Packs actifs
    def get_queryset(self):
        return Pack.objects.filter(is_actif=True)


# API : mon abonnement
class MonAbonnementView(APIView):
    permission_classes = [permissions.IsAuthenticated]

    # Renvoie l'abonnement de l'organisateur
    def get(self, request):
        abo = getattr(request.user, 'abonnement', None)
        if not abo:
            return Response(None)
        return Response(AbonnementSerializer(abo).data)


# API admin : liste et création des packs
class AdminPackListCreateView(generics.ListCreateAPIView):
    serializer_class = PackSerializer
    permission_classes = [IsAdminRole]
    pagination_class = None

    # Liste des packs (filtre actifs ou archivés)
    def get_queryset(self):
        qs = Pack.objects.all()
        is_actif = self.request.query_params.get('is_actif')
        if is_actif == 'true':
            qs = qs.filter(is_actif=True)
        elif is_actif == 'false':
            qs = qs.filter(is_actif=False)
        return qs

    # Crée un pack et l'écrit dans le journal
    def perform_create(self, serializer):
        pack = serializer.save()
        journaliser('pack', 'cree', pack, acteur=self.request.user,
                    details={'prix': str(pack.prix), 'duree': pack.duree,
                             'limite_evenements': pack.limite_evenements})


# API admin : détail, modification et suppression d'un pack
class AdminPackDetailView(generics.RetrieveUpdateDestroyAPIView):
    serializer_class = PackSerializer
    permission_classes = [IsAdminRole]
    queryset = Pack.objects.all()

    CHAMPS_SUIVIS = ('nom', 'prix', 'duree', 'limite_evenements', 'commission_pct', 'max_billets_par_event', 'max_types_billets', 'is_actif')

    # Modifie un pack et note les changements dans le journal
    def perform_update(self, serializer):
        avant = {k: getattr(serializer.instance, k) for k in self.CHAMPS_SUIVIS}
        pack = serializer.save()
        changes = {k: [str(v), str(getattr(pack, k))] for k, v in avant.items()
                   if v != getattr(pack, k)}
        if 'is_actif' in changes and len(changes) == 1:
            action = 'reactive' if pack.is_actif else 'archive'
        else:
            action = 'modifie'
        journaliser('pack', action, pack, acteur=self.request.user,
                    details={'changements': changes} if changes else {})

    # Supprime un pack s'il n'est utilisé par aucun organisateur
    def destroy(self, request, *args, **kwargs):
        pack = self.get_object()
        if pack.abonnements.exists():
            return Response(
                {'detail': "Ce pack est utilisé par des organisateurs. "
                           "Désactivez-le plutôt que de le supprimer."},
                status=status.HTTP_400_BAD_REQUEST,
            )
        journaliser('pack', 'supprime', pack, acteur=request.user,
                    details={'prix': str(pack.prix), 'duree': pack.duree})
        return super().destroy(request, *args, **kwargs)


# API admin : liste des abonnements
class AdminAbonnementListView(generics.ListAPIView):
    serializer_class = AbonnementSerializer
    permission_classes = [IsAdminRole]
    pagination_class = None
    queryset = Abonnement.objects.select_related(
        'organisateur', 'pack', 'assigne_par'
    ).all()


# API admin : attribuer un pack à un organisateur
class AdminAssignerPackView(APIView):
    permission_classes = [IsAdminRole]

    # Attribue ou renouvelle le pack et prévient l'organisateur
    def post(self, request, pk):
        user = get_object_or_404(User, pk=pk)

        if not user.is_organisateur:
            return Response(
                {'detail': "Seul un organisateur peut recevoir un pack."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        pack_id = request.data.get('pack_id')
        if not pack_id:
            return Response(
                {'detail': "Le pack_id est requis."},
                status=status.HTTP_400_BAD_REQUEST,
            )
        pack = get_object_or_404(Pack, pk=pack_id)

        date_fin = None
        if not pack.est_gratuit:
            jours = 365 if pack.duree == 'annuel' else 30
            date_fin = timezone.now() + timedelta(days=jours)

        ancien = getattr(user, 'abonnement', None)
        ancien_pack = ancien.pack.nom if ancien else None

        abo, cree = Abonnement.objects.update_or_create(
            organisateur=user,
            defaults={
                'pack': pack,
                'date_fin': date_fin,
                'statut': 'actif',
                'assigne_par': request.user,
            },
        )

        journaliser('abonnement', 'attribue', cible_id=abo.pk, cible_nom=pack.nom,
                    acteur=request.user, concerne=user,
                    details={**resume_abonnement(abo), 'ancien_pack': ancien_pack})

        notifier(
            user,
            f"Votre abonnement a été mis à jour : pack « {pack.nom} ».",
            lien="/dashboard",
        )

        return Response(AbonnementSerializer(abo).data, status=status.HTTP_200_OK)


# API admin : retirer le pack d'un organisateur
class AdminRetirerPackView(APIView):
    permission_classes = [IsAdminRole]

    # Retire l'abonnement : l'organisateur revient au pack gratuit
    def post(self, request, pk):
        user = get_object_or_404(User, pk=pk)
        abo = getattr(user, 'abonnement', None)
        if not abo:
            return Response(
                {'detail': "Cet organisateur n'a pas d'abonnement."},
                status=status.HTTP_404_NOT_FOUND,
            )
        journaliser('abonnement', 'retire', cible_id=abo.pk, cible_nom=abo.pack.nom,
                    acteur=request.user, concerne=user, details=resume_abonnement(abo))
        abo.delete()
        notifier(user, "Votre abonnement a été retiré : le pack gratuit s'applique désormais.",
                 lien="/dashboard")
        return Response({'detail': "Abonnement retiré."}, status=status.HTTP_200_OK)
