import hashlib
import zipfile
from pathlib import Path
from shutil import copyfileobj
from urllib.request import urlopen

BEIJING_DIR = Path("bj_data")
BEIJING_URL = "https://github.com/astep-aau/data/releases/download/v1.0.0"
BEIJING_CHECKSUMS = {
    "map.zip": "b907f2ed30e97631d4094973b80dbd6e5232ed2959b7cfcd66de746246367a80",
    "traj_train_20.csv": "344e9228cc795bf0574a6efd71d0a4169d38493519261bf0f584d6a167944b2e",
    "traj_train_40.csv": "8674243e521c00d5f1abaa022371344b04caab2da925251b80b4cb7768d5c02b",
    "traj_train_60.csv": "fb527d53ade3b137e05b3c86a4ede557392b13077fb5de95cc9d7a88e598ec25",
    "traj_train_80.csv": "791098d000a669333b5258581d154698f8fcebc930fdd7c439fc9b13dad72fa8",
    "traj_train_100.csv": "f3fa81b87fcbd0804e51f71bcf56cb2182433cc7ab4a96abb3b49214e542b82b",
    "traj_valid.csv": "aa8da7768d80ab3b72da2729f4fd73b24f4f1862c9df161d0740b32a7efa0387",
    "traj_test.csv": "2286d1933f6f84a6f49f1584e3b968eef7841d068afdfab770f2f64fd41dcbe6",
}

PORTO_DIR = Path("porto_data")
PORTO_URL = "https://github.com/astep-aau/Database/releases/download/porto-v1.0.0/porto.zip"
PORTO_SHA256 = "d7915ba3389bb09ee3765b57289efee745df03246bb395e957169644bf1d0468"


def checksum(path):
    with path.open("rb") as file:
        return hashlib.file_digest(file, "sha256").hexdigest()


def download_file(url, path, expected_checksum):
    if path.exists() and checksum(path) == expected_checksum:
        return

    print(f"Downloading {path.name}...", flush=True)
    path.parent.mkdir(exist_ok=True)
    temporary = path.with_suffix(path.suffix + ".part")
    try:
        with urlopen(url, timeout=60) as response, temporary.open("wb") as file:
            copyfileobj(response, file, length=1024 * 1024)
        if checksum(temporary) != expected_checksum:
            raise ValueError(f"Checksum mismatch for {path.name}")
        temporary.replace(path)
    finally:
        temporary.unlink(missing_ok=True)


def download_beijing():
    for name, expected in BEIJING_CHECKSUMS.items():
        download_file(f"{BEIJING_URL}/{name}", BEIJING_DIR / name, expected)

    print("Extracting map...")
    with zipfile.ZipFile(BEIJING_DIR / "map.zip") as archive:
        archive.extractall(BEIJING_DIR)


def download_porto():
    path = PORTO_DIR / "porto.zip"
    download_file(PORTO_URL, path, PORTO_SHA256)
    return path
