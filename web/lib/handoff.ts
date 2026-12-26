// A message another page wants Genie to send. It travels in the tab's own
// storage and never in the address, so a link from outside cannot make someone
// say "yes" by opening it.
const KEY = "say";

export function handOff(text: string) {
  sessionStorage.setItem(KEY, text);
}

export function takeHandoff() {
  const text = sessionStorage.getItem(KEY);
  sessionStorage.removeItem(KEY);
  return text;
}
