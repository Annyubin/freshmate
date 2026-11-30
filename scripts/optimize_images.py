"""Shrink site images to WebP (bandwidth). Originals are kept in assets_src/ (not served).

Run: python scripts/optimize_images.py
"""
from pathlib import Path

from PIL import Image, ImageSequence

ROOT = Path(__file__).resolve().parents[1]
JOBS = [("public/category-photos", 480), ("public/characters", 360)]


def convert(src: Path, dest: Path, width: int):
    with Image.open(src) as image:
        if getattr(image, "is_animated", False):
            frames, durations = [], []
            for frame in ImageSequence.Iterator(image):
                frame = frame.convert("RGBA")
                frame.thumbnail((width, width * 4))
                frames.append(frame)
                durations.append(frame.info.get("duration", image.info.get("duration", 80)))
            frames[0].save(dest, "WEBP", save_all=True, append_images=frames[1:], duration=durations,
                           loop=image.info.get("loop", 0), quality=78, method=6)
        else:
            image = image.convert("RGBA")
            image.thumbnail((width, width * 4))
            image.save(dest, "WEBP", quality=80, method=6)


def main():
    for folder, width in JOBS:
        source_dir = ROOT / "assets_src" / Path(folder).name
        source_dir.mkdir(parents=True, exist_ok=True)
        public = ROOT / folder
        for path in sorted(public.iterdir()):
            if path.suffix.lower() in {".png", ".gif", ".jpg", ".jpeg"}:
                path.replace(source_dir / path.name)  # keep the original outside public/
        for path in sorted(source_dir.iterdir()):
            dest = public / (path.stem + ".webp")
            convert(path, dest, width)
            print(f"{path.name}: {path.stat().st_size // 1024} KB -> {dest.stat().st_size // 1024} KB")


if __name__ == "__main__":
    main()
