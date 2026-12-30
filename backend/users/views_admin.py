from rest_framework import generics, permissions, status
from rest_framework.views import APIView
from rest_framework.response import Response
from django.db.models import Q, Count

from datetime import timedelta
from django.utils import timezone

from .models import User, DemandeOrganisateur, Interet, Pack, Abonnement, journaliser, resume_abonnement
from .serializers import AdminUserListSerializer
from .suppression import SUFFIXE_COMPTE_SUPPRIME, est_supprime, raison_de_garder_compte, supprimer_compte
from events.models import notifier, notifications_traitees
from .models import historiser_demande


# Permission : réservée aux administrateurs
class IsAdminRole(permissions.BasePermission):
    # Vérifie que l'utilisateur est un administrateur
    def has_permission(self, request, view):
        return (
            request.user
            and request.user.is_authenticated
            and request.user.role == 'admin'
        )


# Admin : liste des utilisateurs
class AdminUsersListView(generics.ListAPIView):
    serializer_class = AdminUserListSerializer
    permission_classes = [IsAdminRole]

    # Liste des utilisateurs avec recherche et filtres (rôle, état)
    def get_queryset(self):
        qs = User.objects.all().order_by('-created_at')
        params = self.request.query_params

        # Comptes supprimés (anonymisés) : cachés de la liste, visibles seulement dans leur onglet
        if params.get('supprimes') == 'true':
            qs = qs.filter(email__endswith=SUFFIXE_COMPTE_SUPPRIME)
        else:
            qs = qs.exclude(email__endswith=SUFFIXE_COMPTE_SUPPRIME)

        q = (params.get('q') or '').strip()
        if len(q) >= 2:
            qs = qs.filter(
                Q(email__icontains=q)
                | Q(nom__icontains=q)
                | Q(prenom__icontains=q)
                | Q(ville__icontains=q)
            )

        role = params.get('role')
        if role in ('utilisateur', 'admin'):
            qs = qs.filter(role=role)

        is_orga = params.get('is_organisateur')
        if is_orga == 'true':
            qs = qs.filter(is_organisateur=True)
        elif is_orga == 'false':
            qs = qs.filter(is_organisateur=False)

        is_active = params.get('is_active')
        if is_active == 'true':
            qs = qs.filter(is_active=True)
        elif is_active == 'false':
            qs = qs.filter(is_active=False)

        return qs


# Admin : activer ou désactiver un compte
class AdminUserToggleActiveView(APIView):
    permission_classes = [IsAdminRole]

    # Active ou désactive le compte (l'admin ne peut pas se désactiver)
    def post(self, request, pk):
        try:
            user = User.objects.get(pk=pk)
        except User.DoesNotExist:
            return Response({'detail': 'Utilisateur introuvable'},
                            status=status.HTTP_404_NOT_FOUND)

        if user.id == request.user.id:
            return Response(
                {'detail': "Vous ne pouvez pas désactiver votre propre compte."},
                status=status.HTTP_400_BAD_REQUEST)

        if user.role == 'admin':
            return Response(
                {'detail': "Un compte administrateur ne peut pas être désactivé ici."},
                status=status.HTTP_400_BAD_REQUEST)

        if est_supprime(user):
            return Response(
                {'detail': "Ce compte a été supprimé : il ne peut pas être réactivé."},
                status=status.HTTP_400_BAD_REQUEST)

        user.is_active = not user.is_active
        user.save(update_fields=['is_active'])
        journaliser('utilisateur', 'active' if user.is_active else 'desactive',
                    cible=user, cible_nom=user.email, acteur=request.user, concerne=user,
                    motif=(request.data.get('motif') or '').strip())

        return Response(AdminUserListSerializer(user).data)


# Admin : supprimer le compte d'un utilisateur (données personnelles effacées, historique gardé)
class AdminUserSupprimerView(APIView):
    permission_classes = [IsAdminRole]

    # Vérifie que la suppression est possible, puis supprime avec le motif dans le journal
    def post(self, request, pk):
        try:
            user = User.objects.get(pk=pk)
        except User.DoesNotExist:
            return Response({'detail': 'Utilisateur introuvable'},
                            status=status.HTTP_404_NOT_FOUND)

        if user.id == request.user.id:
            return Response({'detail': "Vous ne pouvez pas supprimer votre propre compte."},
                            status=status.HTTP_400_BAD_REQUEST)
        if user.role == 'admin' or user.is_superuser:
            return Response({'detail': "Un compte administrateur ne peut pas être supprimé ici."},
                            status=status.HTTP_400_BAD_REQUEST)
        if est_supprime(user):
            return Response({'detail': "Ce compte est déjà supprimé."},
                            status=status.HTTP_400_BAD_REQUEST)

        raison = raison_de_garder_compte(user, pour_admin=True)
        if raison:
            return Response({'detail': raison}, status=status.HTTP_400_BAD_REQUEST)

        supprimer_compte(user, acteur=request.user, motif=(request.data.get('motif') or '').strip())
        user.refresh_from_db()
        return Response(AdminUserListSerializer(user).data)


# Admin : retirer ou rendre le statut d'organisateur
class AdminUserToggleOrganisateurView(APIView):
    permission_classes = [IsAdminRole]

    # Change le statut d'organisateur et l'écrit dans le journal
    def post(self, request, pk):
        try:
            user = User.objects.get(pk=pk)
        except User.DoesNotExist:
            return Response({'detail': 'Utilisateur introuvable'},
                            status=status.HTTP_404_NOT_FOUND)

        if user.role == 'admin':
            return Response(
                {'detail': "Un administrateur a déjà tous les droits."},
                status=status.HTTP_400_BAD_REQUEST)

        user.is_organisateur = not user.is_organisateur
        user.save(update_fields=['is_organisateur'])
        journaliser('organisateur', 'promu' if user.is_organisateur else 'retrograde',
                    cible=user, cible_nom=user.email, acteur=request.user, concerne=user,
                    details={'via': 'gestion des utilisateurs'})

        demande = getattr(user, 'demande_organisateur', None)
        if user.is_organisateur:
            if demande and demande.statut != 'valide':
                notifications_traitees('demande', demande.pk)
                demande.statut = 'valide'
                demande.save(update_fields=['statut'])
            notifier(
                user,
                "Vous êtes désormais organisateur sur Eventu ! Vous pouvez créer et publier vos événements.",
                lien="/dashboard",
            )
        else:
            nom_org = demande.nom_organisation if demande else ''
            if demande:
                demande.delete()
            historiser_demande(user, 'retiree', nom_organisation=nom_org)
            notifier(
                user,
                "Votre statut d'organisateur a été retiré. Vous pouvez soumettre une nouvelle demande si vous le souhaitez.",
                lien="/devenir-organisateur",
            )

        return Response(AdminUserListSerializer(user).data)


# Admin : chiffres du tableau de bord
class AdminStatsView(APIView):
    permission_classes = [IsAdminRole]

    # Totaux des utilisateurs, événements, catégories et réservations
    def get(self, request):
        from events.models import Event, Categorie, Reservation

        # Les comptes supprimés ne comptent plus
        comptes = User.objects.exclude(email__endswith=SUFFIXE_COMPTE_SUPPRIME)
        return Response({
            'users': {
                'total': comptes.count(),
                'organisateurs': comptes.filter(is_organisateur=True).count(),
                'inactifs': comptes.filter(is_active=False).count(),
            },
            'demandes': {
                'en_attente': DemandeOrganisateur.objects.filter(
                    statut='en_attente').count(),
            },
            'events': {
                'total': Event.objects.count(),
                'publies': Event.objects.filter(statut='publie').count(),
                'en_attente': Event.objects.filter(statut='en_attente').count(),
            },
            'categories': {
                'total': Categorie.objects.count(),
                'en_attente': Categorie.objects.filter(is_validee=False, date_refus__isnull=True).count(),
            },
            'reservations': {
                'confirmees': Reservation.objects.filter(
                    statut='confirmee').count(),
            },
        })


# Admin : abonnement d'un organisateur
class AdminUserAbonnementView(APIView):
    permission_classes = [IsAdminRole]

    # Récupère l'utilisateur ou rien
    def _get_user(self, pk):
        try:
            return User.objects.get(pk=pk)
        except User.DoesNotExist:
            return None

    # Attribue un pack à l'organisateur
    def post(self, request, pk):
        user = self._get_user(pk)
        if not user:
            return Response({'detail': 'Utilisateur introuvable'},
                            status=status.HTTP_404_NOT_FOUND)
        if not user.is_organisateur:
            return Response(
                {'detail': "Seul un organisateur peut recevoir un pack."},
                status=status.HTTP_400_BAD_REQUEST)

        try:
            pack = Pack.objects.get(pk=request.data.get('pack_id'), is_actif=True)
        except (Pack.DoesNotExist, ValueError, TypeError):
            return Response({'detail': 'Pack introuvable ou archivé'},
                            status=status.HTTP_400_BAD_REQUEST)

        ancien = getattr(user, 'abonnement', None)
        ancien_pack = ancien.pack.nom if ancien else None
        maintenant = timezone.now()
        date_fin = None if pack.is_gratuit else maintenant + timedelta(days=pack.nb_jours)
        abo, _ = Abonnement.objects.update_or_create(
            organisateur=user,
            defaults={
                'pack': pack,
                'date_debut': maintenant,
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
            f"Votre pack organisateur est désormais « {pack.nom} ».",
            lien="/dashboard",
        )
        user.refresh_from_db()
        return Response(AdminUserListSerializer(user).data)

    # Retire l'abonnement de l'organisateur
    def delete(self, request, pk):
        user = self._get_user(pk)
        if not user:
            return Response({'detail': 'Utilisateur introuvable'},
                            status=status.HTTP_404_NOT_FOUND)
        abo = Abonnement.objects.filter(organisateur=user).select_related('pack').first()
        if abo:
            journaliser('abonnement', 'retire', cible_id=abo.pk, cible_nom=abo.pack.nom,
                        acteur=request.user, concerne=user, details=resume_abonnement(abo))
            abo.delete()
            notifier(user, "Votre abonnement a été retiré : le pack gratuit s'applique désormais.",
                     lien="/dashboard")
        user.refresh_from_db()
        return Response(AdminUserListSerializer(user).data)


# Admin : journal d'activité
class AdminJournalView(generics.ListAPIView):
    permission_classes = [IsAdminRole]

    # Format des données du journal
    def get_serializer_class(self):
        from .serializers import JournalActiviteSerializer
        return JournalActiviteSerializer

    # Lignes du journal avec filtres (type, action, recherche, dates)
    def get_queryset(self):
        from .models import JournalActivite
        qs = JournalActivite.objects.all()
        p = self.request.query_params

        if p.get('type'):
            qs = qs.filter(type_cible=p['type'])
        if p.get('action'):
            qs = qs.filter(action=p['action'])
        if p.get('concerne'):
            qs = qs.filter(concerne_id=p['concerne'])
        if p.get('cible_id'):
            qs = qs.filter(cible_id=p['cible_id'])
        if p.get('depuis'):
            qs = qs.filter(created_at__date__gte=p['depuis'])
        if p.get('jusqua'):
            qs = qs.filter(created_at__date__lte=p['jusqua'])

        q = (p.get('q') or '').strip()
        if len(q) >= 2:
            qs = qs.filter(
                Q(cible_nom__icontains=q) | Q(acteur_nom__icontains=q)
                | Q(concerne_nom__icontains=q) | Q(motif__icontains=q)
            )
        return qs
