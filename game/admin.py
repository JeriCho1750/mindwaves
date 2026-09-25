from django.contrib import admin, messages
from django.shortcuts import redirect
from django.urls import path
from django.utils.html import format_html

from main.admin import admin_site
from .models import GameMediaAsset


@admin.register(GameMediaAsset, site=admin_site)
class GameMediaAssetAdmin(admin.ModelAdmin):
    change_form_template = 'admin/game/gamemediaasset/change_form.html'

    fieldsets = (
        ('Ocean', {'fields': ('video_ocean', 'poster_ocean', 'audio_ocean')}),
        ('Forest', {'fields': ('video_forest', 'poster_forest', 'audio_forest')}),
        ('Meadow', {'fields': ('video_meadow', 'poster_meadow', 'audio_meadow')}),
        ('Rain', {'fields': ('video_rain', 'poster_rain', 'audio_rain')}),
        ('Fire', {'fields': ('video_fire', 'poster_fire', 'audio_fire')}),
        ('River', {'fields': ('video_river', 'poster_river', 'audio_river')}),
        ('Links', {
            'fields': ('download_links',),
        }),
    )
    readonly_fields = ('download_links',)

    def has_add_permission(self, request):
        return not GameMediaAsset.objects.exists()

    def has_delete_permission(self, request, obj=None):
        return False

    def get_actions(self, request):
        actions = super().get_actions(request)
        if 'delete_selected' in actions:
            del actions['delete_selected']
        return actions

    def get_urls(self):
        urls = super().get_urls()
        custom = [
            path(
                '<path:object_id>/import-from-static/',
                self.admin_site.admin_view(self.import_from_static_view),
                name='game_gamemediaasset_import_from_static',
            ),
        ]
        return custom + urls

    def import_from_static_view(self, request, object_id):
        obj = self.get_object(request, object_id)
        if not obj:
            self.message_user(request, 'Object not found.', level=messages.ERROR)
            return redirect('..')

        delete_source = request.POST.get('delete_source', '1') == '1'
        imported = obj.import_from_static(delete_source=delete_source)
        self.message_user(request, f'Imported {imported} files from static/game/assets into MEDIA volume.', level=messages.SUCCESS)
        return redirect('..')

    def _link(self, field):
        if not field or not getattr(field, 'url', None):
            return '-'
        return format_html('<a href="{}" target="_blank" rel="noopener">download</a>', field.url)

    def download_links(self, obj):
        if not obj:
            return '-'
        parts = []
        for scene in ['ocean', 'forest', 'meadow', 'rain', 'fire', 'river']:
            parts.append(format_html('<strong>{}</strong>: v={} p={} a={}', scene, self._link(getattr(obj, f'video_{scene}')), self._link(getattr(obj, f'poster_{scene}')), self._link(getattr(obj, f'audio_{scene}'))))
        return format_html('<br>'.join([str(p) for p in parts]))
