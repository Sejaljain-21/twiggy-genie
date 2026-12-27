"use client";

import { useRouter } from "next/navigation";
import {
  createContext,
  type ReactNode,
  useContext,
  useEffect,
  useRef,
  useState,
  useTransition,
} from "react";
import { plural, rupees } from "@/lib/format";
import { handOff } from "@/lib/handoff";
import { call, useQueue } from "@/lib/request";
import type { Cart, Dish, LiveState, Order, RestaurantName } from "@/lib/types";
import { useKeptFocus } from "@/lib/use-kept-focus";
import { useLive } from "@/lib/use-live";
import { ActiveOrders, CartSheet } from "./cart-panel";
import { AskDialog, ErrorNote } from "./controls";
import { Quantity } from "./dish-line";
import { Icon } from "./icons";
import { isOver, OrderNews, progress } from "./order-ticket";
import { Printer } from "./printer";
import { TopBar } from "./top-bar";

type Wish = {
  dish: Pick<Dish, "dish_id" | "name">;
  restaurant: Pick<RestaurantName, "restaurant_id" | "name">;
};

const Shelf = createContext<{
  quantityOf: (dishId: string) => number;
  onStep: (wish: Wish, step: number) => void;
} | null>(null);

// Around every page of the menu: the bar at the top, and the cart. It stays
// while the pages change.
export function MenuFrame({
  initialLive,
  children,
}: {
  initialLive: LiveState;
  children: ReactNode;
}) {
  const { cart, setCart, orders, connected } = useLive(initialLive);
  const { error, add } = useQueue();
  const [other, setOther] = useState<Wish | null>(null);
  const [leaving, startTransition] = useTransition();
  const router = useRouter();
  const sheet = useRef<HTMLDialogElement>(null);
  const keptFocus = useKeptFocus<HTMLElement>();
  const active = orders.filter((order) => !isOver(order));

  // A press can come before the screen shows what the last one did.
  const newest = useRef(cart);
  useEffect(() => {
    newest.current = cart;
  }, [cart]);

  function show(cart: Cart) {
    newest.current = cart;
    setCart(cart);
  }

  const put = ({ dish }: Wish, replace_cart = false) =>
    call<Cart>("POST", "/api/cart/items", {
      dish_id: dish.dish_id,
      replace_cart,
    }).then(show);

  function onStep(wish: Wish, step: number) {
    add(async () => {
      const { restaurant, items } = newest.current;
      const { dish_id } = wish.dish;
      if (step < 0) {
        const quantity = mine(newest.current, dish_id);
        if (quantity > 0)
          show(
            await call<Cart>("PATCH", `/api/cart/items/${dish_id}`, {
              quantity: quantity - 1,
            }),
          );
      } else if (
        items.length > 0 &&
        restaurant?.restaurant_id !== wish.restaurant.restaurant_id
      ) {
        setOther(wish);
      } else {
        await put(wish);
      }
    });
  }

  const printer = (
    <>
      <ActiveOrders orders={active} />
      <Printer
        cart={cart}
        onCart={setCart}
        connected={connected}
        isAsking={false}
        busy={leaving}
        // Genie shows the ticket and asks. An empty id is a yes to nothing.
        onOrder={() => {
          handOff({ confirm: "" });
          startTransition(() => router.push("/chat"));
        }}
      />
    </>
  );

  return (
    <Shelf value={{ quantityOf: (dishId) => mine(cart, dishId), onStep }}>
      <div className="shop bg-counter text-ink">
        <div className="sticky top-0 z-10 bg-counter">
          <TopBar here="/menu" />
        </div>
        <main
          id="main"
          {...keptFocus}
          className="flex min-h-[calc(100dvh-var(--bar))] min-w-0 scroll-mt-(--bar) flex-col"
        >
          <div className="mx-auto w-full max-w-6xl flex-1 px-4 pt-5 pb-16">
            {children}
          </div>
          <div className="sticky bottom-0 z-10">
            <div className="mx-auto w-full max-w-2xl px-5">
              <OrderNews orders={orders} connected={connected} />
            </div>
            {error && (
              <div className="border-t border-line bg-counter px-5 py-3">
                <ErrorNote>{error}</ErrorNote>
              </div>
            )}
            <CartStrip
              cart={cart}
              active={active}
              onOpen={() => sheet.current?.showModal()}
            />
          </div>
          {other && (
            <AskDialog
              title="Start a new cart?"
              yes="Yes, start a new one"
              busy={false}
              onYes={() => {
                setOther(null);
                add(() => put(other, true));
              }}
              onNo={() => setOther(null)}
            >
              <p>
                Your cart holds food from {cart.restaurant?.name}, and one order
                comes from one restaurant. Adding {other.dish.name} from{" "}
                {other.restaurant.name} takes the other food off.
              </p>
            </AskDialog>
          )}
        </main>
      </div>
      <CartSheet sheet={sheet}>{printer}</CartSheet>
    </Shelf>
  );
}

// What is in the cart, always in reach. With an empty one, the order that is on
// its way.
function CartStrip({
  cart,
  active,
  onOpen,
}: {
  cart: Cart;
  active: Order[];
  onOpen: () => void;
}) {
  const [order] = active;
  if (cart.item_count === 0 && !order) return null;
  const isCart = cart.item_count > 0;
  return (
    <div className="mx-auto w-full max-w-3xl px-3 pb-[max(0.75rem,env(safe-area-inset-bottom))]">
      <button
        type="button"
        className={`btn w-full justify-between rounded-xl px-5 py-3 text-left shadow-[0_6px_20px_rgb(20_24_27/0.28)] ${isCart ? "btn-main" : "btn-ink"}`}
        onClick={onOpen}
      >
        <span className="min-w-0 truncate">
          {isCart
            ? `${plural(cart.item_count, "item")} from ${cart.restaurant?.name}`
            : `${order.restaurant.name}: ${progress(order)}`}
        </span>
        <span className="flex shrink-0 items-center gap-2 font-bold">
          {isCart && <span>{rupees(cart.total)}</span>}
          {isCart ? "View cart" : "View"}
          <Icon name="open" className="size-4" />
        </span>
      </button>
    </div>
  );
}

// What friends added to a group order is theirs to change.
function mine(cart: Cart, dishId: string) {
  return (
    cart.items.find((item) => item.dish_id === dishId && !item.added_by)
      ?.quantity ?? 0
  );
}

export function AddDish({ dish, restaurant }: Wish) {
  const shelf = useContext(Shelf);
  if (!shelf) throw new Error("AddDish belongs inside a MenuFrame");
  return (
    <Quantity
      name={dish.name}
      quantity={shelf.quantityOf(dish.dish_id)}
      onStep={(step) => shelf.onStep({ dish, restaurant }, step)}
    />
  );
}
