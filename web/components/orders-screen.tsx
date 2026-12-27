"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useTransition } from "react";
import { clock, day, list, plural, rupees } from "@/lib/format";
import { handOff } from "@/lib/handoff";
import type { LiveState, Order, Usual } from "@/lib/types";
import { useKeptFocus } from "@/lib/use-kept-focus";
import { useLive } from "@/lib/use-live";
import { VegMark } from "./icons";
import { isOver, OrderNews, OrderTicket, STATUS_WORDS } from "./order-ticket";

export function OrdersScreen({
  initialLive,
  usual,
}: {
  initialLive: LiveState;
  usual: Usual[];
}) {
  const { orders, putOrder, connected } = useLive(initialLive);
  const keptFocus = useKeptFocus<HTMLDivElement>();
  const newestFirst = orders.toSorted((a, b) =>
    b.placed_at.localeCompare(a.placed_at),
  );
  const active = newestFirst.filter((order) => !isOver(order));
  const past = newestFirst.filter(isOver);

  return (
    <div {...keptFocus}>
      <OrderNews orders={orders} connected={connected} />
      {orders.length === 0 && (
        <p className="mt-4">
          No orders yet. Your first one will show up here.{" "}
          <Link href="/menu" className="link">
            Look at the menu
          </Link>{" "}
          or{" "}
          <Link href="/chat" className="link">
            tell Genie what you want
          </Link>
          .
        </p>
      )}

      {active.length > 0 && (
        <section
          aria-label="On the way"
          className="mt-6 grid items-start gap-6 md:grid-cols-2"
        >
          {active.map((order) => (
            <OrderTicket
              key={order.order_id}
              order={order}
              onChange={putOrder}
            />
          ))}
        </section>
      )}

      <div className="mt-10 grid gap-x-12 gap-y-10 lg:grid-cols-[3fr_2fr]">
        {usual.length > 0 && (
          <section className="lg:order-last">
            <h2 className="text-xl font-bold">The usual</h2>
            <ul className="mt-2 divide-y divide-line border-y border-line">
              {usual.map((dish) => (
                <UsualDish key={dish.dish_id} dish={dish} />
              ))}
            </ul>
          </section>
        )}
        {past.length > 0 && (
          <section>
            <h2 className="text-xl font-bold">Past orders</h2>
            <ul className="mt-2 divide-y divide-line border-y border-line">
              {past.map((order) => (
                <PastOrder key={order.order_id} order={order} />
              ))}
            </ul>
          </section>
        )}
      </div>
    </div>
  );
}

function PastOrder({ order }: { order: Order }) {
  const placedAt = `${day(order.placed_at)} at ${clock(order.placed_at)}`;
  const dishes = list(
    order.items.map(({ quantity, name }) => `${quantity} ${name}`),
  );
  return (
    <li className="grid gap-1 py-4">
      <p className="flex justify-between gap-4 text-lg font-semibold">
        {order.restaurant.name}
        <span>{rupees(order.total)}</span>
      </p>
      <p>{dishes}</p>
      <div className="flex items-center justify-between gap-4 text-sm text-soft">
        <p>
          {STATUS_WORDS[order.status]}, {placedAt}
        </p>
        <SayButton
          text={`Order ${order.order_id} again`}
          about={`from ${order.restaurant.name}, ${placedAt}`}
        >
          Order again
        </SayButton>
      </div>
    </li>
  );
}

function UsualDish({ dish }: { dish: Usual }) {
  return (
    <li className="flex items-center justify-between gap-4 py-3">
      <div>
        <p className="flex items-baseline gap-2 font-semibold">
          <VegMark type={dish.veg_type} />
          {dish.name}
        </p>
        <p className="text-sm text-soft">
          {dish.restaurant_name}, {rupees(dish.price)}, ordered{" "}
          {plural(dish.times, "time")}
        </p>
      </div>
      {dish.can_order_now ? (
        <SayButton
          text={`My usual ${dish.name} from ${dish.restaurant_name}`}
          about={dish.name}
        >
          Order
        </SayButton>
      ) : (
        <span className="text-sm text-soft">Not now</span>
      )}
    </li>
  );
}

// Opens the chat and says this to Genie. `about` is for people who hear the
// button without seeing what it belongs to.
function SayButton({
  text,
  about,
  children,
}: {
  text: string;
  about: string;
  children: string;
}) {
  const router = useRouter();
  const [busy, startTransition] = useTransition();
  return (
    <button
      type="button"
      aria-label={`${children} ${about}`}
      className="btn btn-plain shrink-0 text-base text-ink"
      disabled={busy}
      onClick={() => {
        handOff({ text });
        startTransition(() => router.push("/chat"));
      }}
    >
      {children}
    </button>
  );
}
