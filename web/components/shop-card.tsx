import Link from "next/link";
import { list, minutes, rupees } from "@/lib/format";
import type { ShopCard as Shop } from "@/lib/types";
import { DishPicture } from "./dish-picture";
import { Rating } from "./icons";

// One restaurant in the list. `picture` is a dish that it sells. On a phone the
// picture stands to the left of the words, so that more places fit the screen.
export function ShopCard({ shop, picture }: { shop: Shop; picture?: string }) {
  const { price_from, eta_from, eta_to } = shop;
  const canOrder = shop.is_open && price_from !== null;
  const why = shop.is_open ? "Nothing here fits your profile" : "Closed now";
  return (
    <li>
      <Link
        href={`/menu/${shop.restaurant_id}`}
        className="group flex items-center gap-4 rounded-2xl sm:block"
      >
        <div
          className={`relative aspect-square w-36 shrink-0 overflow-hidden rounded-2xl sm:aspect-4/3 sm:w-auto bg-steel shadow-[0_2px_10px_rgb(20_24_27/0.14)] ${canOrder ? "" : "grayscale"}`}
        >
          {picture && (
            <DishPicture
              name={picture}
              className="size-full transition-transform duration-300 ease-out group-hover:scale-105 motion-reduce:transition-none"
            />
          )}
          <p className="absolute inset-x-0 bottom-0 bg-linear-to-t from-black/85 to-transparent px-3 pt-12 pb-2 leading-tight sm:text-xl font-extrabold text-white">
            {canOrder ? `Items from ${rupees(price_from)}` : why}
          </p>
        </div>
        <div
          className={`min-w-0 flex-1 sm:px-1 sm:pt-2.5 ${canOrder ? "" : "text-soft"}`}
        >
          <h3 className="truncate text-lg leading-tight font-bold group-hover:underline">
            {shop.name}
          </h3>
          <p className="mt-0.5 flex flex-wrap items-center gap-x-2">
            <Rating value={shop.rating} />
            {canOrder && eta_from !== null && eta_to !== null && (
              <span className="font-semibold">{minutes(eta_from, eta_to)}</span>
            )}
          </p>
          {shop.known_for.length > 0 && (
            <p className="truncate text-soft">{list(shop.known_for)}</p>
          )}
          <p className="text-soft">
            {shop.cuisine}, {shop.distance_km} km
          </p>
        </div>
      </Link>
    </li>
  );
}
