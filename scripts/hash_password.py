"""Create a password hash for the login: python scripts/hash_password.py"""

import getpass
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from planwerk.auth import hash_password  # noqa: E402

pwd = getpass.getpass("Passwort: ")
if pwd != getpass.getpass("Passwort wiederholen: "):
    raise SystemExit("Die Passwörter stimmen nicht überein.")
print('\npassword_hash = "' + hash_password(pwd) + '"')
