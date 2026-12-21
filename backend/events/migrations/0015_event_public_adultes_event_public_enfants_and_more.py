from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ('events', '0014_alter_searchhistory_options_and_more'),
    ]

    operations = [
        migrations.AddField(
            model_name='event',
            name='public_adultes',
            field=models.BooleanField(default=True, help_text='Adapté aux adultes'),
        ),
        migrations.AddField(
            model_name='event',
            name='public_enfants',
            field=models.BooleanField(default=False, help_text='Adapté aux enfants'),
        ),
        migrations.AddField(
            model_name='event',
            name='public_jeunes',
            field=models.BooleanField(default=False, help_text='Adapté aux jeunes'),
        ),
    ]
