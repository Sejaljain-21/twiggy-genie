"use client";

import type { ReactNode } from "react";
import { rupees } from "@/lib/format";
import type { Dish } from "@/lib/types";
import { useKeptFocus } from "@/lib/use-kept-focus";
import { Icon, Spice, VegMark } from "./icons";

// One dish on a menu. `note` says why it cannot be ordered, and `children` is
// the button next to it.
export function DishLine({
  dish,
  from,
  muted,
  children,
}: {
  dish: Dish & { note?: string | null };
  from?: string;
  muted?: boolean;
  children?: ReactNode;
}) {
  return (
    <li className="flex items-center gap-3 py-2">
      <div className={`min-w-0 flex-1 ${muted ? "text-soft" : ""}`}>
        <p className="flex items-baseline gap-2 leading-snug font-medium">
          <VegMark type={dish.veg_type} />
          {dish.name}
        </p>
        <p className="flex flex-wrap items-center gap-x-2 text-sm text-soft">
          <span>{rupees(dish.price)}</span>
          <Spice level={dish.spice_level} />
          {from && <span>{from}</span>}
          <span className="first-letter:uppercase">
            {dish.note ??
              (dish.allergens.length > 0 &&
                // Sent as "tree_nut".
                `contains ${dish.allergens.join(", ").replaceAll("_", " ")}`)}
          </span>
        </p>
      </div>
      {children}
    </li>
  );
}

export function Quantity({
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
      className="flex h-11 w-28 items-center justify-between rounded-lg border border-line bg-counter text-lg font-extrabold text-veg shadow-[0_3px_8px_rgb(20_24_27/0.14)]"
    >
      {isAdded && (
        <>
          <button
            type="button"
            aria-label={`One less ${name}`}
            className="grid h-full w-10 place-items-center"
            onClick={() => onStep(-1)}
          >
            <Icon name="minus" className="size-4" />
          </button>
          <span className="min-w-4 text-center">{quantity}</span>
        </>
      )}
      {/* One button for the first and for more, so the keyboard stays on it. */}
      <button
        type="button"
        aria-label={isAdded ? `One more ${name}` : `Add ${name}`}
        className={`grid h-full place-items-center ${isAdded ? "w-10" : "w-full"}`}
        onClick={() => onStep(1)}
      >
        {isAdded ? <Icon name="plus" className="size-4" /> : "Add"}
      </button>
    </div>
  );
}
