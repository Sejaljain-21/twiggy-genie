"use client";

import Link from "next/link";
import { Suspense, use, useEffect, useRef } from "react";
import { inWords } from "@/lib/format";
import { takeHandoff } from "@/lib/handoff";
import type { Chat, LiveState, PastChat, Suggestions } from "@/lib/types";
import { type Say, useChat } from "@/lib/use-chat";
import { useKeptFocus } from "@/lib/use-kept-focus";
import { useLive } from "@/lib/use-live";
import { useVoice } from "@/lib/use-voice";
import { ActiveOrders, CartSheet, TicketStrip } from "./cart-panel";
import { Composer } from "./composer";
import { ErrorNote } from "./controls";
import { Icon } from "./icons";
import { MessageView } from "./message";
import { isOver, OrderNews } from "./order-ticket";
import { PastChats, PastChatsDrawer, usePastChats } from "./past-chats";
import { Printer } from "./printer";
import { TopBar } from "./top-bar";

export function ChatScreen({
  initialChat,
  initialLive,
  initialPast,
  suggestions,
}: {
  initialChat: Chat;
  initialLive: LiveState;
  initialPast: PastChat[];
  suggestions: Promise<Suggestions | null>;
}) {
  const { chat, busy, error, send, startNew, open } = useChat(initialChat);
  const { cart, setCart, orders, putOrder, connected } = useLive(initialLive);
  const past = usePastChats(initialPast, chat);
  const voice = useVoice();
  const keptFocus = useKeptFocus<HTMLElement>();
  const thread = useRef<HTMLDivElement>(null);
  const sheet = useRef<HTMLDialogElement>(null);
  const drawer = useRef<HTMLDialogElement>(null);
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

  // "Order again" or the cart on another page leaves something here to be sent.
  // biome-ignore lint/correctness/useExhaustiveDependencies: once, on arrival
  useEffect(() => {
    const what = takeHandoff();
    if (what) say(what);
  }, []);

  const { messages, pending, planner } = chat;
  const active = orders.filter((order) => !isOver(order));
  const lastMessage = messages.at(-1);

  // Another chat is a fresh start for the eyes, the ears and the keyboard.
  function turnTo(change: () => void) {
    voice.quiet();
    drawer.current?.close();
    focusBox();
    thread.current?.scrollTo({ top: 0 });
    change();
  }

  const newChat =
    messages.length > 0 ? () => turnTo(() => void startNew()) : null;

  const pastChats = (
    <PastChats
      {...past}
      openId={chat.chat_id}
      busy={busy !== null}
      onPick={(chatId) =>
        turnTo(() => {
          if (chatId !== chat.chat_id) open(chatId);
        })
      }
      onNew={newChat}
    />
  );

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
        <nav
          aria-label="Your chats"
          className="hidden w-64 flex-col border-r border-line xl:flex"
        >
          {pastChats}
        </nav>
        <main id="main" {...keptFocus} className="flex min-w-0 flex-1 flex-col">
          <h1 className="sr-only">Chat with Genie</h1>
          <div className="flex justify-between border-b border-line px-4 text-sm font-medium text-soft xl:hidden">
            <button
              type="button"
              className="flex min-h-11 items-center gap-1.5"
              onClick={() => drawer.current?.showModal()}
            >
              <Icon name="history" />
              Past chats
            </button>
            {newChat && (
              <button
                type="button"
                className="flex min-h-11 items-center gap-1.5"
                disabled={busy !== null}
                onClick={newChat}
              >
                <Icon name="plus" />
                New chat
              </button>
            )}
          </div>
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
                <Welcome
                  suggestions={suggestions}
                  canListen={voice.canListen}
                  onSay={sayText}
                />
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
          />
        </main>
        <aside className="hidden w-[25rem] flex-col border-l border-line lg:flex">
          {printer}
        </aside>
      </div>
      <CartSheet sheet={sheet}>{printer}</CartSheet>
      <PastChatsDrawer drawer={drawer}>{pastChats}</PastChatsDrawer>
      <p aria-live="polite" className="sr-only">
        {lastMessage?.id === 0
          ? "Genie is answering"
          : lastMessage?.role === "assistant" && inWords(lastMessage)}
      </p>
    </div>
  );
}

const HINGLISH = "kuch teekha mangwa do, 300 ke andar";

function Welcome({
  suggestions,
  canListen,
  onSay,
}: {
  suggestions: Promise<Suggestions | null>;
  canListen: boolean;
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
      <p className="text-soft">
        Not sure yet?{" "}
        <Link href="/menu" className="link text-ink">
          Look at the menu
        </Link>
      </p>
      <ul className="grid gap-2 border-t border-line pt-5 text-sm text-soft [&>li]:flex [&>li]:items-center [&>li]:gap-3 [&_svg]:shrink-0">
        {canListen && (
          <li>
            <Icon name="mic" />
            <p>Tap the mic and talk, in English or Hindi.</p>
          </li>
        )}
        <li>
          <Icon name="send" />
          <p>
            Hinglish works too:{" "}
            <button
              type="button"
              className="link text-left text-ink"
              onClick={() => onSay(HINGLISH)}
            >
              “{HINGLISH}”
            </button>
          </p>
        </li>
        <li>
          <Icon name="friends" />
          <p>
            Eating together? Add a dish, then press “Order with friends” under
            your cart to share a link.
          </p>
        </li>
      </ul>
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
      <p className="text-soft">
        {ideas.headline}. How about one of these? They change with the time of
        day and the weather.
      </p>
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
