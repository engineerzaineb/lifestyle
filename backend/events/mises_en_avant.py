from django.db.models import Q
from django.utils import timezone

from .models import MiseEnAvant


# Mises en avant en cours (commencées et pas encore finies)
def mises_en_avant_actives():
    maintenant = timezone.now()
    return MiseEnAvant.objects.filter(debut__lte=maintenant, fin__gt=maintenant)


# Quota de mises en avant de l'organisateur pour le mois en cours (selon son pack)
def quota_mises_en_avant(user):
    from users.models import pack_effectif

    pack = pack_effectif(user)
    limite = pack.mises_en_avant_mois if pack and pack.mise_en_avant else 0
    debut_du_mois = timezone.localtime().replace(day=1, hour=0, minute=0, second=0, microsecond=0)
    utilisees = MiseEnAvant.objects.filter(organisateur=user, debut__gte=debut_du_mois).count()
    return {
        'pack': pack.nom if pack else None,
        'limite': limite,
        'utilisees': utilisees,
        'restantes': max(limite - utilisees, 0),
    }


# Organisateurs dont l'abonnement actif comprend encore la mise en avant
def organisateurs_avec_mise_en_avant():
    from users.models import Abonnement

    maintenant = timezone.now()
    return Abonnement.objects.filter(statut='actif', pack__mise_en_avant=True).filter(
        Q(date_fin__isnull=True) | Q(date_fin__gt=maintenant)
    ).values_list('organisateur_id', flat=True)
