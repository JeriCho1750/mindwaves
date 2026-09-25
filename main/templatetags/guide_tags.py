from django import template
register = template.Library()

@register.filter
def get_pdf_url_lang(guide_asset, lang):
    if not guide_asset:
        return None
    return guide_asset.get_pdf_url(lang)
