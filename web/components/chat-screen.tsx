"use client";

import Link from "next/link";
import { Suspense, use, useEffect, useRef, useState } from "react";
import { inWords, plural, rupees } from "@/lib/format";
import { takeHandoff } from "@/lib/handoff";
import type { Chat, LiveState, Order, Suggestions } from "@/lib/types";
import { type Say, useChat } from "@/lib/use-chat";
import { useKeptFocus } from "@/lib/use-kept-focus";
import { useLive } from "@/lib/use-live";
import { useVoice } from "@/lib/use-voice";
import { Composer } from "./composer";
import { ErrorNote } from "./controls";
import { Icon } from "./icons";
import { MessageView } from "./message";
import { OrderNews, progress } from "./order-ticket";
import { PastChats } from "./past-chats";
import { Printer } from "./printer";
import { Printed } from "./ticket";
import { TopBar } from "./top-bar";

export function ChatScreen({
  initialChat,
  initialLive,
  suggestions,
}: {
  initialChat: Chat;
  initialLive: LiveState;
  suggestions: Promise<Suggestions | null>;
}) {
  const { chat, busy, error, send, startNew, open } = useChat(initialChat);
  const { cart, setCart, orders, putOrder, connected } = useLive(initialLive);
  const [showsPast, setShowsPast] = useState(false);
  const voice = useVoice();
  const keptFocus = useKeptFocus<HTMLElement>();
  const thread = useRef<HTMLDivElement>(null);
  const sheet = useRef<HTMLDialogElement>(null);
  const box = useRef<HTMLTextAreaElement>(null);

  // The button that was pressed often goes away, so the keyboard moves on to the
  // message box. On a phone that would open the keyboard over the answer.
  function focusBox() {
    if (matchMedia("(pointer: fine)").matches) box.current?.focus();
  }

  async function say(what: Say) {
    voice.quiet();
    sheet.current?.close();
    focusBox();
    // The thread is laid out from the bottom, so 0 is the newest message.
    thread.current?.scrollTo({ top: 0 });
    const answer = await send(what);
    if (answer) voice.speak(inWords(answer));
    return answer !== null;
  }

  const sayText = (text: string) => say({ text });

  // "Order again" on another page leaves a message here to be sent.
  // biome-ignore lint/correctness/useExhaustiveDependencies: once, on arrival
  useEffect(() => {
    const text = takeHandoff();
    if (text) sayText(text);
  }, []);

  const { messages, pending, planner } = chat;
  const active = orders.filter(
    ({ status }) => status !== "DELIVERED" && status !== "CANCELLED",
  );
  const lastMessage = messages.at(-1);

  const printer = (
    <>
      <ActiveOrders orders={active} />
      <Printer
        cart={cart}
        onCart={setCart}
        connected={connected}
        isAsking={pending !== null}
        busy={busy !== null}
        // Never words here: they would answer whatever Genie asked last. Without
        // an open ticket, an empty id makes Genie show one and ask.
        onOrder={() => say({ confirm: pending?.confirmation_id ?? "" })}
      />
    </>
  );

  return (
    <div className="flex h-dvh flex-col">
      <TopBar here="/chat" />
      <div className="flex min-h-0 flex-1">
        <main id="main" {...keptFocus} className="flex min-w-0 flex-1 flex-col">
          <h1 className="sr-only">Chat with Genie</h1>
          <div
            ref={thread}
            className="flex min-h-0 flex-1 flex-col-reverse overflow-y-auto overscroll-contain [scrollbar-gutter:stable_both-edges] [scrollbar-width:thin]"
          >
            <div className="mx-auto mb-auto flex w-full max-w-2xl flex-col gap-5 px-4 py-6">
              <p className="text-sm text-soft">
                {planner.kind === "model"
                  ? `Genie is using ${planner.name}.`
                  : "Genie is following simple rules right now, without an AI model."}
              </p>
              {messages.length === 0 && (
                <Welcome suggestions={suggestions} onSay={sayText} />
              )}
              {messages.map((message, index) => (
                <MessageView
                  // The finished answer replaces the streamed one in place. The
                  // position stays the same while the id changes.
                  key={`${chat.chat_id}-${index}`}
                  message={message}
                  isLast={index === messages.length - 1}
                  isPending={
                    message.id !== 0 && pending?.message_id === message.id
                  }
                  isPlacing={busy === "confirm"}
                  busy={busy !== null}
                  orders={orders}
                  onSay={sayText}
                  onOrderChange={putOrder}
                  onConfirm={() =>
                    pending && say({ confirm: pending.confirmation_id })
                  }
                />
              ))}
              <ErrorNote>{error ?? voice.error}</ErrorNote>
            </div>
          </div>
          <div className="mx-auto w-full max-w-2xl px-4">
            <OrderNews orders={orders} connected={connected} />
          </div>
          <TicketStrip
            cart={cart}
            active={active}
            onOpen={() => sheet.current?.showModal()}
          />
          <Composer
            box={box}
            busy={busy !== null}
            voice={voice}
            onSay={sayText}
            onNew={
              messages.length > 0
                ? () => {
                    voice.quiet();
                    focusBox();
                    startNew();
                  }
                : null
            }
            onHistory={() => setShowsPast(true)}
          />
        </main>
        <aside className="hidden w-[25rem] flex-col border-l border-line lg:flex">
          {printer}
        </aside>
      </div>
      <dialog ref={sheet} className="sheet" aria-label="Your cart">
        <div className="flex max-h-[90dvh] flex-col">
          <button
            type="button"
            aria-label="Close"
            className="grid size-12 place-items-center self-end"
            onClick={() => sheet.current?.close()}
          >
            <Icon name="close" />
          </button>
          {printer}
        </div>
      </dialog>
      {showsPast && (
        <PastChats
          openId={chat.chat_id}
          onPick={(chatId) => {
            voice.quiet();
            focusBox();
            thread.current?.scrollTo({ top: 0 });
            open(chatId);
          }}
          onClose={() => setShowsPast(false)}
        />
      )}
      <p aria-live="polite" className="sr-only">
        {lastMessage?.id === 0
          ? "Genie is answering"
          : lastMessage?.role === "assistant" && inWords(lastMessage)}
      </p>
    </div>
  );
}

function Welcome({
  suggestions,
  onSay,
}: {
  suggestions: Promise<Suggestions | null>;
  onSay: (text: string) => void;
}) {
  return (
    <div className="grid gap-5 pt-[6vh]">
      <h2 className="font-stretch-expanded text-4xl leading-[1.05] font-extrabold sm:text-5xl">
        What are you hungry for?
      </h2>
      <Suspense fallback={<div className="h-32" />}>
        <Ideas suggestions={suggestions} onSay={onSay} />
      </Suspense>
    </div>
  );
}

function Ideas({
  suggestions,
  onSay,
}: {
  suggestions: Promise<Suggestions | null>;
  onSay: (text: string) => void;
}) {
  const ideas = use(suggestions);
  if (!ideas?.suggestions.length) return null;
  return (
    <div className="grid gap-3">
      <p className="text-soft">{ideas.headline}. How about one of these?</p>
      <div className="flex flex-wrap gap-2">
        {ideas.suggestions.map(({ label, prompt }) => (
          <button
            key={label}
            type="button"
            className="btn btn-plain"
            onClick={() => onSay(prompt)}
          >
            {label}
          </button>
        ))}
      </div>
    </div>
  );
}

function ActiveOrders({ orders }: { orders: Order[] }) {
  if (orders.length === 0) return null;
  return (
    <ul aria-label="Orders on the way" className="border-b border-line">
      {orders.map((order) => (
        <li key={order.order_id}>
          <Link
            href="/orders"
            className="flex min-h-14 items-center gap-3 px-5 hover:bg-steel"
          >
            <span className="min-w-0 flex-1 truncate font-semibold">
              {order.restaurant.name}
            </span>
            <span className="text-sm">{progress(order)}</span>
          </Link>
        </li>
      ))}
    </ul>
  );
}

// On a phone, the top of the ticket peeks out above the message box.
function TicketStrip({
  cart,
  active,
  onOpen,
}: {
  cart: LiveState["cart"];
  active: Order[];
  onOpen: () => void;
}) {
  const [order] = active;
  if (cart.item_count === 0 && !order) return null;
  return (
    <div className="ticket-shadow mx-auto w-full max-w-2xl px-5 lg:hidden">
      <button
        type="button"
        className="ticket flex min-h-14 w-full items-center gap-3 pt-3 pb-2 text-left"
        data-printing
        onClick={onOpen}
      >
        {cart.item_count > 0 ? (
          <>
            <span className="min-w-0 flex-1 truncate font-semibold">
              {plural(cart.item_count, "item")}
            </span>
            <Printed key={cart.total} className="reprint text-base">
              {rupees(cart.total)}
            </Printed>
          </>
        ) : (
          <>
            <span className="min-w-0 flex-1 truncate font-semibold">
              {order.restaurant.name}
            </span>
            <span className="text-sm">{progress(order)}</span>
          </>
        )}
        <span className="sr-only">Open your cart</span>
        <Icon name="up" />
      </button>
    </div>
  );
}
