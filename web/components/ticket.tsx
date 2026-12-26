import type { ComponentProps, ReactNode } from "react";
import { rupees } from "@/lib/format";
import type { CartItem, OrderItem, RestaurantName } from "@/lib/types";
import { Spice, VegMark } from "./icons";

// The kitchen order ticket. The cart, the preview and the order are all drawn
// on one, so people see the same piece of paper move through the kitchen.
export function Ticket({
  isPrinting,
  isSecondCopy,
  children,
}: {
  isPrinting?: boolean;
  isSecondCopy?: boolean;
  children: ReactNode;
}) {
  return (
    <div className="ticket-shadow">
      <div
        className="ticket"
        data-printing={isPrinting || undefined}
        data-second={isSecondCopy || undefined}
      >
        {children}
      </div>
    </div>
  );
}

export function TicketHead({
  restaurant,
  note,
}: {
  restaurant: RestaurantName;
  note: ReactNode;
}) {
  return (
    <header className="flex items-start justify-between gap-4 pb-3">
      <div>
        <h2 className="font-stretch-expanded text-xl leading-tight font-bold">
          {restaurant.name}
        </h2>
        <p className="text-sm text-soft">{restaurant.cuisine}</p>
      </div>
      <p className="font-stretch-semi-condensed shrink-0 pt-1 text-sm text-soft">
        {note}
      </p>
    </header>
  );
}

type Line = OrderItem &
  Partial<Pick<CartItem, "line_id" | "veg_type" | "spice_level">>;

// `children` adds something of its own to each line.
export function TicketLines<Item extends Line>({
  items,
  children,
}: {
  items: Item[];
  children?: (item: Item) => ReactNode;
}) {
  return (
    <ul className="ticket-cut pt-2">
      {items.map((item, index) => (
        // Two friends can have the same dish. The lines of an order have no id,
        // but they never change.
        <TicketLine key={item.line_id ?? index} item={item}>
          {children?.(item)}
        </TicketLine>
      ))}
    </ul>
  );
}

function TicketLine({ item, children }: { item: Line; children: ReactNode }) {
  return (
    <li className="grid grid-cols-[1.75rem_1fr_auto] items-baseline gap-x-1 py-1.5">
      <Printed key={item.quantity} className="reprint font-semibold">
        {item.quantity}
      </Printed>
      <span className="leading-snug font-medium">
        {item.veg_type && (
          <span className="mr-1.5 align-[-0.08em]">
            <VegMark type={item.veg_type} />
          </span>
        )}
        {item.name}
      </span>
      <Printed className="pl-2">{rupees(item.line_total)}</Printed>
      <div className="col-span-2 col-start-2 flex flex-wrap items-center gap-x-3 text-sm text-soft">
        {item.spice_level !== undefined && <Spice level={item.spice_level} />}
        {item.added_by && <span>{item.added_by} added this</span>}
        {children}
      </div>
    </li>
  );
}

export function TicketTotal({ total }: { total: number }) {
  return (
    <p className="ticket-cut mt-2 flex items-baseline justify-between pt-3 text-lg font-bold">
      Total
      <Printed key={total} className="reprint text-lg">
        {rupees(total)}
      </Printed>
    </p>
  );
}

// Numbers on the ticket come out of the printer, so they use its typeface.
export function Printed({ className = "", ...rest }: ComponentProps<"span">) {
  return (
    <span
      // Anek stands in for the missing rupee sign, scaled to match.
      className={`font-stretch-condensed font-mono text-sm [font-size-adjust:from-font] ${className}`}
      {...rest}
    />
  );
}
