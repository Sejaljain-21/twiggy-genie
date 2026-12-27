"use client";

import { type ReactNode, useRef } from "react";
import { Icon } from "./icons";

// A heading with a row under it that scrolls sideways. The arrows are for
// people with a mouse. Everyone else swipes, or moves with the keyboard.
export function ScrollRow({
  title,
  children,
}: {
  title: string;
  children: ReactNode;
}) {
  const row = useRef<HTMLUListElement>(null);

  function move(direction: number) {
    const width = row.current?.clientWidth ?? 0;
    const calm = matchMedia("(prefers-reduced-motion: reduce)").matches;
    row.current?.scrollBy({
      left: direction * width * 0.8,
      behavior: calm ? "auto" : "smooth",
    });
  }

  return (
    <section>
      <div className="flex items-center justify-between gap-4">
        <h2 className="text-2xl leading-tight font-extrabold">{title}</h2>
        <div aria-hidden="true" className="hidden gap-2 pointer-fine:flex">
          {([-1, 1] as const).map((direction) => (
            <button
              key={direction}
              type="button"
              tabIndex={-1}
              className="grid size-9 place-items-center rounded-full bg-steel hover:bg-line"
              onClick={() => move(direction)}
            >
              <Icon name={direction < 0 ? "back" : "open"} />
            </button>
          ))}
        </div>
      </div>
      <ul
        ref={row}
        className="-mx-4 mt-3 flex gap-4 overflow-x-auto px-4 py-1 [scrollbar-width:none] sm:gap-6"
      >
        {children}
      </ul>
    </section>
  );
}
