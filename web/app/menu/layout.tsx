import type { Metadata } from "next";
import type { ReactNode } from "react";
import { MenuFrame } from "@/components/menu-frame";
import { find, get } from "@/lib/server";
import type { Cart, OrderHistory, User } from "@/lib/types";

export const metadata: Metadata = { title: "Menu" };

export default async function MenuLayout({
  children,
}: {
  children: ReactNode;
}) {
  // The page inside sends a signed-out visitor to log in. Only the page knows its
  // full address, so only it can bring them back to the same place.
  if (!(await find<User>("/api/me"))) return children;
  const [cart, { orders }] = await Promise.all([
    get<Cart>("/api/cart"),
    get<OrderHistory>("/api/orders"),
  ]);
  return <MenuFrame initialLive={{ cart, orders }}>{children}</MenuFrame>;
}
