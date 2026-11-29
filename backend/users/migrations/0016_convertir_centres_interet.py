from django.db import migrations
from django.utils.text import slugify


def convertir(apps, schema_editor):
    """Étape 2 : crée les centres d'intérêt officiels par catégorie, puis convertit les anciens choix.
    - catégorie validée choisie par un utilisateur -> ses centres d'intérêt officiels ;
    - catégorie non validée (saisie libre) -> centre d'intérêt non officiel du même nom."""
    from users.interets_par_categorie import INTERETS_PAR_CATEGORIE
    Categorie = apps.get_model('events', 'Categorie')
    Interet = apps.get_model('users', 'Interet')
    User = apps.get_model('users', 'User')

    officiels = set()
    for nom_categorie, noms in INTERETS_PAR_CATEGORIE.items():
        categorie = Categorie.objects.filter(nom__iexact=nom_categorie).first()
        if categorie is None:
            continue
        for nom in noms:
            interet, _ = Interet.objects.update_or_create(
                nom=nom, defaults={'categorie': categorie, 'is_official': True, 'slug': slugify(nom)})
            officiels.add(interet.pk)

    for user in User.objects.all():
        for categorie in user.interets.all():
            if categorie.is_validee:
                user.interets_v2.add(*Interet.objects.filter(categorie=categorie, is_official=True))
            else:
                interet = Interet.objects.filter(nom__iexact=categorie.nom).first()
                if interet is None:
                    interet = Interet.objects.create(nom=categorie.nom[:50], slug=slugify(categorie.nom)[:60],
                                                     is_official=False)
                user.interets_v2.add(interet)

    # anciens intérêts officiels sans catégorie (ancienne liste) : retirés
    Interet.objects.filter(is_official=True, categorie__isnull=True).exclude(pk__in=officiels).delete()


class Migration(migrations.Migration):

    dependencies = [
        ('users', '0015_interet_categorie_user_interets_v2'),
    ]

    operations = [
        migrations.RunPython(convertir, migrations.RunPython.noop),
    ]
