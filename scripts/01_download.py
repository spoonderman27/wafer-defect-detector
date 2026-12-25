"""Download the public WM-811K file into data/raw and record its SHA-256. No login is needed."""
import hashlib
import os
import shutil
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
RAW = ROOT / "data" / "raw"
KNOWN = "1d04fccb3dd3176b276878b926b20fead7e077c5751e4d353ea9741a5e7b5c65"  # the file that this project was built with
os.environ["KAGGLEHUB_CACHE"] = str(RAW / "kaggle_cache")


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for block in iter(lambda: f.read(1 << 22), b""):
            h.update(block)
    return h.hexdigest()


def main() -> None:
    target = RAW / "LSWMD.pkl"
    RAW.mkdir(parents=True, exist_ok=True)
    if not target.exists():
        import kagglehub

        folder = Path(kagglehub.dataset_download("qingyi/wm811k-wafer-map"))
        found = list(folder.rglob("LSWMD.pkl"))
        if not found:
            sys.exit(f"LSWMD.pkl was not in the download: {folder}")
        shutil.move(str(found[0]), target)
        shutil.rmtree(RAW / "kaggle_cache", ignore_errors=True)
    digest = sha256(target)
    (RAW / "LSWMD.sha256").write_text(f"{digest}  LSWMD.pkl\n", encoding="utf-8")
    print(f"{target}  {target.stat().st_size / 1e9:.2f} GB  sha256 {digest}")
    if digest != KNOWN:
        sys.exit("This is not the same file that this project was built with. The next scripts may give other numbers.")


if __name__ == "__main__":
    main()
