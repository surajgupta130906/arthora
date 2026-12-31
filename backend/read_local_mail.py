"""Show one local development code to the person running the backend."""

import argparse
import hashlib
from pathlib import Path
from time import time


def read(email, purpose):
    key = hashlib.sha256(email.strip().lower().encode()).hexdigest()
    path = Path(__file__).resolve().parent / ".auth-local" / f"{key}-{purpose}.txt"
    if not path.is_file() or time() - path.stat().st_mtime >= 600:
        raise FileNotFoundError("No recent local code. Request another code and check your email address.")
    return path.read_text().strip()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("purpose", choices=("verify", "reset"))
    parser.add_argument("email")
    args = parser.parse_args()
    try:
        print(read(args.email, args.purpose))
    except FileNotFoundError as exc:
        parser.error(str(exc))
