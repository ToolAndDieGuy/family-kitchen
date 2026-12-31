# Changelog

## 0.8.7

Reloading the integration is enough for this one. Home Assistant doesn't have to restart.

- **A pinned recipe also comes back when a button on the phone's home screen opens a dashboard**, not only the first page. Once you're in, tapping a dashboard
  still opens it, and a link to one view of a dashboard still opens that view.

## 0.8.6

Reloading the integration is enough for this one. Home Assistant doesn't have to restart.

- **A pinned recipe also stays open when you leave the phone app and come back.** The Android app can go to its first view each time, without starting over,
  and only a full start went back to the recipe.

## 0.8.5

Reloading the integration is enough for this one. Home Assistant doesn't have to restart.

- **A pinned recipe stays open when your first page is a dashboard of your own.** That dashboard finished loading a moment later and took the page back.

## 0.8.4

Reloading the integration is enough for this one. Home Assistant doesn't have to restart.

- **A pinned recipe comes back in more cases**: when the phone app starts on a dashboard you chose as the first page, and when the app goes to its first view
  by itself right after opening. Tapping anything still takes you where you tap.

## 0.8.3

Reloading the integration is enough for this one. Home Assistant doesn't have to restart.

- **Pin a recipe on your phone.** **Pin** is on every recipe, on a dinner opened from the week, and in the cook view. When Home Assistant starts over after
  the phone was locked, it goes back to the pinned recipe, at the same step and in the size you're making. It's kept on that device only.
  It lets go when you unpin it, when the dinner is marked cooked, or 12 hours later. A link from a notification still opens its own page.
- **The screen stays on while a recipe is pinned**, and in the cook view, now also where Home Assistant is opened over plain http. There, a silent video
  does it, and some phones start it at the first touch. After two hours without a touch the screen may turn off again.
- The cook view is still there, full screen, after the phone was locked for five minutes.

## 0.8.2

Restart Home Assistant after this one.

- **The same package is only kept once.** "5 lb" and "5 lbs" of the same product are one bag. Doubles already on file are put together when Home Assistant starts, with the newest price.
- Cream and milk by the "Pint" or "Quart", or in plain ounces, are read. So is a garlic sleeve written as "3 x 1 head".

## 0.8.1

Restart Home Assistant after this one. Sizes already on file that couldn't be counted are read again when it starts, so nothing has to be looked up twice.

- **More sizes can be counted.** Spices by the ounce, garlic by the sleeve or the pound, parsley by the bunch, lemons by the bag, and butter by the stick or half stick.
  What's worked out from a usual weight is marked as an estimate, and an amount you type in goes before it.
- **Loose produce counts as looked up.** What the store sells without a brand is bought along with the usual brand, so its price is used and it leaves the queue.
  It doesn't replace a brand you chose.
- **AI apps** are told every night which sizes still can't be counted. Sending the same product again with a clearer size corrects it instead of adding a second one.

## 0.8.0

Restart Home Assistant after this one. Saved recipes, dinners and approvals carry over as they are.

- **Prices.** Every ingredient can have several sizes on file, each with a brand, a price and the day it was looked up. Groceries shows what
  each line and the whole list come to at regular prices, how old the prices are, and what has none yet.
- **A running total while you plan.** Dinners shows what the week comes to. An idea says what it adds, the label says what a day would cost
  while you drag, and every change says how much more or less it made the week. Recipes show their cost, whole and per serving.
- **The cheapest packages that cover it** are chosen, from one size or two together. When the price is about the same, the one with less left over wins.
  An approved list keeps its packages when prices are looked up again.
- **Brands.** Meijer is bought unless you choose another brand for an ingredient. With **Brand name** an AI app looks up which ones there are, and you
  choose. The usual brand can be changed in the new kitchen settings.
- **Half, Whole or Double**, chosen on a planned dinner. Each one says what it makes and what it does to the list, and the recipe then shows
  its ingredients in that amount, with the original beside it. A dinner that makes enough for two offers a leftovers night, which says whose leftovers.
- **Cook it**: a recipe one step at a time, in large type, with that step's ingredients standing out. The screen stays on where the browser allows it.
- **Entities**: dinner tonight and tomorrow with what to thaw, when to start cooking, what the week's groceries cost, prices to look up and brands to
  choose, the groceries as a to-do list, a dinner calendar, and an event for automations.
- **Actions**: *Mark dinner cooked*, with a rating, and *Move dinner to next week*. `examples/dinner_reminders.yaml` uses them for phone reminders.
- **AI apps** can see which prices to look up and save what the store's pages say. They can change a brand only on your word, which is written down.
- A small made-up kitchen, and end-to-end tests that run anywhere.

## 0.7.1

- The ideas under each day show their recipe's photo. Reloading the integration is enough to see it.

## 0.7.0

- **Dinners: a click only reads.** It opens the recipe in a large window on top of the week. For a dinner that's planned, the same window has
  its servings, choices, "We cooked it", and taking it off.
- **Hold and drag a dinner to put it on a day.** An idea takes the place of what was picked there, and two picked dinners trade places. On a phone,
  a strip with the seven days comes up to drop on. Every drop can be undone. The days along the bottom of the window do the same without dragging.
- **One block when a cheese is needed in several forms**: grated and shredded Parmesan become one line, "Parmesan, block", with what it's for.
  A cheese needed in one form is bought the way the recipe wants it. The block's size can be changed like any other package.
- The app fits the screen, so it scrolls with a finger on phones and wall screens and the tabs stay in view.
- From the next update on, changes to the pages alone show up after reloading the integration, without restarting Home Assistant.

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
