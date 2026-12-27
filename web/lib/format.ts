import type { Cart, Message } from "./types";

export function rupees(amount: number) {
  return `₹${amount.toLocaleString("en-IN")}`;
}

// All six cities share one time zone. Naming it keeps the server and the
// browser in agreement, and the replace evens out the odd spaces that
// different browsers put before "pm".
function inIndia(iso: string, options: Intl.DateTimeFormatOptions) {
  return new Intl.DateTimeFormat("en-IN", {
    ...options,
    timeZone: "Asia/Kolkata",
  })
    .format(new Date(iso))
    .replace(/\s/g, " ");
}

export function clock(iso: string) {
  return inIndia(iso, { hour: "numeric", minute: "2-digit" });
}

export function day(iso: string) {
  return inIndia(iso, { day: "numeric", month: "short" });
}

export function plural(count: number, one: string) {
  return `${count} ${count === 1 ? one : `${one}s`}`;
}

// "Veg Thali (Coastal) (Large)" is a kind of "Veg Thali".
export function kindOf(dishName: string) {
  return dishName.split(" (")[0];
}

export function minutes(from: number, to: number) {
  return from === to ? `${from} min` : `${from} to ${to} min`;
}

// "a", "a and b", "a, b and c"
export function list(words: string[]) {
  return new Intl.ListFormat("en-GB").format(words);
}

// An answer for people who only hear it: with the dishes or the choices that
// are on the card below it.
export function inWords({ text, card }: Message) {
  let choices: string[] = [];
  if (card?.type === "choices") choices = card.options;
  if (card?.type === "dishes")
    choices = card.dishes.map(
      ({ name, price }) => `${name} for ${rupees(price)}`,
    );
  if (choices.length === 0) return text;
  const either = new Intl.ListFormat("en-GB", { type: "disjunction" });
  return `${text} ${either.format(choices)}.`;
}

const DIET_RULES = {
  jain: "Jain only",
  veg: "vegetarian only",
  eggetarian: "no meat or fish",
  nonveg: null,
};

// The rules that hold for this order only, as short phrases.
export function ruleWords({ diet, avoid }: Cart["order_rules"]) {
  const dietRule = diet && DIET_RULES[diet];
  return [
    ...(dietRule ? [dietRule] : []),
    ...avoid.map((allergen) => `no ${allergen}`),
  ];
}
