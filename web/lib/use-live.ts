"use client";

import { useEffect, useState } from "react";
import { call } from "./request";
import type { LiveState, Order, OrderHistory } from "./types";

// The cart and the orders as the server sees them right now, whoever changed
// them: this tab, another assistant, a friend or the kitchen.
export function useLive(initial: LiveState) {
  const [cart, setCart] = useState(initial.cart);
  const [orders, setOrders] = useState(initial.orders);
  const [connected, setConnected] = useState(true);

  useEffect(() => {
    let source: EventSource;
    let retry: ReturnType<typeof setTimeout>;

    function connect() {
      source = new EventSource("/api/live");

      source.onopen = () => {
        setConnected(true);
        // The stream only carries recent orders. One that finished while we
        // were disconnected would look unfinished forever without this.
        call<OrderHistory>("GET", "/api/orders").then(
          (history) => setOrders(history.orders),
          () => {},
        );
      };

      source.addEventListener("state", (event) => {
        const state: LiveState = JSON.parse(event.data);
        setCart(state.cart);
        setOrders((known) => merge(state.orders, known));
      });

      source.onerror = () => {
        setConnected(false);
        // The browser reconnects after a drop, but gives up if the server
        // answers with an error, for example while it restarts.
        if (source.readyState === EventSource.CLOSED) {
          retry = setTimeout(connect, 3000);
          // If the session is over, this sends the person to log in.
          call("GET", "/api/me").catch(() => {});
        }
      };
    }

    connect();
    return () => {
      clearTimeout(retry);
      source.close();
    };
  }, []);

  const putOrder = (order: Order) =>
    setOrders((known) => merge([order], known));

  return { cart, setCart, orders, putOrder, connected };
}

function merge(fresh: Order[], known: Order[]) {
  const ids = new Set(fresh.map((order) => order.order_id));
  return [...fresh, ...known.filter((order) => !ids.has(order.order_id))];
}
