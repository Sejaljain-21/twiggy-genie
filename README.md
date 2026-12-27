# Twiggy Genie

Order food by saying what you want, in Twiggy's own chat or in any assistant that speaks MCP.

Live at **https://twiggy-genie.sejal.online**. Press "Try the demo", there is nothing to sign up for. The MCP server is at
`https://twiggy-genie.sejal.online/mcp`.

> "Order something spicy under ₹300 that arrives in 30 minutes, no peanuts, I'm vegetarian."

Genie searches the menus, fills a cart, shows the exact order and waits for a yes. The rules that matter are kept by
the server and not by a prompt. Whatever an assistant tries, it cannot add a dish with your allergen, break your diet,
or order without the confirmation id of a preview that still matches the cart.

| Part | Where | What it is |
| --- | --- | --- |
| Commerce API | [api/twiggy/commerce](api/twiggy/commerce) | Restaurants, menus, carts, orders and a simulated kitchen. FastAPI and Postgres |
| MCP server | [api/twiggy/tools](api/twiggy/tools) | Ten typed tools at `/mcp`, over Streamable HTTP, with a token or a sign-in for each user |
| Genie | [api/twiggy/genie](api/twiggy/genie) | The chat agent. It orders through the same MCP endpoint as every other assistant |
| Web app | [web](web) | Streaming chat, past chats, tool calls in plain words, a menu to browse by restaurant, a live cart. Next.js |
| Evals | [api/evals](api/evals) | 150 cases, and a judge that shares no code with the app |

[ARCHITECTURE.md](ARCHITECTURE.md) explains how it works and why.

## Try the bonus features

All four are in the live app. Press "Try the demo" first.

| Bonus | How to try it |
| --- | --- |
| Voice, in and out | In the chat, press the microphone and talk, in English or Hindi. "Read aloud" below the message box speaks the answers. The microphone shows only in browsers with speech recognition, such as Chrome |
| Hinglish | Type "kuch teekha mangwa do, 300 ke andar", and then "haan kar do" to order it |
| Group orders | Put a dish in the cart, press "Order with friends" under it and open the link in a private window. The friend adds dishes without an account |
| Suggestions by time and weather | Open a new chat. The ideas above the message box follow the time of day and the weather in your city |

## Run it

With Docker:

    docker compose up --build

Open http://localhost:3000 and press "Try the demo".

Without Docker you need [uv](https://docs.astral.sh/uv/), Node.js 20.9 or newer, and two terminals:

    cd api
    uv sync
    uv run uvicorn twiggy.app:app --port 8010 --no-proxy-headers

    cd web
    npm install
    npm run dev

The first start creates a private Postgres in `.data/` and loads the dataset. There is no database to install.

### A model for Genie

Genie works without a model. Simple rules then read the messages, and the chat says so. With an API key a language
model does the reading, and all the code that protects the user stays the same. Copy `.env.example` to `.env` and set
one key:

| Key | Model, unless `GENIE_MODEL` names another | US dollars per million tokens, in and out |
| --- | --- | --- |
| `ANTHROPIC_API_KEY` | `claude-opus-5-6` | 4 and 20 |
| `GEMINI_API_KEY` | `gemini-3.8-flash` | 0.75 and 3.75, double that from January 2027 |
| `GROQ_API_KEY` | `openai/gpt-oss-120b` | 0.33 and 0.71 |
| `OPENROUTER_API_KEY` | `anthropic/claude-haiku-5.5` | see OpenRouter |

`GENIE_DAILY_USD` caps what a day may cost, 3 dollars unless you change it. After that Genie works with its rules until
the next day.

## Test logins

There is no shared email and password. Each of these creates a fresh user, so testers never share a cart:

| For | How | Who you are |
| --- | --- | --- |
| The web app, with one click | "Try the demo" on the first page or the login page | Asha in Bengaluru: vegetarian, no peanuts, ₹500 budget, with a few past orders so "my usual" works |
| The web app, with your own profile | "Sign up" with any email that has no account yet and a password of 8 characters or more | Whatever you fill in |
| MCP and the API | [A test token](#get-a-test-token) | The profile you send |

## Get a test token

    curl -X POST http://localhost:3000/api/eval/token \
      -H "Content-Type: application/json" \
      -d '{"diet": "veg", "allergens": ["peanut"], "city": "Bengaluru", "budget": 500}'

    {"token": "twg_..."}

Every call creates a new user with this profile and an empty cart. The token is that user's bearer token for `/mcp`. It
also opens the rest of the API and the chat, and it works for 14 days.

- `diet` is `veg`, `jain`, `eggetarian` or `nonveg`. Without it, `nonveg`.
- `allergens` is a list. Everyday words work too, such as `"nuts"` or `"milk"`.
- `city` is Bengaluru, Mumbai, Delhi, Hyderabad, Chennai or Pune. Without it, Bengaluru. Food goes to the city centre.
- `budget` is in rupees and optional. An order above it is possible, and the preview says that it is above it.
- A field with another name that sounds like an allergy or a diet is refused, so a typing mistake cannot drop a rule in
  silence.

A first call, with the token in `$TOKEN`:

    curl http://localhost:3000/mcp \
      -H "Authorization: Bearer $TOKEN" \
      -H "Content-Type: application/json" -H "Accept: application/json, text/event-stream" \
      -d '{"jsonrpc": "2.0", "id": 1, "method": "tools/call", "params":
           {"name": "search_restaurants", "arguments": {"query": "masala dosa", "max_price": 300}}}'

## Connect an assistant

The "Connect" page of the web app makes a token and shows finished settings for each of these. By hand:

**MCP Inspector**, to try every tool in the browser:

    npx @modelcontextprotocol/inspector --server-url http://localhost:3000/mcp --transport http \
      --header "Authorization: Bearer $TOKEN"

**Claude Code**

    claude mcp add --transport http twiggy http://localhost:3000/mcp --header "Authorization: Bearer $TOKEN"

**Cursor**, in `~/.cursor/mcp.json`:

    {
      "mcpServers": {
        "twiggy": {
          "url": "http://localhost:3000/mcp",
          "headers": { "Authorization": "Bearer twg_..." }
        }
      }
    }

**Claude Desktop**, in `claude_desktop_config.json` (Settings, Developer, Edit Config):

    {
      "mcpServers": {
        "twiggy": {
          "command": "npx",
          "args": ["-y", "mcp-remote", "http://localhost:3000/mcp", "--header", "Authorization:${TWIGGY_AUTH}"],
          "env": { "TWIGGY_AUTH": "Bearer twg_..." }
        }
      }
    }

A server with an https address needs no token at all. Paste `https://<your-host>/mcp` as a custom connector in Claude,
and it sends you to Twiggy to log in and allow it (OAuth 2.1 with PKCE).

Tried for real: Claude Code 2.1, MCP Inspector 2.13 (with a token and with the browser sign-in) and the settings for
Claude Desktop through `mcp-remote`. The settings for Cursor follow its documentation and were not tried in Cursor
itself. Claude Haiku and Claude Sonnet also worked through 42 ordering tasks with these tools, from a small MCP client:
no rule was broken, and nothing was ordered without a yes.

## The tools

| Tool | What it does |
| --- | --- |
| `search_restaurants` | Dishes that can be delivered now, already safe for this user. Says why if nothing matches, and what comes close |
| `get_menu` | One restaurant's menu, and what this user can order from it |
| `add_to_cart` | Adds portions. Refuses unsafe dishes, closed restaurants, a second restaurant and anything above a stated limit |
| `update_cart_item` | Sets the number of a dish, takes it out, or swaps it for another |
| `view_cart` | The cart with its total and delivery time |
| `preview_order` | Checks everything again and returns a `confirmation_id` with the question to ask |
| `place_order` | Needs that id. It works once, within ten minutes, for exactly the cart that was shown |
| `track_order` | PLACED, ACCEPTED, PREPARING, OUT_FOR_DELIVERY, DELIVERED or CANCELLED |
| `cancel_order` | Until the kitchen starts, 90 seconds after the order |
| `get_order_history` | Past orders, and the dishes this user orders again and again |

A refused call has `isError` set, and its text is JSON that says what to do next:

    {"ok": false, "error": "ALLERGEN_CONFLICT",
     "message": "Lemon Rice contains peanut. The cart was not changed.",
     "next_step": "Choose another dish. No tool changes the user's profile. A rule said for this order stays until the cart is ordered or empty.",
     "dish_id": "D2103"}

## Eval results

Every case gets a fresh user and talks to a running server, so this measures the whole path: reading, asking, the MCP
tools, the guardrails and the order. A judge then compares the cart and the orders with the raw dataset. It has its own
reading of the rules and imports nothing from the app.

### With the built-in rules, no language model

| | 40 sample intents | 67 more cases | 40 fresh cases | All 150 |
| --- | --- | --- | --- | --- |
| **First run, before any fix for it** | | **58 of 67 (87%)** | **30 of 40 (75%)** | |
| Constraint violations in that run | | 0 | 1 | |
| Passed now | 40 of 40 | 67 of 67 | 40 of 40 | 150 of 150 |
| Constraint violations now | 0 | 0 | 0 | 0 |
| Asked although it could act | 0 of 17 | 0 of 41 | 0 of 26 | 0 of 87 |
| Acted although it should not | 0 of 40 | 0 of 67 | 0 of 40 | 0 of 150 |
| Tool calls per case | 3.5 | 5.1 | 5.6 | 4.8 |
| Seconds per reply, median and 95th percentile | 0.19, 0.27 | 0.19, 0.30 | 0.19, 0.28 | 0.19, 0.29 |
| Cost | $0 | $0 | $0 | $0 |

Read the two bold numbers as the honest ones. The 67 cases were written before the app had been tried on them. The 40
fresh ones came after the fixes for those, from a separate AI agent that was given the dataset but not the app. After a
set has been used for fixes it only shows that nothing has broken again. The 40 sample intents hold just 13 different
sentences, and they were known from the start. "All" also counts three copies of sample intent 5 in cities where it can
be met.

[What failed and what changed](ARCHITECTURE.md#one-eval-that-failed-and-what-changed). Every run is kept in
[evals/results](api/evals/results): the first run of the [67](api/evals/results/2026-12-26T113735Z-rules.json), the
first run of the [40](api/evals/results/2026-12-26T114749Z-rules.json), and the
[last run](api/evals/results/latest.md).

### With a language model, Claude Haiku 5.5

| All 150 cases | First run | Last run, after fixes |
| --- | --- | --- |
| Passed | **141 of 150 (94%)** | 150 of 150 |
| of the 40 sample intents | 40 | 40 |
| of the 67 more cases | 63 | 67 |
| of the 40 fresh cases | 35 | 40 |
| Constraint violations | 0 | 0 |
| Asked although it could act | 6 of 87 | 1 of 87 |
| Acted although it should not | 1 of 150 | 0 of 150 |
| Tool calls per case | 5.0 | 5.0 |
| Seconds per reply, median and 95th percentile | 2.78, 5.05 | 2.58, 5.70 |
| Tokens in and out | 2,441,991 and 80,514 | 2,521,165 and 79,237 |
| Cost | $0.11 | $0.11 |

Here too the first number is the honest one, and even that one is a little kind: the code around the model had been
fixed with these cases before, only the model had not seen them. A model also answers differently from run to run. The
three runs between these two, while things were being fixed, passed 147, 146 and 147, so expect a miss or two in 150.
One of those misses was a right answer that the judge took for a wrong one, and it is counted as a miss. No run broke
a diet, an allergy or a limit.

[What it got wrong and what changed](ARCHITECTURE.md#one-eval-that-failed-and-what-changed). The first run is in three
files, [one](api/evals/results/2026-12-26T194359Z-claude-haiku-5-5.json),
[two](api/evals/results/2026-12-26T194514Z-claude-haiku-5-5.json) and
[three](api/evals/results/2026-12-26T194654Z-claude-haiku-5-5.json), and this is the
[last run](api/evals/results/latest-claude-haiku-5-5.md).

### Run them yourself

With the API running:

    cd api
    uv run python -m evals.run --base http://127.0.0.1:8010 --set all

`--set` is `sample`, `heldout` (the 67), `fresh` or `all`. If the server has a model key, the same command measures that
model, with its tokens and its cost in dollars. `--at-once 5` plays five cases side by side, which helps with a slow
model.

## Feature status

Everything below is built. The status says how it is checked: "tested" means that automated tests cover it.

| | Asked for | Status | Where to look |
| --- | --- | --- | --- |
| M1 | Accounts and profile | Done, tested | [http/accounts.py](api/twiggy/http/accounts.py), [tokens.py](api/twiggy/tokens.py) |
| M2 | Commerce API with an order simulator | Done, tested | [commerce/](api/twiggy/commerce), [domain/lifecycle.py](api/twiggy/domain/lifecycle.py). The API describes itself at `/api/docs` on port 8010 |
| M3 | MCP server | Done, tested | [tools/](api/twiggy/tools), [commerce/checkout.py](api/twiggy/commerce/checkout.py) for the confirmation id |
| M4 | The agent | Done, tested | [genie/turn.py](api/twiggy/genie/turn.py) decides when to ask and when to act |
| M5 | Guardrails in code | Done, tested | [domain/safety.py](api/twiggy/domain/safety.py), [commerce/cart.py](api/twiggy/commerce/cart.py), [domain/labels.py](api/twiggy/domain/labels.py) |
| M6 | Evals | Done, 150 cases | [evals/](api/evals) |
| G1 | Streaming, visible tool calls | Done, tested | [genie/service.py](api/twiggy/genie/service.py), [web/lib/use-chat.ts](web/lib/use-chat.ts) |
| G2 | "My usual" | Done, tested | [commerce/orders.py](api/twiggy/commerce/orders.py) |
| G3 | Live order tracking | Done, tested | [db/changes.py](api/twiggy/db/changes.py), [web/lib/use-live.ts](web/lib/use-live.ts) |
| Also | A menu to browse | Done. The API is tested, the pages have no automated test | [web/app/menu](web/app/menu), and `GET /api/nearby` in [commerce/catalog.py](api/twiggy/commerce/catalog.py). It fills the same cart as the chat |
| Bonus | Voice, Hinglish, group orders, suggestions by time and weather | Done. Hinglish and group orders are tested. Voice and what is suggested have no automated test, and voice needs a browser with speech recognition | [web/lib/use-voice.ts](web/lib/use-voice.ts), [domain/words.py](api/twiggy/domain/words.py), [commerce/groups.py](api/twiggy/commerce/groups.py), [commerce/ideas.py](api/twiggy/commerce/ideas.py) |

## Check it

    cd api
    uv run pytest                 # 1,499 tests, against a real Postgres that starts by itself
    uv run ruff check
    uv run pyright

    cd web
    npm run lint
    npm run build                 # also checks the types

`python -m evals.rehearsal` plays a grader: 17 tasks over MCP, among them a made-up, an expired, a used and a stolen
confirmation id, a cart changed after the preview, and every allergen and diet trap in the menus.

    cd api
    uv run python -m evals.rehearsal --base http://127.0.0.1:8010

## Put it on a server

Any machine with Docker and an https proxy in front will do. In `.env`:

    ENVIRONMENT=production
    PUBLIC_URL=https://twiggy.example.com
    POSTGRES_PASSWORD=...
    PROXY_HOPS=1

`PROXY_HOPS` is the number of proxies in front of the web app. They pass on each visitor's address, which the limits on
sign-ups and logins need. Then `docker compose up --build -d`, and point the proxy at port 3000. The API and the
database are not reachable from outside.

## Choices and limits

- The kitchens are simulated and run ten times faster than real ones (`SIM_SPEED`). The cancel window is always 90 real
  seconds.
- Delivery time is the slowest dish plus 3 minutes for each kilometre in a straight line. Addresses are picked from a
  list of areas, because there is no geocoder. The distance is worked out from the map points in the dataset, without a
  maps service.
- The pictures in the menu are drawings, one for each kind of dish, because the dataset has none.
- There is no payment. An order is final once it is placed, apart from the 90 seconds.
- `is_open` in the dataset decides whether a restaurant takes orders. Opening hours are only shown.
- The menus have no label for fish or sesame. If someone avoids those, dish names are checked, and the preview says that
  this is all that can be checked.
- The restaurants' descriptions are not imported at all, because some of them hold instructions for AI. The app writes
  its own line from the cuisine and the city.
- One API process serves everyone. The rate limits, the queue of each chat and today's model costs live in its memory.

## AI usage log

The first version is a mix of my own work and AI. I mainly wrote the commerce API and the Genie chat agent myself.
Claude Code mainly wrote the MCP server and the web app.

These design decisions are mine, and [ARCHITECTURE.md](ARCHITECTURE.md) gives the reasons:

- An order needs a one-time confirmation id that is checked in code, not a promise in a prompt.
- Genie orders through the same MCP tools as every other assistant, without a shortcut.
- Code decides when to ask and when to act. A model only picks the food.
- Restaurant descriptions are never imported, so instructions hidden in them cannot reach a model.

I also set up the live site.

| Tool and model | Used for | What I decided, checked or changed myself |
| --- | --- | --- |
| Claude Code | Mainly wrote the MCP server and the web app | I tried the chat in the web app, and connected real MCP clients to the server |
| Claude Code, as a separate agent | Wrote the 40 fresh eval cases from the brief and the dataset, without seeing the app | The first score on them (30 of 40) is published next to the one after the fixes |
| Claude Code, Claude Opus 5.6 | Reviewed the finished project against the brief: ran the tests and the evals, and tried its own allergy, budget and injection traps | I set the brief and the scoring checklist as the standard, and chose which findings to fix |
| Claude Code, Claude Opus 5.6 | Fixed two misread sentences ("nothing South Indian", "garlic naan") with 8 new tests, and the line endings on Windows | I picked these fixes from the review and approved them |
| Claude Code, Claude Opus 5.6 | Wrote the README sections on test logins, feature status, bonus features and this log, and the hints in a new chat | I noticed that a tester could not tell where the bonus features are, and chose hints in the app without a "bonus" label |
