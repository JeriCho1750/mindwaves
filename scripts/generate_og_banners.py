from pathlib import Path
from datetime import datetime, UTC
from typing import Tuple, Optional, List, Dict

from PIL import Image, ImageDraw, ImageFont

# Output directory (relative to this file location)
ROOT = Path(__file__).resolve().parents[1]
OUT_DIR = ROOT / "static" / "images"
OUT_DIR.mkdir(parents=True, exist_ok=True)

# Canvas
WIDTH, HEIGHT = 1200, 630
PADDING = 64

# Default gradient (MindWaves vibe)
DEFAULT_GRADIENT = (
    (58, 28, 113),   # top:   #3a1c71
    (215, 109, 119), # mid:   #d76d77
    (255, 175, 123), # bottom:#ffaf7b
)

TEXT_COLOR = (255, 255, 255)
SUBTEXT_COLOR = (240, 244, 255)
OVERLAY_ALPHA = 60  # 0-255

# Fallback fonts
FONT_BOLD_NAME = "DejaVuSans-Bold.ttf"
FONT_REG_NAME = "DejaVuSans.ttf"


def load_fonts(title_size: int, sub_size: int) -> Tuple[ImageFont.FreeTypeFont, ImageFont.FreeTypeFont]:
    try:
        font_title = ImageFont.truetype(FONT_BOLD_NAME, title_size)
        font_sub = ImageFont.truetype(FONT_REG_NAME, sub_size)
    except Exception:
        font_title = ImageFont.load_default()
        font_sub = ImageFont.load_default()
    return font_title, font_sub


def lerp(a: int, b: int, t: float) -> int:
    return int(a + (b - a) * t)


def gradient_color(y: int, top: Tuple[int, int, int], mid: Tuple[int, int, int], bot: Tuple[int, int, int]) -> Tuple[int, int, int]:
    t = y / (HEIGHT - 1)
    if t <= 0.5:
        tt = t / 0.5
        r = lerp(top[0], mid[0], tt)
        g = lerp(top[1], mid[1], tt)
        b = lerp(top[2], mid[2], tt)
    else:
        tt = (t - 0.5) / 0.5
        r = lerp(mid[0], bot[0], tt)
        g = lerp(mid[1], bot[1], tt)
        b = lerp(mid[2], bot[2], tt)
    return (r, g, b)


def draw_gradient(draw: ImageDraw.ImageDraw, gradient: Tuple[Tuple[int, int, int], Tuple[int, int, int], Tuple[int, int, int]]):
    top, mid, bot = gradient
    for y in range(HEIGHT):
        draw.line([(0, y), (WIDTH, y)], fill=gradient_color(y, top, mid, bot))


def fit_text_size(draw: ImageDraw.ImageDraw, text: str, max_width: int, base_size: int, min_size: int, bold: bool = True) -> ImageFont.FreeTypeFont:
    size = base_size
    while size >= min_size:
        font, _ = load_fonts(size, 10)
        bbox = draw.textbbox((0, 0), text, font=font)
        w = bbox[2] - bbox[0]
        if w <= max_width:
            return font
        size -= 2
    # As a fallback, return minimal size font
    font, _ = load_fonts(min_size, 10)
    return font


def create_banner(title: str,
                  subtitle: str,
                  out_path: Path,
                  gradient: Optional[Tuple[Tuple[int, int, int], Tuple[int, int, int], Tuple[int, int, int]]] = None,
                  brand: str = "mindwaves.life") -> None:
    gradient = gradient or DEFAULT_GRADIENT

    img = Image.new("RGB", (WIDTH, HEIGHT), color=gradient[0])
    draw = ImageDraw.Draw(img)

    # Background gradient
    draw_gradient(draw, gradient)

    # Semi-transparent overlay for readability
    overlay = Image.new("RGBA", (WIDTH - PADDING * 2, HEIGHT - PADDING * 2), (0, 0, 0, OVERLAY_ALPHA))
    img.paste(overlay, (PADDING, PADDING), overlay)

    # Typography
    text_area_w = WIDTH - PADDING * 2 - 80
    x = PADDING + 40
    y = PADDING + 130

    # Title font auto-fit
    font_title = fit_text_size(draw, title, text_area_w, base_size=86, min_size=48)
    draw.text((x, y), title, font=font_title, fill=TEXT_COLOR)

    # Subtitle
    title_bbox = draw.textbbox((x, y), title, font=font_title)
    y_sub = title_bbox[3] + 24
    _, font_sub = load_fonts(10, 36)
    draw.text((x, y_sub), subtitle, font=font_sub, fill=SUBTEXT_COLOR)

    # Brand footer
    brand_bbox = draw.textbbox((0, 0), brand, font=font_sub)
    brand_w = brand_bbox[2] - brand_bbox[0]
    brand_h = brand_bbox[3] - brand_bbox[1]
    draw.text((WIDTH - PADDING - brand_w, HEIGHT - PADDING - brand_h), brand, font=font_sub, fill=(255, 255, 255))

    # Save optimized JPEG
    img = img.convert("RGB")
    out_path.parent.mkdir(parents=True, exist_ok=True)
    img.save(out_path, format="JPEG", quality=82, optimize=True, progressive=True)


def main():
    presets: List[Dict] = [
        {
            "slug": "home",
            "title": "MindWaves",
            "subtitle": "Inspiration • Calm • Focus",
            "filename": "og-home-1200x630.jpg",
        },
        {
            "slug": "video",
            "title": "Video Gallery",
            "subtitle": "Curated Videos for Peace and Focus",
            "filename": "og-video-gallery-1200x630.jpg",
        },
        {
            "slug": "youtube-favorites",
            "title": "YouTube Favorites",
            "subtitle": "Handpicked Chill & Study Mixes",
            "filename": "og-youtube-favorites-1200x630.jpg",
        },
        {
            "slug": "useful-resources",
            "title": "Useful Resources",
            "subtitle": "Tools, Books, and Links We Love",
            "filename": "og-useful-resources-1200x630.jpg",
        },
        {
            "slug": "about",
            "title": "About MindWaves",
            "subtitle": "Our Story and Mission",
            "filename": "og-about-1200x630.jpg",
        },
        {
            "slug": "tired",
            "title": "When You're Tired",
            "subtitle": "Gentle Support | MindWaves",
            "filename": "og-tired-1200x630.jpg",
        },
        {
            "slug": "articles",
            "title": "Articles",
            "subtitle": "Psychology notes, thoughts & stories",
            "filename": "og-articles-1200x630.jpg",
        },
    ]

    for p in presets:
        out_path = OUT_DIR / p["filename"]
        create_banner(
            title=p["title"],
            subtitle=p["subtitle"],
            out_path=out_path,
            gradient=DEFAULT_GRADIENT,
        )
        print(f"Saved: {out_path} at {datetime.now(UTC).isoformat()}")


if __name__ == "__main__":
    main()
