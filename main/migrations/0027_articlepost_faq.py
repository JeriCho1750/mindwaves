from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ('main', '0026_stateglossaryentry'),
    ]

    operations = [
        migrations.AddField(
            model_name='articlepost',
            name='faq',
            field=models.JSONField(blank=True, default=list, help_text='Optional FAQ items as a list of objects: [{"q": ..., "a": ...}]'),
        ),
    ]
