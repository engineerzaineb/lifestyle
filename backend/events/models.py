from datetime import timedelta

from django.db import models
from django.utils import timezone
from django.utils.text import slugify
from users.models import User


# Catégorie d'événements (Musique, Sport...), proposée puis validée
class Categorie(models.Model):
    nom = models.CharField(max_length=50, unique=True)
    slug = models.SlugField(max_length=50, unique=True, blank=True)
    icone = models.CharField(
        max_length=50, 
        blank=True, 
        help_text="Nom de l'icône Lucide (ex: Music, Utensils)"
    )
    couleur = models.CharField(
        max_length=7, 
        default="#4F46E5", 
        help_text="Code hexadécimal (ex: #4F46E5)"
    )
    proposee_par = models.ForeignKey(
        User,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='categories_proposees',
        help_text="Organisateur qui a proposé cette catégorie"
    )
    is_validee = models.BooleanField(
        default=True,
        help_text="False si proposée par un organisateur en attente de validation admin"
    )
    date_validation = models.DateTimeField(null=True, blank=True)
    validee_par = models.ForeignKey(
        User, on_delete=models.SET_NULL, null=True, blank=True,
        related_name='categories_validees',
    )
    date_refus = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name = "Catégorie"
        verbose_name_plural = "Catégories"
        ordering = ['nom']

    # Crée le slug à partir du nom avant d'enregistrer
    def save(self, *args, **kwargs):
        if not self.slug:
            self.slug = slugify(self.nom)
        super().save(*args, **kwargs)

    def __str__(self):
        suffix = " (en attente)" if not self.is_validee else ""
        return f"{self.nom}{suffix}"


# Mot-clé (tag) attaché aux événements
class Tag(models.Model):
    nom = models.CharField(max_length=30, unique=True)
    slug = models.SlugField(max_length=30, unique=True, blank=True)

    class Meta:
        ordering = ['nom']

    # Crée le slug à partir du nom avant d'enregistrer
    def save(self, *args, **kwargs):
        if not self.slug:
            self.slug = slugify(self.nom)
        super().save(*args, **kwargs)

    def __str__(self):
        return self.nom


# Filtre des places occupées : réservations confirmées ou en attente de paiement non expirées
def q_places_occupees(prefixe='reservation__'):
    from django.db.models import Q
    from django.utils import timezone
    return Q(**{f'{prefixe}statut': 'confirmee'}) | Q(**{
        f'{prefixe}statut': 'en_attente_paiement',
        f'{prefixe}expire_le__gt': timezone.now(),
    })


# Événement : informations, statut, validation et traçabilité
class Event(models.Model):
    STATUT_CHOICES = (
    ('brouillon', 'Brouillon'),
    ('en_attente', 'En attente'),
    ('publie', 'Publié'),
    ('refuse', 'Refusé'),
    ('annule', 'Annulé'),
)

    titre = models.CharField(max_length=200)
    description = models.TextField(blank=True)
    date_evenement = models.DateTimeField(null=True, blank=True)
    lieu = models.CharField(max_length=200, blank=True)
    ville = models.CharField(max_length=100, blank=True)
    
    # Nombre de vues de l'événement
    @property
    def vues_count(self):
        return self.views.count()

    # Nombre de billets réservés (réservations confirmées)
    @property
    def inscriptions_count(self):
        from django.db.models import Sum
        return self.reservations.filter(statut='confirmee').aggregate(
            total=Sum('items__quantite')
        )['total'] or 0

    # Revenu total des réservations confirmées
    @property
    def revenue_total(self):
        from django.db.models import Sum
        return self.reservations.filter(statut='confirmee').aggregate(
            total=Sum('total_prix')
        )['total'] or 0

    latitude = models.DecimalField(max_digits=9, decimal_places=6, null=True, blank=True)
    longitude = models.DecimalField(max_digits=9, decimal_places=6, null=True, blank=True)
    
    capacite = models.PositiveIntegerField(
        null=True, 
        blank=True, 
        help_text="Calculé automatiquement depuis les types de billets"
    )
    prix = models.DecimalField(
        max_digits=10, 
        decimal_places=2, 
        null=True, 
        blank=True,
        help_text="Prix minimum (calculé depuis les types de billets)"
    )

    statut = models.CharField(
        max_length=20, 
        choices=STATUT_CHOICES, 
        default='brouillon'
    )

    categorie = models.ForeignKey(
        Categorie,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='evenements'
    )
    # Autres catégories de l'événement, en plus de la principale (2 au plus)
    autres_categories = models.ManyToManyField(
        Categorie, blank=True, related_name='evenements_secondaires',
    )
    tags = models.ManyToManyField(
        Tag,
        blank=True,
        related_name='evenements'
    )

    organisateur = models.ForeignKey(
        User,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='evenements_organises',
        limit_choices_to={'role': 'client'}
    )
    valide_par = models.ForeignKey(
        User,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='evenements_valides',
        limit_choices_to={'role': 'admin'}
    )
    is_valide = models.BooleanField(default=False)
    motif_refus = models.TextField(
        blank=True, 
        help_text="Motif de refus (si applicable)"
    )

    date_soumission = models.DateTimeField(null=True, blank=True, help_text="Envoi à la validation")
    date_validation = models.DateTimeField(null=True, blank=True, help_text="Acceptation par un admin")
    date_publication = models.DateTimeField(null=True, blank=True, help_text="Première mise en ligne")
    date_refus = models.DateTimeField(null=True, blank=True)
    refuse_par = models.ForeignKey(
        User, on_delete=models.SET_NULL, null=True, blank=True,
        related_name='evenements_refuses',
    )
    date_annulation = models.DateTimeField(null=True, blank=True)
    motif_annulation = models.TextField(blank=True)

    image = models.ImageField(upload_to='events/', blank=True)
    image_url = models.URLField(blank=True, help_text="Lien externe vers l'image de couverture")

    public_enfants = models.BooleanField(default=False, help_text="Adapté aux enfants")
    public_jeunes = models.BooleanField(default=False, help_text="Adapté aux jeunes")
    public_adultes = models.BooleanField(default=True, help_text="Adapté aux adultes")

    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['-date_evenement']

    def __str__(self):
        if self.organisateur:
            return f"{self.titre} par {self.organisateur.nom} {self.organisateur.prenom} - {self.date_evenement.strftime('%d/%m/%Y %H:%M')}"
        return f"{self.titre} par Admin - {self.date_evenement.strftime('%d/%m/%Y %H:%M')}"

    # Nom complet de l'organisateur
    @property
    def organisateur_nom_complet(self):
        if self.organisateur:
            return f"{self.organisateur.nom} {self.organisateur.prenom}"
        return "Admin"

    # Capacité totale : somme des capacités des types de billets
    @property
    def capacite_totale(self):
        return sum(tb.capacite for tb in self.types_billets.all())
    
    # Places restantes : somme des places restantes de chaque type de billet
    @property
    def places_restantes(self):
        return sum(tb.places_restantes for tb in self.types_billets.all())

    # Prix le plus bas parmi les types de billets
    @property
    def prix_min(self):
        types = self.types_billets.all()
        if not types.exists():
            return None
        return min(tb.prix for tb in types)

    # Indique si l'événement a un billet en bon plan
    @property
    def has_bon_plan(self):
        return self.types_billets.filter(is_bon_plan=True).exists()

    # Plus grande réduction parmi les bons plans
    @property
    def reduction_max(self):
        billets = self.types_billets.filter(is_bon_plan=True)
        reductions = [tb.pourcentage_reduction for tb in billets if tb.pourcentage_reduction]
        return max(reductions) if reductions else None

    # Met à jour la capacité et le prix de l'événement à partir des billets
    def update_capacite_et_prix(self):
        # Relu dans la base : la liste des billets gardée en mémoire peut être ancienne
        totaux = TypeBillet.objects.filter(event_id=self.pk).aggregate(
            capacite=models.Sum('capacite'), prix=models.Min('prix'), nombre=models.Count('id'))
        if totaux['nombre']:
            self.capacite = totaux['capacite']
            self.prix = totaux['prix']
            Event.objects.filter(pk=self.pk).update(
                capacite=self.capacite,
                prix=self.prix
            )


# Type de billet d'un événement (nom, prix, capacité, bon plan)
class TypeBillet(models.Model):
    event = models.ForeignKey(
        Event,
        on_delete=models.CASCADE,
        related_name='types_billets'
    )
    nom = models.CharField(
        max_length=100, 
        help_text="Ex: Standard, VIP, Early Bird"
    )
    description = models.CharField(
        max_length=255,
        blank=True,
        help_text="Ce qui est inclus dans ce billet"
    )
    prix = models.DecimalField(max_digits=10, decimal_places=2)
    
    is_bon_plan = models.BooleanField(default=False)
    prix_original = models.DecimalField(
        max_digits=10,
        decimal_places=2,
        null=True,
        blank=True,
        help_text="Prix avant réduction (si bon plan)"
    )
    pourcentage_reduction = models.PositiveIntegerField(
        null=True,
        blank=True,
        help_text="% de réduction (calculé automatiquement)"
    )
    
    capacite = models.PositiveIntegerField(
        help_text="Nombre de places disponibles pour ce type"
    )
    ordre = models.PositiveIntegerField(
        default=0, 
        help_text="Ordre d'affichage"
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name = "Type de billet"
        verbose_name_plural = "Types de billets"
        ordering = ['ordre', 'prix']

    # Calcule le pourcentage de réduction puis met à jour l'événement
    def save(self, *args, **kwargs):
        if self.is_bon_plan and self.prix_original and self.prix:
            if self.prix_original > self.prix:
                reduction = ((self.prix_original - self.prix) / self.prix_original) * 100
                self.pourcentage_reduction = int(reduction)
            else:
                self.pourcentage_reduction = None
        else:
            self.pourcentage_reduction = None
        
        super().save(*args, **kwargs)
        
        if self.event_id:
            self.event.update_capacite_et_prix()

    # Supprime le type de billet puis met à jour l'événement
    def delete(self, *args, **kwargs):
        event = self.event
        super().delete(*args, **kwargs)
        event.update_capacite_et_prix()

    def __str__(self):
        return f"{self.nom} - {self.event.titre} ({self.prix} DT)"

    # Places restantes de ce type de billet
    @property
    def places_restantes(self):
        from django.db.models import Sum
        reserved = self.reservation_items.filter(
            q_places_occupees()
        ).aggregate(total=Sum('quantite'))['total'] or 0
        return max(0, self.capacite - reserved)
# Vue d'un événement (sert aux statistiques et aux recommandations)
class EventView(models.Model):
    event = models.ForeignKey(Event, on_delete=models.CASCADE, related_name='views')
    user = models.ForeignKey(
        User, null=True, blank=True,
        on_delete=models.SET_NULL, related_name='event_views',
    )
    ip_address = models.GenericIPAddressField(null=True, blank=True)
    user_agent = models.CharField(max_length=255, blank=True)
    viewed_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        indexes = [
            models.Index(fields=['event', 'viewed_at']),
            models.Index(fields=['user', 'event']),
        ]

    def __str__(self):
        return f"View {self.event.titre} @ {self.viewed_at:%Y-%m-%d %H:%M}"


# Réservation d'un utilisateur pour un événement
class Reservation(models.Model):
    STATUT_CHOICES = (
        ('en_attente_paiement', 'En attente de paiement'),
        ('confirmee', 'Confirmée'),
        ('annulee', 'Annulée'),
    )

    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name='reservations')
    event = models.ForeignKey(Event, on_delete=models.PROTECT, related_name='reservations')
    statut = models.CharField(max_length=20, choices=STATUT_CHOICES, default='confirmee')
    total_prix = models.DecimalField(max_digits=10, decimal_places=2, default=0)
    code_reference = models.CharField(max_length=20, unique=True, blank=True)
    date_reservation = models.DateTimeField(auto_now_add=True)
    date_annulation = models.DateTimeField(null=True, blank=True)
    motif_annulation = models.TextField(blank=True)
    remise_fidelite_pct = models.PositiveIntegerField(default=0)
    montant_remise_fidelite = models.DecimalField(max_digits=8, decimal_places=2, default=0)
    expire_le = models.DateTimeField(null=True, blank=True)
    date_confirmation = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ['-date_reservation']

    # Crée la référence unique RSV-00000042 au premier enregistrement
    def save(self, *args, **kwargs):
        if not self.code_reference:
            super().save(*args, **kwargs)
            self.code_reference = f"RSV-{self.id:08d}"
            super().save(update_fields=['code_reference'])
        else:
            super().save(*args, **kwargs)

    def __str__(self):
        return f"{self.code_reference} - {self.user.email}"

    # Nombre total de places de la réservation
    @property
    def total_places(self):
        return sum(item.quantite for item in self.items.all())


# Ligne de réservation : un type de billet et sa quantité
class ReservationItem(models.Model):
    reservation = models.ForeignKey(Reservation, on_delete=models.CASCADE, related_name='items')
    type_billet = models.ForeignKey('TypeBillet', on_delete=models.PROTECT, related_name='reservation_items')
    quantite = models.PositiveIntegerField()
    prix_unitaire = models.DecimalField(max_digits=10, decimal_places=2)

    def __str__(self):
        return f"{self.quantite}x {self.type_billet.nom}"

    # Sous-total de la ligne (prix x quantité)
    @property
    def sous_total(self):
        return self.prix_unitaire * self.quantite


# Billet électronique : un par place, avec un code unique
class Billet(models.Model):
    STATUT_CHOICES = (
        ('valide', 'Valide'),
        ('utilise', 'Utilisé'),
        ('annule', 'Annulé'),
    )

    reservation = models.ForeignKey(Reservation, on_delete=models.CASCADE, related_name='billets')
    type_billet = models.ForeignKey('TypeBillet', on_delete=models.PROTECT, related_name='billets')
    code = models.CharField(max_length=20, unique=True)
    statut = models.CharField(max_length=10, choices=STATUT_CHOICES, default='valide')
    utilise_le = models.DateTimeField(null=True, blank=True)
    controle_par = models.ForeignKey(
        User, on_delete=models.SET_NULL, null=True, blank=True, related_name='billets_controles',
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['id']

    def __str__(self):
        return f"{self.code} — {self.type_billet.nom} ({self.statut})"


# Événement ajouté aux favoris par un utilisateur
class Favori(models.Model):
    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name='favoris')
    event = models.ForeignKey(Event, on_delete=models.CASCADE, related_name='favoris')
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        unique_together = ('user', 'event')
        ordering = ['-created_at']

    def __str__(self):
        return f"{self.user.email} ♥ {self.event.titre}"
    
# Notification envoyée à un utilisateur
class Notification(models.Model):
    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name='notifications')
    titre = models.CharField(max_length=200)
    lien = models.CharField(max_length=200, blank=True)
    vue = models.BooleanField(default=False)
    lue = models.BooleanField(default=False)
    lue_at = models.DateTimeField(null=True, blank=True)
    # Élément à traiter par l'admin (ex. « demande » n° 12) : la notification est lue quand il est traité
    cible_type = models.CharField(max_length=20, blank=True)
    cible_id = models.PositiveIntegerField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-created_at']
        indexes = [
            models.Index(fields=['user', '-created_at']),
            models.Index(fields=['cible_type', 'cible_id']),
        ]

    def __str__(self):
        return f"{self.user.email} — {self.titre}"


# Envoie une notification à un utilisateur
def notifier(user, titre, lien=""):
    return Notification.objects.create(user=user, titre=titre, lien=lien)


# Envoie une notification à tous les administrateurs
# cible : élément à traiter, ex. ('demande', 12) ; voir notifications_traitees()
def notifier_admins(titre, lien="", cible=None):
    cible_type, cible_id = cible if cible else ('', None)
    admins = User.objects.filter(role='admin')
    objs = [Notification(user=a, titre=titre, lien=lien, cible_type=cible_type, cible_id=cible_id)
            for a in admins]
    Notification.objects.bulk_create(objs)
    return len(objs)


# Élément traité (validé, refusé, supprimé) : ses notifications deviennent lues pour tous les admins
def notifications_traitees(cible_type, cible_id):
    return Notification.objects.filter(cible_type=cible_type, cible_id=cible_id, lue=False).update(
        lue=True, vue=True, lue_at=timezone.now())


# Historique des recherches (sert aux recommandations)
class SearchHistory(models.Model):
    user = models.ForeignKey(
        User, on_delete=models.CASCADE, related_name='search_history',
    )
    terme = models.CharField(max_length=255)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-created_at']
        indexes = [
            models.Index(fields=['user', 'created_at']),
        ]

    def __str__(self):
        return f"{self.user.email} a cherché « {self.terme} »"


# Mise en avant d'un événement par son organisateur (avantage du pack) : « À la une » pendant 7 jours
class MiseEnAvant(models.Model):
    DUREE_JOURS = 7

    event = models.ForeignKey(Event, on_delete=models.CASCADE, related_name='mises_en_avant')
    organisateur = models.ForeignKey(User, on_delete=models.CASCADE, related_name='mises_en_avant')
    debut = models.DateTimeField(default=timezone.now)
    fin = models.DateTimeField()

    class Meta:
        ordering = ['-debut']
        indexes = [models.Index(fields=['organisateur', 'debut'])]

    # Calcule la fin (début + 7 jours) si elle n'est pas donnée
    def save(self, *args, **kwargs):
        if not self.fin:
            self.fin = self.debut + timedelta(days=self.DUREE_JOURS)
        super().save(*args, **kwargs)

    def __str__(self):
        return f"{self.event.titre} à la une jusqu'au {self.fin:%d/%m/%Y}"
