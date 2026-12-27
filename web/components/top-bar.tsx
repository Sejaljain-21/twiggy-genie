import Link from "next/link";
import { LinkHint } from "./link-hint";
import { Logo, LogoMark } from "./logo";

const PAGES = [
  { href: "/chat", name: "Chat" },
  { href: "/menu", name: "Menu" },
  { href: "/orders", name: "Orders" },
  { href: "/connect", name: "Connect" },
  { href: "/profile", name: "Profile" },
];

export function TopBar({ here }: { here: string }) {
  return (
    <header className="flex shrink-0 items-center gap-1 border-b border-line px-2 pt-[env(safe-area-inset-top)] sm:gap-4 sm:px-4">
      <a
        href="#main"
        className="btn btn-ink absolute top-1 left-1 z-10 -translate-y-20 focus:translate-y-0"
      >
        Skip to content
      </a>
      <Link href="/chat" aria-label="Twiggy Genie" className="px-2.5 py-2">
        <span className="sm:hidden">
          <LogoMark />
        </span>
        <span className="hidden sm:block">
          <Logo />
        </span>
      </Link>
      <nav aria-label="Main" className="flex">
        {PAGES.map(({ href, name }) => (
          <Link
            key={href}
            href={href}
            aria-current={href === here ? "page" : undefined}
            className="font-stretch-semi-condensed relative flex min-h-12 items-center px-2.5 font-medium text-soft hover:text-ink aria-[current=page]:text-ink sm:px-4"
          >
            {name}
            <LinkHint isHere={href === here} />
          </Link>
        ))}
      </nav>
    </header>
  );
}
