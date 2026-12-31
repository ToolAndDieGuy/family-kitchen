# Family Kitchen

The family's recipes, weekly dinners and shopping list, kept in Home Assistant and shown on your dashboards. It works
alongside any dashboard, Family Hub included, and needs no other service.

- **Dinners**: up to three options a day by effort. Tap one to pick it, swap it, move it to next week, or mark it
  cooked and rate it.
- **Prices**: what the week comes to as you plan it, what each recipe costs, and the cheapest packages that cover the list. Prices are
  looked up by an AI app or typed in, and each keeps its date.
- **Brands**: one usual brand, and another for any ingredient you choose.
- **Half, Whole or Double**, and a leftovers night when a dinner makes enough for two.
- **Cook it**: one step at a time in large type, with that step's ingredients standing out.
- **Pin**: a pinned recipe comes back when Home Assistant is reopened on that phone, and keeps its screen on.
- **Groceries**: worked out from the dinners you picked, in whole packages, less what is in the house. Open a line to
  see which recipe needs it and in what words. Approving freezes the list, and any later change is shown.
- **Extra shopping**: a separate list for recipes outside the week's plan, with its own approval. Leave a recipe's servings
  empty to buy its whole amount.
- **Choices**: beef, venison or half of each. A recipe can hold several versions of an ingredient, and the list buys what
  you pick for that dinner.
- **Recipes**: search by name or ingredient, read, plan, correct amounts, and add or remove ingredients.
- **Photos**: add one from a phone or computer with **Add a photo** on a recipe. Home Assistant stores them.
- **Family calendar** (optional): picked dinners appear on Family Hub's calendar.

## What it checks

- A picked dinner with no recipe, servings, ingredients, amount or package size blocks approval.
- An approval only covers the list that was on the screen.
- The stored amount is compared with the recipe's own wording, and with other recipes that use the same ingredient.
- An ingredient in the recipe's own list that no shopping line covers is pointed out, on the recipe and before you shop.
- A dinner moved to next week is never bought twice.
- A cheese that dinners need in several forms (grated and shredded) is bought as one block.

## In Home Assistant

| Entity | What it says |
|---|---|
| Dinner tonight, Dinner tomorrow | The dinner, with its photo. Attributes: each dinner with its ID, time, servings and rating, what has to thaw, and when to start |
| Start dinner by | A time, from the recipe's own time and your dinner time |
| Groceries this week | What the list costs, and how many things have no price or an old one |
| Prices to look up, Brands to choose | How many ingredients are waiting |
| Groceries (to-do) | The week's list, to read |
| Dinners (calendar) | Every picked dinner, at dinner time |
| Activity (event) | Dinner picked, dinner cooked, list approved, cart reported, prices recorded, week started |

What has to thaw is every *Meat* ingredient that is always kept or already in the house.

Two actions: `family_kitchen.mark_cooked` (with an optional rating) and `family_kitchen.carry_over`. Without a dinner's ID they apply to
everything picked for that day. [`examples/dinner_reminders.yaml`](examples/dinner_reminders.yaml) has quiet phone messages built on them: did we
cook it and how was it, what to take out of the freezer, and when to start.

The dinner time, the usual brand, how much you eat and how long a price is good for are under the gear in the app.

## Show dinners on the family calendar

Go to **Settings → Devices & services → Family Kitchen → Configure** and choose the meal plan list. For
[Family Hub](https://github.com/JVarhol/HA-Family-Hub) that is *Family Meal Plan*, with dinner in row 3 (Breakfast,
Lunch, Dinner). Its Week view shows meals; for Month view, turn meals on in the calendar's own settings.

It goes one way. Change dinners in Family Kitchen, and the calendar follows. Meals typed on the calendar are never
changed, and a day that already has a dinner there keeps it. Clearing the list removes only what was sent.

## AI apps

An app such as Claude connects at `/api/mcp/family_kitchen`. At first it can only read: the week's dinners, recipes,
ingredients and the approved list. Turn on **Let AI apps make changes** under **Settings → Devices & services → Family
Kitchen → Configure** and it can also:

- **Add a recipe**, to "To try" or "Bulk", never to Favorites. Home Assistant turns the recipe's wording into shopping amounts where it can,
  and says what doesn't add up.
- **Correct a recipe.** You see what changed and can undo it.
- **Suggest dinners**, up to three options a day. Dinners you picked are left alone.
- **Look up sizes and prices.** It's told what to look up, the most useful first and new ingredients ahead of old ones, and saves what the store's pages say. Home Assistant converts
  the sizes, dates them and chooses the packages. A price is looked up again after 30 days.
- **Report the store cart.** It passes on the products, sizes, prices and counts from the store's page. Home Assistant works out
  what is short, missing, too much or replaced, and shows it on the Groceries page.

When someone in the family tells it to, it can also **pick, move and settle dinners**, **start a week**, **make a recipe a Favorite**,
**change a brand** and **approve a list**. It has to say who asked and what they said, which is kept at the bottom of the Dinners page and shown with the
approval. Home Assistant can't check that someone really said it, so look there if something surprises you. An approval covers only the
exact list the app was given: if the list changes, it has to be approved again.

It has no tool to delete a recipe, tick off the pantry or control a device. The shopping list is only given out while an approval stands.
New and changed recipes are marked until someone taps **Looks right**.

Home Assistant requires an administrator login for that address, so give the app its own user. The limits above are those
of this address, not of the login: keep that login for this connection only. Deleting the user cuts the app off at once.

## Requirements

- Home Assistant 2026.12.2 or newer
- A public HTTPS address for cloud apps, such as Nabu Casa remote access

## Install

**From the Marketplace:** go to Settings → Marketplace → ⋮ → Custom repositories, add this repository as an
*Integration*, install **Family Kitchen**, and restart.

**By hand:** copy `custom_components/family_kitchen` into `/config/custom_components/`, then restart.

Then go to **Settings → Devices & services → Add integration → Family Kitchen**.

## Open it

**Family Kitchen** appears in the sidebar. On Dinners, click a dinner to read it, and hold and drag it to put it on a day. Elsewhere, click a field to change it: it saves when you leave it, and you can undo from the message
that follows. Everyone who can log in to Home Assistant can edit. An empty kitchen asks an administrator for a kitchen file.

To hide it from the sidebar, use Home Assistant's own sidebar settings.

## On a dashboard

To put the pages on a dashboard as well, such as a wall screen, give it one view per page, of the type *Panel (single card)*,
with one of these cards:

```yaml
type: custom:family-kitchen-dinners-card
type: custom:family-kitchen-groceries-card
type: custom:family-kitchen-recipes-card
```

**Save a copy of everything** on the Recipes page makes the
same kind of file, so nothing is locked in. Removing the integration deletes its data: save a copy first.

## Connect Claude

1. **Make a user for it.** In Home Assistant, go to Settings → People → Add person. Name it Claude, allow it to log in,
   and turn on Administrator. Use a new password.
2. **Turn on the MCP server.** Go to Settings → System → AI. If the Model Context Protocol card has an Enable button,
   select it.
3. **Copy the address.** On the same page, under Individual URLs, copy the one for **Family Kitchen**. Don't use the
   main URL, which offers every tool set. The address must start with your public one, for example
   `https://<your-id>.ui.nabu.casa/api/mcp/family_kitchen`.
4. **Add it to Claude.** On Claude's connectors page, choose Add → Add custom connector. Name it Family Kitchen, paste
   the address, and use "Sign in now" with "Use Claude's published identity".
5. **Connect.** Use a private browser window, or sign out of Home Assistant first, and log in as the **Claude** user.
   Otherwise the connector is tied to your own account.

## Test it

Ask: *Check the Family Kitchen connection and tell me the code.*

Compare the answer with **Connection code** on the Family Kitchen device. **Last read by an AI app** shows when it was
read, and its attributes show the user, which should be Claude.

## Develop

`python -m pytest tests` checks the rules: shopping, prices, brands and scaling. `tests/e2e` starts a throwaway Home Assistant with a small made-up kitchen and
checks the pages, the AI tools, the entities and the reminders. See [tests/e2e/README.md](tests/e2e/README.md). Never point either at a real house.
