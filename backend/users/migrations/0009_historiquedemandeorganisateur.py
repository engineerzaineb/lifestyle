import django.db.models.deletion
from django.conf import settings
from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ('users', '0008_demandeorganisateur_reseaux_sociaux'),
    ]

    operations = [
        migrations.CreateModel(
            name='HistoriqueDemandeOrganisateur',
            fields=[
                ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
                ('evenement', models.CharField(choices=[('soumise', 'Demande soumise'), ('acceptee', 'Demande acceptée'), ('refusee', 'Demande refusée'), ('retiree', 'Statut organisateur retiré'), ('annulee', 'Demande annulée')], max_length=20)),
                ('motif', models.TextField(blank=True, default='')),
                ('nom_organisation', models.CharField(blank=True, default='', max_length=200)),
                ('created_at', models.DateTimeField(auto_now_add=True)),
                ('user', models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name='historique_demandes', to=settings.AUTH_USER_MODEL)),
            ],
            options={
                'verbose_name': 'Historique demande organisateur',
                'verbose_name_plural': 'Historiques demandes organisateurs',
                'ordering': ['-created_at'],
            },
        ),
    ]
