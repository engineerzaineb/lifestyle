from decimal import Decimal
from rest_framework import serializers
from django.utils.text import slugify
from .models import Event, Categorie, Tag, TypeBillet, Reservation, ReservationItem, Billet
from .fidelite import remise_fidelite_pct
from .models import Notification, notifier, q_places_occupees
from .reservations import confirmer_reservation, delai_paiement
from .validators import verifier_taille_image
from django.utils import timezone


def _nom_complet(user):
    if not user:
        return None
    return f"{user.prenom} {user.nom}".strip() or user.email


# Dates et responsables du cycle de vie d'un événement (lecture seule)
CHAMPS_TRACABILITE_EVENT = [
    'date_soumission', 'date_validation', 'date_publication', 'date_refus',
    'date_annulation', 'motif_annulation', 'valide_par_nom', 'refuse_par_nom',
]


class TracabiliteEventMixin(serializers.Serializer):
    valide_par_nom = serializers.SerializerMethodField()
    refuse_par_nom = serializers.SerializerMethodField()

    def get_valide_par_nom(self, obj):
        return _nom_complet(obj.valide_par)

    def get_refuse_par_nom(self, obj):
        return _nom_complet(obj.refuse_par)


class CategorieSerializer(serializers.ModelSerializer):
    nb_events = serializers.SerializerMethodField()
    proposee_par_email = serializers.CharField(
        source='proposee_par.email', read_only=True, default=None
    )
    validee_par_nom = serializers.SerializerMethodField()

    class Meta:
        model = Categorie
        fields = [
            'id', 'nom', 'slug', 'icone', 'couleur',
            'is_validee', 'nb_events', 'proposee_par_email', 'created_at',
            'date_validation', 'validee_par_nom', 'date_refus',
        ]
        read_only_fields = ['slug', 'nb_events', 'proposee_par_email', 'created_at',
                            'date_validation', 'validee_par_nom', 'date_refus']

    def get_validee_par_nom(self, obj):
        return _nom_complet(obj.validee_par)

    def get_nb_events(self, obj):
        return obj.evenements.count()


class TagSerializer(serializers.ModelSerializer):
    class Meta:
        model = Tag
        fields = ['id', 'nom', 'slug']
        read_only_fields = ['slug']


class TypeBilletSerializer(serializers.ModelSerializer):
    class Meta:
        model = TypeBillet
        fields = [
            'id', 'nom', 'description', 'prix',
            'is_bon_plan', 'prix_original', 'pourcentage_reduction',
            'capacite', 'ordre', 'places_restantes'
        ]
        read_only_fields = ['pourcentage_reduction', 'places_restantes']

    def validate(self, data):
        if data.get('is_bon_plan'):
            prix_original = data.get('prix_original')
            prix = data.get('prix')
            if not prix_original:
                raise serializers.ValidationError({
                    'prix_original': "Requis si le billet est un bon plan."
                })
            if prix_original <= prix:
                raise serializers.ValidationError({
                    'prix_original': "Doit être supérieur au prix actuel."
                })
        return data


def url_couverture(obj, request):
    """Image de couverture : le fichier envoyé (adresse complète), sinon le lien externe collé."""
    if obj.image:
        return request.build_absolute_uri(obj.image.url) if request else obj.image.url
    return obj.image_url or None


class EventListSerializer(TracabiliteEventMixin, serializers.ModelSerializer):
    """Pour la liste des événements (vue allégée)."""
    categorie = CategorieSerializer(read_only=True)
    organisateur_nom = serializers.CharField(source='organisateur_nom_complet', read_only=True)
    capacite_totale = serializers.IntegerField(read_only=True)
    prix_min = serializers.DecimalField(max_digits=10, decimal_places=2, read_only=True)
    has_bon_plan = serializers.BooleanField(read_only=True)
    reduction_max = serializers.IntegerField(read_only=True)
    image_url = serializers.SerializerMethodField()
    cover = serializers.SerializerMethodField()
    is_favori = serializers.SerializerMethodField()

    # Stats organisateur
    vues = serializers.SerializerMethodField()
    inscriptions = serializers.SerializerMethodField()
    revenue = serializers.SerializerMethodField()

    class Meta:
        model = Event
        fields = [
            'id', 'titre', 'description', 'date_evenement',
            'lieu', 'ville', 'statut',
            'categorie', 'capacite_totale', 'prix_min',
            'has_bon_plan', 'reduction_max',
            'organisateur_nom', 'image_url', 'cover', 'created_at',
            'motif_refus',
            'vues', 'inscriptions', 'revenue','is_favori',
        ] + CHAMPS_TRACABILITE_EVENT

    def get_image_url(self, obj):
        # Priorité au fichier uploadé ; sinon on renvoie le lien externe collé.
        return url_couverture(obj, self.context.get('request'))

    def get_cover(self, obj):
        return url_couverture(obj, self.context.get('request'))

    def get_vues(self, obj):
        return obj.vues_count
    def get_is_favori(self, obj):
        """True si l'utilisateur connecté a mis cet événement en favori."""
        request = self.context.get('request')
        if not request or not request.user.is_authenticated:
            return False
        # favori_ids est injecté par la vue quand elle est dispo (évite N requêtes)
        favori_ids = getattr(request, '_favori_ids', None)
        if favori_ids is not None:
            return obj.id in favori_ids
        return obj.favoris.filter(user=request.user).exists()

    def get_inscriptions(self, obj):
        return obj.inscriptions_count

    def get_revenue(self, obj):
        """Revenue exposé uniquement à l'organisateur ou à l'admin."""
        request = self.context.get('request')
        if not request or not request.user.is_authenticated:
            return None
        if request.user.role == 'admin' or obj.organisateur_id == request.user.id:
            return float(obj.revenue_total)
        return None


class EventDetailSerializer(TracabiliteEventMixin, serializers.ModelSerializer):
    """Pour la création / détail / mise à jour."""
    categorie = CategorieSerializer(read_only=True)
    tags = TagSerializer(many=True, read_only=True)
    types_billets = TypeBilletSerializer(many=True, read_only=True)

    categorie_slug = serializers.CharField(write_only=True, required=False, allow_null=True, allow_blank=True)
    nouvelle_categorie = serializers.DictField(write_only=True, required=False, allow_null=True)
    tags_list = serializers.ListField(
        child=serializers.CharField(max_length=30),
        write_only=True, required=False
    )
    types_billets_data = serializers.ListField(
        child=serializers.DictField(),
        write_only=True, required=False
    )
    is_draft = serializers.BooleanField(write_only=True, required=False, default=False)

    completion_percentage = serializers.SerializerMethodField()
    missing_fields = serializers.SerializerMethodField()

    organisateur_nom = serializers.CharField(source='organisateur_nom_complet', read_only=True)
    capacite_totale = serializers.IntegerField(read_only=True)
    places_restantes = serializers.IntegerField(read_only=True)
    cover = serializers.SerializerMethodField()
    prix_min = serializers.DecimalField(max_digits=10, decimal_places=2, read_only=True)

    # Stats organisateur
    vues = serializers.SerializerMethodField()
    inscriptions = serializers.SerializerMethodField()
    revenue = serializers.SerializerMethodField()
    is_favori = serializers.SerializerMethodField()

    class Meta:
        model = Event
        fields = [
            'id', 'titre', 'description', 'date_evenement',
            'lieu', 'ville', 'statut', 'image', 'image_url', 'cover',
            'categorie', 'tags', 'types_billets',
            'capacite','places_restantes', 'prix', 'capacite_totale', 'prix_min',
            'organisateur', 'organisateur_nom', 'is_valide', 'motif_refus',
            'created_at', 'updated_at',
            'completion_percentage', 'missing_fields',
            'categorie_slug', 'nouvelle_categorie', 'tags_list',
            'types_billets_data', 'is_draft',
            'vues', 'inscriptions', 'revenue','is_favori',
            'public_enfants', 'public_jeunes', 'public_adultes',
        ] + CHAMPS_TRACABILITE_EVENT
        # statut en lecture seule : il ne change que par is_draft ou par les actions
        # dédiées (soumettre, valider, refuser, annuler), jamais directement par l'API.
        read_only_fields = CHAMPS_TRACABILITE_EVENT + [
            'statut', 'capacite', 'prix', 'is_valide', 'motif_refus',
            'created_at', 'updated_at', 'organisateur',
        ]

    def validate_image(self, value):
        return verifier_taille_image(value)

    def get_cover(self, obj):
        return url_couverture(obj, self.context.get('request'))

    def get_vues(self, obj):
        return obj.vues_count
    def get_is_favori(self, obj):
        """True si l'utilisateur connecté a mis cet événement en favori."""
        request = self.context.get('request')
        if not request or not request.user.is_authenticated:
            return False
        return obj.favoris.filter(user=request.user).exists()

    def get_inscriptions(self, obj):
        return obj.inscriptions_count

    def get_revenue(self, obj):
        """Revenue exposé uniquement à l'organisateur ou à l'admin."""
        request = self.context.get('request')
        if not request or not request.user.is_authenticated:
            return None
        if request.user.role == 'admin' or obj.organisateur_id == request.user.id:
            return float(obj.revenue_total)
        return None

    def get_completion_percentage(self, obj):
        if not obj.pk:
            return 0
        weights = {
            'titre': 15, 'description': 15, 'date_evenement': 15,
            'lieu': 10, 'ville': 10, 'categorie': 10,
            'types_billets': 20, 'image': 5,
        }
        checks = {
            'titre': bool(obj.titre),
            'description': bool(obj.description and len(obj.description) >= 20),
            'date_evenement': bool(obj.date_evenement),
            'lieu': bool(obj.lieu),
            'ville': bool(obj.ville),
            'categorie': bool(obj.categorie_id),
            'types_billets': obj.types_billets.exists(),
            'image': bool(obj.image),
        }
        score = sum(weights[k] for k, v in checks.items() if v)
        return min(score, 100)

    def get_missing_fields(self, obj):
        if not obj.pk:
            return []
        missing = []
        if not obj.titre:
            missing.append({'field': 'titre', 'label': 'Titre'})
        if not obj.description or len(obj.description) < 20:
            missing.append({'field': 'description', 'label': 'Description (min 20 caractères)'})
        if not obj.date_evenement:
            missing.append({'field': 'date_evenement', 'label': 'Date et heure'})
        if not obj.lieu:
            missing.append({'field': 'lieu', 'label': 'Lieu'})
        if not obj.ville:
            missing.append({'field': 'ville', 'label': 'Ville'})
        if not obj.categorie_id:
            missing.append({'field': 'categorie', 'label': 'Catégorie'})
        if not obj.types_billets.exists():
            missing.append({'field': 'types_billets', 'label': 'Au moins un type de billet'})
        if not obj.image:
            missing.append({'field': 'image', 'label': 'Image de couverture'})
        return missing

    def validate(self, attrs):
        is_draft = attrs.get('is_draft', False)

        if is_draft:
            if not attrs.get('titre') and not (self.instance and self.instance.titre):
                raise serializers.ValidationError({
                    'titre': "Le titre est obligatoire même pour un brouillon."
                })
        else:
            required = ['titre', 'description', 'date_evenement', 'lieu', 'ville']
            for field in required:
                value = attrs.get(field) or (self.instance and getattr(self.instance, field, None))
                if not value:
                    raise serializers.ValidationError({
                        field: f"Ce champ est obligatoire pour publier."
                    })
        return attrs

    def _resolve_categorie(self, validated_data, organisateur):
        slug = validated_data.pop('categorie_slug', None)
        nouvelle = validated_data.pop('nouvelle_categorie', None)

        if nouvelle:
            nom = nouvelle.get('nom', '').strip()
            couleur = nouvelle.get('couleur', '#4F46E5')
            if not nom:
                raise serializers.ValidationError({
                    'nouvelle_categorie': "Le nom est requis."
                })
            cat_slug = slugify(nom)
            cat, created = Categorie.objects.get_or_create(
                slug=cat_slug,
                defaults={
                    'nom': nom, 'couleur': couleur,
                    'icone': 'FolderPlus', 'is_validee': False,
                    'proposee_par': organisateur,
                }
            )
            if created:
                from users.models import journaliser
                journaliser('categorie', 'propose', cat, acteur=organisateur, concerne=organisateur,
                            details={'depuis': "formulaire d'événement"})
            return cat

        if slug:
            try:
                return Categorie.objects.get(slug=slug)
            except Categorie.DoesNotExist:
                return None
        return None

    def _resolve_tags(self, tags_list):
        tags = []
        for tag_name in tags_list or []:
            tag_name = tag_name.strip().lower()
            if tag_name:
                tag, _ = Tag.objects.get_or_create(
                    slug=slugify(tag_name),
                    defaults={'nom': tag_name}
                )
                tags.append(tag)
        return tags

    def _create_types_billets(self, event, types_billets_data):
        for index, billet_data in enumerate(types_billets_data or []):
            if not billet_data.get('nom'):
                continue
            TypeBillet.objects.create(
                event=event,
                nom=billet_data.get('nom', ''),
                description=billet_data.get('description', ''),
                prix=billet_data.get('prix') or 0,
                is_bon_plan=billet_data.get('is_bon_plan', False),
                prix_original=billet_data.get('prix_original') or None,
                capacite=billet_data.get('capacite') or 0,
                ordre=index,
            )

    def create(self, validated_data):
        organisateur = self.context['request'].user
        is_draft = validated_data.pop('is_draft', False)
        tags_list = validated_data.pop('tags_list', [])
        types_billets_data = validated_data.pop('types_billets_data', [])

        categorie = self._resolve_categorie(validated_data, organisateur)
        validated_data['categorie'] = categorie
        validated_data['organisateur'] = organisateur
        validated_data['statut'] = 'brouillon' if is_draft else 'en_attente'

        event = Event.objects.create(**validated_data)

        if tags_list:
            event.tags.set(self._resolve_tags(tags_list))

        if types_billets_data:
            self._create_types_billets(event, types_billets_data)
            event.update_capacite_et_prix()

        return event

    def update(self, instance, validated_data):
        organisateur = self.context['request'].user
        is_draft = validated_data.pop('is_draft', False)
        tags_list = validated_data.pop('tags_list', None)
        types_billets_data = validated_data.pop('types_billets_data', None)

        if 'categorie_slug' in validated_data or 'nouvelle_categorie' in validated_data:
            categorie = self._resolve_categorie(validated_data, organisateur)
            instance.categorie = categorie

        for attr, value in validated_data.items():
            setattr(instance, attr, value)

        if is_draft:
            instance.statut = 'brouillon'
        elif instance.statut == 'brouillon':
            instance.statut = 'en_attente'

        instance.save()

        if tags_list is not None:
            instance.tags.set(self._resolve_tags(tags_list))

        if types_billets_data is not None:
            instance.types_billets.all().delete()
            self._create_types_billets(instance, types_billets_data)
            instance.update_capacite_et_prix()

        return instance


# RÉSERVATIONS

class ReservationItemReadSerializer(serializers.ModelSerializer):
    type_billet_nom = serializers.CharField(source='type_billet.nom', read_only=True)
    sous_total = serializers.DecimalField(max_digits=10, decimal_places=2, read_only=True)

    class Meta:
        model = ReservationItem
        fields = ['id', 'type_billet', 'type_billet_nom', 'quantite', 'prix_unitaire', 'sous_total']


class ReservationItemCreateSerializer(serializers.Serializer):
    type_billet = serializers.IntegerField()
    quantite = serializers.IntegerField(min_value=1, max_value=20)


class BilletSerializer(serializers.ModelSerializer):
    type_billet = serializers.CharField(source='type_billet.nom', read_only=True)
    statut_label = serializers.CharField(source='get_statut_display', read_only=True)

    class Meta:
        model = Billet
        fields = ['code', 'type_billet', 'statut', 'statut_label', 'utilise_le']


class ReservationReadSerializer(serializers.ModelSerializer):
    event = EventListSerializer(read_only=True)
    items = ReservationItemReadSerializer(many=True, read_only=True)
    total_places = serializers.IntegerField(read_only=True)
    statut_label = serializers.CharField(source='get_statut_display', read_only=True)
    billets = BilletSerializer(many=True, read_only=True)
    paiement = serializers.SerializerMethodField()

    class Meta:
        model = Reservation
        fields = [
            'id', 'code_reference', 'statut', 'statut_label', 'total_prix',
            'remise_fidelite_pct', 'montant_remise_fidelite', 'total_places',
            'date_reservation', 'date_confirmation', 'expire_le',
            'date_annulation', 'motif_annulation',
            'event', 'items', 'billets', 'paiement',
        ]

    def get_paiement(self, obj):
        """Dernier paiement en ligne de la réservation (aucun si l'événement est gratuit).
        `url` permet de reprendre le paiement tant que le délai n'est pas dépassé."""
        paiements = sorted(obj.paiements.all(), key=lambda p: p.created_at, reverse=True)
        if not paiements:
            return None
        p = paiements[0]
        ouvert = (p.statut == 'en_attente' and obj.statut == 'en_attente_paiement'
                  and obj.expire_le and obj.expire_le > timezone.now())
        return {
            'statut': p.statut,
            'statut_label': p.get_statut_display(),
            'montant': str(p.montant),
            'paye_le': p.paye_le,
            'rembourse_le': p.rembourse_le,
            'url': p.checkout_url if ouvert else None,
        }


class ReservationCreateSerializer(serializers.Serializer):
    event_id = serializers.IntegerField()
    items = ReservationItemCreateSerializer(many=True)

    def validate(self, attrs):
        try:
            event = Event.objects.get(pk=attrs['event_id'])
        except Event.DoesNotExist:
            raise serializers.ValidationError({'event_id': 'Événement introuvable.'})

        # Seul un événement publié ET validé par l'administrateur, et pas encore passé, se réserve
        if event.statut != 'publie' or not event.is_valide:
            raise serializers.ValidationError({'event_id': "Cet événement n'est pas ouvert à la réservation."})
        if event.date_evenement and event.date_evenement < timezone.now():
            raise serializers.ValidationError({'event_id': "Cet événement est déjà passé."})

        items = attrs.get('items', [])
        if not items:
            raise serializers.ValidationError({'items': 'Au moins un billet est requis.'})

        total_prix = Decimal('0')
        errors = []
        for item in items:
            try:
                tb = TypeBillet.objects.get(pk=item['type_billet'])
            except TypeBillet.DoesNotExist:
                errors.append(f"Type de billet {item['type_billet']} introuvable.")
                continue
            if tb.event_id != event.id:
                errors.append(f"Le billet {tb.nom} n'appartient pas à cet événement.")
                continue
            if item['quantite'] > tb.places_restantes:
                errors.append(f"Il ne reste que {tb.places_restantes} place(s) pour {tb.nom}.")
                continue
            total_prix += tb.prix * item['quantite']

        if errors:
            raise serializers.ValidationError({'items': errors})

        attrs['_event'] = event
        attrs['_total_prix'] = total_prix
        return attrs

    def create(self, validated_data):
        from django.db import transaction
        from django.db.models import Sum

        user = self.context['request'].user
        event = validated_data['_event']
        items_data = validated_data['items']

        with transaction.atomic():
            total_prix = Decimal('0')

            # Verrouille les lignes TypeBillet AVANT toute lecture de stock.
            # Toute autre réservation sur les mêmes billets devra attendre
            # la fin de cette transaction (commit inclus) avant de continuer.
            billet_ids = [item['type_billet'] for item in items_data]
            billets = {
                tb.id: tb
                for tb in TypeBillet.objects
                    .select_for_update()
                    .filter(pk__in=billet_ids)
            }

            # Re-vérifie le stock sous verrou, en recalculant les places réservées directement
            for item in items_data:
                tb = billets.get(item['type_billet'])
                if tb is None:
                    raise serializers.ValidationError(
                        {'items': [f"Type de billet {item['type_billet']} introuvable."]}
                    )
                # Places occupées : confirmées + en attente de paiement non expirées
                reserved = tb.reservation_items.filter(
                    q_places_occupees()
                ).aggregate(total=Sum('quantite'))['total'] or 0
                restantes = max(0, tb.capacite - reserved)
                if item['quantite'] > restantes:
                    raise serializers.ValidationError(
                        {'items': [f"Il ne reste que {restantes} place(s) pour {tb.nom}."]}
                    )
                total_prix += tb.prix * item['quantite']

            #REMISE FIDELITE 
            # Le palier est calculé sur les réservations confirmées avant celle-ci
            pct = remise_fidelite_pct(user)
            montant_remise = (total_prix * Decimal(pct) / Decimal(100)).quantize(Decimal('0.01'))
            total_paye = total_prix - montant_remise

            # Gratuit : confirmée tout de suite. Payant : places bloquées le temps du paiement.
            payant = total_paye > 0
            reservation = Reservation.objects.create(
                user=user,
                event=event,
                total_prix=total_paye,
                remise_fidelite_pct=pct,
                montant_remise_fidelite=montant_remise,
                statut='en_attente_paiement',
                expire_le=timezone.now() + delai_paiement() if payant else None,
            )
            for item in items_data:
                tb = billets[item['type_billet']]
                ReservationItem.objects.create(
                    reservation=reservation,
                    type_billet=tb,
                    quantite=item['quantite'],
                    prix_unitaire=tb.prix,
                )

        # Événement gratuit : confirmation immédiate (billets émis, organisateur prévenu).
        # Événement payant : la confirmation viendra du paiement (webhook Stripe).
        if not payant:
            reservation, _ = confirmer_reservation(reservation)

        return reservation
    
    def to_representation(self, instance):
        return ReservationReadSerializer(instance, context=self.context).data


class NotificationSerializer(serializers.ModelSerializer):
    class Meta:
        model = Notification
        fields = ['id', 'titre', 'lien', 'vue', 'lue', 'lue_at', 'created_at']