# End-to-end tests

These run from a fresh clone, on a throwaway Home Assistant with a small made-up kitchen (`made_up.py`). **Never point them at a real
house**: they create users and replace the kitchen's data.

```bash
pip install "homeassistant==2026.12.3" pyyaml aiohttp playwright && playwright install chromium
bash tests/e2e/start.sh                       # starts Home Assistant on port 8123, in /tmp/family_kitchen_test
export NO_PROXY=localhost,127.0.0.1
python tests/e2e/prices_and_entities.py       # sizes, brands, prices, Half and Double, entities, actions, and the AI tools over MCP
python tests/e2e/reminders.py                 # examples/dinner_reminders.yaml, with two pretend phones
python tests/e2e/pages.py                     # every page in a browser, at computer, phone and wall size
python tests/e2e/pinning.py                   # a pinned recipe on a phone, as https and as plain http
kill "$(cat /tmp/family_kitchen_test/pid)"
```

| Setting | What it's for |
|---|---|
| `FAMILY_KITCHEN_TEST_DIR` | Where the throwaway Home Assistant lives. Wiped by `start.sh`. Default `/tmp/family_kitchen_test` |
| `HASS` | The `hass` command, if it isn't on the path |
| `TZ` | The house's time zone. Default `America/Detroit` |
| `FAMILY_KITCHEN_SHOTS` | A folder for screenshots |
| `FAMILY_KITCHEN_CHROME` | A browser to use instead of Playwright's own |

On GitHub, **Checks** runs the rules, ruff and hassfest on every push. **End to end** is started by hand from the Actions tab, and keeps the
screenshots.

The timed reminder is only waited for between 7 AM and 8 PM in the house's time zone. Outside that, it's set off by hand.
