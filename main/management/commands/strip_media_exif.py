import os
import sys
import concurrent.futures
from pathlib import Path
from io import BytesIO
from typing import Iterable, Tuple

from django.core.management.base import BaseCommand, CommandParser
from django.conf import settings

try:
    from PIL import Image
except Exception as e:  # pragma: no cover
    Image = None


IMAGE_EXTS = {".jpg", ".jpeg", ".png", ".webp"}


def iter_image_files(root: Path, exts: Iterable[str]) -> Iterable[Path]:
    exts_lower = {e.lower() if e.startswith(".") else f".{e.lower()}" for e in exts}
    for path in root.rglob("*"):
        if path.is_file() and path.suffix.lower() in exts_lower:
            yield path


def strip_file_metadata(path: Path) -> Tuple[Path, bool, str]:
    if Image is None:
        return path, False, "Pillow not available"
    try:
        with Image.open(path) as img:
            fmt = (img.format or path.suffix.replace(".", "")).upper()
            # Recreate image without metadata
            out = BytesIO()
            save_kwargs = {}
            out_img = img
            # Ensure RGB for JPEG
            if fmt in ("JPEG", "JPG") and img.mode in ("RGBA", "P"):
                out_img = img.convert("RGB")
                save_kwargs.update({"optimize": True, "quality": 90})
            elif fmt == "WEBP":
                save_kwargs.update({"method": 6, "quality": 90})
            else:
                out_img = img.copy()
            # Drop metadata explicitly when possible
            if fmt in ("JPEG", "JPG"):
                save_kwargs["exif"] = b""  # clear EXIF
            out_img.save(out, format=fmt, **save_kwargs)
            data = out.getvalue()
        # Write back if different size (heuristic) or always overwrite
        with open(path, "wb") as f:
            f.write(data)
        return path, True, "ok"
    except Exception as e:  # pragma: no cover
        return path, False, str(e)


class Command(BaseCommand):
    help = "Strip EXIF/metadata from all images under MEDIA_ROOT."

    def add_arguments(self, parser: CommandParser) -> None:
        parser.add_argument(
            "--extensions",
            nargs="*",
            default=sorted(IMAGE_EXTS),
            help="File extensions to include (default: jpg jpeg png webp)",
        )
        parser.add_argument(
            "--workers",
            type=int,
            default=max(1, (os.cpu_count() or 2) // 2),
            help="Number of worker threads (default: half of CPU cores)",
        )
        parser.add_argument(
            "--dry-run",
            action="store_true",
            help="Only list files that would be processed without modifying them",
        )

    def handle(self, *args, **options):
        media_root = getattr(settings, "MEDIA_ROOT", None)
        if not media_root:
            self.stderr.write("MEDIA_ROOT is not configured")
            sys.exit(1)
        root = Path(media_root)
        if not root.exists():
            self.stderr.write(f"MEDIA_ROOT does not exist: {root}")
            sys.exit(1)

        exts = options["extensions"]
        workers = options["workers"]
        dry_run = options["dry_run"]

        files = list(iter_image_files(root, exts))
        self.stdout.write(f"Found {len(files)} image files to process under {root}")

        if dry_run:
            for p in files:
                self.stdout.write(f"DRY-RUN: {p}")
            self.stdout.write("Dry-run complete")
            return

        ok = 0
        failed = 0
        with concurrent.futures.ThreadPoolExecutor(max_workers=workers) as ex:
            for path, success, msg in ex.map(strip_file_metadata, files):
                if success:
                    ok += 1
                    self.stdout.write(f"OK: {path}")
                else:
                    failed += 1
                    self.stderr.write(f"FAIL: {path} -> {msg}")

        self.stdout.write(self.style.SUCCESS(
            f"Completed. Processed: {ok}, Failed: {failed}, Total: {len(files)}"
        ))
