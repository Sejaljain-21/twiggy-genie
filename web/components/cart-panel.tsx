"use client";

import Link from "next/link";
import type { ReactNode, RefObject } from "react";
import { plural, rupees } from "@/lib/format";
import type { LiveState, Order } from "@/lib/types";
import { Icon } from "./icons";
import { progress } from "./order-ticket";
import { Printed } from "./ticket";

// On a phone the cart comes up from the bottom. On a computer it stands beside
// the chat, and next to the menu it comes in from the side.
export function CartSheet({
  sheet,
  children,
}: {
  sheet: RefObject<HTMLDialogElement | null>;
  children: ReactNode;
}) {
  return (
    <dialog ref={sheet} className="sheet" closedby="any" aria-label="Your cart">
      <div className="flex max-h-[90dvh] flex-col lg:h-dvh lg:max-h-none">
        <button
          type="button"
          aria-label="Close"
          className="grid size-12 place-items-center self-end"
          onClick={() => sheet.current?.close()}
        >
          <Icon name="close" />
        </button>
        {children}
      </div>
    </dialog>
  );
}

export function ActiveOrders({ orders }: { orders: Order[] }) {
  if (orders.length === 0) return null;
  return (
    <ul aria-label="Orders on the way" className="border-b border-line">
      {orders.map((order) => (
        <li key={order.order_id}>
          <Link
            href="/orders"
            className="flex min-h-14 items-center gap-3 px-5 hover:bg-steel"
          >
            <span className="min-w-0 flex-1 truncate font-semibold">
              {order.restaurant.name}
            </span>
            <span className="text-sm">{progress(order)}</span>
          </Link>
        </li>
      ))}
    </ul>
  );
}

// On a phone, the top of the ticket peeks out at the bottom of the screen.
export function TicketStrip({
  cart,
  active,
  onOpen,
}: {
  cart: LiveState["cart"];
  active: Order[];
  onOpen: () => void;
}) {
  const [order] = active;
  if (cart.item_count === 0 && !order) return null;
  return (
    <div className="ticket-shadow mx-auto w-full max-w-2xl px-5 lg:hidden">
      <button
        type="button"
        className="ticket flex min-h-14 w-full items-center gap-3 pt-3 pb-2 text-left"
        data-printing
        onClick={onOpen}
      >
        {cart.item_count > 0 ? (
          <>
            <span className="min-w-0 flex-1 truncate font-semibold">
              {plural(cart.item_count, "item")}
            </span>
            <Printed key={cart.total} className="reprint text-base">
              {rupees(cart.total)}
            </Printed>
          </>
        ) : (
          <>
            <span className="min-w-0 flex-1 truncate font-semibold">
              {order.restaurant.name}
            </span>
            <span className="text-sm">{progress(order)}</span>
          </>
        )}
        <span className="sr-only">Open your cart</span>
        <Icon name="up" />
      </button>
    </div>
  );
}
