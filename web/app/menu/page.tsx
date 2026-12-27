import Form from "next/form";
import Link from "next/link";
import { DishCard } from "@/components/dish-card";
import { DishPicture } from "@/components/dish-picture";
import { Icon, Rating } from "@/components/icons";
import { AddDish } from "@/components/menu-frame";
import { ScrollRow } from "@/components/scroll-row";
import { ShopCard } from "@/components/shop-card";
import { list } from "@/lib/format";
import { get, requireUser } from "@/lib/server";
import type { Nearby, Search, ShopCard as Shop, User } from "@/lib/types";

const SORTS = { eta: "Fastest", price: "Cheapest", rating: "Best rated" };
const TOP = 4;

const ORDER: Record<string, (shop: Shop) => number> = {
  eta: (shop) => shop.eta_from ?? Infinity,
  price: (shop) => shop.price_from ?? Infinity,
  rating: (shop) => -shop.rating,
};

type Asked = {
  q?: string;
  cuisine?: string;
  veg?: string;
  top?: string;
  sort?: string;
};

function address(path: string, params: Record<string, string | undefined>) {
  const given = Object.entries(params).filter(
    (param): param is [string, string] => Boolean(param[1]),
  );
  return given.length ? `${path}?${new URLSearchParams(given)}` : path;
}

export default async function MenuPage({ searchParams }: PageProps<"/menu">) {
  const params = await searchParams;
  // An address can name something twice. Then it is a list, and left out.
  const word = (name: string) => {
    const value = params[name];
    return typeof value === "string" ? value.trim().slice(0, 300) : undefined;
  };
  const sort = word("sort");
  const asked: Asked = {
    q: word("q"),
    cuisine: word("cuisine"),
    veg: word("veg") && "1",
    top: word("top") && "1",
    sort: sort && Object.hasOwn(SORTS, sort) ? sort : undefined,
  };
  const user = await requireUser(address("/menu", asked));

  return (
    <>
      <div className="flex flex-wrap items-center gap-x-6 gap-y-3">
        <Link
          href="/profile"
          aria-label={`Delivers to ${user.area || user.city}. Change it`}
          className="flex min-h-11 items-center gap-1.5"
        >
          <b className="font-bold underline decoration-2 underline-offset-4">
            {user.area || user.city}
          </b>
          {user.area && <span className="text-soft">{user.city}</span>}
          <Icon name="down" className="size-4" />
        </Link>
        <Form action="/menu" role="search" className="relative min-w-64 flex-1">
          <Icon
            name="search"
            className="pointer-events-none absolute top-3 left-3 size-5 text-soft"
          />
          {/* A new address gets a new field, so it always shows what was asked. */}
          <input
            key={asked.q}
            type="search"
            name="q"
            aria-label="Search for restaurants and dishes"
            placeholder="Search a dish or restaurant, or “spicy under ₹300”"
            maxLength={300}
            enterKeyHint="search"
            className="field pl-10"
            defaultValue={asked.q}
          />
        </Form>
      </div>
      {asked.q ? (
        <Results asked={asked} user={user} />
      ) : (
        <City asked={asked} user={user} />
      )}
    </>
  );
}

// ── Every restaurant ──────────────────────────────────────────────────────

async function City({ asked, user }: { asked: Asked; user: User }) {
  const { restaurants, dishes, filters } = await get<Nearby>(
    address("/api/nearby", { veg_only: asked.veg && "true" }),
  );
  const cuisines = [...new Set(restaurants.map((shop) => shop.cuisine))].sort();
  let shown = restaurants.filter(
    (shop) =>
      (!asked.cuisine || shop.cuisine === asked.cuisine) &&
      (!asked.top || shop.rating >= TOP),
  );
  if (asked.sort) {
    const place = ORDER[asked.sort];
    // Places that cannot deliver now stay at the end.
    shown = shown.toSorted(
      (a, b) => Number(b.is_open) - Number(a.is_open) || place(a) - place(b),
    );
  }

  return (
    <div className="mt-8 grid grid-cols-[minmax(0,1fr)] gap-10">
      <h1 className="sr-only">Menu</h1>
      <ScrollRow title={`${user.name}, what’s on your mind?`}>
        {dishes.map((name) => (
          <li key={name} className="shrink-0">
            <Link
              href={address("/menu", { q: name, veg: asked.veg })}
              className="group block w-24 text-center sm:w-32"
            >
              <DishPicture
                name={name}
                className="aspect-square w-full rounded-full transition-transform duration-300 ease-out group-hover:scale-105 motion-reduce:transition-none"
              />
              <span className="mt-2 block text-sm leading-tight font-medium text-balance sm:text-base">
                {name}
              </span>
            </Link>
          </li>
        ))}
      </ScrollRow>

      <section className="border-t border-line pt-8">
        <h2 className="text-2xl leading-tight font-extrabold">
          Restaurants with online food delivery in {user.city}
        </h2>
        <Narrow asked={asked} user={user} cuisines={cuisines} />
        <Rules filters={filters} />
        {shown.length === 0 && (
          <p className="mt-8 text-lg">No restaurant fits all of that.</p>
        )}
        <ul className="mt-6 grid grid-cols-1 gap-x-7 gap-y-6 sm:grid-cols-2 sm:gap-y-9 md:grid-cols-3 xl:grid-cols-4">
          {withPictures(shown).map(({ shop, picture }) => (
            <ShopCard key={shop.restaurant_id} shop={shop} picture={picture} />
          ))}
        </ul>
      </section>
    </div>
  );
}

// Many places are known for the same dish. Each shows one that no card before
// it has, as long as there is one.
function withPictures(shops: Shop[]) {
  const used = new Set<string>();
  return shops.map((shop) => {
    const picture =
      shop.known_for.find((name) => !used.has(name)) ?? shop.known_for.at(0);
    if (picture) used.add(picture);
    return { shop, picture };
  });
}

// ── What a search found ───────────────────────────────────────────────────

async function Results({ asked, user }: { asked: Asked; user: User }) {
  const found = await get<Search>(
    // No city has more than 20 restaurants, so this is all of them.
    address("/api/restaurants", {
      limit: "20",
      query: asked.q,
      cuisine: asked.cuisine,
      veg_only: asked.veg && "true",
      min_rating: asked.top && `${TOP}`,
      sort_by: asked.sort,
    }),
  );
  return (
    <div className="mt-6">
      <Link href="/menu" className="link text-sm">
        <Icon name="back" className="size-4" /> All restaurants
      </Link>
      <h1 className="mt-1 text-2xl leading-tight font-extrabold">
        Results for “{asked.q}”
      </h1>
      <output className="mt-1 block text-soft">{found.message}</output>
      <Narrow asked={asked} user={user} />

      <div className="mt-6 grid grid-cols-1 gap-8">
        {found.restaurants.map((shop) => (
          <section
            key={shop.restaurant_id}
            className="rounded-2xl border border-line px-4 pt-4"
          >
            <Link
              href={`/menu/${shop.restaurant_id}`}
              className="group flex items-center gap-4"
            >
              <span className="min-w-0 flex-1">
                <h2 className="text-lg leading-tight font-bold group-hover:underline">
                  {shop.name}
                </h2>
                <span className="flex flex-wrap items-center gap-x-3 text-soft">
                  <Rating value={shop.rating} />
                  {shop.cuisine}, {shop.distance_km} km
                </span>
              </span>
              <Icon name="open" />
            </Link>
            <ul className="mt-3 grid grid-cols-1 gap-x-10 border-t border-line lg:grid-cols-2">
              {shop.matching_dishes.map((dish) => (
                <DishCard key={dish.dish_id} dish={dish}>
                  <AddDish dish={dish} restaurant={shop} />
                </DishCard>
              ))}
            </ul>
            {shop.more_dishes > 0 && (
              <Link
                href={`/menu/${shop.restaurant_id}`}
                className="link mb-2 text-sm"
              >
                {shop.more_dishes} more from {shop.name}
              </Link>
            )}
          </section>
        ))}
      </div>

      {found.alternatives.length > 0 && (
        <section className="mt-6">
          <h2 className="text-xl font-extrabold">These come close</h2>
          <ul className="mt-2 grid grid-cols-1 gap-x-10 lg:grid-cols-2">
            {found.alternatives.map((dish) => (
              <DishCard key={dish.dish_id} dish={dish}>
                <AddDish
                  dish={dish}
                  restaurant={{
                    restaurant_id: dish.restaurant_id,
                    name: dish.restaurant_name,
                  }}
                />
              </DishCard>
            ))}
          </ul>
        </section>
      )}

      {found.hidden.length > 0 && (
        <details className="mt-8 text-sm text-soft">
          <summary className="min-h-11 py-3 font-medium">
            What was left out, and why
          </summary>
          <ul className="list-disc pl-5">
            {found.hidden.map((reason) => (
              <li key={reason}>{reason}</li>
            ))}
          </ul>
        </details>
      )}
    </div>
  );
}

// ── Narrowing ─────────────────────────────────────────────────────────────

function Narrow({
  asked,
  user,
  cuisines = [],
}: {
  asked: Asked;
  user: User;
  cuisines?: string[];
}) {
  const eatsOnlyVeg = user.diet === "veg" || user.diet === "jain";
  return (
    <nav aria-label="Narrow the list">
      {/* One line to swipe on a phone, where three lines would hide the food. */}
      <ul className="-mx-4 mt-4 flex gap-2 overflow-x-auto px-4 py-0.5 [scrollbar-width:none] sm:flex-wrap">
        {Object.entries(SORTS).map(([sort, name]) => (
          <Choice key={sort} asked={asked} change={{ sort }}>
            {name}
          </Choice>
        ))}
        <Choice asked={asked} change={{ top: "1" }}>
          {`Rated ${TOP.toFixed(1)}+`}
        </Choice>
        {!eatsOnlyVeg && (
          <Choice asked={asked} change={{ veg: "1" }}>
            Vegetarian
          </Choice>
        )}
        {cuisines.map((cuisine) => (
          <Choice key={cuisine} asked={asked} change={{ cuisine }}>
            {cuisine}
          </Choice>
        ))}
      </ul>
    </nav>
  );
}

// A link to the same page with one thing changed. Pressed again, it is undone.
function Choice({
  asked,
  change,
  children,
}: {
  asked: Asked;
  change: Asked;
  children: string;
}) {
  const [[name, value]] = Object.entries(change) as [[keyof Asked, string]];
  const isOn = asked[name] === value;
  return (
    <li>
      <Link
        href={address("/menu", { ...asked, [name]: isOn ? undefined : value })}
        aria-current={isOn || undefined}
        scroll={false}
        className="chip rounded-full whitespace-nowrap aria-[current=true]:[scroll-initial-target:nearest] aria-[current=true]:bg-ink aria-[current=true]:text-counter"
      >
        {children}
      </Link>
    </li>
  );
}

function Rules({ filters }: { filters: string[] }) {
  if (filters.length === 0) return null;
  return (
    <p className="mt-3 text-sm text-soft">
      Prices and times are for dishes that fit you: {list(filters)}.{" "}
      <Link href="/profile" className="underline underline-offset-2">
        Change your profile
      </Link>
    </p>
  );
}
