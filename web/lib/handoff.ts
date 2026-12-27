import type { Say } from "./use-chat";

// A message another page wants Genie to get. It travels in the tab's own
// storage and never in the address, so a link from outside cannot make someone
// say "yes" by opening it.
const KEY = "say";

export function handOff(say: Say) {
  sessionStorage.setItem(KEY, JSON.stringify(say));
}

export function takeHandoff(): Say | null {
  const say = sessionStorage.getItem(KEY);
  sessionStorage.removeItem(KEY);
  return say && JSON.parse(say);
}
