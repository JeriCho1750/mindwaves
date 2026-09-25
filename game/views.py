from django.conf import settings
from django.shortcuts import render

from .models import GameMediaAsset

def game_index(request):
    asset = GameMediaAsset.get_instance()

    media_base = None
    if asset and asset.pk and (asset.video_ocean or asset.poster_ocean or asset.audio_ocean):
        media_base = settings.MEDIA_URL.rstrip('/') + '/game/assets'

    return render(request, 'game/index.html', {
        'breathloop_asset_base': media_base or (settings.STATIC_URL.rstrip('/') + '/game/assets'),
    })
