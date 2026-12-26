"use client";

import { useLinkStatus } from "next/link";

// The line under a menu link: solid for this page, pale while a tapped page is
// on its way.
export function LinkHint({ isHere }: { isHere: boolean }) {
  const { pending } = useLinkStatus();
  return (
    <span
      aria-hidden="true"
      className={`absolute inset-x-2.5 -bottom-px h-0.5 bg-ink transition-opacity sm:inset-x-4 ${
        isHere ? "" : pending ? "opacity-40" : "opacity-0"
      }`}
    />
  );
}
