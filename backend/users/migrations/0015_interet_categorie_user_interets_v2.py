import django.db.models.deletion
from django.db import migrations, models


class Migration(migrations.Migration):
    """Étape 1 : chaque centre d'intérêt peut être rattaché à une catégorie ;
    nouveau lien temporaire Utilisateur -> Interet (l'ancien pointe vers Categorie)."""

    dependencies = [
        ('users', '0014_alter_journalactivite_action_and_more'),
        ('events', '0018_reservation_date_confirmation_reservation_expire_le_and_more'),
    ]

    operations = [
        migrations.AddField(
            model_name='interet',
            name='categorie',
            field=models.ForeignKey(
                blank=True, null=True, on_delete=django.db.models.deletion.CASCADE,
                related_name='interets', to='events.categorie',
                help_text="Catégorie d'événements à laquelle appartient cet intérêt (vide pour un intérêt saisi par un utilisateur)"),
        ),
        migrations.AddField(
            model_name='user',
            name='interets_v2',
            field=models.ManyToManyField(blank=True, related_name='utilisateurs_v2', to='users.interet'),
        ),
    ]
