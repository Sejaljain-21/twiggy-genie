import Link from "next/link";
import type { ReactNode } from "react";
import { Logo } from "./logo";

export function FormPage({
  title,
  children,
}: {
  title: string;
  children: ReactNode;
}) {
  return (
    <div className="mx-auto w-full max-w-md px-5 pt-[max(1rem,env(safe-area-inset-top))] pb-16">
      <Link href="/" aria-label="Twiggy Genie" className="inline-block py-2">
        <Logo />
      </Link>
      <main id="main" className="pt-10">
        <h1 className="font-stretch-expanded mb-6 text-3xl leading-tight font-extrabold">
          {title}
        </h1>
        {children}
      </main>
    </div>
  );
}
