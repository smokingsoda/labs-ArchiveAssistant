# memorial-cli/memorial/__main__.py
import sys

from .app import MemorialApp
from .fetch import run_fetch
from .pending_storage import init_pending_db
from .seed import SEED_ITEMS
from .storage import init_db, insert_item, is_empty


def main() -> None:
    init_db()
    init_pending_db()

    if len(sys.argv) > 1 and sys.argv[1] == "fetch":
        print(run_fetch())
        return

    if is_empty():
        for item in SEED_ITEMS:
            insert_item(item)

    app = MemorialApp()
    app.run()


if __name__ == "__main__":
    main()
