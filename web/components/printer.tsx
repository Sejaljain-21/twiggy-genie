"use client";

import {
  type Dispatch,
  type ReactNode,
  type RefObject,
  type SetStateAction,
  useEffect,
  useRef,
} from "react";
import { clock, list, plural, ruleWords, rupees } from "@/lib/format";
import { call, useQueue, useRequest } from "@/lib/request";
import type { Cart, CartItem, Group } from "@/lib/types";
import { useKeptFocus } from "@/lib/use-kept-focus";
import { AskButton, CopyField, ErrorNote } from "./controls";
import { Icon } from "./icons";
import { Ticket, TicketHead, TicketLines, TicketTotal } from "./ticket";

// The live cart: a ticket that is still in the printer.
export function Printer({
  cart,
  onCart,
  connected,
  isAsking,
  busy,
  onOrder,
}: {
  cart: Cart;
  onCart: Dispatch<SetStateAction<Cart>>;
  connected: boolean;
  isAsking: boolean;
  busy: boolean;
  onOrder: () => void;
}) {
  const paper = useRef<HTMLDivElement>(null);
  usePaperFeed(paper);
  const keptFocus = useKeptFocus<HTMLElement>();
  const { error, add } = useQueue();
  const { restaurant, items } = cart;

  // The next press in the queue starts before the screen is drawn again, so the
  // newest cart is kept here as well.
  const newest = useRef(cart);
  useEffect(() => {
    newest.current = cart;
  }, [cart]);

  function change(
    { line_id }: CartItem,
    request: (line: CartItem) => Promise<Cart>,
  ) {
    add(async () => {
      const line = newest.current.items.find(
        (item) => item.line_id === line_id,
      );
      if (!line) return; // the press before this one took it off
      newest.current = await request(line);
      onCart(newest.current);
    });
  }

  if (!restaurant || items.length === 0) {
    return (
      <Slot
        region={keptFocus}
        paper={paper}
        ticket={
          <p className="py-2 text-center text-soft">
            Nothing here yet. Tell Genie what you feel like, or pick from the
            menu.
          </p>
        }
      />
    );
  }

  const rules = ruleWords(cart.order_rules);
  const isClosed = !restaurant.is_open;

  return (
    <Slot
      region={keptFocus}
      paper={paper}
      ticket={
        <>
          <TicketHead
            restaurant={restaurant}
            note={connected ? "Not ordered yet" : "Reconnecting"}
          />
          <TicketLines items={items}>
            {(item) => (
              <>
                {item.added_by ? (
                  <TakeOff
                    item={item}
                    onTakeOff={() =>
                      change(item, ({ line_id }) =>
                        call<Cart>("DELETE", `/api/cart/lines/${line_id}`),
                      )
                    }
                  />
                ) : (
                  <Stepper
                    item={item}
                    onStep={(step) =>
                      change(item, ({ dish_id, quantity }) =>
                        call<Cart>("PATCH", `/api/cart/items/${dish_id}`, {
                          quantity: quantity + step,
                        }),
                      )
                    }
                  />
                )}
                {!isClosed && <Problems cart={cart} item={item} />}
              </>
            )}
          </TicketLines>
          <TicketTotal total={cart.total} />
          <div className="mt-1 text-sm text-soft">
            {cart.eta_minutes !== null && (
              <p>About {cart.eta_minutes} minutes to your door.</p>
            )}
            {cart.over_budget && cart.budget !== null && (
              <p>Above your usual {rupees(cart.budget)}.</p>
            )}
            {rules.length > 0 && (
              <div className="flex flex-wrap items-center gap-x-2">
                For this order: {list(rules)}.
                <AskButton
                  label="Drop the rules"
                  title="Drop the rules for this order?"
                  detail={`Genie keeps to "${list(rules)}" until you do. Your profile stays as it is.`}
                  yes="Yes, drop them"
                  onYes={async () =>
                    onCart(await call<Cart>("DELETE", "/api/cart/rules"))
                  }
                />
              </div>
            )}
          </div>
          {isClosed && (
            <p className="mt-2 font-medium text-chilli">
              {restaurant.name} is closed now, so it cannot take this order.
            </p>
          )}
          {!isClosed && cart.problems.length > 0 && (
            <p className="mt-2 font-medium">
              Take off the dishes marked in red to order.
            </p>
          )}
          <ErrorNote>{error}</ErrorNote>
        </>
      }
    >
      <button
        type="button"
        className={`btn w-full ${isAsking ? "btn-plain" : "btn-main"}`}
        disabled={busy || isClosed || cart.problems.length > 0}
        onClick={onOrder}
      >
        Place the order
      </button>
      <div className="flex flex-wrap items-center justify-between gap-x-4">
        <Share
          group={cart.group}
          onGroup={(group) => onCart((cart) => ({ ...cart, group }))}
        />
        <AskButton
          label="Empty the cart"
          title="Empty the cart?"
          detail={`${plural(cart.item_count, "item")} from ${restaurant.name} will be taken off.`}
          yes="Yes, empty it"
          onYes={async () => onCart(await call<Cart>("DELETE", "/api/cart"))}
        />
      </div>
      <output className="sr-only">
        {plural(cart.item_count, "item")} in the cart, {rupees(cart.total)}
      </output>
    </Slot>
  );
}

function Slot({
  region,
  paper,
  ticket,
  children,
}: {
  region: ReturnType<typeof useKeptFocus<HTMLElement>>;
  paper: RefObject<HTMLDivElement | null>;
  ticket: ReactNode;
  children?: ReactNode;
}) {
  return (
    <section
      {...region}
      aria-label="Your cart"
      className="flex min-h-0 flex-1 flex-col"
    >
      {/* Reversed, so a long ticket stays at its newest end. */}
      <div className="flex min-h-0 flex-1 flex-col-reverse overflow-x-clip overflow-y-auto overscroll-contain px-5 pt-6 [scrollbar-width:thin]">
        <div ref={paper}>
          <Ticket isPrinting>{ticket}</Ticket>
        </div>
      </div>
      <div className="printer relative px-3">
        <div className="min-h-8 px-2 py-3">{children}</div>
      </div>
    </section>
  );
}

// New lines come out of the slot below. The paper starts lower by as much as it
// has grown, and is then fed up in small steps like a real printer does it.
function usePaperFeed(paper: RefObject<HTMLDivElement | null>) {
  useEffect(() => {
    const element = paper.current;
    if (!element) return;
    let height = 0;
    const observer = new ResizeObserver(() => {
      const grown = element.offsetHeight - height;
      const isFirst = height === 0;
      height = element.offsetHeight;
      const calm = matchMedia("(prefers-reduced-motion: reduce)").matches;
      if (isFirst || grown <= 0 || calm) return;
      element.animate(
        { transform: [`translateY(${grown}px)`, "none"] },
        {
          duration: Math.min(grown * 4, 700),
          easing: `steps(${Math.ceil(grown / 12)})`,
        },
      );
    });
    observer.observe(element);
    return () => observer.disconnect();
  }, [paper]);
}

function Stepper({
  item,
  onStep,
}: {
  item: CartItem;
  onStep: (step: number) => void;
}) {
  return (
    <span className="-my-1.5 -mr-3 ml-auto flex text-ink">
      <button
        type="button"
        aria-label={`One less ${item.name}`}
        className="grid size-11 place-items-center active:scale-90"
        onClick={() => onStep(-1)}
      >
        <Icon name="minus" className="size-4" />
      </button>
      <button
        type="button"
        aria-label={`One more ${item.name}`}
        className="grid size-11 place-items-center active:scale-90"
        onClick={() => onStep(1)}
      >
        <Icon name="plus" className="size-4" />
      </button>
    </span>
  );
}

// A dish that a friend added. How many they want is up to them.
function TakeOff({
  item,
  onTakeOff,
}: {
  item: CartItem;
  onTakeOff: () => void;
}) {
  return (
    <button
      type="button"
      aria-label={`Take off ${item.name}, added by ${item.added_by}`}
      className="link -my-1.5 ml-auto"
      onClick={onTakeOff}
    >
      Take off
    </button>
  );
}

function Problems({ cart, item }: { cart: Cart; item: CartItem }) {
  return cart.problems
    .filter(({ dish_id }) => dish_id === item.dish_id)
    .map(({ reason }) => (
      <span
        key={reason}
        className="w-full font-semibold text-chilli first-letter:uppercase"
      >
        {reason}
      </span>
    ));
}

function Share({
  group,
  onGroup,
}: {
  group: Group | null;
  onGroup: (group: Group | null) => void;
}) {
  const { busy, error, run } = useRequest();

  if (!group) {
    return (
      <div>
        <button
          type="button"
          className="link"
          aria-disabled={busy}
          onClick={() =>
            run(async () => onGroup(await call<Group>("POST", "/api/group")))
          }
        >
          <Icon name="friends" /> Order with friends
        </button>
        <ErrorNote>{error}</ErrorNote>
      </div>
    );
  }

  const guests = group.guests.map(({ name }) => name);
  return (
    <div className="w-full pt-3 text-sm">
      <p className="mb-2">
        Send this link to your friends. They can add dishes until{" "}
        {clock(group.expires_at)}, without an account.
      </p>
      <CopyField label="Link for your friends" text={group.url} />
      <div className="flex items-center justify-between gap-4">
        <p>
          {guests.length ? `${list(guests)} joined.` : "Nobody has joined yet."}
        </p>
        <button
          type="button"
          className="link"
          aria-disabled={busy}
          onClick={() =>
            run(async () => {
              await call("DELETE", "/api/group");
              onGroup(null);
            })
          }
        >
          Stop sharing
        </button>
      </div>
      <ErrorNote>{error}</ErrorNote>
    </div>
  );
}
