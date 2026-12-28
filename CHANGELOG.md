# Changelog

## 0.6.0

- **Family Kitchen is its own app in the sidebar**, with Dinners, Groceries, Recipes and Ingredients. The dashboard cards still work.
- **Every recipe field can be edited where it stands**: name, description, list, meal, effort, main ingredient, servings, time,
  source, nutrition, ingredients, steps and notes. Each change can be undone from the message that follows it.
- Recipes as a table or a gallery, with filters, sorting, and changes to several recipes at once. Meals and main ingredients can have new names.
- Changing the wording of an ingredient changes what is bought for it. When the amount can't be worked out, it asks.
- Start a new recipe, or delete one. The last 30 deleted recipes can be brought back.
- **Ingredients**: change aisles, package sizes and what is always kept. Changing the unit converts every recipe that uses it.
- **AI apps can act on your word**: pick, move, carry over and settle dinners, start a week, make a Favorite, and approve the exact list
  you were shown. Who asked and what they said is written down on the Dinners page.
- AI apps can use meal categories the family has added, but can't add their own.

## 0.5.0

- Choices: an ingredient can have more than one version, such as beef or venison, or canned or homemade beans. Pick one
  for a dinner, or half and half, and the shopping list follows. With nothing picked, the usual one is bought.
- Make a choice yourself: add an ingredient and say what it can be used instead of. **Edit amounts** sets the usual one.
- A choice with no usual version and nothing picked blocks approval, so it can't quietly be left off the list.
- **Bulk**, a third list beside Favorites and To try, for recipes taken in from cookbooks, photos and screenshots.
- **Extra shopping** on the Groceries page: a list for recipes outside the week's plan, such as a party. It has its own ticks,
  approval and cart check, and leaves the week's list alone. **Done, clear this list** keeps it so it can be used again.
- AI apps can add choices to recipes, suggest a version with a dinner, and put recipes in Bulk. They can
  work out what recipes would take to shop for, and check a cart against the extra list.

## 0.4.0

- AI apps can read the week's dinners, recipes, ingredients and the approved list.
- With **Let AI apps make changes** on (it starts off), they can add and correct recipes, suggest dinners and report the
  store cart. Picking dinners, approving the list, deleting recipes and choosing Favorites stay with people.
- Recipes added or changed by an AI app are marked until someone has looked at them, and can be undone or removed.
- The Groceries page checks the reported cart against the approved list: too little, too much, missing, replaced, or not
  on the list. The size that was in the cart can be kept for later weeks.
- **Look at next week** on the Dinners page, once there are ideas for it.

## 0.3.0

- Ingredients that a recipe lists but the shopping list doesn't know about are pointed out, with **Add it** and **Not
  needed**. Ingredients can be added to and taken off any recipe, new ones included.
- **Check before you shop** on the Groceries page, for the dinners you picked.
- Photos: add one to a recipe from a phone or computer. They show on the recipe, on the picked dinner and in the list, and are
  kept in Home Assistant's own picture storage, so its backups include them.
- Picked dinners can be shown on the family calendar, such as Family Hub's. Off until you choose a list.
- A second message inside an open recipe shows again (it could be lost after the recipe refreshed).

## 0.2.2

- A page left open, such as on a wall screen, recovers by itself after Home Assistant or the integration restarts.

## 0.2.1

- Recipes can hold a description, the full ingredient wording and parts such as "For the dough". **Add recipe text from a
  file** on the Recipes page fills them in without touching amounts, dinners or approvals.
- Text on picked dinners and buttons is black or white, whichever reads better on the theme's color.

## 0.2.0

Recipes, dinners and groceries: three dashboard cards, the shopping rules, list approval, amount checks, and loading
and saving everything as one file. AI apps still only get `check_connection`.

## 0.1.0

Connection test. One read-only tool, `check_connection`, in its own tool set at `/api/mcp/family_kitchen`.
