from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ('users', '0011_pack_abonnement'),
    ]

    operations = [
        migrations.AddField(
            model_name='pack',
            name='badge_verifie',
            field=models.BooleanField(default=False, help_text='Badge « Organisateur vérifié »'),
        ),
        migrations.AddField(
            model_name='pack',
            name='couleur',
            field=models.CharField(default='#4F46E5', help_text='Couleur du pack (#RRGGBB)', max_length=7),
        ),
        migrations.AddField(
            model_name='pack',
            name='essai_jours',
            field=models.PositiveIntegerField(default=0, help_text="Période d'essai gratuite (0 = aucune)"),
        ),
        migrations.AddField(
            model_name='pack',
            name='etiquette',
            field=models.CharField(blank=True, help_text='Ex. « Populaire », « Meilleure offre »', max_length=30),
        ),
        migrations.AddField(
            model_name='pack',
            name='max_billets_par_event',
            field=models.PositiveIntegerField(blank=True, help_text="Capacité totale max d'un événement (tous types de billets). Vide = illimité.", null=True),
        ),
        migrations.AddField(
            model_name='pack',
            name='max_types_billets',
            field=models.PositiveIntegerField(blank=True, help_text='Nombre max de types de billets par événement. Vide = illimité.', null=True),
        ),
        migrations.AddField(
            model_name='pack',
            name='mise_en_avant',
            field=models.BooleanField(default=False, help_text="Événements mis en avant sur l'accueil"),
        ),
        migrations.AddField(
            model_name='pack',
            name='mises_en_avant_mois',
            field=models.PositiveIntegerField(default=0, help_text="Nombre d'événements pouvant être mis en avant par mois."),
        ),
        migrations.AddField(
            model_name='pack',
            name='prix_barre',
            field=models.DecimalField(blank=True, decimal_places=2, help_text='Ancien prix affiché barré (réduction). Vide = pas de réduction.', max_digits=8, null=True),
        ),
        migrations.AddField(
            model_name='pack',
            name='stats_avancees',
            field=models.BooleanField(default=False, help_text='Accès aux statistiques détaillées'),
        ),
        migrations.AddField(
            model_name='pack',
            name='support_prioritaire',
            field=models.BooleanField(default=False),
        ),
    ]
