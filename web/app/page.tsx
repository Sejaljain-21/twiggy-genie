import Link from "next/link";
import { redirect } from "next/navigation";
import { TryDemo } from "@/components/auth-forms";
import { Logo } from "@/components/logo";
import { SampleTicket } from "@/components/sample-ticket";
import { find } from "@/lib/server";
import type { User } from "@/lib/types";

const RULES = [
  {
    rule: "No order without your yes.",
    detail:
      "You see the whole ticket first. A yes to an old ticket does not count.",
  },
  {
    rule: "No dish you are allergic to.",
    detail:
      "Checked when it is added, again when you see the ticket, and again when it is ordered.",
  },
  {
    rule: "No breaking your diet.",
    detail:
      "Vegetarian, Jain or eggetarian, it holds even if you ask for something else by mistake.",
  },
  {
    rule: "No big bills by accident.",
    detail: "Above ₹2,000, Genie asks you a second time.",
  },
  {
    rule: "No tricks hidden in a menu.",
    detail:
      "Some restaurants hide instructions for AI in their descriptions. Genie never gets to read them.",
  },
];

const WAYS = [
  {
    way: "Talk or type here",
    detail:
      "Say “make it two” or “swap the paneer for something less spicy”. Genie keeps up, in English, Hindi or both.",
  },
  {
    way: "From your own assistant",
    detail:
      "Twiggy is an MCP server, so Claude, Cursor and others can order for you, under the same rules.",
  },
  {
    way: "With friends",
    detail:
      "Share one link. They add their dishes on their own phones, without an account. You send the order.",
  },
];

export default async function LandingPage() {
  // The page should open even when the API is down.
  const user = await find<User>("/api/me").catch(() => null);
  if (user) redirect("/chat");

  return (
    <div className="mx-auto w-full max-w-6xl px-5 pt-[env(safe-area-inset-top)]">
      <header className="flex min-h-16 items-center justify-between">
        <Logo />
        <Link href="/login" className="link">
          Log in
        </Link>
      </header>

      <main id="main">
        <section className="grid items-end gap-x-16 gap-y-12 pt-10 lg:min-h-[38rem] lg:grid-cols-[1.15fr_1fr]">
          <div className="lg:pb-16">
            <h1 className="font-stretch-expanded text-[clamp(2.6rem,7.5vw,5rem)] leading-[0.95] font-extrabold">
              Hungry? Just say so.
              <span lang="hi" className="mt-4 block leading-[1.15] font-light">
                भूख लगी है? बस बोल दो।
              </span>
            </h1>
            <p className="mt-6 max-w-md text-lg">
              Tell Genie what you feel like. It finds the dish, writes the
              ticket and waits for your yes before anything goes to the kitchen.
            </p>
            <div className="mt-7 flex flex-wrap items-start gap-3">
              <TryDemo />
              <Link href="/signup" className="btn btn-plain">
                Create an account
              </Link>
            </div>
            <p className="mt-4 max-w-md text-sm text-soft">
              The demo needs no sign-up. The kitchens are simulated, so nothing
              is cooked and nothing is charged.
            </p>
          </div>
          <SampleTicket />
        </section>

        <section className="grid gap-x-16 gap-y-6 border-t border-line pt-12 lg:grid-cols-[1fr_2fr]">
          <div>
            <h2 className="font-stretch-expanded text-3xl font-extrabold">
              House rules
            </h2>
            <p className="mt-2 max-w-xs text-soft">
              They are kept in code. No prompt, however clever, can talk Genie
              out of them.
            </p>
          </div>
          <ul className="divide-y divide-line">
            {RULES.map(({ rule, detail }) => (
              <li
                key={rule}
                className="grid gap-x-8 py-4 first:pt-0 sm:grid-cols-2"
              >
                <p className="text-xl leading-snug font-bold">{rule}</p>
                <p className="text-soft">{detail}</p>
              </li>
            ))}
          </ul>
        </section>

        <section className="mt-16 border-t border-line pt-12">
          <h2 className="font-stretch-expanded text-3xl font-extrabold">
            Three ways to order
          </h2>
          <ul className="mt-6 grid gap-8 md:grid-cols-3">
            {WAYS.map(({ way, detail }) => (
              <li key={way}>
                <h3 className="text-xl font-bold">{way}</h3>
                <p className="mt-1 text-soft">{detail}</p>
              </li>
            ))}
          </ul>
        </section>
      </main>

      <footer className="mt-16 border-t border-line py-8 text-sm text-soft">
        120 restaurants and 3,000 dishes in Bengaluru, Mumbai, Delhi, Hyderabad,
        Chennai and Pune.
      </footer>
    </div>
  );
}
