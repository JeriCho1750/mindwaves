import os

from django.conf import settings
from django.core.files import File
from django.db import models


class GameMediaAsset(models.Model):
    video_ocean = models.FileField(upload_to='game/assets/video/', blank=True, null=True)
    video_forest = models.FileField(upload_to='game/assets/video/', blank=True, null=True)
    video_meadow = models.FileField(upload_to='game/assets/video/', blank=True, null=True)
    video_rain = models.FileField(upload_to='game/assets/video/', blank=True, null=True)
    video_fire = models.FileField(upload_to='game/assets/video/', blank=True, null=True)
    video_river = models.FileField(upload_to='game/assets/video/', blank=True, null=True)

    poster_ocean = models.FileField(upload_to='game/assets/posters/', blank=True, null=True)
    poster_forest = models.FileField(upload_to='game/assets/posters/', blank=True, null=True)
    poster_meadow = models.FileField(upload_to='game/assets/posters/', blank=True, null=True)
    poster_rain = models.FileField(upload_to='game/assets/posters/', blank=True, null=True)
    poster_fire = models.FileField(upload_to='game/assets/posters/', blank=True, null=True)
    poster_river = models.FileField(upload_to='game/assets/posters/', blank=True, null=True)

    audio_ocean = models.FileField(upload_to='game/assets/audio/', blank=True, null=True)
    audio_forest = models.FileField(upload_to='game/assets/audio/', blank=True, null=True)
    audio_meadow = models.FileField(upload_to='game/assets/audio/', blank=True, null=True)
    audio_rain = models.FileField(upload_to='game/assets/audio/', blank=True, null=True)
    audio_fire = models.FileField(upload_to='game/assets/audio/', blank=True, null=True)
    audio_river = models.FileField(upload_to='game/assets/audio/', blank=True, null=True)

    updated_at = models.DateTimeField(auto_now=True)

    STATIC_IMPORT_ROOT = os.path.join(settings.BASE_DIR, 'static', 'game', 'assets')

    def _import_file(self, field_name: str, src_abs_path: str, delete_source: bool = True):
        if not os.path.exists(src_abs_path):
            return False

        field = getattr(self, field_name)
        filename = os.path.basename(src_abs_path)

        # Delete existing stored file to allow overwriting same name
        try:
            if field and field.name:
                field.delete(save=False)
        except Exception:
            pass

        with open(src_abs_path, 'rb') as fh:
            field.save(filename, File(fh), save=False)

        if delete_source:
            try:
                os.remove(src_abs_path)
            except Exception:
                pass
        return True

    def import_from_static(self, delete_source: bool = True):
        scenes = ['ocean', 'forest', 'meadow', 'rain', 'fire', 'river']
        imported = 0

        for scene in scenes:
            imported += int(self._import_file(f'video_{scene}', os.path.join(self.STATIC_IMPORT_ROOT, 'video', f'{scene}.mp4'), delete_source))
            imported += int(self._import_file(f'poster_{scene}', os.path.join(self.STATIC_IMPORT_ROOT, 'posters', f'{scene}.webp'), delete_source))
            imported += int(self._import_file(f'audio_{scene}', os.path.join(self.STATIC_IMPORT_ROOT, 'audio', f'{scene}.mp3'), delete_source))

        self.save(update_fields=[
            'video_ocean','video_forest','video_meadow','video_rain','video_fire','video_river',
            'poster_ocean','poster_forest','poster_meadow','poster_rain','poster_fire','poster_river',
            'audio_ocean','audio_forest','audio_meadow','audio_rain','audio_fire','audio_river',
            'updated_at'
        ])
        return imported

    class Meta:
        verbose_name = 'Game Assets'
        verbose_name_plural = 'Game Assets'

    def save(self, *args, **kwargs):
        self.pk = 1
        super().save(*args, **kwargs)

    @classmethod
    def get_instance(cls):
        obj, _ = cls.objects.get_or_create(pk=1)
        return obj
