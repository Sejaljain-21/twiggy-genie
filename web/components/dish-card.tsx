import type { ReactNode } from "react";
import { list, rupees } from "@/lib/format";
import type { Dish } from "@/lib/types";
import { DishPicture } from "./dish-picture";
import { Rating, Spice, VegMark } from "./icons";

// A dish on the menu, with its picture. `note` says why it cannot be ordered,
// and `children` is the button on the picture.
export function DishCard({
  dish,
  note,
  children,
}: {
  dish: Dish;
  note?: string;
  children?: ReactNode;
}) {
  return (
    <li className={`flex gap-4 py-5 ${note ? "text-soft" : ""}`}>
      <div className="min-w-0 flex-1">
        <VegMark type={dish.veg_type} />
        <h4 className="text-lg leading-snug font-bold">{dish.name}</h4>
        <p className="font-semibold">{rupees(dish.price)}</p>
        <p className="mt-1.5 flex flex-wrap items-center gap-x-3 text-sm">
          <Rating value={dish.rating} />
          <Spice level={dish.spice_level} />
          {!note && <span className="text-soft">{dish.eta_minutes} min</span>}
        </p>
        <p className="mt-1.5 text-sm text-soft first-letter:uppercase">
          {note ??
            (dish.allergens.length > 0
              ? // Sent as "tree_nut".
                `contains ${list(dish.allergens).replaceAll("_", " ")}`
              : "no allergens on the label")}
        </p>
      </div>
      <div className={`relative w-34 shrink-0 ${children ? "pb-5" : ""}`}>
        <DishPicture
          name={dish.name}
          className={`h-32 w-full rounded-2xl ${note ? "opacity-60 grayscale" : ""}`}
        />
        {children && (
          <div className="absolute inset-x-0 bottom-0 flex justify-center">
            {children}
          </div>
        )}
      </div>
    </li>
  );
}
