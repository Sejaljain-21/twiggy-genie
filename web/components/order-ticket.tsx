"use client";

import { useState } from "react";
import { clock } from "@/lib/format";
import { call } from "@/lib/request";
import type { Order, OrderStatus } from "@/lib/types";
import { AskButton } from "./controls";
import {
  Printed,
  Ticket,
  TicketHead,
  TicketLines,
  TicketTotal,
} from "./ticket";

export const STATUS_WORDS: Record<OrderStatus, string> = {
  PLACED: "Placed",
  ACCEPTED: "Accepted",
  PREPARING: "Preparing",
  OUT_FOR_DELIVERY: "On the way",
  DELIVERED: "Delivered",
  CANCELLED: "Cancelled",
};

export function isOver({ status }: Order) {
  return status === "DELIVERED" || status === "CANCELLED";
}

// "On the way, here about 8:42 pm"
export function progress({ status, arrives_at }: Order) {
  return `${STATUS_WORDS[status]}, here about ${clock(arrives_at)}`;
}

// Reads out each step of the orders, for people who do not see the stamps. When
// the live connection is lost, everybody sees that instead.
export function OrderNews({
  orders,
  connected,
}: {
  orders: Order[];
  connected: boolean;
}) {
  const lastStep = ({ steps }: Order) =>
    steps.findLast(({ done }) => done)?.at ?? "";
  const [newest] = orders.toSorted((a, b) =>
    lastStep(b).localeCompare(lastStep(a)),
  );
  return (
    <output className={connected ? "sr-only" : "text-sm text-soft"}>
      {connected
        ? newest && `${newest.restaurant.name}: ${STATUS_WORDS[newest.status]}`
        : "Reconnecting"}
    </output>
  );
}

// A placed order: the same ticket, stamped by the kitchen as it moves along.
export function OrderTicket({
  order,
  onChange,
}: {
  order: Order;
  onChange: (order: Order) => void;
}) {
  const isCancelled = order.status === "CANCELLED";
  return (
    <Ticket>
      <TicketHead
        restaurant={order.restaurant}
        note={<Printed>{order.order_id}</Printed>}
      />
      {isCancelled ? (
        <p className="ticket-cut py-4">
          <span className="stamp text-lg text-chilli">Cancelled</span>
        </p>
      ) : (
        <Stamps order={order} />
      )}
      <TicketLines items={order.items} />
      <TicketTotal total={order.total} />
      <div className="mt-1 text-sm text-soft">
        <p>{whereTo(order)}</p>
        {order.next_change_at && order.sim_speed > 1 && (
          <p>
            This demo kitchen runs {order.sim_speed} times faster than a real
            one.
          </p>
        )}
        {order.can_cancel && (
          <AskButton
            label={`Cancel, until ${clock(order.cancel_until)}`}
            title="Cancel this order?"
            detail={`${order.restaurant.name} will stop. After the cooking starts, it cannot be cancelled.`}
            yes="Yes, cancel it"
            onYes={async () =>
              onChange(
                await call<Order>(
                  "POST",
                  `/api/orders/${order.order_id}/cancel`,
                ),
              )
            }
          />
        )}
      </div>
    </Ticket>
  );
}

function whereTo({ status, placed_at, deliver_to }: Order) {
  if (status === "CANCELLED") return `Placed at ${clock(placed_at)}.`;
  const verb = status === "DELIVERED" ? "Delivered to" : "Going to";
  return `${verb} ${deliver_to}.`;
}

function Stamps({ order }: { order: Order }) {
  // Only a stamp that lands while you are watching is animated.
  const [statusAtFirst] = useState(order.status);
  // The ticket itself says that it was placed.
  const stamps = order.steps.filter((step) => step.status !== "PLACED");

  return (
    <ol className="ticket-cut grid grid-cols-2 gap-x-4 gap-y-3 py-4">
      {stamps.map((step) => (
        <li key={step.status} className="flex flex-col items-start gap-1">
          {step.done ? (
            <span
              className={`stamp ${order.status !== statusAtFirst && order.status === step.status ? "stamp-lands" : ""}`}
            >
              {STATUS_WORDS[step.status]}
            </span>
          ) : (
            <span className="font-stretch-semi-condensed py-1 text-soft">
              {STATUS_WORDS[step.status]}
            </span>
          )}
          <Printed className="text-soft">
            {step.done ? "" : "about "}
            {clock(step.at)}
          </Printed>
        </li>
      ))}
    </ol>
  );
}
