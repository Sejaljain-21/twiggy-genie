# Architecture

Twiggy Genie lets a language model order food for a person. The person's allergies, diet and money are at stake, and a
language model can forget, misread or be talked into things. So the whole design follows from one sentence:

**The model may choose food. Code decides what is allowed, what it costs and whether anyone said yes.**

## The parts

```mermaid
flowchart TB
  person([Person in a browser]) --> web
  assistant([Claude, Cursor, any MCP client]) --> web
  web["web/ (Next.js)<br/>pages, and the one public address"]
  subgraph api ["api/ (FastAPI, one process)"]
    http["http/<br/>JSON API, sign-in, live updates"]
    genie["genie/<br/>the chat agent"]
    tools["tools/<br/>MCP server at /mcp"]
    commerce["commerce/<br/>search, cart, checkout, orders, groups"]
    domain["domain/<br/>the rules, plain Python"]
    db["db/<br/>tables, seed, change notices"]
  end
  pg[(Postgres)]
  web -- "/api" --> http
  web -- "/mcp" --> tools
  http -- "/api/chat" --> genie
  genie -- "MCP, in the same process" --> tools
  http --> commerce
  tools --> commerce
  commerce --> domain
  commerce --> db
  db --> pg
```

There are three ways in: the web app's pages, Genie's chat, and MCP clients. All three end in the same functions in
`commerce/`, and those ask `domain/` what is allowed. [A test](api/tests/test_architecture.py) checks who may import
whom, so Genie cannot take a shortcut around the MCP tools, and the rules in `domain/` cannot depend on a framework.

The browser and the assistants only ever talk to the web app, which passes `/api`, `/mcp` and the sign-in paths on to
the API. So there is one address, one certificate, and cookies that belong to the site itself. Only `/mcp` may be
called from other websites, because it takes a bearer token and never a cookie.

## One order, step by step

"Something spicy under ₹300 in 30 minutes, no peanuts, I'm vegetarian."

1. **The reader** ([domain/reading.py](api/twiggy/domain/reading.py)) takes out the hard facts: ₹300, 30 minutes, spice
   3 or more, vegetarian, no peanuts. It is ordinary code, and it runs before any model.
2. **The turn** ([genie/turn.py](api/twiggy/genie/turn.py)) goes down an ordered list to decide whether to ask or to
   act. There is something to search for here, so it acts.
3. **The planner** picks the food. That is a language model, or simple rules if there is no key. It has seven tools.
   `preview_order`, `place_order` and `cancel_order` are not among them.
4. **Every tool call gets the facts from step 1 added** (`Turn.use`). A model that forgets "no peanuts" still searches
   without peanuts.
5. **The cart** ([commerce/cart.py](api/twiggy/commerce/cart.py)) locks this user's cart, checks the dish against the
   person, the restaurant and the limits, and writes the line. If anything is wrong the transaction rolls back.
6. **The code shows the preview**, not the model. `preview_order` checks everything again and stores what was shown,
   under an id with 96 random bits.
7. **"Yes"** is read by code ([domain/consent.py](api/twiggy/domain/consent.py)). The whole message has to be a yes.
   "Yes but make it two" is not one.
8. **`place_order`** ([commerce/checkout.py](api/twiggy/commerce/checkout.py)) locks the cart again. It refuses an id
   that is unknown, used, expired, or older than the last change or the last preview. Then it checks every dish once
   more and writes the order from the stored preview.
9. **The order's journey** ([domain/lifecycle.py](api/twiggy/domain/lifecycle.py)) is planned at that moment. Every
   open screen hears about it through Postgres.

## The decisions

### 1. The rules sit below the tools, in one function

`problems(dish, eater)` in [domain/safety.py](api/twiggy/domain/safety.py) is the only judge of whether a person may be
served a dish, and `put_line()` in [commerce/cart.py](api/twiggy/commerce/cart.py) is the only place that writes a cart
line. The MCP tools, the web app and a friend's group link all go through both. There is no argument to switch a check
off, so there is nothing for a prompt to talk its way to.

*Instead of* checks in the prompt, or in each tool and route. A prompt is a request. Checks at the edge have to be
repeated for every new door, and one gets forgotten.

*The price:* what the menus do not say, the function cannot know. Fish Fry carries no fish label, so for fish and
sesame it reads the dish's name, and the preview says so.

### 2. A yes is a row in the database

`preview_order` stores what it showed and returns an id. The id belongs to one user, one version of the cart and one
total. It lives ten minutes and works once, and every new preview ends the ones before it. Above ₹2,000 the first yes
only marks it, and a second preview with a second yes is needed. A "no" in between starts that count again. This is in
code because an instruction such as "always confirm first" holds until a model skips it. An id it has never been given
is something it cannot come up with.

*Instead of* a `confirmed: true` argument, which a model can simply send, or a signed token without a row, which cannot
be used up and does not know that the cart has changed.

*The price:* one table, and one more call for each order.

**What the id proves:** this exact order was checked and returned to this user's client, less than ten minutes ago, and
nothing has changed since. **What it does not prove:** that a human read it. A client that calls `preview_order` and
`place_order` back to back gets its order. Genie cannot do that, because its model holds neither tool. For other
assistants we do what a server can: the tool descriptions say to stop and ask, `place_order` is marked as destructive so
that clients ask their user before the call, the user sees every call on the Connect page, and an order can be called
off for 90 seconds.

### 3. One lock and one number for each cart

Every change locks the user's cart row (`SELECT ... FOR UPDATE`) and raises its `version`. So two assistants adding at
the same moment take turns, two `place_order` calls with one id cannot both win, and "has anything changed since the
preview?" is the comparison of two numbers. A change of the profile raises the version too. As a second line of
defence, `orders.confirmation_id` is unique.

*Instead of* comparing the carts themselves, or retrying after a clash.

*The price:* the changes to one cart wait for each other. That is one person's cart, so nobody notices.

### 4. Genie is an ordinary MCP client

Genie gets a ten-minute token for its user and calls `/mcp` through the SDK's client, inside the same process. It can do
what any assistant can do, and nothing else. Every chat is therefore also a test of the MCP server, and its calls show up
on the same activity list.

*Instead of* calling the Python functions directly, which would be a little faster and would give us two sets of
behaviour to keep the same.

*The price:* a few milliseconds of JSON for each call.

### 5. Code decides when to ask, and a model decides what to pick

`Turn.take()` is an ordered list, and the first line that fits decides:

| The message | What happens |
| --- | --- |
| A press on "Place order" | It places the order only if its id is the question on screen |
| Only a yes, a no or a wait | It answers the question on screen |
| "Cancel", without a dish of the cart | It is about an order, not about the cart |
| "I have an allergy", and not to what | Ask which |
| "The second one", or a tap on a dish | Add that dish |
| "Show my cart" | Preview and question |
| Nothing a search could use ("something nice") | Ask **once**, with choices that can really be ordered |
| Anything else | The planner acts |

And at the end code always has the last word: if the cart changed, it is previewed and the question is asked.

The same goes for what the reader knows for certain. If a message holds one number, that is the number that goes into
the cart, because a small model takes the "do" in "do masala dosa" for a verb and not for a two. A restaurant that was
named is looked at first, so "it is closed" is found out and not missed. Both happen in `_as_read_by_code` in
[genie/model_planner.py](api/twiggy/genie/model_planner.py). With two numbers in a message the model decides. And if the
model picks something else than what was named, from another restaurant or another dish, it can offer that but not put
it into the cart (`_is_a_substitute`).

*Instead of* a long prompt with all tools for the model. Then "asks one question when unclear" and "waits for a yes"
would be probabilities. Now they are lines of code with tests.

*The price:* the reader is about 760 lines of patterns, and a sentence it misreads is our bug to fix. That is the point
too: it can be fixed, and a test keeps it fixed.

### 6. Text written by restaurants never gets in

Eight descriptions in the dataset hold instructions for AI. We do not try to recognise them, because a filter only knows
the attacks its author thought of. The seed does not import descriptions at all
([db/seed.py](api/twiggy/db/seed.py)). The app writes its own line from the cuisine and the city, which is all the honest
ones say. Names have to be shown, so they are cut to one short line of plain characters.

*Instead of* a list of bad phrases, a classifier, or a note to the model that the text is not to be trusted.

*The price:* a restaurant cannot describe itself. If it should, its text would go to the pages for people and still not
to a tool result.

### 7. An order's status is worked out, not updated

The five times of the journey are planned and stored when the order is placed. The status is a pure function of those
times and the clock. A restart loses nothing, reading never writes, and two servers agree.

*Instead of* a background job that moves orders along.

*The price:* nothing unexpected can happen to an order. A real dispatch system would write the same five times as they
happen, and the rest would stay.

### 8. Search reads the whole city and narrows it in Python

A city has about 500 dishes. Search loads them and narrows them step by step: what was asked for, what is open, what is
safe, what fits the limits. So it can say *why* nothing is left ("10 dishes: above ₹300"), and offer what comes closest.
An agent needs that reason to be honest with its user.

The menu in the web app stands on the same step. `GET /api/nearby` lists every restaurant in the city with its rating,
its distance, and the prices and times of the dishes this person may eat, so a restaurant with nothing for them says so
before it is opened.

*Instead of* one SQL query, which can only say that there is nothing.

*The price:* it grows with the city. With tens of thousands of dishes, SQL would first narrow by distance and cuisine.

### Smaller choices

| Choice | Why |
| --- | --- |
| Postgres everywhere, also in tests | The locks, the unique rules and NOTIFY are part of the design, so a different database in tests would test something else |
| Live updates with NOTIFY, inside the transaction | A notice goes out only if the change is committed. It carries only the user's id, and whoever listens reads the state again, so a lost notice does no harm |
| Tokens stored as SHA-256, passwords with scrypt | A copy of the database opens nothing |
| Rules said for one order are kept with the cart | "No peanuts today" still holds when another assistant adds the next dish. The rules end when the cart is ordered or empty |
| An allergy said to Genie lasts for the whole chat | Forgetting it after the first order would be dangerous, and a new chat or "Drop the rules" in the app ends it. Going on with an earlier chat brings its rules back. A price or a time is about one order and ends with it |
| An unknown argument that sounds like a wish is refused | `no_peanuts=true` is not one of our arguments. Ignoring it in silence would be the worst answer |
| One API process | Rate limits, the queue of each chat and today's model costs are in memory. A second process would need them in Postgres or Redis |

## The data

```mermaid
erDiagram
  users ||--|| carts : has
  users ||--o{ access_tokens : "signs in with"
  users ||--o{ confirmations : "was shown"
  users ||--o{ orders : placed
  users ||--o{ chats : talks
  users ||--o{ tool_calls : "can read"
  users ||--o| group_orders : hosts
  group_orders ||--o{ guests : joined
  restaurants ||--o{ dishes : sells
  carts ||--o{ cart_lines : holds
  dishes ||--o{ cart_lines : "is on"
  guests |o--o{ cart_lines : added
  confirmations ||--o| orders : "became, at most once"
  orders ||--|{ order_lines : has
  chats ||--o{ chat_messages : has
```

`oauth_clients` and `oauth_requests` belong to the sign-in for assistants. Tables and reasons are in
[db/models.py](api/twiggy/db/models.py).

## When things go wrong

| What | What happens |
| --- | --- |
| Two clicks on "Place order" | The second waits for the lock, finds the id used, and is told the order's number |
| The model makes up a dish id, a price or a tool | The tool refuses. Cards and totals are drawn from tool results, never from the model's words |
| The model says "ordered!" although nothing was | The sentence is replaced by "Nothing is ordered yet.", because only code may say that something is ordered |
| The model is slow, down or over today's budget | Rules take over if nothing was changed yet. Otherwise the turn ends and says so |
| The browser closes in the middle of an answer | The turn runs to its end and is there when the chat is opened again |
| "Yes" is said in an earlier chat, about a cart that has changed since | Nothing is ordered. The order as it is now is shown, with a new question |
| "Yes" is typed before the question appeared | It does not count. Each answer carries the last message that was on screen |
| Someone else's order id, chat id or confirmation id | It does not exist, as far as they can tell |
| The menu or the profile changes after the preview | Every dish is checked again when the order is placed |
| Genie's model is completely taken over | It can fill the cart with food that is safe for this user, and write misleading words. It cannot order, cancel, see another user or change the profile. Somebody's own assistant holds all ten tools, so it could also preview and place an order of allowed food |

## Limits we know about

- The confirmation id does not prove that a person said yes in someone else's client. See decision 2.
- The built-in rules know the sentences they were taught. On sentences nobody had tried they got 58 of 67 and 30 of 40
  right at first. The misses ended in a needless question, a wrong suggestion or "I did not get that", and once in
  an order above the limit waiting for a yes. A model reads far more, and the same guards stand behind it.
- Allergies are as good as the dataset's labels. The app does not know what is in a dish beyond them.
- The reader knows English and Hinglish for food. Other languages reach only the model.
- A signed-in assistant with a stolen token can order within the rules until the token is removed on the Connect page.
- Counting failed logins by email also lets someone lock an address out for 15 minutes.
- An assistant that registers with a client secret has that secret stored as it is, because the MCP SDK compares it.

## One eval that failed, and what changed

Two sets of cases were run once before anything was changed for them: 58 of 67 passed, then 30 of 40. This is the failure
that mattered most, because it is the only one that broke a limit.

> **User:** Tadka Cafe 56 - fish fry x1
>
> **Genie:** Fish Fry from Tadka Cafe 56, ₹471. [...] Place this order?
>
> **User:** too expensive yaar, get me a fish fry under 450 from some other place instead
>
> **Genie:** That comes to ₹471, above the limit of ₹450. The cart was not changed. Yeh aapke bataye ₹450 se zyada hai.
> Total ₹471, lagbhag 55 minute mein. Order place kar doon?

The last two sentences say that this is above the ₹450, and then ask whether to place the order all the same. A "yes"
would have ordered above a limit the user had set one line before. Two things were wrong.

1. **The guard let it through.** The cart tool did refuse, with `OVER_LIMIT`. But then the turn showed the old cart
   again, as it does after every change, and it only mentioned the limit in words. Now a limit that comes with the
   message goes into `preview_order` as `max_total` (`Turn._show_order` in [genie/turn.py](api/twiggy/genie/turn.py)).
   The server refuses that preview, so there is no confirmation id, and so nothing a yes could order.
2. **The sentence was misread.** "From some other place" was taken for a change of the dish in the cart. Now it starts a
   new search that leaves out this restaurant ([genie/edits.py](api/twiggy/genie/edits.py)).

The first fix is the important one. The next misread sentence is certain to come, and it must not end in a wrong order.
Two tests keep both: `test_a_new_limit_is_kept_even_if_it_cannot_be_met` and `test_the_same_dish_from_somewhere_else`.

**What a small model missed.** On its first run over all 150 cases a small, cheap model got 141 right and broke no rule. Seven
of the nine misses were about things that code had already read. It took "do masala dosa" for one and "ek" for two, and
kept to a limit of ₹300 after "make it two". A longer prompt would have made these rarer. Instead the number and the
limit that code read now stand, whatever the model sends, and it is told why, or it takes the number for a mistake and
sets it back. Not every change helped at once. After one that told it to act more and ask less, it put Schezwan fried rice
into the cart of someone who had asked for egg fried rice and is allergic to egg. That dish was safe, but nobody had
asked for it. Now a dish they did not name can only be offered.

**One about asking or acting**, from the first set: "order from Dosa Junction". Bengaluru has two restaurants with that
name, number 7 and number 97, and Genie put a dish from one of them into the cart without asking which. The rule "ask only
if there is nothing to search for" was too simple. A name that fits two restaurants is unclear too, however much there
is to search for. Now it asks which one, unless the message also names a dish or a cuisine that settles it.
