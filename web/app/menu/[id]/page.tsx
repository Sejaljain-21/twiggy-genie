import Link from "next/link";
import { notFound } from "next/navigation";
import { Icon, Rating } from "@/components/icons";
import { MenuList } from "@/components/menu-list";
import { minutes, rupees } from "@/lib/format";
import { find, requireUser } from "@/lib/server";
import type { Menu } from "@/lib/types";

export default async function RestaurantPage({
  params,
}: PageProps<"/menu/[id]">) {
  const id = encodeURIComponent((await params).id);
  const user = await requireUser(`/menu/${id}`);
  const menu = await find<Menu>(`/api/restaurants/${id}/menu`);
  if (!menu) notFound();

  const { restaurant, message } = menu;
  // By name, so that the sizes of a dish stand together.
  const dishes = menu.dishes.toSorted(
    (a, b) => a.name.localeCompare(b.name) || a.price - b.price,
  );
  const canOrder = dishes.filter((dish) => dish.can_order);
  const times = canOrder.map((dish) => dish.eta_minutes);

  return (
    <div className="mx-auto max-w-3xl">
      <Link href="/menu" className="link text-sm">
        <Icon name="back" className="size-4" /> All restaurants
      </Link>
      <h1 className="mt-2 text-3xl leading-tight font-extrabold">
        {restaurant.name}
      </h1>
      <div className="mt-4 rounded-2xl border border-line p-4 shadow-[0_6px_16px_rgb(20_24_27/0.08)]">
        <p className="flex flex-wrap items-center gap-x-3 text-lg font-bold">
          <Rating value={restaurant.rating} />
          {canOrder.length > 0 && (
            <span>
              Items from{" "}
              {rupees(Math.min(...canOrder.map((dish) => dish.price)))}
            </span>
          )}
        </p>
        <p className="font-medium">{restaurant.cuisine}</p>
        {/* From there to here. */}
        <ul className="mt-3 border-t border-line pt-3">
          <Stop>
            <b className="font-semibold">{restaurant.distance_km} km away</b>{" "}
            <span className="text-soft">in a straight line</span>
          </Stop>
          {times.length > 0 && (
            <Stop>
              <b className="font-semibold">
                {minutes(Math.min(...times), Math.max(...times))}
              </b>{" "}
              <span className="text-soft">
                to {user.area || user.city}, cooking included
              </span>
            </Stop>
          )}
        </ul>
      </div>
      {canOrder.length === 0 && (
        <p className="mt-6 text-lg font-semibold">{message}</p>
      )}
      <MenuList restaurant={restaurant} dishes={dishes} />
    </div>
  );
}

// A dot on the way. The line leads to the next one.
function Stop({ children }: { children: React.ReactNode }) {
  return (
    <li className="relative pb-2 pl-6 before:absolute before:top-2 before:left-1 before:size-2 before:rounded-full before:bg-edge last:pb-0 not-last:after:absolute not-last:after:top-4 not-last:after:bottom-[-0.5rem] not-last:after:left-[0.45rem] not-last:after:w-px not-last:after:bg-edge">
      {children}
    </li>
  );
}
