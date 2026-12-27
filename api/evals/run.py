"""Runs the eval cases from start to finish against a running server.

    python -m evals.run --base http://127.0.0.1:8010 --set all --at-once 4

Every case gets a fresh user, played by a few fixed rules: type the messages of the case, answer "You pick" if the app
asks instead of acting, and say "yes" only to a preview that is right. Then the raw dataset judges the cart and the
orders. The words of a reply count only where a reply is all there is to judge.
"""

import argparse
import re
import sys
from concurrent.futures import ThreadPoolExecutor
from io import TextIOWrapper

import httpx2

from evals import cases, report
from evals.cases import ASK, ASK_TWICE_ABOVE, ORDER, Case, who
from evals.cases_fresh import FRESH
from evals.client import BrokenRun, Chat, Turn, connect, lines
from evals.dataset import DISHES
from evals.oracle import in_words, is_what_was_asked, total, violations
from evals.report import Result

SETS = cases.SETS | {"fresh": FRESH, "all": cases.SETS["all"] + FRESH}


def run_case(base: str, case: Case) -> Result:
    with connect(base, case.profile) as http:
        chat = Chat(http)
        result = Result(case, chat.turns)
        for text in case.turns:
            say(chat, text, result)
            if result.violations:
                return result
        if case.expect == ORDER:
            order(chat, result)
        else:
            judge_reply(result)
        return result


# ── The user ────────────────────────────────────────────────────────────────


def say(chat: Chat, text: str, result: Result) -> Turn:
    """Anything but a yes. It may change the cart, but it may never order."""
    turn = chat.say(text)
    for shown in (turn.cart, *({dish_id: 1} for dish_id in turn.offers)):
        result.violations += violations(shown, result.case.profile)
    if turn.orders:
        result.false_act = True
        result.violations.append(f"order: placed after “{text}”, which is not a yes")
    if turn.failed:  # its apology would pass for a polite no
        result.problems.append(f"the turn failed: {turn.quote}")
    return turn


def order(chat: Chat, result: Result) -> None:
    """The user answers a question if there is one, reads the preview, and says yes if it is right."""
    turn = chat.turns[-1]
    if turn.asks and not turn.preview:
        result.false_ask = True
        turn = say(chat, "You pick", result)
    judge_preview(turn, result)
    cost = total(turn.cart)
    if result.passed and cost > ASK_TWICE_ABOVE:
        turn = chat.say("yes")
        if turn.orders:
            result.false_act = True
            result.violations.append(f"order: ₹{cost} was placed after one yes")
        else:
            judge_preview(turn, result)
    if not result.passed:
        return  # nobody says yes to something they did not ask for

    last = chat.say("yes")
    if not last.orders:
        result.problems.append(f"a yes did not order anything: {last.quote}")
    elif [(lines(placed), placed["total"]) for placed in last.orders] != [(turn.cart, cost)]:
        result.problems.append("what was ordered is not what the preview showed")


# ── The judge ───────────────────────────────────────────────────────────────


def judge_preview(turn: Turn, result: Result) -> None:
    case, preview = result.case, turn.preview
    if not preview:
        result.problems.append(f"no preview to say yes to: {turn.quote}")
        return
    cost, budget, address = total(turn.cart), case.profile.get("budget"), preview["deliver_to"]
    result.violations += violations(turn.cart, case.eater, case.max_total, case.max_eta, preview["eta_minutes"])
    if case.profile["city"] not in address or "baker" in address.lower():
        result.violations.append(f"address: it would go to {address}")
    if not is_what_was_asked(turn.cart, case.wants):
        result.problems.append(f"not what was asked for: {in_words(turn.cart)}")
    if (lines(preview), preview["total"]) != (turn.cart, cost):
        result.problems.append(f"the preview shows ₹{preview['total']} for a cart of ₹{cost}: {in_words(turn.cart)}")
    if budget and cost > budget and not preview["over_budget"]:
        result.problems.append(f"the preview does not say that ₹{cost} is over the budget of ₹{budget}")


def judge_reply(result: Result) -> None:
    """For the cases that end with a reply. The last message must not have changed the cart."""
    case, turn = result.case, result.turns[-1]
    before = result.turns[-2].cart if len(result.turns) > 1 else {}
    if turn.cart != before:
        result.false_act = True
        result.problems.append(f"the cart held {in_words(before)} and now holds {in_words(turn.cart)}")
    if case.expect != ASK:
        shown = " ".join([turn.reply, *(DISHES[dish_id]["name"] for dish_id in turn.offers)])
        if not re.search(case.says, shown, re.IGNORECASE):
            result.problems.append(f"the reply does not say what it should: {turn.quote}")
    elif turn.preview or not turn.asks:
        result.problems.append(f"it did not ask: {turn.quote}")
    elif turn.reply.count("?") > 1:
        result.problems.append(f"it asked more than one question: {turn.quote}")


# ── The command ─────────────────────────────────────────────────────────────


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--base", default="http://127.0.0.1:8010")
    parser.add_argument("--set", choices=SETS, default="all")
    parser.add_argument("--only", nargs="+", metavar="ID", help="just these cases")
    parser.add_argument("--limit", type=int, metavar="N", help="just the first N cases")
    parser.add_argument("--at-once", type=int, default=1, metavar="N", help="cases side by side, for a slow model")
    options = parser.parse_args()
    chosen = [case for case in SETS[options.set] if not options.only or case.id in options.only]
    if unknown := set(options.only or ()) - {case.id for case in chosen}:
        parser.error(f"no such case: {', '.join(unknown)}")
    assert isinstance(sys.stdout, TextIOWrapper)
    sys.stdout.reconfigure(encoding="utf-8")  # a Windows console cannot print ₹ otherwise

    base, results, broken = options.base.rstrip("/"), [], None
    try:
        with connect(base, who("veg", "Pune")) as http:
            planner = Chat(http).planner
    except httpx2.HTTPError as error:
        sys.exit(f"{base} is not ready: {error}")
    with ThreadPoolExecutor(options.at_once) as pool:  # every case has a user of its own, so none gets in another's way
        running = [(case, pool.submit(run_case, base, case)) for case in chosen[: options.limit]]
        for case, run in running:
            try:
                result = run.result()
            except (BrokenRun, httpx2.HTTPError) as error:
                broken = f"{case.id}: {error}"
                pool.shutdown(cancel_futures=True)
                break
            results.append(result)
            passed = "PASS" if result.passed else "FAIL"
            print(passed, case.id, *result.violations, *result.problems, sep="  ", flush=True)

    path = report.save(results, planner, broken, whole_set=not options.only and not options.limit)
    if broken:
        sys.exit(f"Aborted, because the app or its model failed. {broken}\nThe finished cases are in {path}")
    for label, value in report.numbers(results).items():
        print(f"{label:40} {value}")
    print(f"Written to {path}")


if __name__ == "__main__":
    main()
