"""« I forgot the code »: switches the code of Admin off, from the NAS (ADR-0049).

    sudo docker exec kids-tada-backend python -m app.admin_code_off

It works at once, without a restart. Whoever can run this administers the NAS, so nothing is asked.
"""
import sys

from app.db.session import SessionLocal, init_db
from app.services import admin_code


def main() -> int:
    init_db()
    with SessionLocal() as db:
        was_on = admin_code.switch_off(db)
    print("The code is off: Admin opens without it. Choose a new one in Admin, Système, Réglages."
          if was_on else "There was no code: Admin already opens without one.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
