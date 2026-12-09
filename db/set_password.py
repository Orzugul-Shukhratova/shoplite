"""Set a new password for an existing account (e.g. the seeded admin before
a public deployment). The password is read without echo and stored only as
a scrypt hash, like registration does.

Usage (run from the project root):
    python db/set_password.py admin@shoplite.test
"""
import getpass
import sys

import psycopg
from werkzeug.security import generate_password_hash

from migrate import get_direct_url

sys.path.insert(0, str(__import__("pathlib").Path(__file__).resolve().parent.parent))
from app.validation import validate_registration  # noqa: E402  same password rules as sign-up


def main() -> None:
    if len(sys.argv) != 2:
        sys.exit("usage: python db/set_password.py EMAIL")
    email = sys.argv[1].strip().lower()

    password = getpass.getpass("New password: ")
    if password != getpass.getpass("Repeat it: "):
        sys.exit("Passwords do not match.")
    error = validate_registration({"name": "xx", "email": email, "password": password}).get("password")
    if error:
        sys.exit(error)

    with psycopg.connect(get_direct_url()) as conn:
        updated = conn.execute(
            "UPDATE users SET password_hash = %s WHERE email = %s",
            (generate_password_hash(password), email),
        ).rowcount
        conn.commit()
    sys.exit(f"Password updated for {email}." if updated else f"No account with email {email}.")


if __name__ == "__main__":
    main()
