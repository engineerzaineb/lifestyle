from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ('users', '0009_historiquedemandeorganisateur'),
    ]

    operations = [
        migrations.AddField(
            model_name='user',
            name='date_naissance',
            field=models.DateField(blank=True, null=True),
        ),
        migrations.AddField(
            model_name='user',
            name='genre',
            field=models.CharField(blank=True, choices=[('homme', 'Homme'), ('femme', 'Femme'), ('autre', 'Autre')], max_length=10),
        ),
    ]
