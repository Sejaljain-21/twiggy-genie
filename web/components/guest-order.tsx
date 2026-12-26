"use client";

import {
  type FormEvent,
  useCallback,
  useEffect,
  useRef,
  useState,
} from "react";
import { clock, plural, rupees } from "@/lib/format";
import { call, useQueue, useRequest } from "@/lib/request";
import type { GroupPage, Options } from "@/lib/types";
import { useKeptFocus } from "@/lib/use-kept-focus";
import { ErrorNote } from "./controls";
import { EaterFields, Field, readEater } from "./fields";
import { Icon, Spice, VegMark } from "./icons";
import { Logo } from "./logo";
import { Printed } from "./ticket";

// What a friend sees after opening the link: say who you are and what you
// cannot eat, then add dishes to the host's cart.
export function GuestOrder({
  code,
  initialGroup,
  options,
}: {
  code: string;
  initialGroup: GroupPage;
  options: Options;
}) {
  const [group, setGroup] = useState(initialGroup);
  const [isKnown, setIsKnown] = useState(false);
  const joining = useRequest();
  const changes = useQueue();
  const keptFocus = useKeptFocus<HTMLElement>();
  const { host_name, restaurant, me, closed } = group;
  const address = `/api/group/${encodeURIComponent(code)}`;

  // What is on the screen, or will be once it is drawn.
  const newest = useRef(initialGroup);
  const show = useCallback((group: GroupPage) => {
    newest.current = group;
    setGroup(group);
  }, []);

  const refresh = useCallback(async () => {
    const before = newest.current;
    try {
      const fresh = await call<GroupPage>("GET", address);
      // The friend may have changed something while this was on its way.
      if (newest.current === before) show(fresh);
    } catch (problem) {
      // The link stops working once the host has sent the order.
      if ((problem as Error).cause === 404)
        show({ ...newest.current, closed: true });
    }
  }, [address, show]);

  // The cookie that says who this friend is only goes to the API, so the server
  // did not have it while it drew the page. Ask again from here, and then every
  // now and then, so that the friend sees when the order is on its way.
  useEffect(() => {
    refresh().then(() => setIsKnown(true));
    const timer = setInterval(refresh, 15_000);
    return () => clearInterval(timer);
  }, [refresh]);

  async function send(method: string, path: string, body: unknown) {
    try {
      show(await call<GroupPage>(method, path, body));
    } catch (problem) {
      await refresh(); // often the order was sent in the meantime
      throw problem;
    }
  }

  function join(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = new FormData(event.currentTarget);
    joining.run(() =>
      send("POST", `${address}/join`, {
        name: form.get("name"),
        ...readEater(form),
      }),
    );
  }

  function changeQuantity(dish_id: string, step: number) {
    changes.add(() => {
      const mine = newest.current.my_items.find(
        (item) => item.dish_id === dish_id,
      );
      const quantity = Math.max(0, (mine?.quantity ?? 0) + step);
      return send("PUT", `${address}/items/${dish_id}`, { quantity });
    });
  }

  return (
    <div className="mx-auto flex min-h-dvh w-full max-w-xl flex-col px-4 pt-[max(0.75rem,env(safe-area-inset-top))]">
      <Logo />
      <main id="main" {...keptFocus} className="flex-1 pt-6 pb-8">
        <h1 className="font-stretch-expanded text-3xl leading-tight font-extrabold">
          {closed
            ? `${host_name}'s order is closed`
            : `Add your food to ${host_name}'s order`}
        </h1>
        <p className="mt-2 text-soft">
          From {restaurant.name}, {restaurant.cuisine}.{" "}
          {!closed && `Open until ${clock(group.expires_at)}.`}
        </p>

        {closed ? (
          <p className="mt-6">
            This link takes no more dishes. Ask {host_name} if you still want to
            add something.
          </p>
        ) : me ? (
          <Menu group={group} onStep={changeQuantity} />
        ) : !isKnown ? (
          <p className="mt-8 text-soft">One moment.</p>
        ) : (
          <form method="post" className="mt-8 grid gap-6" onSubmit={join}>
            <Field
              label="Your name"
              name="name"
              autoComplete="given-name"
              maxLength={20}
              required
            />
            <EaterFields options={options} />
            <ErrorNote>{joining.error}</ErrorNote>
            <button
              type="submit"
              className="btn btn-main"
              aria-disabled={joining.busy}
            >
              {joining.busy ? "Opening the menu" : "See the menu"}
            </button>
          </form>
        )}
      </main>
      {me && !closed && <MyItems group={group} error={changes.error} />}
    </div>
  );
}

function Menu({
  group,
  onStep,
}: {
  group: GroupPage;
  onStep: (dish_id: string, step: number) => void;
}) {
  const quantities = new Map(
    group.my_items.map(({ dish_id, quantity }) => [dish_id, quantity]),
  );
  // What this person can eat comes first. The rest stays visible, with the reason.
  const dishes = group.dishes.toSorted(
    (a, b) => Number(b.can_order) - Number(a.can_order),
  );

  return (
    <ul className="mt-6 divide-y divide-line border-y border-line">
      {dishes.map((dish) => {
        const quantity = quantities.get(dish.dish_id) ?? 0;
        return (
          <li key={dish.dish_id} className="flex items-center gap-3 py-2">
            <div
              className={`min-w-0 flex-1 ${dish.can_order ? "" : "text-soft"}`}
            >
              <p className="flex items-baseline gap-2 leading-snug font-medium">
                <VegMark type={dish.veg_type} />
                {dish.name}
              </p>
              <p className="flex flex-wrap items-center gap-x-2 text-sm text-soft">
                <span>{rupees(dish.price)}</span>
                <Spice level={dish.spice_level} />
                <span className="first-letter:uppercase">
                  {dish.note ??
                    (dish.allergens.length > 0 &&
                      // Sent as "tree_nut".
                      `contains ${dish.allergens.join(", ").replaceAll("_", " ")}`)}
                </span>
              </p>
            </div>
            {dish.can_order && (
              <Quantity
                name={dish.name}
                quantity={quantity}
                onStep={(step) => onStep(dish.dish_id, step)}
              />
            )}
          </li>
        );
      })}
    </ul>
  );
}

function Quantity({
  name,
  quantity,
  onStep,
}: {
  name: string;
  quantity: number;
  onStep: (step: number) => void;
}) {
  const isAdded = quantity > 0;
  const keptFocus = useKeptFocus<HTMLDivElement>();
  return (
    <div
      {...keptFocus}
      className={`flex items-center rounded-lg ${isAdded ? "bg-ink text-counter" : ""}`}
    >
      {isAdded && (
        <>
          <button
            type="button"
            aria-label={`One less ${name}`}
            className="grid size-11 place-items-center"
            onClick={() => onStep(-1)}
          >
            <Icon name="minus" className="size-4" />
          </button>
          <span className="min-w-4 text-center font-semibold">{quantity}</span>
        </>
      )}
      {/* One button for the first and for more, so the keyboard stays on it. */}
      <button
        type="button"
        aria-label={isAdded ? `One more ${name}` : `Add ${name}`}
        className={
          isAdded ? "grid size-11 place-items-center" : "btn btn-plain min-w-20"
        }
        onClick={() => onStep(1)}
      >
        {isAdded ? <Icon name="plus" className="size-4" /> : "Add"}
      </button>
    </div>
  );
}

function MyItems({
  group: { me, my_items, host_name },
  error,
}: {
  group: GroupPage;
  error: string | null;
}) {
  const count = my_items.reduce((sum, item) => sum + item.quantity, 0);
  const total = my_items.reduce((sum, item) => sum + item.line_total, 0);
  return (
    <div className="ticket-shadow sticky bottom-0">
      <div
        className="ticket pb-[max(1rem,env(safe-area-inset-bottom))]"
        data-printing
      >
        <output className="flex justify-between gap-4 text-lg font-bold">
          {count === 0
            ? `Hi ${me?.name}, what would you like?`
            : `${me?.name}, ${plural(count, "item")}`}
          {count > 0 && (
            <Printed key={total} className="reprint text-base">
              {rupees(total)}
            </Printed>
          )}
        </output>
        <p className="text-sm text-soft">
          {count === 0
            ? "Pick from the menu above."
            : `It is in ${host_name}'s cart. ${host_name} places the order.`}
        </p>
        <ErrorNote>{error}</ErrorNote>
      </div>
    </div>
  );
}
