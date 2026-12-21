import django.db.models.deletion
from django.conf import settings
from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ('users', '0010_user_date_naissance_user_genre'),
    ]

    operations = [
        migrations.CreateModel(
            name='Pack',
            fields=[
                ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
                ('nom', models.CharField(max_length=100)),
                ('description', models.TextField(blank=True, default='')),
                ('prix', models.DecimalField(decimal_places=2, default=0, help_text='Prix en DT (0 = pack gratuit)', max_digits=8)),
                ('duree', models.CharField(choices=[('mensuel', 'Mensuel'), ('annuel', 'Annuel')], default='mensuel', max_length=10)),
                ('limite_evenements', models.PositiveIntegerField(blank=True, help_text="Nombre max d'événements. Laisser vide = illimité.", null=True)),
                ('commission_pct', models.DecimalField(decimal_places=2, default=0, help_text='Taux de commission en % sur les ventes de billets.', max_digits=5)),
                ('avantages', models.TextField(blank=True, default='', help_text='Un avantage par ligne (mise en avant, stats avancées, support...).')),
                ('is_actif', models.BooleanField(default=True, help_text="Un pack inactif n'est plus assignable (archivé).")),
                ('ordre', models.PositiveIntegerField(default=0, help_text="Ordre d'affichage (0 = en premier).")),
                ('created_at', models.DateTimeField(auto_now_add=True)),
                ('updated_at', models.DateTimeField(auto_now=True)),
            ],
            options={
                'verbose_name': "Pack d'abonnement",
                'verbose_name_plural': "Packs d'abonnement",
                'ordering': ['ordre', 'prix'],
            },
        ),
        migrations.CreateModel(
            name='Abonnement',
            fields=[
                ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
                ('date_debut', models.DateTimeField(auto_now_add=True)),
                ('date_fin', models.DateTimeField(blank=True, null=True)),
                ('statut', models.CharField(choices=[('actif', 'Actif'), ('expire', 'Expiré')], default='actif', max_length=10)),
                ('created_at', models.DateTimeField(auto_now_add=True)),
                ('updated_at', models.DateTimeField(auto_now=True)),
                ('assigne_par', models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL, related_name='abonnements_assignes', to=settings.AUTH_USER_MODEL)),
                ('organisateur', models.OneToOneField(on_delete=django.db.models.deletion.CASCADE, related_name='abonnement', to=settings.AUTH_USER_MODEL)),
                ('pack', models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name='abonnements', to='users.pack')),
            ],
            options={
                'verbose_name': 'Abonnement',
                'verbose_name_plural': 'Abonnements',
                'ordering': ['-created_at'],
            },
        ),
    ]
