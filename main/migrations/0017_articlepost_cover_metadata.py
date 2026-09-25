from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ("main", "0016_articlepost_rating_count_articlepost_rating_sum_and_more"),
    ]

    operations = [
        migrations.AddField(
            model_name="articlepost",
            name="cover_alt",
            field=models.CharField(blank=True, default="", help_text="Alt text for cover image (accessibility/SEO)", max_length=255),
        ),
        migrations.AddField(
            model_name="articlepost",
            name="cover_caption",
            field=models.CharField(blank=True, default="", help_text="Optional caption shown under cover image", max_length=300),
        ),
        migrations.AddField(
            model_name="articlepost",
            name="cover_credit",
            field=models.CharField(blank=True, default="", help_text="Photo credit/author (optional)", max_length=200),
        ),
        migrations.AddField(
            model_name="articlepost",
            name="cover_source_url",
            field=models.URLField(blank=True, default="", help_text="Source URL for the cover image (optional)"),
        ),
    ]
