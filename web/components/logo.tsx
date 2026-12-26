// A torn ticket with one line on it.
export function LogoMark() {
  return (
    <svg viewBox="0 0 24 28" aria-hidden="true" className="h-7 w-6">
      <path
        d="M2 4 4.5 1.5 7 4 9.5 1.5 12 4 14.5 1.5 17 4 19.5 1.5 22 4V24L19.5 26.5 17 24 14.5 26.5 12 24 9.5 26.5 7 24 4.5 26.5 2 24Z"
        fill="var(--haldi)"
      />
      <path
        d="M6.5 10h11M6.5 14.5h7"
        stroke="#14181b"
        strokeWidth="2.2"
        strokeLinecap="round"
      />
    </svg>
  );
}

export function Logo() {
  return (
    <span className="flex items-center gap-2">
      <LogoMark />
      <span className="font-stretch-expanded text-lg font-bold">
        Twiggy <span className="font-normal">Genie</span>
      </span>
    </span>
  );
}
