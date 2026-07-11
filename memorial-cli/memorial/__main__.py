# memorial-cli/memorial/__main__.py
from .storage import init_db, is_empty, insert_item
from .seed import SEED_ITEMS
from .app import MemorialApp


def main() -> None:
    init_db()
    if is_empty():
        for item in SEED_ITEMS:
            insert_item(item)
    app = MemorialApp()
    app.run()


if __name__ == "__main__":
    main()
