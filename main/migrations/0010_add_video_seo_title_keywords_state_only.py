from django.db import migrations, models

class Migration(migrations.Migration):

    dependencies = [
        ('main', '0009_add_video_seo_description_state_only'),
    ]

    operations = [
        migrations.SeparateDatabaseAndState(
            database_operations=[],
            state_operations=[
                migrations.AddField(
                    model_name='video',
                    name='seo_title',
                    field=models.CharField(max_length=255, blank=True, default=''),
                ),
                migrations.AddField(
                    model_name='video',
                    name='seo_keywords',
                    field=models.CharField(max_length=300, blank=True, default=''),
                ),
            ],
        ),
    ]