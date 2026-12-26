import type { ReactNode } from "react";
import { TopBar } from "./top-bar";

// A signed-in page that scrolls. The chat has its own frame.
export function Page({
  here,
  title,
  children,
}: {
  here: string;
  title: string;
  children: ReactNode;
}) {
  return (
    <>
      <TopBar here={here} />
      <main id="main" className="mx-auto w-full max-w-5xl px-4 pt-8 pb-16">
        <h1 className="font-stretch-expanded text-3xl leading-tight font-extrabold">
          {title}
        </h1>
        {children}
      </main>
    </>
  );
}
