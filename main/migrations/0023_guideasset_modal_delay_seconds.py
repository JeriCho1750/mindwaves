# Generated manually - Add modal_delay_seconds to GuideAsset
from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        ('main', '0022_guideasset_newslettersubscriber'),
    ]

    operations = [
        migrations.AddField(
            model_name='guideasset',
            name='modal_delay_seconds',
            field=models.IntegerField(
                choices=[
                    (0, '0 seconds (immediate)'),
                    (5, '5 seconds'),
                    (10, '10 seconds'),
                    (15, '15 seconds'),
                    (20, '20 seconds'),
                    (25, '25 seconds'),
                    (30, '30 seconds'),
                ],
                default=0,
                help_text='Delay before showing the modal after page load',
            ),
        ),
    ]
