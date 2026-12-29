# Browser and end-to-end tests

These are the suites that were run by hand before each release up to 0.7.1. They are saved here as they were, so they aren't lost.
**They don't run from a fresh clone yet.**

## What they cover

| File | Checks |
|---|---|
| `app_test.py` | The sidebar app: editing fields, undo, bulk edits, ingredients, the trash |
| `drag_test.py` | Dinners: a click reads, hold and drag plans, with a mouse, on a phone and on a wall touchscreen |
| `ideas_test.py` | Photos on the dinner ideas at four screen sizes |
| `cheese_test.py` | One block when a cheese is needed in several forms |
| `choice_test.py` | Either/or ingredients (beef, venison, half and half) and the Bulk list |
| `extra_test.py` | The extra shopping list |
| `photos_test.py` | Adding, changing and removing recipe photos |
| `duet_test.py`, `act_test.py` | An AI app over the real MCP address: a whole week, acting on the family's word, and everything it must not do |
| `add_test.py`, `fix_test.py`, `keep_test.py`, `merge_test.py` | Adding and correcting recipes, and merging a new kitchen file |
| `between_test.py`, `reload_test.py` | Pages between an update and a restart, and new pages after a reload |
| `scroll_test.py` | Every tab scrolls on a phone, a computer and a wall screen |
| `live_bridge.py` | Dinners sent to the family calendar |
| `live_kitchen.py` | Sets up the throwaway Home Assistant: users, the integration, the kitchen file, and one real week compared with a list worked out by hand |

`start.sh` wipes and starts the throwaway Home Assistant and runs `live_kitchen.py`. `at.sh` runs one suite with the system Python.
`shots.py` signs a browser in. `tour.py` takes a screenshot of every tab.

## What they need, and what is missing

- A throwaway Home Assistant in a virtual environment at `/home/claude/ha`, with its config in `/home/claude/cfg` and this
  integration linked into it. **Never point these at a real house**: they wipe storage and create users.
- Playwright for Python, and Chrome at `/usr/bin/google-chrome`.
- A kitchen file at `/tmp/merged.json` and recipe photos in `ph/`. **Neither is in this repository**, because they hold a
  family's own recipes. Several suites name recipes from that file.
- The paths above are written into the files.

## To do

1. Add a small made-up kitchen file and a few stock photos, and change the suites to use them.
2. Take the paths from the environment.
3. Run them in GitHub Actions with `pytest`, `ruff` and hassfest.
