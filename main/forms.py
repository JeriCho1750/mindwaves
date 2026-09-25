from django import forms
from .models import TiredFeedback, QuoteImage, VideoCategory


class BulkVideoUploadForm(forms.Form):
    # НЕ включаем поле video_files - оно обрабатывается напрямую через HTML input
    default_seo = forms.CharField(
        widget=forms.Textarea(attrs={'rows': 4, 'cols': 60}),
        label='Default SEO text',
        initial='Inspiring video for inner harmony and support. Find your moment of peace and inspiration with our project.',
        help_text='This text will be set as the description for all uploaded videos.',
        max_length=500
    )
    
    categories = forms.ModelMultipleChoiceField(
        queryset=None,  
        required=False,
        label='Categories',
        help_text='Select categories to assign to all uploaded videos',
        widget=forms.CheckboxSelectMultiple
    )
    
    set_active = forms.BooleanField(
        initial=True,
        required=False,
        label='Set all videos as active',
        help_text='Check this to make all uploaded videos active immediately'
    )
    
    # Optional JSON mapping: [{"file": "video.mp4", "categories": ["Lake", "People"]}, ...]
    categories_json_file = forms.FileField(
        required=False,
        label='Categories JSON file',
        help_text='Upload a JSON file with items: [{"file": "...", "categories": ["..."]}]'
    )
    categories_json_text = forms.CharField(
        required=False,
        widget=forms.Textarea(attrs={'rows': 8, 'cols': 80}),
        label='Categories JSON (paste)',
        help_text='Paste JSON array like [{"file": "video.mp4", "categories": ["Lake", "People"]}]'
    )
    
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['categories'].queryset = VideoCategory.objects.all()
    
    def clean(self):
        cleaned_data = super().clean()
        # Ensure at most one JSON source is used (file or text). If both provided, prefer file.
        file = self.files.get('categories_json_file') if hasattr(self, 'files') else None
        text = cleaned_data.get('categories_json_text') or ''
        if file and text:
            # Not a hard error: ignore text if file provided
            cleaned_data['categories_json_text'] = ''
        # Форма всегда валидна, так как файлы обрабатываются отдельно
        return cleaned_data


class TiredFeedbackForm(forms.ModelForm):
    class Meta:
        model = TiredFeedback
        fields = ['email', 'message']
        widgets = {
            'message': forms.Textarea(attrs={'rows': 5}),
        }


class BulkQuoteUploadForm(forms.Form):
    DATA_FORMAT_CHOICES = [
        ('json', 'JSON Format'),
        ('csv', 'CSV Format (| separator)'),
    ]
    
    data_format = forms.ChoiceField(
        choices=DATA_FORMAT_CHOICES,
        initial='json',
        label='Data Format',
        help_text='Choose the format for your quote data'
    )
    
    quote_data = forms.CharField(
        widget=forms.Textarea(attrs={'rows': 15, 'cols': 80}),
        label='Quote Data',
        required=False,
        help_text='''Enter quote data in your chosen format.

JSON Format Example:
[
  {
    "title": "Inspiration 1",
    "quote_text": "Life is beautiful",
    "author": "John Doe",
    "font_family": "serif",
    "font_size": 28,
    "text_color": "#333333",
    "image_filename": "image1.webp"
  },
  {
    "title": "Motivation 2", 
    "quote_text": "Never give up",
    "author": "Jane Smith",
    "font_family": "sans-serif",
    "font_size": 32,
    "text_color": "#ffffff",
    "image_filename": "image2.webp"
  }
]

CSV Format Example:
TITLE|QUOTE_TEXT|AUTHOR|FONT_FAMILY|FONT_SIZE|TEXT_COLOR|IMAGE_FILENAME
"Inspiration 1"|"Life is beautiful"|John Doe|serif|28|#333333|image1.webp
"Motivation 2"|"Never give up"|Jane Smith|sans-serif|32|#ffffff|image2.webp

Notes:
- Images should be in WebP format (.webp extension)
- Font families: serif, sans-serif, cursive, monospace, Georgia, Arial, Helvetica, Times New Roman
- Font size: 16-48 pixels
- Text color: hex code (e.g., #333333, #ffffff)
- Author is optional (can be empty)
- Font family defaults to "serif" if not specified
- Font size defaults to 24 if not specified
- Text color defaults to "#333333" if not specified'''
    )
    
    default_font_family = forms.ChoiceField(
        choices=[
            ('serif', 'Serif'),
            ('sans-serif', 'Sans Serif'),
            ('cursive', 'Cursive'),
            ('monospace', 'Monospace'),
            ('Georgia, serif', 'Georgia'),
            ('Arial, sans-serif', 'Arial'),
            ('Helvetica, sans-serif', 'Helvetica'),
            ('"Times New Roman", serif', 'Times New Roman'),
        ],
        initial='serif',
        label='Default Font Family',
        help_text='Default font family for quotes that don\'t specify one'
    )
    
    default_font_size = forms.IntegerField(
        min_value=16,
        max_value=48,
        initial=24,
        label='Default Font Size',
        help_text='Default font size in pixels for quotes that don\'t specify one'
    )
    
    default_text_color = forms.CharField(
        max_length=7,
        initial='#333333',
        label='Default Text Color',
        help_text='Default text color in hex format (e.g., #333333)'
    )
    
    set_all_active = forms.BooleanField(
        initial=True,
        required=False,
        label='Set all quotes as active',
        help_text='Check this to make all uploaded quotes active immediately'
    )