"""Constants for Family Kitchen."""

DOMAIN = "family_kitchen"
NAME = "Family Kitchen"

# The tool set's ID is also the last part of its address: /api/mcp/family_kitchen
LLM_API_ID = DOMAIN

CONF_CODE = "connection_code"
CONF_CALENDAR = "calendar_list"
CONF_MEAL_ROW = "meal_row"
DEFAULT_MEAL_ROW = 3
CONF_AI_CHANGES = "ai_changes"
CODE_LENGTH = 6
# No 0/O, 1/I/L: the code is compared by eye.
CODE_ALPHABET = "ABCDEFGHJKMNPQRSTUVWXYZ23456789"
