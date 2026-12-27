"use client";

import { type ReactNode, useState } from "react";
import { kindOf } from "@/lib/format";
import type { MenuDish, Restaurant } from "@/lib/types";
import { DishCard } from "./dish-card";
import { Icon } from "./icons";
import { AddDish } from "./menu-frame";

const RECOMMENDED = 5;
const TOP = 4.5;

// The menu of one restaurant, in sections that fold.
export function MenuList({
  restaurant,
  dishes,
}: {
  restaurant: Restaurant;
  dishes: MenuDish[];
}) {
  const [text, setText] = useState("");
  const [vegOnly, setVegOnly] = useState(false);
  const [topOnly, setTopOnly] = useState(false);

  const words = text.toLowerCase().split(/\s+/).filter(Boolean);
  const isNarrowed = words.length > 0 || vegOnly || topOnly;
  const shown = dishes.filter(
    (dish) =>
      words.every((word) => dish.name.toLowerCase().includes(word)) &&
      (!vegOnly || dish.veg_type === "veg") &&
      (!topOnly || dish.rating >= TOP),
  );
  const canOrder = shown.filter((dish) => dish.can_order);
  const cannotOrder = shown.filter((dish) => !dish.can_order);
  const kinds = Map.groupBy(canOrder, (dish) => kindOf(dish.name));
  const best = canOrder
    .toSorted((a, b) => b.rating - a.rating || a.price - b.price)
    .slice(0, RECOMMENDED);
  const isMixed = new Set(dishes.map((dish) => dish.veg_type)).size > 1;

  return (
    <>
      <div className="mt-6 grid gap-3">
        <SearchField
          label={`Search in ${restaurant.name}`}
          value={text}
          onChange={setText}
        />
        <div className="flex flex-wrap gap-2">
          {isMixed && (
            <Toggle isOn={vegOnly} onChange={setVegOnly}>
              Vegetarian
            </Toggle>
          )}
          <Toggle isOn={topOnly} onChange={setTopOnly}>
            Rated {TOP}+
          </Toggle>
        </div>
      </div>

      <output className="mt-6 block text-soft empty:hidden">
        {shown.length === 0
          ? "No dish here fits that."
          : isNarrowed
            ? `${canOrder.length} of ${dishes.length} dishes`
            : ""}
      </output>

      <div className="mt-2 divide-y-8 divide-steel">
        {!isNarrowed && kinds.size > 1 && (
          <Section title="Recommended" count={best.length}>
            {best.map((dish) => (
              <DishCard key={dish.dish_id} dish={dish}>
                <AddDish dish={dish} restaurant={restaurant} />
              </DishCard>
            ))}
          </Section>
        )}
        {[...kinds].map(([kind, dishes]) => (
          <Section key={kind} title={kind} count={dishes.length}>
            {dishes.map((dish) => (
              <DishCard key={dish.dish_id} dish={dish}>
                <AddDish dish={dish} restaurant={restaurant} />
              </DishCard>
            ))}
          </Section>
        ))}
        {cannotOrder.length > 0 && (
          <Section
            title={restaurant.is_open ? "Not for you" : "What it sells"}
            count={cannotOrder.length}
          >
            {cannotOrder.map((dish) => (
              <DishCard
                key={dish.dish_id}
                dish={dish}
                note={dish.blocked_by.join(", ")}
              />
            ))}
          </Section>
        )}
      </div>
    </>
  );
}

function Section({
  title,
  count,
  children,
}: {
  title: string;
  count: number;
  children: ReactNode;
}) {
  return (
    <details open className="group">
      <summary className="flex min-h-16 list-none items-center justify-between gap-4 text-xl [&::-webkit-details-marker]:hidden">
        <h3 className="font-extrabold">
          {title} ({count})
        </h3>
        <Icon
          name="down"
          className="size-6 transition-transform group-open:rotate-180 motion-reduce:transition-none"
        />
      </summary>
      <ul className="divide-y divide-line border-t border-line">{children}</ul>
    </details>
  );
}

function SearchField({
  label,
  value,
  onChange,
}: {
  label: string;
  value: string;
  onChange: (text: string) => void;
}) {
  return (
    <div className="relative">
      <Icon
        name="search"
        className="pointer-events-none absolute top-3 left-3 size-5 text-soft"
      />
      <input
        type="search"
        aria-label={label}
        placeholder={label}
        enterKeyHint="search"
        className="field pl-10"
        value={value}
        onChange={(event) => onChange(event.target.value)}
      />
    </div>
  );
}

function Toggle({
  isOn,
  onChange,
  children,
}: {
  isOn: boolean;
  onChange: (isOn: boolean) => void;
  children: ReactNode;
}) {
  return (
    <button
      type="button"
      aria-pressed={isOn}
      className="chip aria-pressed:bg-ink aria-pressed:text-counter"
      onClick={() => onChange(!isOn)}
    >
      {children}
    </button>
  );
}
