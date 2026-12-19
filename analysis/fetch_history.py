"""Fetch the pinned NTES archive to a local directory outside the repository."""

import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from datetime import date, timedelta
from pathlib import Path

REVISION = "a91fd8b303ddb1540d849fc83e29e2170fc224f5"
BASE = f"https://huggingface.co/datasets/pjay-in/indian-railways-delays/resolve/{REVISION}"
DAYS = [date(2026, 10, 10) + timedelta(days=i) for i in range(70) if i not in (16, 17)]


def download(root, day):
    target = root / f"{day}.parquet"
    if target.exists():
        return
    temp = target.with_suffix(".part")
    subprocess.run(
        [
            "curl",
            "-fsSL",
            "--retry",
            "3",
            "--max-time",
            "120",
            f"{BASE}/data/{day:%Y/%m}/{target.name}",
            "-o",
            str(temp),
        ],
        check=True,
    )
    temp.replace(target)


if __name__ == "__main__":
    directory = Path(sys.argv[1])
    directory.mkdir(parents=True, exist_ok=True)
    with ThreadPoolExecutor(4) as pool:
        list(pool.map(lambda day: download(directory, day), DAYS))
