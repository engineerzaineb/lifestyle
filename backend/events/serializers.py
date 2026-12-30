from decimal import Decimal
from rest_framework import serializers
from django.utils.text import slugify
from .models import Event, Categorie, Tag, TypeBillet, Reservation, ReservationItem, Billet
from .fidelite import remise_fidelite_pct
from .models import Notification, notifier, q_places_occupees
from .reservations import confirmer_reservation, delai_paiement
from .validators import verifier_taille_image
from django.utils import timezone
from django.db import transaction
from django.db.models import Sum


# Nom complet d'un utilisateur (ou son e-mail)
def _nom_complet(user):
    if not user:
        return None
    return f"{user.prenom} {user.nom}".strip() or user.email


CHAMPS_TRACABILITE_EVENT = [
    'date_soumission', 'date_validation', 'date_publication', 'date_refus',
    'date_annulation', 'motif_annulation', 'valide_par_nom', 'refuse_par_nom',
]


# Ajoute les noms de qui a validé ou refusé l'événement
class TracabiliteEventMixin(serializers.Serializer):
    valide_par_nom = serializers.SerializerMethodField()
    refuse_par_nom = serializers.SerializerMethodField()

    # Nom de l'administrateur qui a validé l'événement
    def get_valide_par_nom(self, obj):
        return _nom_complet(obj.valide_par)

    # Nom de l'administrateur qui a refusé l'événement
    def get_refuse_par_nom(self, obj):
        return _nom_complet(obj.refuse_par)


# Données d'une catégorie envoyées au frontend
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

    # Nom de l'administrateur qui a validé la catégorie
    def get_validee_par_nom(self, obj):
        return _nom_complet(obj.validee_par)

    # Nombre d'événements de la catégorie
    def get_nb_events(self, obj):
        return obj.evenements.count() + obj.evenements_secondaires.count()


# Catégorie en bref (nom, icône, couleur) pour les autres catégories d'un événement
class CategorieCourteSerializer(serializers.ModelSerializer):
    class Meta:
        model = Categorie
        fields = ['id', 'nom', 'slug', 'icone', 'couleur']


# Données d'un tag
class TagSerializer(serializers.ModelSerializer):
    class Meta:
        model = Tag
        fields = ['id', 'nom', 'slug']
        read_only_fields = ['slug']


# Données d'un type de billet
class TypeBilletSerializer(serializers.ModelSerializer):
    class Meta:
        model = TypeBillet
        fields = [
            'id', 'nom', 'description', 'prix',
            'is_bon_plan', 'prix_original', 'pourcentage_reduction',
            'capacite', 'ordre', 'places_restantes'
        ]
        read_only_fields = ['pourcentage_reduction', 'places_restantes']

    # Vérifie le prix d'origine d'un billet en bon plan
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


# Adresse de l'image de couverture de l'événement
def url_couverture(obj, request):
    if obj.image:
        return request.build_absolute_uri(obj.image.url) if request else obj.image.url
    return obj.image_url or None


# Données courtes d'un événement pour les listes
class EventListSerializer(TracabiliteEventMixin, serializers.ModelSerializer):
    categorie = CategorieSerializer(read_only=True)
    autres_categories = CategorieCourteSerializer(many=True, read_only=True)
    organisateur_nom = serializers.CharField(source='organisateur_nom_complet', read_only=True)
    capacite_totale = serializers.IntegerField(read_only=True)
    prix_min = serializers.DecimalField(max_digits=10, decimal_places=2, read_only=True)
    has_bon_plan = serializers.BooleanField(read_only=True)
    reduction_max = serializers.IntegerField(read_only=True)
    image_url = serializers.SerializerMethodField()
    cover = serializers.SerializerMethodField()
    is_favori = serializers.SerializerMethodField()

    vues = serializers.SerializerMethodField()
    inscriptions = serializers.SerializerMethodField()
    revenue = serializers.SerializerMethodField()

    class Meta:
        model = Event
        fields = [
            'id', 'titre', 'description', 'date_evenement',
            'lieu', 'ville', 'statut',
            'categorie', 'autres_categories', 'capacite_totale', 'prix_min',
            'has_bon_plan', 'reduction_max',
            'organisateur_nom', 'image_url', 'cover', 'created_at',
            'motif_refus',
            'vues', 'inscriptions', 'revenue','is_favori',
        ] + CHAMPS_TRACABILITE_EVENT

    # Adresse de l'image de l'événement
    def get_image_url(self, obj):
        return url_couverture(obj, self.context.get('request'))

    # Image de couverture de l'événement
    def get_cover(self, obj):
        return url_couverture(obj, self.context.get('request'))

    # Nombre de vues de l'événement
    def get_vues(self, obj):
        return obj.vues_count
    # Indique si l'événement est dans les favoris de l'utilisateur
    def get_is_favori(self, obj):
        request = self.context.get('request')
        if not request or not request.user.is_authenticated:
            return False
        favori_ids = getattr(request, '_favori_ids', None)
        if favori_ids is not None:
            return obj.id in favori_ids
        return obj.favoris.filter(user=request.user).exists()

    # Nombre de billets réservés
    def get_inscriptions(self, obj):
        return obj.inscriptions_count

    # Revenu, visible seulement par l'organisateur ou l'administrateur
    def get_revenue(self, obj):
        request = self.context.get('request')
        if not request or not request.user.is_authenticated:
            return None
        if request.user.role == 'admin' or obj.organisateur_id == request.user.id:
            return float(obj.revenue_total)
        return None


# Données complètes d'un événement (détail, création, modification)
class EventDetailSerializer(TracabiliteEventMixin, serializers.ModelSerializer):
    categorie = CategorieSerializer(read_only=True)
    autres_categories = CategorieCourteSerializer(many=True, read_only=True)
    # Autres catégories choisies (2 au plus, en plus de la principale)
    autres_categories_slugs = serializers.ListField(
        child=serializers.CharField(max_length=60), write_only=True, required=False,
    )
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
    organisateur_info = serializers.SerializerMethodField()
    capacite_totale = serializers.IntegerField(read_only=True)
    places_restantes = serializers.IntegerField(read_only=True)
    cover = serializers.SerializerMethodField()
    prix_min = serializers.DecimalField(max_digits=10, decimal_places=2, read_only=True)

    vues = serializers.SerializerMethodField()
    inscriptions = serializers.SerializerMethodField()
    revenue = serializers.SerializerMethodField()
    is_favori = serializers.SerializerMethodField()

    class Meta:
        model = Event
        fields = [
            'id', 'titre', 'description', 'date_evenement',
            'lieu', 'ville', 'statut', 'image', 'image_url', 'cover',
            'categorie', 'autres_categories', 'tags', 'types_billets',
            'capacite','places_restantes', 'prix', 'capacite_totale', 'prix_min',
            'organisateur', 'organisateur_nom', 'organisateur_info', 'is_valide', 'motif_refus',
            'created_at', 'updated_at',
            'completion_percentage', 'missing_fields',
            'categorie_slug', 'nouvelle_categorie', 'autres_categories_slugs', 'tags_list',
            'types_billets_data', 'is_draft',
            'vues', 'inscriptions', 'revenue','is_favori',
            'public_enfants', 'public_jeunes', 'public_adultes',
        ] + CHAMPS_TRACABILITE_EVENT
        read_only_fields = CHAMPS_TRACABILITE_EVENT + [
            'statut', 'capacite', 'prix', 'is_valide', 'motif_refus',
            'created_at', 'updated_at', 'organisateur',
        ]

    # Vérifie la taille de l'image envoyée
    def validate_image(self, value):
        return verifier_taille_image(value)

    # Image de couverture de l'événement
    def get_cover(self, obj):
        return url_couverture(obj, self.context.get('request'))

    # Nombre de vues de l'événement
    def get_vues(self, obj):
        return obj.vues_count
    # Indique si l'événement est dans les favoris de l'utilisateur
    def get_is_favori(self, obj):
        request = self.context.get('request')
        if not request or not request.user.is_authenticated:
            return False
        return obj.favoris.filter(user=request.user).exists()

    # Nombre de billets réservés
    def get_inscriptions(self, obj):
        return obj.inscriptions_count

    # Revenu, visible seulement par l'organisateur ou l'administrateur
    def get_revenue(self, obj):
        request = self.context.get('request')
        if not request or not request.user.is_authenticated:
            return None
        if request.user.role == 'admin' or obj.organisateur_id == request.user.id:
            return float(obj.revenue_total)
        return None

    # Pourcentage de remplissage du formulaire (pour les brouillons)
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

    # Liste des champs qui manquent avant la soumission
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

    # Vérifie les champs : titre seul pour un brouillon, tous les champs sinon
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

    # Carte de l'organisateur : nom de l'organisation validée, logo et nombre d'événements publiés
    def get_organisateur_info(self, obj):
        orga = obj.organisateur
        if not orga:
            return None
        demande = getattr(orga, 'demande_organisateur', None)
        validee = demande is not None and demande.statut == 'valide'
        request = self.context.get('request')
        logo = None
        if validee and demande.logo:
            logo = request.build_absolute_uri(demande.logo.url) if request else demande.logo.url
        return {
            'id': orga.id,
            'nom': demande.nom_organisation if validee else f"{orga.prenom} {orga.nom}".strip(),
            'prenom': orga.prenom,
            'verifie': validee,
            'logo': logo,
            'events_count': Event.objects.filter(organisateur=orga, statut='publie', is_valide=True).count(),
        }

    # Autres catégories à partir de leurs slugs : 2 au plus, sans répéter la principale
    def _autres_categories(self, slugs, principale):
        choisies = []
        for slug in slugs or []:
            cat = Categorie.objects.filter(slug=slug).first()
            if cat and cat != principale and cat not in choisies:
                choisies.append(cat)
        return choisies[:2]

    # Choisit la catégorie ou crée une nouvelle catégorie proposée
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

    # Crée ou récupère les tags de l'événement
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

    # Crée les types de billets de l'événement
    def _create_types_billets(self, event, types_billets_data):
        for index, billet_data in enumerate(types_billets_data or []):
            if not billet_data.get('nom'):
                continue
            TypeBillet.objects.create(event=event, **self._valeurs_billet(billet_data, index))

    # Valeurs d'un type de billet envoyées par le formulaire
    def _valeurs_billet(self, billet_data, index):
        return {
            'nom': billet_data.get('nom', ''),
            'description': billet_data.get('description', ''),
            'prix': billet_data.get('prix') or 0,
            'is_bon_plan': billet_data.get('is_bon_plan', False),
            'prix_original': billet_data.get('prix_original') or None,
            'capacite': billet_data.get('capacite') or 0,
            'ordre': index,
        }

    # Met à jour les billets un par un : les billets déjà réservés sont gardés
    def _mettre_a_jour_billets(self, event, types_billets_data):
        # Billets relus dans la base (pas la copie gardée en mémoire)
        getattr(event, '_prefetched_objects_cache', {}).pop('types_billets', None)
        existants = {tb.id: tb for tb in TypeBillet.objects.filter(event=event)}
        gardes = set()
        for index, billet_data in enumerate(types_billets_data or []):
            if not billet_data.get('nom'):
                continue
            valeurs = self._valeurs_billet(billet_data, index)
            billet = existants.get(billet_data.get('id'))
            if billet is None:
                TypeBillet.objects.create(event=event, **valeurs)
                continue
            reservees = billet.reservation_items.filter(
                q_places_occupees()).aggregate(total=Sum('quantite'))['total'] or 0
            if int(valeurs['capacite']) < reservees:
                raise serializers.ValidationError({'detail': (
                    f"Le billet « {billet.nom} » a déjà {reservees} place(s) réservée(s) : "
                    f"sa capacité ne peut pas être plus petite.")})
            for champ, valeur in valeurs.items():
                setattr(billet, champ, valeur)
            billet.save()
            gardes.add(billet.id)
        # Billets retirés du formulaire : supprimés seulement s'ils n'ont aucune réservation
        for billet in existants.values():
            if billet.id in gardes:
                continue
            if billet.reservation_items.exists() or billet.billets.exists():
                raise serializers.ValidationError({'detail': (
                    f"Le billet « {billet.nom} » a déjà des réservations : il ne peut pas être supprimé.")})
            billet.delete()

    # Crée un événement (brouillon ou soumis) avec ses billets et ses tags
    def create(self, validated_data):
        organisateur = self.context['request'].user
        is_draft = validated_data.pop('is_draft', False)
        tags_list = validated_data.pop('tags_list', [])
        types_billets_data = validated_data.pop('types_billets_data', [])

        autres_slugs = validated_data.pop('autres_categories_slugs', [])
        categorie = self._resolve_categorie(validated_data, organisateur)
        validated_data['categorie'] = categorie
        validated_data['organisateur'] = organisateur
        validated_data['statut'] = 'brouillon' if is_draft else 'en_attente'

        event = Event.objects.create(**validated_data)
        event.autres_categories.set(self._autres_categories(autres_slugs, categorie))

        if tags_list:
            event.tags.set(self._resolve_tags(tags_list))

        if types_billets_data:
            self._create_types_billets(event, types_billets_data)
            event.update_capacite_et_prix()

        return event

    # Modifie un événement, ses billets et ses tags (tout ou rien)
    @transaction.atomic
    def update(self, instance, validated_data):
        organisateur = self.context['request'].user
        is_draft = validated_data.pop('is_draft', False)
        tags_list = validated_data.pop('tags_list', None)
        types_billets_data = validated_data.pop('types_billets_data', None)

        autres_slugs = validated_data.pop('autres_categories_slugs', None)
        if 'categorie_slug' in validated_data or 'nouvelle_categorie' in validated_data:
            categorie = self._resolve_categorie(validated_data, organisateur)
            instance.categorie = categorie
        if autres_slugs is not None:
            instance.autres_categories.set(self._autres_categories(autres_slugs, instance.categorie))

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
            self._mettre_a_jour_billets(instance, types_billets_data)
            instance.update_capacite_et_prix()

        return instance


# Ligne de réservation affichée au frontend
class ReservationItemReadSerializer(serializers.ModelSerializer):
    type_billet_nom = serializers.CharField(source='type_billet.nom', read_only=True)
    sous_total = serializers.DecimalField(max_digits=10, decimal_places=2, read_only=True)

    class Meta:
        model = ReservationItem
        fields = ['id', 'type_billet', 'type_billet_nom', 'quantite', 'prix_unitaire', 'sous_total']


# Ligne demandée lors d'une réservation (type de billet et quantité)
class ReservationItemCreateSerializer(serializers.Serializer):
    type_billet = serializers.IntegerField()
    quantite = serializers.IntegerField(min_value=1, max_value=20)


# Données d'un billet (code, type, statut)
class BilletSerializer(serializers.ModelSerializer):
    type_billet = serializers.CharField(source='type_billet.nom', read_only=True)
    statut_label = serializers.CharField(source='get_statut_display', read_only=True)

    class Meta:
        model = Billet
        fields = ['code', 'type_billet', 'statut', 'statut_label', 'utilise_le']


# Données d'une réservation avec ses billets et son paiement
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

    # Dernier paiement de la réservation
    def get_paiement(self, obj):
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


# Données reçues pour créer une réservation
class ReservationCreateSerializer(serializers.Serializer):
    event_id = serializers.IntegerField()
    items = ReservationItemCreateSerializer(many=True)

    # Vérifie l'événement, les billets demandés et les places disponibles
    def validate(self, attrs):
        try:
            event = Event.objects.get(pk=attrs['event_id'])
        except Event.DoesNotExist:
            raise serializers.ValidationError({'event_id': 'Événement introuvable.'})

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

    # Crée la réservation en bloquant les places (verrou contre la survente)
    def create(self, validated_data):
        from django.db import transaction
        from django.db.models import Sum

        user = self.context['request'].user
        event = validated_data['_event']
        items_data = validated_data['items']

        # Transaction : tout est enregistré, ou rien
        with transaction.atomic():
            total_prix = Decimal('0')

            # Verrouille les types de billets pour éviter la survente
            billet_ids = [item['type_billet'] for item in items_data]
            billets = {
                tb.id: tb
                for tb in TypeBillet.objects
                    .select_for_update()
                    .filter(pk__in=billet_ids)
            }

            # Vérifie les places restantes et calcule le total
            for item in items_data:
                tb = billets.get(item['type_billet'])
                if tb is None:
                    raise serializers.ValidationError(
                        {'items': [f"Type de billet {item['type_billet']} introuvable."]}
                    )
                reserved = tb.reservation_items.filter(
                    q_places_occupees()
                ).aggregate(total=Sum('quantite'))['total'] or 0
                restantes = max(0, tb.capacite - reserved)
                if item['quantite'] > restantes:
                    raise serializers.ValidationError(
                        {'items': [f"Il ne reste que {restantes} place(s) pour {tb.nom}."]}
                    )
                total_prix += tb.prix * item['quantite']

            # Applique la remise de fidélité
            pct = remise_fidelite_pct(user)
            montant_remise = (total_prix * Decimal(pct) / Decimal(100)).quantize(Decimal('0.01'))
            total_paye = total_prix - montant_remise

            # Crée la réservation et ses lignes (places bloquées pendant le délai de paiement)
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

        # Réservation gratuite : confirmée tout de suite
        if not payant:
            reservation, _ = confirmer_reservation(reservation)

        return reservation
    
    # Renvoie la réservation créée au format de lecture
    def to_representation(self, instance):
        return ReservationReadSerializer(instance, context=self.context).data


# Données d'une notification
class NotificationSerializer(serializers.ModelSerializer):
    class Meta:
        model = Notification
        fields = ['id', 'titre', 'lien', 'vue', 'lue', 'lue_at', 'created_at']
