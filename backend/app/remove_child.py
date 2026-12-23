"""Takes a child off the screens from the NAS, for a household that locked it in Admin
(CHILD_DELETION_ONLY_ON_NAS=true, ADR-0078).

    python -m app.remove_child            the children, with their ids
    python -m app.remove_child child1     asks for the name, then removes them

Run through `scripts/remove-child.sh`, which also restarts the backend: the running one has the
children in memory. Like in Admin, nothing is erased: « Remettre » brings the child back.
"""
import sys

from app.db.session import SessionLocal
from app.models import HouseholdChild
from app.services import household


def main(args: list[str]) -> int:
    with SessionLocal() as db:
        if not args:
            for child in household.children(db):
                print(f"{child.id}: {child.name}")
            return 0
        child = db.get(HouseholdChild, args[0])
        if child is None or child.removed_at is not None:
            print(f"No child {args[0]}. Without a name, this command lists them.")
            return 2
        try:
            typed = input(f'Type the name "{child.name}" to remove this child from every screen: ')
        except EOFError:
            typed = ""
        if not household.same_name(typed, child.name):
            print("Not the same name: nothing was changed.")
            return 1
        household.remove_child(db, child)
        print("Removed. Coins and history are kept: Admin, Système, Enfants, Enfants retirés brings the child back.")
        return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
