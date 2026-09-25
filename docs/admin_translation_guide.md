# 🔐 Admin Panel Translation Guide

## Access Admin Panel
- URL: `http://192.168.1.150:8000/gramm/`
- Login with your admin credentials

## Translation Management in Admin

### 1. 📝 Site Texts (`/gramm/main/sitetext/`)
**What it does**: Manage all translatable UI/Engine texts

**Features**:
- View all 2143 translatable keys
- Edit source English texts
- Add new translatable keys
- Search and filter texts

**Bulk Translation**:
1. Select texts you want to translate
2. Choose "Bulk translate selected texts" from Actions dropdown
3. Select target languages
4. Click "Go" - translations will be created automatically

### 2. 🌐 Site Text Translations (`/gramm/main/sitetexttranslation/`)
**What it does**: Edit individual translations

**Features**:
- Filter by language: `lang=de`
- Edit translation text directly
- Mark as verified/unverified
- See which are AI-generated
- Bulk edit multiple translations

**How to edit**:
1. Filter by language (e.g., German)
2. Click on any translation
3. Edit the text field
4. Uncheck "AI generated" if manually edited
5. Check "Verified" when reviewed
6. Save

### 3. 🔗 Content Translations (`/gramm/main/contenttranslation/`)
**What it does**: Manage resource and article translations

**Features**:
- Filter by model: `usefulresource` or `articlepost`
- Filter by language and field
- Edit field-specific translations (title, description, etc.)
- Bulk actions available

### 4. 🌍 Languages (`/gramm/main/language/`)
**What it does**: Manage active languages

**Features**:
- Enable/disable languages
- Set display order
- Configure language settings

### 5. 💾 Translation Cache (`/gramm/main/translationcache/`)
**What it does**: View and manage translation cache

**Features**:
- View cached translations
- Clear cache entries
- Monitor performance

## Admin Workflow Examples

### Translate New Content:
1. Add new SiteText in admin
2. Use bulk action to translate to all languages
3. Review translations in SiteTextTranslations
4. Mark as verified when approved

### Fix Translation:
1. Go to SiteTextTranslations
2. Filter by language
3. Find incorrect translation
4. Edit and save
5. Uncheck "AI generated"

### Manage Languages:
1. Go to Languages admin
2. Enable/disable languages as needed
3. Set display order for frontend

## Quick Admin URLs:
- Site Texts: `/gramm/main/sitetext/`
- Translations: `/gramm/main/sitetexttranslation/`
- Content: `/gramm/main/contenttranslation/`
- Languages: `/gramm/main/language/`
- Cache: `/gramm/main/translationcache/`
