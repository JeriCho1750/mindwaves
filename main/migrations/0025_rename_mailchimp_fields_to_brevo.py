from django.db import migrations


class Migration(migrations.Migration):

    dependencies = [
        ('main', '0024_alter_guideasset_modal_delay_seconds_and_more'),
    ]

    operations = [
        migrations.RenameField(
            model_name='newslettersubscriber',
            old_name='mailchimp_id',
            new_name='brevo_id',
        ),
        migrations.RenameField(
            model_name='newslettersubscriber',
            old_name='mailchimp_synced',
            new_name='brevo_synced',
        ),
    ]
