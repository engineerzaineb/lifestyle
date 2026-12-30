import re
from datetime import timedelta, datetime, time
from rest_framework import viewsets, permissions, status
from rest_framework.decorators import action
from rest_framework import serializers as drf_serializers
from rest_framework.parsers import MultiPartParser, FormParser
from django.core.exceptions import ValidationError as DjangoValidationError
from .validators import verifier_taille_image
from rest_framework.response import Response
from django_filters.rest_framework import DjangoFilterBackend
from django.utils import timezone
from django.db import transaction
from django.db.models import Q, F, Exists, OuterRef, Subquery, Case, When, Value, IntegerField, Count, ProtectedError
from django.db.models.functions import Coalesce
from django.contrib.postgres.search import SearchVector, SearchQuery, SearchRank
from .models import (
    Event, Categorie, Tag, TypeBillet, EventView, Reservation, Favori, SearchHistory,
    notifier, notifier_admins, notifications_traitees,
)
from .serializers import (
    EventListSerializer, EventDetailSerializer,
    CategorieSerializer, TagSerializer,
    ReservationReadSerializer, ReservationCreateSerializer,
)
from rest_framework.views import APIView
from rest_framework.exceptions import PermissionDenied
from users.models import verifier_quota_evenements, verifier_limites_billets, journaliser


MOIS_FR = {
    'janvier': 1, 'fevrier': 2, 'février': 2, 'mars': 3, 'avril': 4,
    'mai': 5, 'juin': 6, 'juillet': 7, 'aout': 8, 'août': 8,
    'septembre': 9, 'octobre': 10, 'novembre': 11, 'decembre': 12, 'décembre': 12,
}


_ACCENTS = str.maketrans(
    'àâäéèêëîïôöùûüçÀÂÄÉÈÊËÎÏÔÖÙÛÜÇ',
    'aaaeeeeiioouuucAAAEEEEIIOOUUUC'
)


# Enlève les accents d'un texte (pour la recherche)
def strip_accents(text):
    return text.translate(_ACCENTS) if text else text


# Permission : lecture pour tous, modification par l'organisateur ou l'admin
class IsOrganisateurOrReadOnly(permissions.BasePermission):
    # Vérifie le droit de créer ou de modifier un événement
    def has_permission(self, request, view):
        if request.method in permissions.SAFE_METHODS:
            return True
        if not (request.user and request.user.is_authenticated):
            return False

        if request.user.role == 'admin' or request.user.is_organisateur:
            return True

        from users.models import DemandeOrganisateur
        has_pending = DemandeOrganisateur.objects.filter(
            user=request.user, statut='en_attente'
        ).exists()

        if has_pending:
            return True

        return False

    # Vérifie que l'événement appartient à l'organisateur
    def has_object_permission(self, request, view, obj):
        if request.method in permissions.SAFE_METHODS:
            return True
        if request.user.role == 'admin':
            return True
        if obj.organisateur != request.user:
            return False
        if not request.user.is_organisateur and obj.statut != 'brouillon':
            return False
        return True


# Permission : réservée aux administrateurs
class IsAdminRole(permissions.BasePermission):
    # Vérifie que l'utilisateur est un administrateur
    def has_permission(self, request, view):
        return (
            request.user
            and request.user.is_authenticated
            and request.user.role == 'admin'
        )


# Enregistre la soumission et prévient les administrateurs
def _marquer_soumis(event, acteur):
    event.date_soumission = timezone.now()
    event.save(update_fields=['date_soumission'])
    journaliser('evenement', 'soumis', event, acteur=acteur, concerne=event.organisateur)
    notifier_admins(
        f"Nouvel événement à valider : « {event.titre} » par {event.organisateur.prenom} {event.organisateur.nom}.",
        lien="/admin/events",
        cible=('evenement', event.pk),
    )


# Filtre les événements par période (aujourd'hui, week-end, semaine, mois)
def apply_date_filter(qs, period):
    now = timezone.now()

    if period == 'today':
        end_of_day = now.replace(hour=23, minute=59, second=59)
        return qs.filter(date_evenement__gte=now, date_evenement__lte=end_of_day)

    elif period == 'weekend':
        today = now.date()
        days_until_saturday = (5 - today.weekday()) % 7
        if days_until_saturday == 0 and today.weekday() != 5:
            days_until_saturday = 7
        saturday = today + timedelta(days=days_until_saturday)
        sunday = saturday + timedelta(days=1)

        sat_start = timezone.make_aware(datetime.combine(saturday, time.min))
        sun_end = timezone.make_aware(datetime.combine(sunday, time.max))
        return qs.filter(date_evenement__gte=sat_start, date_evenement__lte=sun_end)

    elif period == 'month':
        import calendar
        dernier_jour = calendar.monthrange(now.year, now.month)[1]
        fin_du_mois = now.replace(
            day=dernier_jour, hour=23, minute=59, second=59
        )
        return qs.filter(date_evenement__gte=now, date_evenement__lte=fin_du_mois)

    return qs


# Motif « début de mot » : « ar » trouve « Art » ou « Ariana », mais pas « Marsa » ni « parc »
def debut_de_mot(texte):
    return r'\m' + re.escape(texte)


# Popularité d'un événement : 3 points par réservation confirmée, 2 par favori, 1 par vue.
# Même calcul pour la section « Populaires » de l'accueil et le tri « Plus populaire ».
def annoter_popularite(qs):
    def compter(modele, **filtres):
        sous_requete = (modele.objects.filter(event=OuterRef('pk'), **filtres)
                        .order_by().values('event').annotate(n=Count('id')).values('n'))
        return Coalesce(Subquery(sous_requete, output_field=IntegerField()), 0)

    return qs.annotate(
        nb_reservations=compter(Reservation, statut='confirmee'),
        nb_favoris=compter(Favori),
        nb_vues=compter(EventView),
    ).annotate(
        popularite=F('nb_reservations') * 3 + F('nb_favoris') * 2 + F('nb_vues'),
    )


# Jours de la semaine, avec les numéros de Django (__week_day : 1 = dimanche, 7 = samedi)
JOURS_FR = {
    'lundi': 2, 'mardi': 3, 'mercredi': 4, 'jeudi': 5,
    'vendredi': 6, 'samedi': 7, 'dimanche': 1,
}


# Sépare les mots de date de la recherche (jour, mois, numéro du jour) du reste du texte.
# « mer. 30 déc. » donne trois mots de date : mercredi, le 30, décembre.
# « mar » peut être mardi ou mars : les deux sont acceptés.
def separer_mots_de_date(query):
    mois_ascii = {strip_accents(k): v for k, v in MOIS_FR.items()}
    mots_date, mots_texte = [], []

    for mot in query.split():
        propre = strip_accents(mot.lower()).strip(".,;:!?")
        condition = None

        if propre.isdigit():
            if 1 <= int(propre) <= 31:
                condition = Q(date_evenement__day=int(propre))
        elif len(propre) >= 3:
            jours = {n for nom, n in JOURS_FR.items() if nom.startswith(propre)}
            mois = {n for nom, n in mois_ascii.items() if nom.startswith(propre)}
            if len(jours) == 1:
                condition = Q(date_evenement__week_day__in=jours)
            if 0 < len(mois) <= 2:
                q_mois = Q(date_evenement__month__in=mois)
                condition = q_mois if condition is None else condition | q_mois

        if condition is None:
            mots_texte.append(mot)
        else:
            mots_date.append((propre, condition))

    return mots_date, ' '.join(mots_texte).strip()


# Expression qui cherche les centres d'intérêt dans le texte
def build_interets_pattern(noms):
    return r'(' + '|'.join(re.escape(n) for n in noms) + r')'


# Notifie chaque participant de l'événement une seule fois
def _notifier_participants(event, message, lien=""):
    reservations = (
        Reservation.objects.filter(event=event, statut='confirmee')
        .select_related('user')
    )
    deja_notifies = set()
    for resa in reservations:
        if resa.user_id in deja_notifies:
            continue
        deja_notifies.add(resa.user_id)
        notifier(resa.user, message, lien=lien)


# Événements : liste, détail, création, modification et actions
class EventViewSet(viewsets.ModelViewSet):
    queryset = Event.objects.all()
    permission_classes = [IsOrganisateurOrReadOnly]
    filter_backends = [DjangoFilterBackend]
    filterset_fields = ['statut']

    # Choisit le format des données selon l'action (liste ou détail)
    def get_serializer_class(self):
        if self.action == 'list':
            return EventListSerializer
        return EventDetailSerializer

    # Liste des événements avec recherche plein texte, filtres et tri
    def get_queryset(self):
        qs = Event.objects.select_related('categorie', 'organisateur') \
                          .prefetch_related('tags', 'types_billets', 'autres_categories')
        user = self.request.user
        # Paramètres de la recherche (remplacés pour chercher dans la ville la plus proche)
        params = getattr(self, '_params_remplaces', None)
        if params is None:
            params = self.request.query_params

        # Étape 1 : recherche plein texte en français (PostgreSQL), avec les jours et mois écrits dans la recherche
        q = (params.get('q') or '').strip()
        self._search_active = False
        self._dates_actives = False

        if len(q) >= 2:
            mots_date, q_texte = separer_mots_de_date(q)

            if len(q_texte) >= 2:
                vector = (
                    SearchVector('titre', weight='A', config='french')
                    + SearchVector('ville', weight='B', config='french')
                    + SearchVector('lieu', weight='B', config='french')
                    + SearchVector('categorie__nom', weight='B', config='french')
                    + SearchVector('description', weight='C', config='french')
                )
                search_query = SearchQuery(q_texte, config='french', search_type='websearch')

                # Un mot du titre, de la ville, du lieu, d'un tag ou de la catégorie commence par la recherche
                motif = debut_de_mot(q_texte)
                # La note sert au tri ; le filtre garde seulement les vraies correspondances
                qs = qs.annotate(
                    search_doc=vector,
                    search_rank=SearchRank(vector, search_query),
                ).filter(
                    Q(search_doc=search_query)
                    | Q(titre__unaccent__iregex=motif)
                    | Q(ville__unaccent__iregex=motif)
                    | Q(lieu__unaccent__iregex=motif)
                    | Q(tags__nom__unaccent__iregex=motif)
                    | Q(categorie__nom__unaccent__iregex=motif)
                    | Q(autres_categories__nom__unaccent__iregex=motif)
                ).distinct()

                self._search_active = True

                # Enregistre la recherche pour les recommandations
                if user.is_authenticated:
                    SearchHistory.objects.create(user=user, terme=q_texte[:255])

            # Mot de date (« mer », « 30 », « déc ») : la date correspond, ou le mot est dans le texte
            # (« mer » trouve aussi « vue sur mer », « jeu » trouve aussi « jeu de société »)
            if mots_date:
                toutes_les_dates = Q()
                for mot, condition in mots_date:
                    motif_mot = debut_de_mot(mot)
                    qs = qs.filter(
                        condition
                        | Q(titre__unaccent__iregex=motif_mot)
                        | Q(ville__unaccent__iregex=motif_mot)
                        | Q(lieu__unaccent__iregex=motif_mot)
                        | Q(tags__nom__unaccent__iregex=motif_mot)
                        | Q(categorie__nom__unaccent__iregex=motif_mot)
                        | Q(autres_categories__nom__unaccent__iregex=motif_mot)
                    )
                    toutes_les_dates &= condition
                # Les événements dont la date correspond passent en premier
                qs = qs.annotate(
                    correspond_date=Case(
                        When(toutes_les_dates, then=Value(1)),
                        default=Value(0), output_field=IntegerField(),
                    )
                ).distinct()
                self._dates_actives = True


        # Étape 2 : filtres (catégorie, ville, bon plan, public, tag, prix, date)
        categorie = params.get('categorie')
        if categorie:
            categorie_slugs = [c.strip() for c in categorie.split(',') if c.strip()]
            if categorie_slugs:
                # Catégorie principale ou une des autres catégories
                qs = qs.filter(
                    Q(categorie__slug__in=categorie_slugs) | Q(autres_categories__slug__in=categorie_slugs)
                ).distinct()

        ville = params.get('ville')
        if ville:
            villes_list = [v.strip() for v in ville.split(',') if v.strip()]
            if villes_list:
                ville_query = Q()
                for v in villes_list:
                    ville_query |= Q(ville__iexact=v)
                qs = qs.filter(ville_query)

        if params.get('has_bon_plan') == 'true' or params.get('bon_plan') == 'true':
            bon_plan_subquery = TypeBillet.objects.filter(
                event=OuterRef('pk'), is_bon_plan=True
            )
            qs = qs.annotate(has_bp=Exists(bon_plan_subquery)).filter(has_bp=True)

        public = params.get('public')
        if public:
            publics_list = [p.strip().lower() for p in public.split(',') if p.strip()]
            public_query = Q()
            if 'enfants' in publics_list:
                public_query |= Q(public_enfants=True)
            if 'jeunes' in publics_list:
                public_query |= Q(public_jeunes=True)
            if 'adultes' in publics_list:
                public_query |= Q(public_adultes=True)
            if public_query:
                qs = qs.filter(public_query)

        tag = params.get('tag')
        if tag:
            tag_slugs = [t.strip() for t in tag.split(',') if t.strip()]
            if tag_slugs:
                qs = qs.filter(tags__slug__in=tag_slugs).distinct()

        prix_min = params.get('prix_min')
        prix_max = params.get('prix_max')
        if prix_min:
            try:
                qs = qs.filter(prix__gte=float(prix_min))
            except (ValueError, TypeError):
                pass
        if prix_max:
            try:
                qs = qs.filter(prix__lte=float(prix_max))
            except (ValueError, TypeError):
                pass

        date_period = params.get('date')
        if date_period:
            qs = apply_date_filter(qs, date_period)

        date_exacte = params.get('date_exacte')
        if date_exacte:
            try:
                target_date = datetime.strptime(date_exacte, '%Y-%m-%d').date()
                qs = qs.filter(date_evenement__date=target_date)
            except (ValueError, TypeError):
                pass

        # Étape 3 : événements visibles selon le rôle de l'utilisateur
        if not user.is_authenticated:
            qs = qs.filter(statut='publie', is_valide=True)
        elif user.role == 'admin':
            pass
        elif self.action == 'list':
            mes_events = params.get('mes_events')
            mes_brouillons = params.get('mes_brouillons')
            if mes_brouillons == 'true':
                qs = qs.filter(organisateur=user, statut='brouillon')
            elif mes_events == 'true':
                qs = qs.filter(organisateur=user)
            else:
                qs = qs.filter(statut='publie', is_valide=True)
        elif self.action == 'retrieve':
            if user.is_authenticated and user.role == 'admin':
                pass
            elif user.is_authenticated:
                qs = qs.filter(Q(statut='publie', is_valide=True) | Q(organisateur=user))
            else:
                qs = qs.filter(statut='publie', is_valide=True)

        # Étape 4 : seulement les événements à venir
        include_past = params.get('include_past') == 'true'
        is_mes_events = params.get('mes_events') == 'true'
        is_mes_brouillons = params.get('mes_brouillons') == 'true'
        is_admin = user.is_authenticated and user.role == 'admin'

        if not include_past and not is_mes_events and not is_mes_brouillons and not is_admin:
            now = timezone.now()
            if self.action == 'list' or not user.is_authenticated:
                qs = qs.filter(date_evenement__gte=now)
            else:
                # Ouvrir, modifier ou supprimer un événement : l'organisateur garde l'accès aux siens,
                # même sans date (brouillon) ou déjà passés
                qs = qs.filter(Q(date_evenement__gte=now) | Q(organisateur=user))

        # Étape 5 : tri (date, prix, popularité, pertinence, ou ville de l'utilisateur en premier)
        sort = params.get('sort')

        if sort == 'date_asc':
            qs = qs.order_by('date_evenement')
        elif sort == 'date_desc':
            qs = qs.order_by('-date_evenement')
        elif sort == 'price_asc':
            qs = qs.order_by(F('prix').asc(nulls_last=True))
        elif sort == 'price_desc':
            qs = qs.order_by(F('prix').desc(nulls_last=True))
        elif sort == 'popular':
            # Les plus réservés, mis en favori et vus d'abord, puis la date la plus proche
            qs = annoter_popularite(qs).order_by('-popularite', 'date_evenement')
        else:
            if self._search_active or self._dates_actives:
                # Date qui correspond d'abord, puis la note du texte, puis la date la plus proche
                ordre = []
                if self._dates_actives:
                    ordre.append('-correspond_date')
                if self._search_active:
                    ordre.append('-search_rank')
                qs = qs.order_by(*ordre, 'date_evenement')
            else:
                bon_plan_subquery = TypeBillet.objects.filter(
                    event=OuterRef('pk'), is_bon_plan=True
                )
                qs = qs.annotate(
                    has_bon_plan_annot=Exists(bon_plan_subquery),
                )

                user_ville = (
                    getattr(user, 'ville', '') if user.is_authenticated else ''
                )
                if user_ville:
                    qs = qs.annotate(
                        is_same_city=Case(
                            When(ville__iexact=user_ville, then=Value(1)),
                            default=Value(0),
                            output_field=IntegerField(),
                        )
                    ).order_by(
                        '-is_same_city',
                        '-has_bon_plan_annot',
                        'date_evenement',
                    )
                else:
                    qs = qs.order_by(
                        '-has_bon_plan_annot',
                        'date_evenement',
                    )

        return qs

    # Liste des événements ; si une ville n'a aucun événement, propose ceux de la ville la plus proche
    def list(self, request, *args, **kwargs):
        response = super().list(request, *args, **kwargs)
        nb = response.data.get('count') if isinstance(response.data, dict) else len(response.data)
        if nb == 0:
            proche = self._ville_la_plus_proche(request.query_params)
            if proche:
                params = request.query_params.copy()
                params.pop('q', None)
                params['ville'] = proche['proposee']
                self._params_remplaces = params
                response = super().list(request, *args, **kwargs)
                self._params_remplaces = None
                response.data['ville_proche'] = proche
        return response

    # Ville demandée (filtre ou mot recherché) sans événement : ville la plus proche qui en a
    def _ville_la_plus_proche(self, params):
        from .villes import coordonnees, distance_km, ville_connue

        if params.get('mes_events') == 'true' or params.get('mes_brouillons') == 'true':
            return None
        villes = [v.strip() for v in (params.get('ville') or '').split(',') if v.strip()]
        demandee = None
        if len(villes) == 1:
            demandee = ville_connue(villes[0]) or villes[0]
        elif not villes and ville_connue(params.get('q')):
            demandee = ville_connue(params.get('q'))
        depart = coordonnees(demandee) if demandee else None
        if not depart:
            return None

        # Mêmes filtres, sans la ville ni le mot : villes qui ont des événements
        autres = params.copy()
        autres.pop('q', None)
        autres.pop('ville', None)
        self._params_remplaces = autres
        candidates = set(self.get_queryset().exclude(ville='').values_list('ville', flat=True))
        self._params_remplaces = None

        meilleure = None
        for ville in candidates:
            arrivee = coordonnees(ville)
            if not arrivee or ville_connue(ville) == ville_connue(demandee):
                continue
            km = distance_km(depart, arrivee)
            if meilleure is None or km < meilleure[1]:
                meilleure = (ville, km)
        if not meilleure:
            return None
        return {'demandee': demandee, 'proposee': meilleure[0], 'distance_km': round(meilleure[1])}

    # Crée un événement : brouillon, ou soumis à validation si les limites du pack le permettent
    def perform_create(self, serializer):
        user = self.request.user
        is_organisateur = user.is_organisateur or user.role == 'admin'

        if not is_organisateur:
            serializer.validated_data['is_draft'] = True

        if not serializer.validated_data.get('is_draft', False):
            erreur = (
                verifier_quota_evenements(user)
                or verifier_limites_billets(
                    user, serializer.validated_data.get('types_billets_data') or [])
            )
            if erreur:
                raise PermissionDenied(erreur)

        event = serializer.save(organisateur=user, is_valide=False)
        journaliser('evenement', 'cree', event, acteur=user, concerne=user,
                    details={'statut': event.statut})
        if event.statut == 'en_attente':
            _marquer_soumis(event, user)

    # Supprime un événement, sauf s'il a des réservations
    def destroy(self, request, *args, **kwargs):
        event = self.get_object()
        if event.reservations.exists():
            return Response({'detail': self._message_suppression_refusee(event)},
                            status=status.HTTP_400_BAD_REQUEST)
        try:
            self.perform_destroy(event)
        except ProtectedError:
            return Response({'detail': self._message_suppression_refusee(event)},
                            status=status.HTTP_400_BAD_REQUEST)
        return Response(status=status.HTTP_204_NO_CONTENT)

    # Message expliquant pourquoi l'événement ne peut pas être supprimé
    def _message_suppression_refusee(self, event):
        message = ("Cet événement a des réservations : il ne peut pas être supprimé, "
                   "pour garder les billets et les paiements des participants.")
        if event.organisateur == self.request.user and event.statut in ('publie', 'en_attente'):
            message += " Vous pouvez l'annuler : les participants seront remboursés."
        return message

    # Supprime l'événement, l'écrit dans le journal et prévient l'organisateur
    @transaction.atomic
    def perform_destroy(self, instance):
        acteur = self.request.user
        organisateur = instance.organisateur
        titre = instance.titre
        journaliser('evenement', 'supprime', instance, acteur=acteur,
                    concerne=organisateur, details={'statut': instance.statut})
        notifications_traitees('evenement', instance.pk)
        instance.delete()
        if organisateur and organisateur != acteur:
            notifier(organisateur,
                     f"Votre événement « {titre} » a été supprimé par l'administration.",
                     lien="/organizer")

    # Modifie un événement et prévient les participants si la date ou le lieu change
    def perform_update(self, serializer):
        event = serializer.instance
        ancien = {
            'date': event.date_evenement,
            'lieu': event.lieu,
            'ville': event.ville,
        }
        etait_publie = event.statut == 'publie'
        etait_brouillon = event.statut == 'brouillon'

        user = self.request.user
        soumis = not serializer.validated_data.get('is_draft', False)

        if event.statut == 'brouillon' and soumis:
            erreur = verifier_quota_evenements(user)
            if erreur:
                raise PermissionDenied(erreur)

        if soumis:
            billets = serializer.validated_data.get('types_billets_data')
            if billets is None:
                billets = list(event.types_billets.all())
            erreur = verifier_limites_billets(event.organisateur, billets)
            if erreur:
                raise PermissionDenied(erreur)

        event = serializer.save()

        if etait_brouillon and event.statut == 'en_attente':
            _marquer_soumis(event, user)

        if not etait_publie:
            return

        changements = []
        if ancien['date'] != event.date_evenement:
            changements.append("la date/heure")
        if ancien['lieu'] != event.lieu:
            changements.append("le lieu")
        if ancien['ville'] != event.ville:
            changements.append("la ville")

        journaliser('evenement', 'modifie', event, acteur=user, concerne=event.organisateur,
                    details={'champs_importants': changements} if changements else {})

        if changements:
            quoi = ", ".join(changements)
            _notifier_participants(
                event,
                f"L'événement « {event.titre} » a été modifié ({quoi}). "
                f"Consultez les nouvelles informations.",
                lien=f"/event/{event.id}",
            )

    # Recommandations selon les centres d'intérêt de l'utilisateur
    @action(
        detail=False,
        methods=['get'],
        url_path='recommandations',
        permission_classes=[permissions.IsAuthenticated]
    )
    def recommandations(self, request):
        user = request.user
        now = timezone.now()
        user_cat_ids = list(user.interets.exclude(categorie__isnull=True).values_list('categorie_id', flat=True).distinct())

        base_qs = Event.objects.filter(
            statut='publie',
            is_valide=True,
            date_evenement__gte=now
        ).select_related('categorie', 'organisateur') \
         .prefetch_related('tags', 'types_billets')

        if user_cat_ids:
            recommended = base_qs.filter(
                Q(categorie_id__in=user_cat_ids) | Q(autres_categories__in=user_cat_ids)).distinct()
            if not recommended.exists() and user.ville:
                recommended = base_qs.filter(ville__iexact=user.ville)
            if not recommended.exists():
                recommended = base_qs
        elif user.ville:
            recommended = base_qs.filter(ville__iexact=user.ville)
        else:
            recommended = base_qs

        if user.ville:
            same_city = list(recommended.filter(ville__iexact=user.ville)[:10])
            other_city = list(recommended.exclude(ville__iexact=user.ville)[:10])
            results = same_city + other_city
        else:
            results = list(recommended[:20])

        results = results[:20]
        serializer = EventListSerializer(results, many=True, context={'request': request})
        return Response({'results': serializer.data, 'count': len(results)})

    # Suggestions de la barre de recherche (événements et catégories)
    @action(
        detail=False,
        methods=['get'],
        url_path='suggestions',
        permission_classes=[permissions.AllowAny],
    )
    def suggestions(self, request):
        q = (request.query_params.get('q') or '').strip()
        if len(q) < 2:
            return Response({'events': [], 'categories': []})

        now = timezone.now()
        events = Event.objects.filter(
            statut='publie', is_valide=True, date_evenement__gte=now,
            titre__unaccent__iregex=debut_de_mot(q),
        ).values('id', 'titre')[:6]

        cats = Categorie.objects.filter(
            is_validee=True, nom__unaccent__iregex=debut_de_mot(q),
        ).values('id', 'nom', 'slug')[:4]

        return Response({'events': list(events), 'categories': list(cats)})

    # Recommandations personnalisées : score par catégorie selon réservations, favoris, vues et recherches
    @action(
        detail=False,
        methods=['get'],
        url_path='recommandations-perso',
        permission_classes=[permissions.IsAuthenticated]
    )
    def recommandations_perso(self, request):
        user = request.user
        now = timezone.now()

        # Étape 1 : score d'affinité de chaque catégorie
        scores = {}

        def add(cat_id, points):
            if cat_id:
                scores[cat_id] = scores.get(cat_id, 0) + points

        # Réservation confirmée : 3 points
        for cat_id in Reservation.objects.filter(
            user=user, statut='confirmee'
        ).values_list('event__categorie_id', flat=True):
            add(cat_id, 3)

        # Favori : 2 points
        for cat_id in Favori.objects.filter(
            user=user
        ).values_list('event__categorie_id', flat=True):
            add(cat_id, 2)

        # Vue : 1 point
        for cat_id in EventView.objects.filter(
            user=user
        ).values_list('event__categorie_id', flat=True):
            add(cat_id, 1)

        # Recherche qui correspond à une catégorie : 2 points
        termes = SearchHistory.objects.filter(user=user).values_list('terme', flat=True)
        for terme in termes:
            cat = Categorie.objects.filter(nom__unaccent__iexact=terme.strip()).first()
            if cat:
                add(cat.id, 2)

        # Étape 2 : sans activité, on utilise les centres d'intérêt
        if not scores:
            user_cat_ids = list(user.interets.exclude(categorie__isnull=True).values_list('categorie_id', flat=True).distinct())
        else:
            user_cat_ids = [cid for cid, _ in sorted(
                scores.items(), key=lambda kv: kv[1], reverse=True
            )]

        # Étape 3 : événements publiés et à venir
        base_qs = Event.objects.filter(
            statut='publie',
            is_valide=True,
            date_evenement__gte=now
        ).select_related('categorie', 'organisateur') \
         .prefetch_related('tags', 'types_billets')

        # On retire les événements déjà vus ou réservés
        seen_ids = set(EventView.objects.filter(user=user).values_list('event_id', flat=True))
        seen_ids |= set(Reservation.objects.filter(user=user).values_list('event_id', flat=True))
        if seen_ids:
            base_qs = base_qs.exclude(id__in=seen_ids)

        # Étape 4 : classement par affinité, puis par date
        if user_cat_ids:
            ordering = Case(
                *[When(categorie_id=cid, then=Value(i)) for i, cid in enumerate(user_cat_ids)],
                default=Value(len(user_cat_ids)),
                output_field=IntegerField(),
            )
            recommended = base_qs.filter(
                Q(categorie_id__in=user_cat_ids) | Q(autres_categories__in=user_cat_ids)
            ).distinct().annotate(
                _affinite_rank=ordering
            ).order_by('_affinite_rank', 'date_evenement')
        else:
            recommended = base_qs.order_by('date_evenement')

        # Étape 5 : les événements de la ville de l'utilisateur en premier
        if user.ville:
            same_city = list(recommended.filter(ville__iexact=user.ville)[:10])
            other_city = list(recommended.exclude(ville__iexact=user.ville)[:10])
            results = (same_city + other_city)[:20]
        else:
            results = list(recommended[:20])

        serializer = EventListSerializer(results, many=True, context={'request': request})
        return Response({'results': serializer.data, 'count': len(results)})

    # Enregistre une vue de l'événement (une seule par heure et par personne)
    @action(
        detail=True,
        methods=['post'],
        url_path='track-view',
        permission_classes=[permissions.AllowAny],
    )
    def track_view(self, request, pk=None):
        event = self.get_object()

        cutoff = timezone.now() - timedelta(hours=1)
        ip = request.META.get('HTTP_X_FORWARDED_FOR', request.META.get('REMOTE_ADDR', ''))
        ip = ip.split(',')[0].strip() if ip else None

        recent_filter = {'event': event, 'viewed_at__gte': cutoff}
        if request.user.is_authenticated:
            recent_filter['user'] = request.user
        else:
            recent_filter['user__isnull'] = True
            recent_filter['ip_address'] = ip

        if not EventView.objects.filter(**recent_filter).exists():
            EventView.objects.create(
                event=event,
                user=request.user if request.user.is_authenticated else None,
                ip_address=ip,
                user_agent=request.META.get('HTTP_USER_AGENT', '')[:255],
            )

        return Response({'vues': event.vues_count})

    # Découvertes : événements de catégories hors des centres d'intérêt
    @action(
        detail=False,
        methods=['get'],
        url_path='decouvertes',
        permission_classes=[permissions.IsAuthenticated]
    )
    def decouvertes(self, request):
        user = request.user
        now = timezone.now()
        user_cat_ids = list(user.interets.exclude(categorie__isnull=True).values_list('categorie_id', flat=True).distinct())

        base_qs = Event.objects.filter(
            statut='publie',
            is_valide=True,
            date_evenement__gte=now
        ).select_related('categorie', 'organisateur') \
         .prefetch_related('tags', 'types_billets')

        if user_cat_ids:
            decouvertes = base_qs.exclude(categorie_id__in=user_cat_ids)
        else:
            decouvertes = base_qs

        if user.ville:
            same_city = list(decouvertes.filter(ville__iexact=user.ville)[:6])
            other_city = list(decouvertes.exclude(ville__iexact=user.ville)[:6])
            results = same_city + other_city
        else:
            results = list(decouvertes[:12])

        results = results[:6]
        serializer = EventListSerializer(results, many=True, context={'request': request})
        return Response({'results': serializer.data, 'count': len(results)})

    # Événements les plus populaires
    # Quota de mises en avant du mois et événements de l'organisateur actuellement à la une
    @action(detail=False, methods=['get'], url_path='mises-en-avant',
            permission_classes=[permissions.IsAuthenticated])
    def mes_mises_en_avant(self, request):
        from .mises_en_avant import mises_en_avant_actives, quota_mises_en_avant

        actives = mises_en_avant_actives().filter(organisateur=request.user)
        return Response({
            'quota': quota_mises_en_avant(request.user),
            'actives': [{'event_id': m.event_id, 'fin': m.fin} for m in actives],
        })

    # L'organisateur met son événement à la une pendant 7 jours, dans la limite du quota de son pack
    @action(detail=True, methods=['post'], url_path='mettre-en-avant',
            permission_classes=[permissions.IsAuthenticated])
    def mettre_en_avant(self, request, pk=None):
        from .mises_en_avant import mises_en_avant_actives, quota_mises_en_avant
        from .models import MiseEnAvant

        event = self.get_object()
        if event.organisateur_id != request.user.id:
            return Response({'detail': "Seul l'organisateur de l'événement peut le mettre à la une."},
                            status=status.HTTP_403_FORBIDDEN)
        if event.statut != 'publie' or not event.is_valide or event.date_evenement < timezone.now():
            return Response({'detail': "Seul un événement publié et à venir peut être mis à la une."},
                            status=status.HTTP_400_BAD_REQUEST)
        en_cours = mises_en_avant_actives().filter(event=event).first()
        if en_cours:
            return Response(
                {'detail': f"Cet événement est déjà à la une jusqu'au "
                           f"{timezone.localtime(en_cours.fin):%d/%m/%Y à %H:%M}."},
                status=status.HTTP_400_BAD_REQUEST)

        quota = quota_mises_en_avant(request.user)
        if quota['limite'] == 0:
            return Response(
                {'detail': "Votre pack ne comprend pas la mise en avant. "
                           "Choisissez un pack avec cette option pour mettre vos événements à la une."},
                status=status.HTTP_403_FORBIDDEN)
        if quota['restantes'] == 0:
            return Response(
                {'detail': f"Vous avez déjà utilisé vos {quota['limite']} mises en avant de ce mois."},
                status=status.HTTP_400_BAD_REQUEST)

        mise = MiseEnAvant.objects.create(event=event, organisateur=request.user)
        return Response({
            'detail': f"« {event.titre} » est à la une pendant {MiseEnAvant.DUREE_JOURS} jours.",
            'fin': mise.fin,
            'quota': quota_mises_en_avant(request.user),
        }, status=status.HTTP_201_CREATED)

    # Section « Les événements incontournables » de l'accueil (6 au plus) :
    # 1) à la une : événements mis en avant par leur organisateur (quota du pack, 1 par organisateur),
    # 2) bons plans, 3) les plus populaires pour compléter
    @action(
        detail=False,
        methods=['get'],
        url_path='incontournables',
        permission_classes=[permissions.AllowAny]
    )
    def incontournables(self, request):
        from .mises_en_avant import mises_en_avant_actives, organisateurs_avec_mise_en_avant

        now = timezone.now()
        a_venir = annoter_popularite(
            Event.objects.filter(statut='publie', is_valide=True, date_evenement__gte=now)
            .select_related('categorie', 'organisateur').prefetch_related('tags', 'types_billets')
        ).order_by('-popularite', 'date_evenement')

        # À la une : mise en avant en cours (7 jours) et abonnement qui comprend encore la mise en avant.
        # La plus récente passe en premier.
        actives = mises_en_avant_actives().filter(organisateur_id__in=organisateurs_avec_mise_en_avant())
        derniere = actives.filter(event=OuterRef('pk')).order_by('-debut').values('debut')[:1]
        a_la_une = a_venir.filter(pk__in=actives.values('event_id')).annotate(
            mis_en_avant_le=Subquery(derniere)).order_by('-mis_en_avant_le')
        bon_plan = TypeBillet.objects.filter(event=OuterRef('pk'), is_bon_plan=True)

        choisis = []

        # Ajoute des événements d'un groupe, sans doublon
        def prendre(qs, raison, nombre, un_par_organisateur=False):
            deja = {ev.pk for ev, _ in choisis}
            organisateurs = set()
            for ev in qs.exclude(pk__in=deja)[:30]:
                if len([1 for _, r in choisis if r == raison]) >= nombre:
                    break
                if un_par_organisateur and ev.organisateur_id in organisateurs:
                    continue
                organisateurs.add(ev.organisateur_id)
                choisis.append((ev, raison))

        prendre(a_la_une, 'a_la_une', 2, un_par_organisateur=True)
        prendre(a_venir.annotate(bp=Exists(bon_plan)).filter(bp=True), 'bon_plan', 2)
        prendre(a_venir, 'populaire', 6 - len(choisis))

        donnees = EventListSerializer([ev for ev, _ in choisis], many=True,
                                      context={'request': request}).data
        for d, (_, raison) in zip(donnees, choisis):
            d['raison'] = raison
        return Response({'results': donnees, 'count': len(donnees)})

    @action(
        detail=False,
        methods=['get'],
        url_path='populaires',
        permission_classes=[permissions.AllowAny]
    )
    def populaires(self, request):
        now = timezone.now()
        user = request.user
        base_qs = Event.objects.filter(
            statut='publie',
            is_valide=True,
            date_evenement__gte=now
        ).select_related('categorie', 'organisateur') \
         .prefetch_related('tags', 'types_billets')

        populaires = annoter_popularite(base_qs).order_by('-popularite', '-created_at')

        if user.is_authenticated and user.ville:
            same_city = list(populaires.filter(ville__iexact=user.ville)[:6])
            other_city = list(populaires.exclude(ville__iexact=user.ville)[:6])
            results = (same_city + other_city)[:6]
        else:
            results = list(populaires[:6])

        serializer = EventListSerializer(results, many=True, context={'request': request})
        return Response({'results': serializer.data, 'count': len(results)})

    # Événements des 7 prochains jours
    @action(
        detail=False,
        methods=['get'],
        url_path='bientot',
        permission_classes=[permissions.AllowAny]
    )
    def bientot(self, request):
        now = timezone.now()
        end_window = now + timedelta(days=7)

        base_qs = Event.objects.filter(
            statut='publie',
            is_valide=True,
            date_evenement__gte=now,
            date_evenement__lte=end_window,
        ).select_related('categorie', 'organisateur') \
         .prefetch_related('tags', 'types_billets').order_by('date_evenement')

        user = request.user
        if user.is_authenticated and user.ville:
            same_city = list(base_qs.filter(ville__iexact=user.ville)[:3])
            other_city = list(base_qs.exclude(ville__iexact=user.ville)[:3])
            results = same_city + other_city
        else:
            results = list(base_qs[:6])

        results = results[:6]
        serializer = EventListSerializer(results, many=True, context={'request': request})
        return Response({'results': serializer.data, 'count': len(results)})

    # Événements similaires (même catégorie)
    @action(
        detail=True,
        methods=['get'],
        url_path='similaires'
    )
    def similaires(self, request, pk=None):
        event = self.get_object()
        now = timezone.now()

        similar = Event.objects.filter(
            statut='publie',
            is_valide=True,
            date_evenement__gte=now,
        ).exclude(pk=event.pk).select_related('categorie') \
         .prefetch_related('tags', 'types_billets')

        if event.categorie:
            categorie_match = similar.filter(categorie=event.categorie)
            if categorie_match.exists():
                similar = categorie_match

        if similar.count() > 6 and event.ville:
            same_city = similar.filter(ville__iexact=event.ville)
            if same_city.count() >= 3:
                similar = same_city

        results = list(similar[:6])
        serializer = EventListSerializer(results, many=True, context={'request': request})
        return Response({'results': serializer.data, 'count': len(results)})

    # Statistiques de l'organisateur (vues, réservations, revenus)
    @action(
        detail=False,
        methods=['get'],
        url_path='stats-organisateur',
        permission_classes=[permissions.IsAuthenticated],
    )
    def stats_organisateur(self, request):
        from decimal import Decimal
        from django.db.models import Sum

        user = request.user
        if not (user.is_organisateur or user.role == 'admin'):
            return Response(
                {'detail': "Réservé aux organisateurs."},
                status=status.HTTP_403_FORBIDDEN,
            )

        now = timezone.now()
        week_ago = now - timedelta(days=7)
        two_weeks_ago = now - timedelta(days=14)
        month_ago = now - timedelta(days=30)
        two_months_ago = now - timedelta(days=60)

        def pct_delta(current, previous):
            current, previous = float(current), float(previous)
            if previous == 0:
                return 100 if current > 0 else 0
            return round(((current - previous) / previous) * 100)

        mes_events = Event.objects.filter(organisateur=user)
        event_ids = list(mes_events.values_list('id', flat=True))
        published_ids = list(
            mes_events.filter(statut='publie').values_list('id', flat=True)
        )

        views_qs = EventView.objects.filter(event_id__in=event_ids)
        total_views = views_qs.count()
        views_w1 = views_qs.filter(viewed_at__gte=week_ago).count()
        views_w0 = views_qs.filter(
            viewed_at__gte=two_weeks_ago, viewed_at__lt=week_ago
        ).count()

        resa_qs = Reservation.objects.filter(
            event_id__in=event_ids, statut='confirmee'
        )

        def places(qs):
            return qs.aggregate(t=Sum('items__quantite'))['t'] or 0

        def revenue(qs):
            return qs.aggregate(t=Sum('total_prix'))['t'] or Decimal('0')

        total_places = places(resa_qs)
        places_w1 = places(resa_qs.filter(date_reservation__gte=week_ago))
        places_w0 = places(resa_qs.filter(
            date_reservation__gte=two_weeks_ago, date_reservation__lt=week_ago
        ))

        total_revenue = revenue(resa_qs)
        rev_m1 = revenue(resa_qs.filter(date_reservation__gte=month_ago))
        rev_m0 = revenue(resa_qs.filter(
            date_reservation__gte=two_months_ago, date_reservation__lt=month_ago
        ))

        published = mes_events.filter(statut='publie')
        total_capacite = sum(e.capacite_totale or 0 for e in published)

        resa_pub = resa_qs.filter(event_id__in=published_ids)
        places_pub_now = places(resa_pub)
        places_pub_before = places(resa_pub.filter(date_reservation__lt=month_ago))

        if total_capacite:
            fill_now = round((places_pub_now / total_capacite) * 100)
            fill_before = round((places_pub_before / total_capacite) * 100)
        else:
            fill_now = fill_before = 0

        return Response({
            'views': {
                'value': total_views,
                'delta': pct_delta(views_w1, views_w0),
            },
            'inscriptions': {
                'value': total_places,
                'total': total_capacite,
                'delta': pct_delta(places_w1, places_w0),
            },
            'revenue': {
                'value': float(total_revenue),
                'delta': pct_delta(rev_m1, rev_m0),
            },
            'fillRate': {
                'value': fill_now,
                'delta': fill_now - fill_before,
            },
        })

    # Tableau de bord détaillé de l'organisateur (évolution et performance par événement)
    @action(
        detail=False,
        methods=['get'],
        url_path='dashboard-detaille',
        permission_classes=[permissions.IsAuthenticated],
    )
    def dashboard_detaille(self, request):
        from django.db.models import Sum
        from django.db.models.functions import TruncDate, TruncMonth
        from events.models import ReservationItem

        user = request.user
        if not (user.is_organisateur or user.role == 'admin'):
            return Response(
                {'detail': "Réservé aux organisateurs."},
                status=status.HTTP_403_FORBIDDEN,
            )

        try:
            periode = int(request.query_params.get('periode', 30))
        except ValueError:
            periode = 30
        if periode not in (7, 30, 365):
            periode = 30

        now = timezone.now()
        debut = now - timedelta(days=periode)
        mes_events = Event.objects.filter(organisateur=user)

        par_mois = periode == 365
        trunc_vue = TruncMonth('viewed_at') if par_mois else TruncDate('viewed_at')
        trunc_resa = (
            TruncMonth('reservation__date_reservation') if par_mois
            else TruncDate('reservation__date_reservation')
        )

        vues_par_date = dict(
            EventView.objects.filter(event__in=mes_events, viewed_at__gte=debut)
            .annotate(jour=trunc_vue).values('jour')
            .annotate(n=Count('id')).values_list('jour', 'n')
        )
        inscr_par_date = dict(
            ReservationItem.objects.filter(
                reservation__event__in=mes_events,
                reservation__statut='confirmee',
                reservation__date_reservation__gte=debut,
            )
            .annotate(jour=trunc_resa).values('jour')
            .annotate(n=Sum('quantite')).values_list('jour', 'n')
        )

        def cle(d):
            d = d.date() if hasattr(d, 'date') and callable(d.date) else d
            return d.replace(day=1) if par_mois else d

        vues_par_date = {cle(k): v for k, v in vues_par_date.items()}
        inscr_par_date = {cle(k): v for k, v in inscr_par_date.items()}

        serie = []
        if par_mois:
            mois = now.date().replace(day=1)
            dates = []
            for _ in range(12):
                dates.append(mois)
                mois = (mois - timedelta(days=1)).replace(day=1)
            dates.reverse()
        else:
            aujourd_hui = timezone.localdate()
            dates = [aujourd_hui - timedelta(days=i) for i in range(periode - 1, -1, -1)]
        for d in dates:
            serie.append({
                'date': d.isoformat(),
                'vues': vues_par_date.get(d, 0),
                'inscriptions': inscr_par_date.get(d, 0),
            })

        # Taux de conversion : part des visiteurs (personnes) qui ont réservé
        vues_periode = EventView.objects.filter(event__in=mes_events, viewed_at__gte=debut)
        visiteurs_connectes = set(
            vues_periode.filter(user__isnull=False).values_list('user_id', flat=True))
        visiteurs_anonymes = set(
            vues_periode.filter(user__isnull=True, ip_address__isnull=False)
            .values_list('ip_address', flat=True))
        reservateurs = set(
            Reservation.objects.filter(event__in=mes_events, statut='confirmee',
                                       date_reservation__gte=debut)
            .values_list('user_id', flat=True))
        nb_visiteurs = len(visiteurs_connectes) + len(visiteurs_anonymes)
        nb_convertis = len(reservateurs & visiteurs_connectes)
        conversion = round(nb_convertis / nb_visiteurs * 100, 1) if nb_visiteurs else 0

        stats_events = []
        for ev in mes_events.exclude(statut='brouillon').order_by('-date_evenement'):
            vues = ev.vues_count
            inscrits = ev.inscriptions_count
            capacite = ev.capacite or 0
            stats_events.append({
                'id': ev.id,
                'titre': ev.titre,
                'statut': ev.statut,
                'vues': vues,
                'inscriptions': inscrits,
                'capacite': capacite,
                'revenue': float(ev.revenue_total),
                'remplissage': round(inscrits / capacite * 100) if capacite else 0,
            })

        reservations_recentes = [
            {
                'id': r.id,
                'prenom': r.user.prenom,
                'nom': r.user.nom,
                'places': r.places or 0,
                'event_titre': r.event.titre,
                'total': float(r.total_prix),
                'date': r.date_reservation,
            }
            for r in Reservation.objects.filter(event__in=mes_events, statut='confirmee')
            .select_related('user', 'event')
            .annotate(places=Sum('items__quantite'))
            .order_by('-date_reservation')[:5]
        ]

        return Response({
            'periode': periode,
            'conversion': conversion,
            'visiteurs': nb_visiteurs,
            'visiteurs_convertis': nb_convertis,
            'serie': serie,
            'stats_events': stats_events,
            'reservations_recentes': reservations_recentes,
        })

    # Profil du public de l'organisateur (villes, âges, genre)
    @action(
        detail=False,
        methods=['get'],
        url_path='demographie',
        permission_classes=[permissions.IsAuthenticated],
    )
    def demographie(self, request):
        from datetime import date
        from users.models import User

        user = request.user
        if not (user.is_organisateur or user.role == 'admin'):
            return Response(
                {'detail': "Réservé aux organisateurs."},
                status=status.HTTP_403_FORBIDDEN,
            )

        mes_events = Event.objects.filter(organisateur=user)
        reservateurs = User.objects.filter(
            reservations__event__in=mes_events,
            reservations__statut='confirmee',
        ).distinct()
        visiteurs = User.objects.filter(event_views__event__in=mes_events).distinct()

        TRANCHES = [
            ('Moins de 18 ans', 0, 17),
            ('18-24 ans', 18, 24),
            ('25-34 ans', 25, 34),
            ('35-44 ans', 35, 44),
            ('45-54 ans', 45, 54),
            ('55 ans et +', 55, 200),
        ]
        GENRES = dict(User.GENRE_CHOICES)
        today = date.today()

        def compter(valeurs, ordre=None, top=None):
            compte = {}
            for v in valeurs:
                compte[v] = compte.get(v, 0) + 1
            if ordre:
                items = [(k, compte[k]) for k in ordre if compte.get(k)]
            else:
                items = sorted(compte.items(), key=lambda kv: -kv[1])
            if top and len(items) > top:
                autres = sum(v for _, v in items[top:])
                items = items[:top] + [('Autres', autres)]
            return [{'label': k, 'value': v} for k, v in items]

        def tranche(naissance):
            if not naissance:
                return 'Non renseigné'
            age = today.year - naissance.year - (
                (today.month, today.day) < (naissance.month, naissance.day))
            for label, mini, maxi in TRANCHES:
                if mini <= age <= maxi:
                    return label
            return 'Non renseigné'

        def profil(qs):
            lignes = list(qs.values('ville', 'date_naissance', 'genre'))
            return {
                'total': len(lignes),
                'villes': compter(
                    [(l['ville'] or '').strip() or 'Non renseignée' for l in lignes], top=5),
                'ages': compter(
                    [tranche(l['date_naissance']) for l in lignes],
                    ordre=[t[0] for t in TRANCHES] + ['Non renseigné']),
                'genres': compter(
                    [GENRES.get(l['genre'], 'Non renseigné') for l in lignes],
                    ordre=list(GENRES.values()) + ['Non renseigné']),
            }

        return Response({
            'reservateurs': profil(reservateurs),
            'visiteurs': profil(visiteurs),
        })

    # Ajoute ou supprime l'image d'un événement
    @action(detail=True, methods=['post', 'delete'], url_path='image',
            parser_classes=[MultiPartParser, FormParser])
    def image(self, request, pk=None):
        event = self.get_object()
        if request.method == 'DELETE':
            event.image.delete(save=True)
            return Response(EventDetailSerializer(event, context={'request': request}).data)
        try:
            fichier = verifier_taille_image(drf_serializers.ImageField().to_internal_value(request.FILES.get('image')))
        except drf_serializers.ValidationError as e:
            return Response({'image': e.detail}, status=status.HTTP_400_BAD_REQUEST)
        except DjangoValidationError as e:
            return Response({'image': e.messages}, status=status.HTTP_400_BAD_REQUEST)
        event.image.save(fichier.name, fichier, save=True)
        return Response(EventDetailSerializer(event, context={'request': request}).data)

    # Duplique un événement en brouillon, avec ses billets et ses tags
    @action(
        detail=True,
        methods=['post'],
        url_path='duplicate'
    )
    def duplicate(self, request, pk=None):
        original = self.get_object()

        tags = list(original.tags.all())
        types_billets_data = [
            {
                'nom': tb.nom,
                'description': tb.description,
                'prix': tb.prix,
                'is_bon_plan': tb.is_bon_plan,
                'prix_original': tb.prix_original,
                'capacite': tb.capacite,
                'ordre': tb.ordre,
            }
            for tb in original.types_billets.all()
        ]

        original.pk = None
        original._state.adding = True
        original.titre = f"{original.titre} (copie)"
        original.statut = 'brouillon'
        original.is_valide = False
        original.valide_par = None
        original.motif_refus = ''
        original.date_evenement = None
        original.capacite = None
        original.prix = None
        original.organisateur = request.user
        original.save()

        if tags:
            original.tags.set(tags)
        for data in types_billets_data:
            TypeBillet.objects.create(event=original, **data)
        original.update_capacite_et_prix()

        serializer = EventDetailSerializer(original, context={'request': request})
        return Response(serializer.data, status=status.HTTP_201_CREATED)

    # Annule un événement : participants notifiés et remboursés
    @action(
        detail=True,
        methods=['post'],
        url_path='cancel'
    )
    def cancel(self, request, pk=None):
        event = self.get_object()

        if event.statut not in ('publie', 'en_attente'):
            return Response(
                {'detail': "Seuls les événements publiés ou en attente peuvent être annulés."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        motif = (request.data.get('reason') or request.data.get('motif') or '').strip()

        # Passe l'événement en annulé et l'écrit dans le journal
        event.statut = 'annule'
        event.date_annulation = timezone.now()
        event.motif_annulation = motif
        if motif:
            event.motif_refus = motif
        event.save()
        journaliser('evenement', 'annule', event, acteur=request.user,
                    concerne=event.organisateur, motif=motif)

        # Prévient les participants
        msg = f"L'événement « {event.titre} » a été annulé."
        if motif:
            msg += f" Motif : {motif}"
        msg += " Votre réservation est annulée et, si vous aviez payé, vous êtes remboursé."
        _notifier_participants(event, msg, lien=f"/event/{event.id}")

        # Annule et rembourse les réservations
        from paiements.services import annuler_reservations_evenement
        annuler_reservations_evenement(event, motif=motif, acteur=request.user)

        # Prévient les administrateurs
        notifier_admins(
            f"L'événement « {event.titre} » (organisateur : {event.organisateur.prenom} "
            f"{event.organisateur.nom}) a été annulé.",
            lien="/admin",
        )

        serializer = EventDetailSerializer(event, context={'request': request})
        return Response(serializer.data)

    # Soumet un brouillon à la validation de l'administrateur
    @action(
        detail=True,
        methods=['post'],
        url_path='publish'
    )
    def publish(self, request, pk=None):
        event = self.get_object()

        if not (request.user.is_organisateur or request.user.role == 'admin'):
            return Response(
                {'detail': "Vous devez être organisateur pour publier un événement."},
                status=status.HTTP_403_FORBIDDEN,
            )

        if event.statut != 'brouillon':
            return Response(
                {'detail': "Seul un brouillon peut être publié."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        missing = []
        if not event.titre:
            missing.append('titre')
        if not event.description or len(event.description) < 20:
            missing.append('description')
        if not event.date_evenement:
            missing.append('date_evenement')
        if not event.lieu:
            missing.append('lieu')
        if not event.ville:
            missing.append('ville')
        if not event.categorie_id:
            missing.append('categorie')
        if not event.types_billets.exists():
            missing.append('types_billets')

        if missing:
            return Response(
                {
                    'detail': "Champs manquants pour publier.",
                    'missing_fields': missing,
                },
                status=status.HTTP_400_BAD_REQUEST,
            )

        erreur = (
            verifier_quota_evenements(event.organisateur)
            or verifier_limites_billets(event.organisateur, list(event.types_billets.all()))
        )
        if erreur:
            return Response({'detail': erreur}, status=status.HTTP_403_FORBIDDEN)

        event.statut = 'en_attente'
        event.save()
        _marquer_soumis(event, request.user)

        serializer = EventDetailSerializer(event, context={'request': request})
        return Response(serializer.data)

    # L'administrateur valide et publie l'événement
    @action(
        detail=True,
        methods=['post'],
        url_path='valider',
        permission_classes=[IsAdminRole]
    )
    def valider(self, request, pk=None):
        event = self.get_object()
        notifications_traitees('evenement', event.pk)
        maintenant = timezone.now()
        event.is_valide = True
        event.statut = 'publie'
        event.valide_par = request.user
        event.date_validation = maintenant
        if not event.date_publication:
            event.date_publication = maintenant
        event.save()
        journaliser('evenement', 'valide', event, acteur=request.user,
                    concerne=event.organisateur, details={'publie_le': maintenant.isoformat()})
        notifier(
            event.organisateur,
            f"Votre événement « {event.titre} » a été validé et est maintenant publié.",
            lien=f"/event/{event.id}",
        )
        return Response({'status': 'validé'})

    # L'administrateur refuse l'événement avec un motif
    @action(
        detail=True,
        methods=['post'],
        url_path='refuser',
        permission_classes=[IsAdminRole]
    )
    def refuser(self, request, pk=None):
        event = self.get_object()
        notifications_traitees('evenement', event.pk)
        event.statut = 'refuse'
        event.motif_refus = request.data.get('motif', '')
        event.refuse_par = request.user
        event.date_refus = timezone.now()
        event.save()
        journaliser('evenement', 'refuse', event, acteur=request.user,
                    concerne=event.organisateur, motif=event.motif_refus)
        msg = f"Votre événement « {event.titre} » a été refusé."
        if event.motif_refus:
            msg += f" Motif : {event.motif_refus}"
        notifier(event.organisateur, msg, lien=f"/event/{event.id}")
        return Response({'status': 'refusé', 'motif': event.motif_refus})


# Catégories : liste, proposition, validation et refus
class CategorieViewSet(viewsets.ModelViewSet):
    serializer_class = CategorieSerializer

    # Droits : lecture pour tous, proposition si connecté, gestion par l'admin
    def get_permissions(self):
        if self.action in ('list', 'retrieve'):
            return [permissions.AllowAny()]
        if self.action == 'create':
            return [permissions.IsAuthenticated()]
        return [IsAdminRole()]

    # Liste des catégories (l'admin peut filtrer par statut)
    def get_queryset(self):
        user = self.request.user
        qs = Categorie.objects.all().order_by('nom')
        if user.is_authenticated and user.role == 'admin':
            statut = self.request.query_params.get('statut')
            if statut == 'validee':
                qs = qs.filter(is_validee=True)
            elif statut == 'en_attente':
                qs = qs.filter(is_validee=False, date_refus__isnull=True)
            elif statut == 'refusee':
                qs = qs.filter(is_validee=False, date_refus__isnull=False)
            return qs
        return qs.filter(is_validee=True)

    # Crée une catégorie : validée si admin, proposée sinon
    def perform_create(self, serializer):
        user = self.request.user
        est_admin = user.is_authenticated and user.role == 'admin'
        cat = serializer.save(
            is_validee=est_admin,
            proposee_par=user,
            date_validation=timezone.now() if est_admin else None,
            validee_par=user if est_admin else None,
        )
        journaliser('categorie', 'cree' if est_admin else 'propose', cat,
                    acteur=user, concerne=None if est_admin else user)
        if not est_admin:
            notifier_admins(
                f"Nouvelle catégorie proposée : « {cat.nom} » par {user.prenom} {user.nom}.",
                lien="/admin/categories",
                cible=('categorie', cat.pk),
            )

    # Modifie une catégorie et l'écrit dans le journal
    def perform_update(self, serializer):
        avant = {k: getattr(serializer.instance, k) for k in ('nom', 'icone', 'couleur')}
        cat = serializer.save()
        changes = {k: [v, getattr(cat, k)] for k, v in avant.items() if v != getattr(cat, k)}
        if changes:
            journaliser('categorie', 'modifie', cat, acteur=self.request.user,
                        details={'changements': changes})

    # Supprime une catégorie si aucun événement ne l'utilise
    def destroy(self, request, *args, **kwargs):
        categorie = self.get_object()
        nb_utilisations = categorie.evenements.count() + categorie.evenements_secondaires.count()
        if nb_utilisations:
            return Response(
                {'detail': f"Impossible de supprimer : {nb_utilisations} "
                           f"événement(s) utilisent cette catégorie."},
                status=status.HTTP_400_BAD_REQUEST,
            )
        journaliser('categorie', 'supprime', categorie, acteur=request.user,
                    concerne=categorie.proposee_par)
        notifications_traitees('categorie', categorie.pk)
        return super().destroy(request, *args, **kwargs)
        
        

    # Catégories proposées en attente de validation
    @action(detail=False, methods=['get'], url_path='en-attente')
    def en_attente(self, request):
        cats = Categorie.objects.filter(is_validee=False, date_refus__isnull=True).order_by('-created_at')
        serializer = self.get_serializer(cats, many=True)
        return Response(serializer.data)

    # L'administrateur valide une catégorie proposée
    @action(detail=True, methods=['post'], url_path='valider')
    def valider(self, request, pk=None):
        cat = self.get_object()
        notifications_traitees('categorie', cat.pk)
        cat.is_validee = True
        cat.date_validation = timezone.now()
        cat.validee_par = request.user
        cat.date_refus = None
        cat.save(update_fields=['is_validee', 'date_validation', 'validee_par', 'date_refus'])
        journaliser('categorie', 'valide', cat, acteur=request.user, concerne=cat.proposee_par)
        if cat.proposee_par and cat.proposee_par != request.user:
            notifier(cat.proposee_par,
                     f"Votre proposition de catégorie « {cat.nom} » a été acceptée.",
                     lien="/organizer/create")
        return Response(self.get_serializer(cat).data)

    # L'administrateur refuse une catégorie proposée
    @action(detail=True, methods=['post'], url_path='refuser')
    def refuser(self, request, pk=None):
        cat = self.get_object()
        notifications_traitees('categorie', cat.pk)
        motif = (request.data.get('motif') or '').strip()
        garde = cat.evenements.exists()
        journaliser('categorie', 'refuse', cat, acteur=request.user, concerne=cat.proposee_par,
                    motif=motif, details={'supprimee': not garde})
        if cat.proposee_par and cat.proposee_par != request.user:
            msg = f"Votre proposition de catégorie « {cat.nom} » a été refusée."
            if motif:
                msg += f" Motif : {motif}"
            notifier(cat.proposee_par, msg)
        if garde:
            cat.is_validee = False
            cat.date_refus = timezone.now()
            cat.save(update_fields=['is_validee', 'date_refus'])
            return Response({
                'detail': "Catégorie masquée (des événements l'utilisent).",
                'deleted': False,
            })
        cat.delete()
        return Response({'detail': 'Proposition supprimée.', 'deleted': True})


# Tags (lecture seule)
class TagViewSet(viewsets.ReadOnlyModelViewSet):
    queryset = Tag.objects.all()
    serializer_class = TagSerializer
    permission_classes = [permissions.AllowAny]


# Réservations de l'utilisateur connecté
class ReservationViewSet(viewsets.ModelViewSet):
    permission_classes = [permissions.IsAuthenticated]
    http_method_names = ['get', 'post', 'head', 'options']

    # Réservations de l'utilisateur (expire d'abord les paiements dépassés)
    def get_queryset(self):
        from paiements.services import expirer_paiements
        expirer_paiements()
        return Reservation.objects.filter(user=self.request.user) \
            .select_related('event', 'event__categorie', 'event__organisateur') \
            .prefetch_related('items', 'items__type_billet', 'billets', 'paiements')

    # Choisit le format des données (création ou lecture)
    def get_serializer_class(self):
        if self.action == 'create':
            return ReservationCreateSerializer
        return ReservationReadSerializer

    # Crée une réservation puis lance le paiement Stripe si elle est payante
    def create(self, request, *args, **kwargs):
        from paiements import stripe_service
        from paiements.services import demarrer_paiement_reservation
        from .reservations import annuler_reservation

        # Vérifie la demande (événement, billets, places)
        serializer = ReservationCreateSerializer(data=request.data, context={'request': request})
        serializer.is_valid(raise_exception=True)
        if serializer.validated_data['_total_prix'] > 0 and not stripe_service.est_configure():
            return Response(
                {'detail': "Le paiement en ligne n'est pas encore configuré (clé Stripe manquante)."},
                status=status.HTTP_503_SERVICE_UNAVAILABLE,
            )
        # Crée la réservation en attente de paiement
        reservation = serializer.save()
        data = ReservationReadSerializer(reservation, context={'request': request}).data
        # Réservation payante : crée la session Stripe et renvoie son lien
        if reservation.statut == 'en_attente_paiement':
            try:
                paiement = demarrer_paiement_reservation(reservation)
            except stripe_service.PaiementIndisponible as e:
                annuler_reservation(reservation, motif="Paiement indisponible.")
                return Response({'detail': str(e)}, status=status.HTTP_503_SERVICE_UNAVAILABLE)
            data = ReservationReadSerializer(reservation, context={'request': request}).data
            data['checkout_url'] = paiement.checkout_url
        return Response(data, status=status.HTTP_201_CREATED)

    # Liste « Mes réservations »
    @action(detail=False, methods=['get'], url_path='mes-reservations')
    def mes_reservations(self, request):
        qs = self.get_queryset()
        serializer = ReservationReadSerializer(qs, many=True, context={'request': request})
        return Response(serializer.data)

    # Annule une réservation (remboursement si elle est payée)
    @action(detail=True, methods=['post'])
    def cancel(self, request, pk=None):
        reservation = self.get_object()
        if reservation.statut == 'annulee':
            return Response(
                {'detail': 'Cette réservation est déjà annulée.'},
                status=status.HTTP_400_BAD_REQUEST,
            )
        from paiements.services import annuler_reservation_avec_paiement
        from paiements.stripe_service import PaiementIndisponible

        motif = (request.data.get('reason') or '').strip()
        try:
            issue = annuler_reservation_avec_paiement(reservation, motif=motif, acteur=request.user)
        except PaiementIndisponible as e:
            return Response({'detail': str(e)}, status=status.HTTP_409_CONFLICT)
        reservation.refresh_from_db()

        event = reservation.event
        user = reservation.user
        notifier(
            event.organisateur,
            f"Une réservation pour « {event.titre} » a été annulée "
            f"({user.prenom} {user.nom}, réf {reservation.code_reference}).",
            lien=f"/event/{event.id}",
        )
        message = f"Votre réservation pour « {event.titre} » (réf {reservation.code_reference}) a bien été annulée."
        if issue == 'rembourse':
            message += f" Le montant de {reservation.total_prix} DT vous a été remboursé."
        notifier(user, message, lien="/my-reservations")
        data = ReservationReadSerializer(reservation, context={'request': request}).data
        data['issue_annulation'] = issue
        return Response(data)

    # Télécharge les billets PDF d'une réservation confirmée
    @action(detail=True, methods=['get'], url_path='tickets-pdf')
    def tickets_pdf(self, request, pk=None):
        from django.http import HttpResponse
        from .billets_pdf import generer_pdf_billets

        reservation = self.get_object()
        if reservation.statut != 'confirmee' or not reservation.billets.exclude(statut='annule').exists():
            return Response(
                {'detail': "Les billets sont disponibles une fois la réservation confirmée."},
                status=status.HTTP_409_CONFLICT,
            )
        pdf = generer_pdf_billets(reservation)
        reponse = HttpResponse(pdf, content_type='application/pdf')
        reponse['Content-Disposition'] = f'attachment; filename="billets-{reservation.code_reference}.pdf"'
        return reponse


# Favoris de l'utilisateur
class FavoriViewSet(viewsets.ViewSet):
    permission_classes = [permissions.IsAuthenticated]

    # Liste des événements favoris
    def list(self, request):
        favoris = Favori.objects.filter(user=request.user) \
            .select_related('event', 'event__categorie', 'event__organisateur') \
            .prefetch_related('event__tags', 'event__types_billets')
        events = [f.event for f in favoris]

        request._favori_ids = {e.id for e in events}

        serializer = EventListSerializer(events, many=True, context={'request': request})
        return Response({'results': serializer.data, 'count': len(events)})

    # Ajoute un événement aux favoris
    def create(self, request):
        event_id = request.data.get('event_id')
        if not event_id:
            return Response({'detail': 'event_id requis.'},
                            status=status.HTTP_400_BAD_REQUEST)
        try:
            event = Event.objects.get(pk=event_id)
        except Event.DoesNotExist:
            return Response({'detail': 'Événement introuvable.'},
                            status=status.HTTP_404_NOT_FOUND)

        favori, created = Favori.objects.get_or_create(user=request.user, event=event)
        return Response(
            {'event_id': event.id, 'is_favori': True, 'created': created},
            status=status.HTTP_201_CREATED if created else status.HTTP_200_OK,
        )

    # Retire un événement des favoris
    def destroy(self, request, pk=None):
        deleted, _ = Favori.objects.filter(user=request.user, event_id=pk).delete()
        return Response(
            {'event_id': int(pk), 'is_favori': False, 'deleted': bool(deleted)},
            status=status.HTTP_200_OK,
        ) 
    
from .fidelite import get_palier_info

# Fidélité (palier et remise)
class FideliteView(APIView):
    permission_classes = [permissions.IsAuthenticated]

    # Renvoie le palier de fidélité de l'utilisateur
    def get(self, request):
        return Response(get_palier_info(request.user))      
from .models import Notification
from .serializers import NotificationSerializer

# Notifications de l'utilisateur
class NotificationViewSet(viewsets.ViewSet):
    permission_classes = [permissions.IsAuthenticated]
    TAILLE_PAGE = 20

    # Liste paginée des notifications (filtre « non lues »)
    def list(self, request):
        tout = Notification.objects.filter(user=request.user)
        qs = tout.filter(lue=False) if request.query_params.get('filtre') == 'non_lues' else tout

        try:
            page = max(int(request.query_params.get('page', 1)), 1)
        except ValueError:
            page = 1
        debut = (page - 1) * self.TAILLE_PAGE
        total = qs.count()
        serializer = NotificationSerializer(qs[debut:debut + self.TAILLE_PAGE], many=True)
        return Response({
            'results': serializer.data,
            'count': total,
            'page': page,
            'has_next': debut + self.TAILLE_PAGE < total,
            'non_lues': tout.filter(lue=False).count(),
            'non_vues': tout.filter(vue=False).count(),
        })

    # Marque toutes les notifications comme vues
    @action(detail=False, methods=['post'], url_path='vues')
    def marquer_vues(self, request):
        Notification.objects.filter(user=request.user, vue=False).update(vue=True)
        return Response({'non_vues': 0})

    # Marque une notification comme lue
    @action(detail=True, methods=['post'], url_path='lue')
    def marquer_lue(self, request, pk=None):
        n = Notification.objects.filter(user=request.user, pk=pk).first()
        if not n:
            return Response({'detail': 'Introuvable.'}, status=status.HTTP_404_NOT_FOUND)
        if not n.lue:
            n.lue = True
            n.vue = True
            n.lue_at = timezone.now()
            n.save(update_fields=['lue', 'vue', 'lue_at'])
        return Response(NotificationSerializer(n).data)

    # Marque toutes les notifications comme lues
    @action(detail=False, methods=['post'], url_path='tout-lu')
    def tout_lu(self, request):
        Notification.objects.filter(user=request.user, lue=False).update(
            lue=True, vue=True, lue_at=timezone.now())
        return Response({'detail': 'Toutes les notifications sont lues.'})
    
