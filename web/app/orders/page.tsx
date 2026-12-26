import type { Metadata } from "next";
import { OrdersScreen } from "@/components/orders-screen";
import { Page } from "@/components/page";
import { get, requireUser } from "@/lib/server";
import type { Cart, OrderHistory } from "@/lib/types";

export const metadata: Metadata = { title: "Orders" };

export default async function OrdersPage() {
  await requireUser("/orders");
  const [cart, { orders, usual }] = await Promise.all([
    get<Cart>("/api/cart"),
    get<OrderHistory>("/api/orders"),
  ]);

  return (
    <Page here="/orders" title="Orders">
      <OrdersScreen initialLive={{ cart, orders }} usual={usual} />
    </Page>
  );
}
