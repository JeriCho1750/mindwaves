"""Context processors for MindWaves."""
from .models import GuideAsset


def guide_asset(request):
    """Make GuideAsset singleton available in all templates."""
    asset = GuideAsset.get_instance()

    current_lang = 'en'
    try:
        language_code = getattr(request, 'LANGUAGE_CODE', None) or 'en'
        current_lang = (language_code.split('-')[0] or 'en').strip() or 'en'
    except Exception:
        current_lang = 'en'

    url_name = None
    try:
        match = getattr(request, 'resolver_match', None)
        url_name = getattr(match, 'url_name', None)
    except Exception:
        url_name = None

    show_guide_modal = asset.should_show_modal_on(url_name) if url_name else asset.modal_enabled

    return {
        'guide_asset': asset,
        'show_guide_modal': show_guide_modal,
        'current_url_name': url_name,
        'current_lang': current_lang,
    }
