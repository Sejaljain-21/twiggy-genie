"use client";

import { type FocusEvent, useLayoutEffect, useRef } from "react";

// When the button that has the focus goes away, the browser sends the keyboard
// back to the top of the page. Spread this on the part of the page around such
// a button, and the keyboard stays there.
export function useKeptFocus<Region extends HTMLElement>() {
  const region = useRef<Region>(null);
  const focused = useRef<Element | null>(null);

  useLayoutEffect(() => {
    if (!focused.current || focused.current.isConnected) return;
    focused.current = null;
    if (document.activeElement === document.body)
      region.current?.focus({ preventScroll: true });
  });

  return {
    ref: region,
    tabIndex: -1,
    onFocus: (event: FocusEvent) => {
      focused.current = event.target;
    },
  };
}
