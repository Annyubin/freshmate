"""Build a clean, runnable single-folder FreshMate archive for a private team drive."""

import argparse
import os
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile

HERE = Path(__file__).resolve().parents[1]
ROOT_NAME = "FreshMate"
PROJECT_FILES = (
    ".env.example", ".gitignore", "index.html",
    "package.json", "package-lock.json", "README.md", "PIPELINE_INTEGRATION.md", "TEAM_HANDOFF.md", "requirements.txt",
    "tsconfig.json", "vite.config.ts",
)
PROJECT_DIRS = ("src", "public", "scripts", "model", "tests", "초기재고")


def files_under(root: Path, name: str):
    folder = root / name
    if not folder.is_dir():
        raise FileNotFoundError(folder)
    return sorted(path for path in folder.rglob("*") if path.is_file()
                  and "__pycache__" not in path.parts and path.suffix not in (".pyc", ".pyo")
                  and not path.name.startswith("~$"))


def add_file(archive: ZipFile, root: Path, path: Path, prefix: str):
    if not path.is_file():
        raise FileNotFoundError(path)
    archive.write(path, f"{prefix}/{path.relative_to(root).as_posix()}")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", type=Path, default=HERE / "release/FreshMate-team-share.zip")
    parser.add_argument("--include-env", action="store_true", help="Include the private API key in the archive")
    args = parser.parse_args()
    target = args.output.resolve()
    if not (HERE / "model/SCM_Project/finalmodel.py").is_file():
        raise FileNotFoundError("Bundled model is missing. Keep model/ inside the FreshMate project.")
    target.parent.mkdir(parents=True, exist_ok=True)
    temporary = target.with_suffix(target.suffix + ".tmp")
    try:
        with ZipFile(temporary, "w", compression=ZIP_DEFLATED, compresslevel=6) as archive:
            for name in PROJECT_FILES:
                add_file(archive, HERE, HERE / name, ROOT_NAME)
            for name in PROJECT_DIRS:
                for path in files_under(HERE, name):
                    add_file(archive, HERE, path, ROOT_NAME)
            if args.include_env:
                env_path = HERE / ".env"
                if not env_path.is_file():
                    raise FileNotFoundError(env_path)
                lines = [line for line in env_path.read_text(encoding="utf-8-sig").splitlines()
                         if not line.strip().startswith("SCM_SOURCE_DIR=")]
                lines.append("SCM_SOURCE_DIR=./model")
                archive.writestr(f"{ROOT_NAME}/.env", "\n".join(lines) + "\n")
        os.replace(temporary, target)
    finally:
        temporary.unlink(missing_ok=True)
    with ZipFile(target) as archive:
        file_count = len(archive.namelist())
    print(f"Created {target.name}: {target.stat().st_size / 1024 / 1024:.1f} MB, {file_count} files")


if __name__ == "__main__":
    main()
