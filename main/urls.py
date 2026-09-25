from django.urls import path
from . import views
from . import newsletter_views

app_name = 'main'

urlpatterns = [
    path('', views.home, name='home'),
    path('video/', views.video_gallery, name='video_gallery'),
    path('about/', views.about, name='about'),
    path('support/', views.support, name='support'),
    path('quiz/<slug:slug>/', views.quiz, name='quiz'),
    path('quiz/<slug:slug>/result/', views.quiz_result, name='quiz_result'),
    # Newsletter / Lead Magnet
    path('guide/7-days-to-calm/', newsletter_views.guide_7days, name='guide_7days'),
    path('newsletter/subscribe/', newsletter_views.newsletter_subscribe, name='newsletter_subscribe'),
    path('newsletter/confirm/<str:token>/', newsletter_views.newsletter_confirm, name='newsletter_confirm'),
    path('newsletter/unsubscribe/<str:token>/', newsletter_views.newsletter_unsubscribe, name='newsletter_unsubscribe'),
    # API endpoints (auto-prefixed by i18n_patterns in project urls)
    path('api/random-quote/', views.get_random_quote, name='random_quote'),
    path('api/youtube-embed/<int:pk>/', views.get_youtube_embed_url, name='youtube_embed_url'),
    path('api/track-time/', views.track_time, name='track_time'),
    path('api/engagement/', views.track_time, name='engagement'),
    path('health/', views.health_check, name='health_check'),
    # Inline edit API (staff only)
    path('api/inline-edit/', views.inline_edit, name='inline_edit'),
    
    # Detail pages for models
    path('background/<int:pk>/', views.background_detail, name='background_detail'),
    path('quote/<int:pk>/', views.quote_detail, name='quote_detail'),
    path('gallery/<int:pk>/', views.gallery_detail, name='gallery_detail'),
    path('video/<int:pk>/', views.video_detail, name='video_detail'),
    path('youtube-favorites/', views.YouTubeFavoritesView.as_view(), name='youtube_favorites'),
    path('youtube-video/<int:pk>/', views.youtube_video_detail, name='youtube_video_detail'),
    path('tired/', views.tired_view, name='tired'),
    path('resources/', views.useful_resources, name='useful_resources'),
    path('resources/<int:pk>/', views.useful_resource_detail, name='useful_resource_detail'),
    # Articles (Blog)
    path('articles/', views.articles_list, name='articles'),
    path('articles/category/<slug:slug>/', views.articles_by_category, name='articles_by_category'),
    path('articles/<slug:slug>/', views.article_detail, name='article_detail'),
    path('articles/<slug:slug>/rate/', views.article_rate, name='article_rate'),
    path('articles/<slug:slug>/feedback/', views.article_feedback, name='article_feedback'),

    path('og/article/<slug:slug>.png', views.social_card_article, name='social_card_article'),
    path('og/resource/<int:pk>.png', views.social_card_resource, name='social_card_resource'),
    path('og/quote/<int:pk>.png', views.social_card_quote, name='social_card_quote'),
    path('og/video/<int:pk>.png', views.social_card_video, name='social_card_video'),
    path('og/youtube/<int:pk>.png', views.social_card_youtube, name='social_card_youtube'),

    # Glossary of States
    path('glossary/', views.glossary_list, name='glossary_list'),
    path('glossary/<slug:slug>/', views.glossary_detail, name='glossary_detail'),

    # Admin utilities (staff-only views)
    path('admin/translations/', views.translations_admin, name='translations_admin'),
]