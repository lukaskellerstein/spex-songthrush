"""One-shot: create the signing key pair into the shared volume."""

from pathlib import Path

from common.auth import write_keys
from common.config import load_settings

if __name__ == "__main__":
    settings = load_settings("identity")
    write_keys(Path(settings.keys_dir), Path(settings.private_keys_dir))
