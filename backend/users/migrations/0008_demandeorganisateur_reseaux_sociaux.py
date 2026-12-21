from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ('users', '0007_alter_user_interets'),
    ]

    operations = [
        migrations.AddField(
            model_name='demandeorganisateur',
            name='reseaux_sociaux',
            field=models.URLField(blank=True, help_text='Lien réseaux sociaux (Instagram, Facebook...)', null=True),
        ),
    ]
