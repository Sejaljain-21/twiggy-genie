import type { VegType } from "@/lib/types";

const PATHS = {
  mic: "M12 15a3 3 0 0 0 3-3V6a3 3 0 1 0-6 0v6a3 3 0 0 0 3 3Zm6-3.5a6 6 0 0 1-12 0M12 17.5V21",
  stop: "M8 8h8v8H8z",
  send: "M12 19V5m-6 6 6-6 6 6",
  sound:
    "M4 10v4h3l5 4V6l-5 4H4Zm11.5-1a4.2 4.2 0 0 1 0 6M18 6.5a8 8 0 0 1 0 11",
  silent: "M4 10v4h3l5 4V6l-5 4H4Zm12 0 4 4m0-4-4 4",
  open: "m9 6 6 6-6 6",
  check: "m5 12.5 4.5 4.5L19 7.5",
  blocked: "M12 4a8 8 0 1 0 0 16 8 8 0 0 0 0-16ZM6.5 6.5l11 11",
  plus: "M12 6v12M6 12h12",
  minus: "M6 12h12",
  close: "m7 7 10 10M17 7 7 17",
  up: "m6 15 6-6 6 6",
  history: "M4 5v4.5h4.5M4.6 9.2A8 8 0 1 1 4 12.5M12 8v4.5l3 2",
  search: "M10.5 17a6.5 6.5 0 1 0 0-13 6.5 6.5 0 0 0 0 13Zm4.7-1.8L20 20",
  back: "m15 6-6 6 6 6",
  down: "m6 9 6 6 6-6",
  friends:
    "M9 11a3 3 0 1 0 0-6 3 3 0 0 0 0 6Zm-6 8c0-3 2.7-5 6-5s6 2 6 5m1-8a3 3 0 0 0 0-6m2.5 9.5c1.6.8 2.5 2.3 2.5 4.5",
};

export function Icon({
  name,
  className = "size-5",
}: {
  name: keyof typeof PATHS;
  className?: string;
}) {
  return (
    <svg
      viewBox="0 0 24 24"
      fill="none"
      stroke="currentColor"
      strokeWidth="1.8"
      strokeLinecap="round"
      strokeLinejoin="round"
      aria-hidden="true"
      className={`shrink-0 ${className}`}
    >
      <path d={PATHS[name]} />
    </svg>
  );
}

export function Rating({ value }: { value: number }) {
  return (
    <span className="inline-flex items-center gap-1 font-semibold">
      <svg viewBox="0 0 20 20" aria-hidden="true" className="size-4.5 shrink-0">
        <circle cx="10" cy="10" r="9.5" className="fill-veg" />
        <path
          d="m10 4.4 1.7 3.6 3.9.5-2.9 2.7.8 3.9L10 13.2l-3.5 1.9.8-3.9-2.9-2.7 3.9-.5Z"
          className="fill-counter"
        />
      </svg>
      <span className="sr-only">Rated</span>
      {value.toFixed(1)}
    </span>
  );
}

const MARKS = {
  veg: { name: "Vegetarian", color: "text-veg" },
  egg: { name: "Contains egg", color: "text-egg" },
  nonveg: { name: "Non-vegetarian", color: "text-nonveg" },
};

// The square-and-mark symbols printed on every food packet in India. The shape
// differs as well as the colour, so nobody has to tell green from brown.
export function VegMark({ type }: { type: VegType }) {
  const { name, color } = MARKS[type];
  return (
    <svg
      viewBox="0 0 16 16"
      role="img"
      aria-label={name}
      className={`inline-block size-3.5 shrink-0 ${color}`}
    >
      <rect
        x="1"
        y="1"
        width="14"
        height="14"
        rx="1"
        fill="none"
        stroke="currentColor"
        strokeWidth="1.6"
      />
      {type === "veg" && <circle cx="8" cy="8" r="3.6" fill="currentColor" />}
      {type === "egg" && (
        <path
          d="M8 3.8c1.8 0 3.3 2.7 3.3 4.8a3.3 3.3 0 0 1-6.6 0c0-2.1 1.5-4.8 3.3-4.8Z"
          fill="currentColor"
        />
      )}
      {type === "nonveg" && (
        <path d="M8 4 12.2 11.6H3.8Z" fill="currentColor" />
      )}
    </svg>
  );
}

export function Spice({ level }: { level: number }) {
  if (level === 0) return null;
  const chillies = Array.from({ length: level }, (_, index) => index);
  return (
    <span
      role="img"
      aria-label={`Spice ${level} of 5`}
      className="inline-flex text-chilli"
    >
      {chillies.map((chilli) => (
        <svg
          key={chilli}
          viewBox="0 0 12 14"
          aria-hidden="true"
          className="h-3.5 w-3"
        >
          <path
            d="M3 4.6c1.3-1.2 3.2-.7 3.7.8.8 2.3.8 5 3.8 7.1C5.7 13 1.6 9 3 4.6Z"
            fill="currentColor"
          />
          <path
            d="M4.7 4.2C4.7 2.8 4 2 2.8 1.5"
            fill="none"
            stroke="currentColor"
            strokeLinecap="round"
          />
        </svg>
      ))}
    </span>
  );
}
