// Draws one picture for every dish on the menus, seen from above, into public/dishes.
// The dataset has no photos. After a change: node scripts/draw-dishes.mjs
import { mkdirSync } from "node:fs";
import { fileURLToPath } from "node:url";
import sharp from "sharp";

const OUT = fileURLToPath(new URL("../public/dishes/", import.meta.url));
const TAU = Math.PI * 2;

// ── Pencils ───────────────────────────────────────────────────────────────

// The same dish gets the same picture every time.
function dice(name) {
  let state = [...name].reduce((sum, c) => (sum * 31 + c.charCodeAt(0)) | 0, 7);
  return (from = 0, to = 1) => {
    state = (state + 0x6d2b79f5) | 0;
    let t = Math.imul(state ^ (state >>> 15), 1 | state);
    t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t;
    return from + (((t ^ (t >>> 14)) >>> 0) / 4294967296) * (to - from);
  };
}
const n = (value) => +value.toFixed(1);
const pick = (roll, list) => list[Math.floor(roll(0, list.length))];
const times = (count, draw) =>
  Array.from({ length: count }, (_, i) => draw(i)).join("");

const circle = (x, y, r, fill, more = "") =>
  `<circle cx="${n(x)}" cy="${n(y)}" r="${n(r)}" fill="${fill}" ${more}/>`;
const oval = (x, y, rx, ry, fill, turn = 0, more = "") =>
  `<ellipse cx="${n(x)}" cy="${n(y)}" rx="${n(rx)}" ry="${n(ry)}" fill="${fill}" transform="rotate(${n(turn)} ${n(x)} ${n(y)})" ${more}/>`;
const box = (x, y, w, h, r, fill, turn = 0, more = "") =>
  `<rect x="${n(x - w / 2)}" y="${n(y - h / 2)}" width="${n(w)}" height="${n(h)}" rx="${n(r)}" fill="${fill}" transform="rotate(${n(turn)} ${n(x)} ${n(y)})" ${more}/>`;
const line = (d, color, width, more = "") =>
  `<path d="${d}" fill="none" stroke="${color}" stroke-width="${width}" stroke-linecap="round" stroke-linejoin="round" ${more}/>`;
const shape = (d, fill, more = "") => `<path d="${d}" fill="${fill}" ${more}/>`;
const raised = (what) => `<g filter="url(#low)">${what}</g>`;

// A place inside a circle, spread evenly.
function spot(roll, x, y, r) {
  const angle = roll(0, TAU);
  const far = Math.sqrt(roll()) * r;
  return [x + Math.cos(angle) * far, y + Math.sin(angle) * far];
}
// Places that keep their distance from each other.
function spots(roll, count, x, y, r, apart) {
  const found = [];
  for (let tries = 0; found.length < count && tries < 600; tries++) {
    const [a, b] = spot(roll, x, y, r);
    if (found.every(([c, d]) => Math.hypot(a - c, b - d) >= apart))
      found.push([a, b]);
  }
  return found;
}
// A round thing that no compass drew.
function blob(roll, x, y, r, rough = 0.16, points = 7) {
  const at = Array.from({ length: points }, (_, i) => {
    const angle = (i / points) * TAU;
    const far = r * roll(1 - rough, 1 + rough);
    return [x + Math.cos(angle) * far, y + Math.sin(angle) * far];
  });
  const middle = ([a, b], [c, d]) => `${n((a + c) / 2)} ${n((b + d) / 2)}`;
  const curves = at.map((p, i) => {
    const next = at[(i + 1) % points];
    return `Q${n(p[0])} ${n(p[1])} ${middle(p, next)}`;
  });
  return `M${middle(at[points - 1], at[0])}${curves.join("")}Z`;
}

// ── Crockery ──────────────────────────────────────────────────────────────

const glow = (id, light, dark, spread = "") =>
  `<radialGradient id="${id}" cx=".38" cy=".32" r=".8" ${spread}><stop offset="0" stop-color="${light}"/><stop offset="1" stop-color="${dark}"/></radialGradient>`;

const PLATES = {
  white: ["#ffffff", "#dfe3e6", "#f4f6f7", "#cdd3d7"],
  steel: ["#f1f4f6", "#a9b3ba", "#dbe1e5", "#8d989f"],
  copper: ["#f0b98a", "#9a4f22", "#c97b45", "#7c3b16"],
  black: ["#4a4f55", "#1b1e21", "#2f3337", "#0f1113"],
  clay: ["#c98a63", "#7d4526", "#a86a45", "#643319"],
  blue: ["#e8f1f7", "#9fbdd0", "#cfe0eb", "#6e93ab"],
};
let ids = 0;
function plate(x, y, r, kind, depth = 0.82) {
  const [light, dark, inLight, inDark] = PLATES[kind];
  const id = `p${ids++}`;
  return `<defs>${glow(id, light, dark)}${glow(`${id}i`, inDark, inLight)}</defs>
<g filter="url(#high)">${circle(x, y, r, `url(#${id})`)}</g>${circle(x, y, r * depth, `url(#${id}i)`)}`;
}
// A bowl with something wet in it.
function bowl(roll, x, y, r, kind, light, dark, inside = "") {
  const id = `s${ids++}`;
  const fill = r * 0.84;
  return `${plate(x, y, r, kind, 0.88)}<defs>${glow(id, light, dark)}</defs>${circle(x, y, fill, `url(#${id})`)}
${times(Math.round(r / 5), () => {
  const [a, b] = spot(roll, x, y, fill * 0.85);
  return circle(a, b, roll(1, r / 14), "#fff", 'opacity=".13"');
})}${inside}${line(`M${n(x - fill * 0.72)} ${n(y - fill * 0.52)}A${n(fill * 0.9)} ${n(fill * 0.9)} 0 0 1 ${n(x - fill * 0.1)} ${n(y - fill * 0.88)}`, "#fff", n(r / 18), 'opacity=".45"')}`;
}

// ── Things to put on it ───────────────────────────────────────────────────

function leaf(roll, x, y, size = 6) {
  const turn = roll(0, 360);
  const green = pick(roll, ["#3f9142", "#2f7a35", "#5aa845"]);
  return `<g transform="translate(${n(x)} ${n(y)}) rotate(${n(turn)}) scale(${n(size / 6)})">${circle(-3.4, 0, 3, green)}${circle(3.4, 0, 3, green)}${circle(0, -3.6, 3.2, green)}${line("M0 7V-3", "#256128", 0.9)}</g>`;
}
const leaves = (roll, count, x, y, r, size) =>
  spots(roll, count, x, y, r, r / 2.6)
    .map(([a, b]) => leaf(roll, a, b, size))
    .join("");
function cream(x, y, r, color = "#fff6e6", width = 3.4) {
  return line(
    `M${n(x - r * 0.62)} ${n(y + r * 0.1)}C${n(x - r * 0.5)} ${n(y - r * 0.7)} ${n(x + r * 0.55)} ${n(y - r * 0.62)} ${n(x + r * 0.5)} ${n(y)}S${n(x - r * 0.25)} ${n(y + r * 0.55)} ${n(x - r * 0.2)} ${n(y + r * 0.08)}`,
    color,
    width,
    'opacity=".88"',
  );
}
const chunk = (roll, x, y, r, colors, rough = 0.18) => {
  const color = pick(roll, colors);
  return raised(
    shape(blob(roll, x, y, r, rough), color) +
      oval(
        x - r * 0.25,
        y - r * 0.3,
        r * 0.4,
        r * 0.22,
        "#fff",
        -25,
        'opacity=".28"',
      ),
  );
};
const cube = (roll, x, y, size, color, scorched) => {
  const turn = roll(-40, 40);
  return raised(
    box(x, y, size, size * 0.92, 3, color, turn) +
      (scorched
        ? times(2, (i) =>
            box(
              x,
              y - size * 0.18 + i * size * 0.36,
              size * 0.7,
              size * 0.09,
              1,
              "#8a4a1a",
              turn,
              'opacity=".55"',
            ),
          )
        : box(
            x - 1,
            y - 1,
            size * 0.55,
            size * 0.42,
            2,
            "#fff",
            turn,
            'opacity=".4"',
          )),
  );
};
const chilli = (roll, x, y, color = "#c9241b", size = 1) =>
  `<g transform="translate(${n(x)} ${n(y)}) rotate(${n(roll(0, 360))}) scale(${size})">${raised(`${shape("M-13 2C-6-7 7-6 14 1C6 3-5 7-13 2Z", color)}${line("M-13 2-18 5", "#3d7a34", 2.4)}`)}</g>`;
const onion = (roll, x, y, r) =>
  circle(x, y, r, "none", `stroke="#b0568f" stroke-width="2.2"`) +
  circle(x, y, r * 0.62, "none", `stroke="#dba7ca" stroke-width="1.8"`) +
  circle(x + roll(-0.5, 0.5), y, r * 0.28, "#ecd0e2");
const lemon = (roll, x, y, r) =>
  `<g transform="rotate(${n(roll(0, 90))} ${n(x)} ${n(y)})">${raised(circle(x, y, r, "#e9b90f"))}${circle(x, y, r * 0.84, "#fdf3b8")}${times(
    8,
    (i) => {
      const a = (i / 8) * TAU;
      return shape(
        `M${n(x)} ${n(y)}L${n(x + Math.cos(a + 0.1) * r * 0.74)} ${n(y + Math.sin(a + 0.1) * r * 0.74)}A${n(r * 0.74)} ${n(r * 0.74)} 0 0 1 ${n(x + Math.cos(a + 0.68) * r * 0.74)} ${n(y + Math.sin(a + 0.68) * r * 0.74)}Z`,
        "#f6d544",
      );
    },
  )}</g>`;
const tomato = (x, y, r) =>
  raised(circle(x, y, r, "#d8362a")) +
  circle(x, y, r * 0.78, "#ec6a55") +
  times(5, (i) => {
    const a = (i / 5) * TAU;
    return oval(
      x + Math.cos(a) * r * 0.42,
      y + Math.sin(a) * r * 0.42,
      r * 0.2,
      r * 0.13,
      "#f9c777",
      (a * 360) / TAU,
    );
  });
const cucumber = (x, y, r) =>
  raised(circle(x, y, r, "#3f8a3a")) +
  circle(x, y, r * 0.86, "#d5ecb2") +
  times(7, (i) => {
    const a = (i / 7) * TAU;
    return oval(
      x + Math.cos(a) * r * 0.42,
      y + Math.sin(a) * r * 0.42,
      r * 0.13,
      r * 0.06,
      "#a6cd7d",
      (a * 360) / TAU,
    );
  });
function egg(x, y, r) {
  return (
    raised(oval(x, y, r, r * 0.8, "#fffdf6", -20)) +
    circle(x + r * 0.08, y, r * 0.46, "#f4a91d") +
    circle(x - r * 0.08, y - r * 0.14, r * 0.13, "#ffd97a")
  );
}
function prawn(roll, x, y, size) {
  const turn = roll(0, 360);
  return `<g transform="translate(${n(x)} ${n(y)}) rotate(${n(turn)}) scale(${n(size / 14)})">${raised(
    `${line("M-9 6C-13-6 2-14 9-5C12-1 10 5 6 7", "#f0835a", 8.5)}${line("M-9 6C-13-6 2-14 9-5C12-1 10 5 6 7", "#ffb48f", 4, 'stroke-dasharray="1.5 4.5"')}${shape("M6 7 14 9 10 14 4 12Z", "#d95b34")}`,
  )}</g>`;
}
// Rice, or anything else that is a heap of small grains.
function grains(roll, x, y, r, colors, count = 330, size = 1) {
  const base = circle(x, y, r, colors[0]);
  return raised(
    base +
      times(count, () => {
        const [a, b] = spot(roll, x, y, r - 3);
        const turn = roll(0, TAU);
        const long = roll(2.4, 4.4) * size;
        return line(
          `M${n(a)} ${n(b)}l${n(Math.cos(turn) * long)} ${n(Math.sin(turn) * long)}`,
          pick(roll, colors),
          n(1.9 * size),
        );
      }),
  );
}
const flecks = (roll, count, x, y, r, colors, size = 2) =>
  times(count, () => {
    const [a, b] = spot(roll, x, y, r);
    return oval(
      a,
      b,
      roll(size * 0.7, size * 1.4),
      size * 0.6,
      pick(roll, colors),
      roll(0, 180),
    );
  });
function bread(roll, x, y, r, light = "#efc98d", dark = "#c98d47") {
  const id = `b${ids++}`;
  return `<defs>${glow(id, light, dark)}</defs>${raised(shape(blob(roll, x, y, r, 0.04, 11), `url(#${id})`))}${times(
    Math.round(r / 2.4),
    () => {
      const [a, b] = spot(roll, x, y, r * 0.84);
      return shape(
        blob(roll, a, b, roll(r / 22, r / 9), 0.3),
        "#8c5118",
        `opacity="${n(roll(0.25, 0.6))}"`,
      );
    },
  )}`;
}
function bun(roll, x, y, r, turn = 0) {
  const id = `u${ids++}`;
  return `<defs>${glow(id, "#f2c07a", "#a85a1e")}</defs><g transform="rotate(${turn} ${n(x)} ${n(y)})">${raised(box(x, y, r * 2, r * 1.8, r * 0.55, `url(#${id})`))}${oval(x - r * 0.3, y - r * 0.38, r * 0.45, r * 0.18, "#fff", -12, 'opacity=".38"')}${flecks(roll, 7, x, y, r * 0.6, ["#fbe7c0"], 1.6)}</g>`;
}

// ── Whole dishes ──────────────────────────────────────────────────────────

const C = 120; // the middle

const curry =
  (light, dark, inside, crockery = "copper") =>
  (roll) =>
    bowl(roll, C, C, 82, crockery, light, dark, inside(roll));

const rice =
  (colors, inside, crockery = "copper") =>
  (roll) =>
    plate(C, C, 82, crockery, 0.88) +
    grains(roll, C, C, 67, colors) +
    inside(roll);

const biryani = (inside, veg) =>
  rice(
    ["#f2dfae", "#fdf6e0", "#f0b93a", "#e28a22", "#fff9ea", "#f6e4b4"],
    (roll) =>
      [
        flecks(roll, 26, C, C, 60, ["#7a3d16", "#a35a22"], 2.6),
        inside(roll),
        leaves(roll, veg ? 9 : 7, C, C, 56, 6),
        onion(roll, C - 45, C + 34, 11),
      ].join(""),
  );

const katori = (roll, x, y, r, light, dark, inside = "") =>
  bowl(roll, x, y, r, "steel", light, dark, inside);
const sambar = (roll, x, y, r) =>
  katori(
    roll,
    x,
    y,
    r,
    "#dd8636",
    "#a94d14",
    flecks(roll, 9, x, y, r * 0.6, ["#6f9b3a", "#c93b22", "#f0c063"], 2.4) +
      leaf(roll, x + 2, y - 2, 5),
  );
const chutney = (roll, x, y, r) =>
  katori(
    roll,
    x,
    y,
    r,
    "#fbfaf0",
    "#dcdcc4",
    flecks(roll, 7, x, y, r * 0.6, ["#33291f", "#7d2f1a", "#5b8f3b"], 1.7),
  );

const dosa = (light, dark, red) => (roll) => {
  const id = `d${ids++}`;
  return `${plate(C, C, 84, "steel", 0.88)}<defs><linearGradient id="${id}" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="${dark}"/><stop offset=".35" stop-color="${light}"/><stop offset=".7" stop-color="${dark}"/><stop offset="1" stop-color="#8a4513"/></linearGradient></defs>
<g transform="rotate(-24 120 120)">${raised(`${box(C, C + 12, 184, 42, 20, `url(#${id})`)}${red ? box(C, C + 18, 172, 10, 5, "#b8371d", 0, 'opacity=".55"') : ""}${times(9, (i) => line(`M${42 + i * 18} ${n(roll(114, 119))}q9 ${n(roll(3, 9))} 16 ${n(roll(-1, 4))}`, "#8f4c14", 1.6, 'opacity=".5"'))}`)}${shape(blob(roll, 214, C + 12, 12, 0.2), "#e9b64b")}${flecks(roll, 6, 214, C + 12, 8, ["#5b8f3b", "#8a3d14"], 2)}</g>
${sambar(roll, 88, 78, 23)}${chutney(roll, 137, 66, 20)}`;
};

const salad = (inside) => (roll) =>
  [
    plate(C, C, 84, "white", 0.86),
    raised(
      times(26, () => {
        const [x, y] = spot(roll, C, C, 58);
        return shape(
          blob(roll, x, y, roll(11, 19), 0.34, 8),
          pick(roll, ["#5da23f", "#7dbb4c", "#98cc61", "#3f8736"]),
        );
      }),
    ),
    inside(roll),
  ].join("");

const DISHES = {
  // South Indian, on a banana leaf
  "Masala Dosa": dosa("#f2bd62", "#c67a25", false),
  "Mysore Masala Dosa": dosa("#e79a4a", "#b75a1e", true),
  "Idli Sambar": (roll) =>
    plate(C, C, 84, "steel", 0.88) +
    [
      [92, 146],
      [136, 158],
      [84, 104],
    ]
      .map(
        ([x, y]) =>
          raised(circle(x, y, 27, "#fdfcf6")) +
          circle(x - 5, y - 6, 17, "#fff") +
          flecks(roll, 9, x, y, 20, ["#e8e4d3"], 1.8),
      )
      .join("") +
    sambar(roll, 146, 98, 31) +
    chutney(roll, 108, 62, 18),
  "Medu Vada": (roll) =>
    plate(C, C, 84, "steel", 0.88) +
    [
      [88, 142],
      [138, 154],
      [90, 94],
    ]
      .map(
        ([x, y]) =>
          raised(shape(blob(roll, x, y, 27, 0.05, 10), "#c57a2c")) +
          shape(blob(roll, x - 2, y - 3, 21, 0.07, 9), "#dc9843") +
          flecks(roll, 16, x, y, 22, ["#94521a", "#eebb71"], 2) +
          circle(x, y, 7.5, "#7d4212") +
          circle(x + 1, y + 1, 5.5, "#c9d0d4"),
      )
      .join("") +
    sambar(roll, 148, 92, 28) +
    chutney(roll, 118, 58, 16),
  "Rava Upma": rice(
    ["#f3e1ae", "#fbf0cf", "#ecd290", "#f7e9bf"],
    (roll) =>
      [
        flecks(roll, 22, C, C, 58, ["#3a2c1d", "#d1862b", "#e4562f"], 2.4),
        spots(roll, 8, C, C, 52, 20)
          .map(([x, y]) =>
            oval(x, y, 7, 4, "#e9c98b", roll(0, 180), 'stroke="#c08a3d"'),
          )
          .join(""),
        leaves(roll, 8, C, C, 54, 7),
      ].join(""),
    "steel",
  ),
  "Lemon Rice": rice(
    ["#f7d64a", "#fbe888", "#f0c224", "#fff3ae"],
    (roll) =>
      [
        flecks(roll, 20, C, C, 58, ["#33261a", "#b8641e", "#c78b45"], 2.8),
        chilli(roll, 98, 100),
        leaves(roll, 8, C, C, 54, 7),
        lemon(roll, 152, 142, 15),
      ].join(""),
    "steel",
  ),
  "Chettinad Chicken": curry(
    "#a5421c",
    "#571a0a",
    (roll) =>
      [
        spots(roll, 7, C, C, 46, 28)
          .map(([x, y]) =>
            chunk(roll, x, y, 17, ["#b9622e", "#a14d20", "#c87238"]),
          )
          .join(""),
        flecks(roll, 30, C, C, 58, ["#2a1208", "#e08a4a"], 1.8),
        leaves(roll, 7, C, C, 52, 8),
        chilli(roll, 146, 92),
      ].join(""),
    "clay",
  ),

  // Chinese, on black
  "Veg Manchurian": curry(
    "#8a3a17",
    "#451406",
    (roll) =>
      [
        spots(roll, 9, C, C, 48, 27)
          .map(([x, y]) =>
            chunk(roll, x, y, 16, ["#a1501f", "#b5622b", "#8d4218"], 0.09),
          )
          .join(""),
        flecks(roll, 34, C, C, 58, ["#6cb04a", "#8fcf62", "#e8efdc"], 2.6),
      ].join(""),
    "black",
  ),
  "Kung Pao Chicken": curry(
    "#a13317",
    "#4c0f08",
    (roll) =>
      [
        spots(roll, 10, C, C, 52, 24)
          .map(([x, y]) =>
            chunk(roll, x, y, 13, ["#d18340", "#c0702f", "#dd985a"]),
          )
          .join(""),
        spots(roll, 10, C, C, 54, 14)
          .map(([x, y]) =>
            oval(x, y, 5.5, 3.6, "#f3d8a0", roll(0, 180), 'stroke="#c99a50"'),
          )
          .join(""),
        chilli(roll, 92, 98),
        chilli(roll, 146, 116),
        chilli(roll, 112, 152),
        flecks(roll, 16, C, C, 56, ["#78b84f"], 2.8),
      ].join(""),
    "black",
  ),
  "Chilli Paneer": curry(
    "#b23a1a",
    "#5c130a",
    (roll) =>
      [
        spots(roll, 9, C, C, 50, 27)
          .map(([x, y]) => cube(roll, x, y, 23, "#f7d9a4", true))
          .join(""),
        spots(roll, 8, C, C, 56, 20)
          .map(([x, y], i) =>
            box(x, y, 15, 12, 4, i % 2 ? "#4b9a3b" : "#d5382b", roll(0, 180)),
          )
          .join(""),
        flecks(roll, 14, C, C, 56, ["#a5d873", "#fff3dd"], 2.4),
      ].join(""),
    "black",
  ),
  "Schezwan Fried Rice": rice(
    ["#e07a35", "#f0a055", "#d45f22", "#f7bd7c", "#c94b1b"],
    (roll) =>
      [
        flecks(
          roll,
          34,
          C,
          C,
          60,
          ["#4b9a3b", "#ef8a1d", "#c9241b", "#f7efd8"],
          3.2,
        ),
        chilli(roll, 96, 104),
        chilli(roll, 144, 140),
        leaves(roll, 4, C, C, 50, 6),
      ].join(""),
    "black",
  ),
  "Egg Fried Rice": rice(
    ["#f2dca0", "#fbf0cc", "#e9c878", "#fff8e2"],
    (roll) =>
      [
        flecks(roll, 30, C, C, 60, ["#4b9a3b", "#ef8a1d", "#7fbf55"], 3.2),
        spots(roll, 9, C, C, 54, 22)
          .map(([x, y]) =>
            raised(
              shape(
                blob(roll, x, y, 9, 0.3),
                pick(roll, ["#f8c83c", "#fbd95f"]),
              ),
            ),
          )
          .join(""),
        egg(122, 112, 26),
      ].join(""),
    "black",
  ),
  "Veg Hakka Noodles": (roll) =>
    plate(C, C, 82, "black", 0.88) +
    raised(
      circle(C, C, 64, "#b9742a") +
        times(74, (i) => {
          const [x, y] = spot(roll, C, C, 40);
          const r = roll(10, 34);
          const from = roll(0, TAU);
          const to = from + roll(1.6, 3.6);
          return line(
            `M${n(x + Math.cos(from) * r)} ${n(y + Math.sin(from) * r)}A${n(r)} ${n(r)} 0 ${to - from > Math.PI ? 1 : 0} 1 ${n(x + Math.cos(to) * r)} ${n(y + Math.sin(to) * r)}`,
            ["#e9b657", "#f3cb79", "#d79a3a", "#c5822a"][i % 4],
            3.4,
          );
        }),
    ) +
    spots(roll, 16, C, C, 56, 15)
      .map(([x, y], i) =>
        box(
          x,
          y,
          19,
          4.4,
          2,
          ["#4b9a3b", "#ef8a1d", "#d5382b", "#e6efcf"][i % 4],
          roll(0, 180),
        ),
      )
      .join(""),

  // Biryani, in copper
  "Hyderabadi Chicken Biryani": biryani(
    (roll) =>
      spots(roll, 4, C, C, 40, 36)
        .map(([x, y]) =>
          chunk(roll, x, y, 21, ["#a9541f", "#b9642b", "#97451a"]),
        )
        .join("") + egg(150, 88, 15),
  ),
  "Mutton Biryani": biryani((roll) =>
    spots(roll, 5, C, C, 42, 31)
      .map(
        ([x, y]) =>
          chunk(roll, x, y, 18, ["#6e3113", "#7f3d1a", "#5f280f"]) +
          circle(x + 4, y + 2, 5, "#f3e8d2", 'stroke="#c7b18b"'),
      )
      .join(""),
  ),
  "Egg Biryani": biryani(
    (roll) =>
      [
        [96, 98],
        [146, 108],
        [112, 146],
      ]
        .map(([x, y]) => egg(x, y, 23))
        .join("") + flecks(roll, 12, C, C, 54, ["#b8371d"], 2),
  ),
  "Paneer Biryani": biryani((roll) =>
    spots(roll, 8, C, C, 48, 26)
      .map(([x, y]) => cube(roll, x, y, 21, "#fbe6bd", true))
      .join(""),
  ),
  "Veg Dum Biryani": biryani(
    (roll) =>
      spots(roll, 16, C, C, 54, 17)
        .map(([x, y], i) =>
          i % 3 === 0
            ? circle(x, y, 5, "#5fae45")
            : box(
                x,
                y,
                14,
                7,
                3,
                i % 3 === 1 ? "#ef8a1d" : "#7fbf55",
                roll(0, 180),
              ),
        )
        .join(""),
    true,
  ),

  // Street food, on blue enamel
  "Pav Bhaji": (roll) =>
    plate(C, C, 86, "white", 0.88) +
    bowl(
      roll,
      92,
      128,
      45,
      "steel",
      "#e0632a",
      "#a2300f",
      box(92, 124, 15, 13, 3, "#fbe58c", 14, 'filter="url(#low)"') +
        leaves(roll, 5, 92, 128, 28, 5) +
        flecks(roll, 8, 92, 128, 30, ["#f3c9d6"], 2.6),
    ) +
    bun(roll, 154, 92, 26, 12) +
    bun(roll, 161, 146, 26, -8) +
    lemon(roll, 111, 66, 12),
  "Vada Pav": (roll) =>
    plate(C, C, 86, "white", 0.88) +
    [
      [92, 104, -14],
      [146, 138, 12],
    ]
      .map(
        ([x, y, turn]) =>
          `<g transform="rotate(${turn} ${x} ${y})">${raised(box(x, y + 15, 66, 22, 10, "#d08a3f"))}${raised(oval(x, y + 6, 31, 14, "#dc9a2f"))}${flecks(roll, 16, x, y + 8, 24, ["#a8631a", "#f2c766"], 2)}${line(`M${x - 30} ${y + 9}q15 8 30 0t30 0`, "#4f9b3a", 4)}${raised(shape(`M${x - 34} ${y + 3}C${x - 34} ${y - 36} ${x + 34} ${y - 36} ${x + 34} ${y + 3}Z`, "#c9762b"))}${oval(x - 9, y - 15, 15, 5, "#fff", -12, 'opacity=".35"')}</g>`,
      )
      .join("") +
    chilli(roll, 158, 82, "#4b9a3b", 1.15) +
    circle(82, 158, 13, "#b8371d") +
    flecks(roll, 12, 82, 158, 11, ["#7c1f10", "#e6875d"], 1.8),
  Dabeli: (roll) =>
    plate(C, C, 86, "white", 0.88) +
    [
      [88, 112],
      [150, 126],
    ]
      .map(
        ([x, y], i) =>
          bun(roll, x, y, 32, i ? 9 : -11) +
          raised(shape(blob(roll, x, y, 17, 0.18), "#8a3414")) +
          spots(roll, 7, x, y, 13, 7)
            .map(([a, b]) => circle(a, b, 2.9, "#c9213f"))
            .join("") +
          flecks(
            roll,
            12,
            x,
            y,
            16,
            ["#f2c14b", "#e3b04a", "#4b9a3b", "#e2b98a"],
            2.2,
          ),
      )
      .join("") +
    spots(roll, 7, 116, 172, 14, 8)
      .map(([x, y]) => oval(x, y, 4.4, 3, "#c98b4b", roll(0, 180)))
      .join(""),
  "Pani Puri": (roll) =>
    plate(C, C, 86, "steel", 0.88) +
    times(6, (i) => {
      const a = (i / 6) * TAU + 0.3;
      const x = C + Math.cos(a) * 51;
      const y = C + Math.sin(a) * 51;
      return (
        raised(shape(blob(roll, x, y, 21, 0.05, 10), "#dba048")) +
        circle(x - 5, y - 6, 10, "#f0c27a", 'opacity=".75"') +
        shape(blob(roll, x, y, 10, 0.18), "#5c3a10") +
        shape(blob(roll, x, y, 8.6, 0.16), "#7d9b35") +
        flecks(roll, 4, x, y, 6, ["#f2e3b8", "#c93b22"], 2)
      );
    }) +
    katori(roll, C, C, 28, "#8fae3e", "#4e7020", leaves(roll, 3, C, C, 14, 5)),
  "Bhel Puri": rice(
    ["#f0d6a0", "#f9ecc9", "#e3bb74", "#fbf3dc"],
    (roll) =>
      [
        times(60, () => {
          const [x, y] = spot(roll, C, C, 60);
          return line(
            `M${n(x)} ${n(y)}l${n(roll(-9, 9))} ${n(roll(-9, 9))}`,
            pick(roll, ["#f0b429", "#e29a1b"]),
            1.7,
          );
        }),
        flecks(
          roll,
          40,
          C,
          C,
          58,
          ["#d5382b", "#b0568f", "#4b9a3b", "#7a3a16"],
          3.2,
        ),
        leaves(roll, 9, C, C, 54, 6),
      ].join(""),
    "white",
  ),
  "Chicken Kathi Roll": (roll) =>
    plate(C, C, 86, "white", 0.88) +
    [
      [-17, 0],
      [27, 4],
    ]
      .map(
        ([shift]) =>
          `<g transform="rotate(-38 120 120) translate(0 ${shift})">${raised(box(C, C, 152, 36, 17, "#e6b566"))}${flecks(roll, 18, C - 24, C, 40, ["#9a5a1c"], 4)}${raised(box(C + 34, C, 82, 39, 5, "#f7f5ee"))}${times(4, (i) => line(`M${84 + i * 21 + 24} 102v36`, "#d9d4c4", 1.6))}${oval(C - 75, C, 9, 16, "#8a3e17")}${flecks(roll, 9, C - 75, C, 9, ["#4b9a3b", "#d9a7c8", "#e07a35"], 2.8)}</g>`,
      )
      .join(""),

  // Healthy
  "Sprouts Chaat": salad((roll) =>
    [
      grains(
        roll,
        C,
        C,
        52,
        ["#b9c66a", "#d3dc93", "#97ab49", "#e6ecc0"],
        190,
        1.5,
      ),
      flecks(roll, 26, C, C, 48, ["#d5382b", "#b0568f", "#fff"], 3.4),
      leaves(roll, 6, C, C, 44, 7),
      lemon(roll, 158, 90, 14),
    ].join(""),
  ),
  "Paneer Tikka Salad": salad((roll) =>
    [
      spots(roll, 7, C, C, 46, 28)
        .map(([x, y]) => cube(roll, x, y, 25, "#f0a243", true))
        .join(""),
      tomato(72, 104, 14),
      tomato(152, 164, 13),
      onion(roll, 160, 92, 13),
      cucumber(92, 166, 14),
    ].join(""),
  ),
  "Millet Khichdi": rice(
    ["#e4b548", "#f1d07c", "#cf9a2c", "#f6e0a2"],
    (roll) =>
      [
        flecks(roll, 28, C, C, 58, ["#4b9a3b", "#ef8a1d", "#6a3d14"], 3),
        raised(circle(118, 112, 13, "#fbe58c")),
        leaves(roll, 8, C, C, 54, 7),
      ].join(""),
    "clay",
  ),
  "Grilled Chicken Bowl": salad((roll) =>
    [
      grains(roll, 90, 132, 31, ["#f2e5c2", "#fff9ea", "#e2cf9b"], 90),
      times(
        5,
        (i) =>
          `<g transform="rotate(${-26 + i * 3} ${128 + i * 9} ${84 + i * 14})">${raised(box(128 + i * 9, 84 + i * 14, 56, 15, 7, "#d08a45"))}${times(4, (j) => box(110 + i * 9 + j * 12, 84 + i * 14, 2.6, 14, 1, "#5d2a0c"))}</g>`,
      ),
      cucumber(84, 82, 14),
      tomato(66, 100, 12),
      egg(112, 164, 16),
    ].join(""),
  ),
  "Quinoa Salad": salad((roll) =>
    [
      grains(
        roll,
        C,
        C,
        50,
        ["#efe0b8", "#d9b77a", "#fbf3dc", "#b98a4a"],
        260,
        0.7,
      ),
      spots(roll, 6, C, C, 46, 30)
        .map(([x, y], i) => (i % 2 ? cucumber(x, y, 12) : tomato(x, y, 11)))
        .join(""),
      leaves(roll, 6, C, C, 48, 7),
      spots(roll, 5, C, C, 46, 20)
        .map(([x, y]) => cube(roll, x, y, 11, "#fffdf6"))
        .join(""),
    ].join(""),
  ),

  // Desserts
  "Gulab Jamun": curry(
    "#e39a3c",
    "#a7591a",
    (roll) =>
      spots(roll, 6, C, C, 42, 38)
        .map(
          ([x, y]) =>
            raised(circle(x, y, 21, "#7a2f0e")) +
            circle(x - 4, y - 5, 13, "#a1491c", 'opacity=".8"') +
            oval(x - 7, y - 9, 5, 2.8, "#fff", -30, 'opacity=".6"'),
        )
        .join("") + flecks(roll, 26, C, C, 54, ["#8fb84f", "#c8dc8a"], 2.6),
    "white",
  ),
  Rasmalai: curry(
    "#fff3cf",
    "#f0cf82",
    (roll) =>
      spots(roll, 5, C, C, 40, 40)
        .map(
          ([x, y]) =>
            raised(oval(x, y, 22, 20, "#fffdf4")) +
            circle(x - 3, y - 4, 12, "#fff"),
        )
        .join("") +
      flecks(roll, 26, C, C, 56, ["#8fb84f", "#6f9b3a", "#d9b98a"], 2.8) +
      times(16, () => {
        const [x, y] = spot(roll, C, C, 56);
        return line(
          `M${n(x)} ${n(y)}l${n(roll(-6, 6))} ${n(roll(-6, 6))}`,
          "#d9531e",
          1.3,
        );
      }),
    "blue",
  ),
  "Fruit Custard": curry(
    "#ffe9a3",
    "#f1c14d",
    (roll) =>
      [
        spots(roll, 15, C, C, 54, 18)
          .map(([x, y], i) =>
            [
              () =>
                circle(
                  x,
                  y,
                  9,
                  "#fdf3c4",
                  'stroke="#e6cf7a" stroke-width="1.5"',
                ) + flecks(roll, 3, x, y, 3, ["#8a6a2a"], 1.2),
              () =>
                raised(circle(x, y, 7.5, "#7a2857")) +
                circle(x - 2, y - 2, 2, "#d79bbf"),
              () =>
                box(x, y, 12, 11, 3, "#e8483b", roll(0, 90)) +
                box(x, y, 8, 7, 2, "#fbeadd", roll(0, 90)),
              () =>
                raised(circle(x, y, 7.5, "#8fbf46")) +
                circle(x - 2, y - 2, 2, "#e1f2bd"),
            ][i % 4](),
          )
          .join(""),
        spots(roll, 9, C, C, 52, 16)
          .map(([x, y]) => circle(x, y, 3.6, "#c9213f"))
          .join(""),
      ].join(""),
    "white",
  ),
  "Peanut Chikki": (roll) =>
    plate(C, C, 84, "steel", 0.88) +
    [
      [90, 98, -10],
      [147, 92, 9],
      [96, 150, 7],
      [152, 146, -12],
    ]
      .map(
        ([x, y, turn]) =>
          `${raised(box(x, y, 48, 44, 4, "#b5651d", turn))}${spots(
            roll,
            13,
            x,
            y,
            19,
            8,
          )
            .map(([a, b]) =>
              oval(
                a,
                b,
                6,
                4.2,
                pick(roll, ["#ecc689", "#e0b069", "#f5dcae"]),
                roll(0, 180),
                'stroke="#a65c1c" stroke-width=".8"',
              ),
            )
            .join(
              "",
            )}${line(`M${x - 18} ${y - 16}l16-3`, "#fff", 2.2, 'opacity=".5"')}`,
      )
      .join(""),
  "Chocolate Brownie": (roll) =>
    plate(C, C, 84, "white", 0.88) +
    line("M58 150C82 176 96 118 122 168S168 128 186 146", "#4a220d", 5) +
    [
      [96, 104, -12],
      [146, 126, 16],
    ]
      .map(
        ([x, y, turn]) =>
          `${raised(box(x, y + 6, 60, 54, 5, "#2c1208", turn))}${raised(box(x, y, 60, 52, 5, "#54290f", turn))}${times(
            9,
            () => {
              const [a, b] = spot(roll, x, y, 20);
              return line(
                `M${n(a)} ${n(b)}l${n(roll(-10, 10))} ${n(roll(-8, 8))}`,
                "#7d4520",
                1.6,
              );
            },
          )}${spots(roll, 5, x, y, 19, 11)
            .map(([a, b]) =>
              raised(shape(blob(roll, a, b, 5.4, 0.2), "#c99355")),
            )
            .join("")}`,
      )
      .join("") +
    raised(circle(146, 84, 21, "#fff8ea")) +
    circle(140, 78, 11, "#fff") +
    leaf(roll, 156, 70, 7),

  // North Indian, in copper
  "Butter Chicken": curry(
    "#f08a35",
    "#c1440f",
    (roll) =>
      spots(roll, 6, C, C, 42, 31)
        .map(([x, y]) =>
          chunk(roll, x, y, 18, ["#e39a4f", "#d5843a", "#eaa862"]),
        )
        .join("") +
      cream(C, C, 58) +
      leaves(roll, 5, C, C, 50, 7),
  ),
  "Paneer Butter Masala": curry(
    "#f2913d",
    "#c94a14",
    (roll) =>
      spots(roll, 8, C, C, 48, 28)
        .map(([x, y]) => cube(roll, x, y, 23, "#fff3d9"))
        .join("") +
      cream(C, C, 58) +
      leaves(roll, 5, C, C, 50, 7),
  ),
  "Kadai Paneer": curry(
    "#c4501d",
    "#6f1f0a",
    (roll) =>
      [
        spots(roll, 7, C, C, 46, 29)
          .map(([x, y]) => cube(roll, x, y, 22, "#fbe6bd"))
          .join(""),
        spots(roll, 10, C, C, 56, 18)
          .map(([x, y], i) =>
            box(
              x,
              y,
              21,
              8,
              4,
              ["#4b9a3b", "#d5382b", "#d9a7c8"][i % 3],
              roll(0, 180),
            ),
          )
          .join(""),
        leaves(roll, 5, C, C, 52, 6),
      ].join(""),
    "black",
  ),
  "Dal Makhani": curry(
    "#7d3a1b",
    "#3b1408",
    (roll) =>
      times(60, () => {
        const [x, y] = spot(roll, C, C, 60);
        return oval(
          x,
          y,
          4.6,
          3.1,
          pick(roll, ["#2c1008", "#5b2612", "#8c4a26"]),
          roll(0, 180),
        );
      }) +
      cream(C, C, 62, "#fff6e6", 4.4) +
      box(118, 124, 14, 12, 3, "#fbe58c", 20, 'filter="url(#low)"') +
      leaves(roll, 4, C, C, 52, 7),
  ),
  "Rogan Josh": curry(
    "#b5301a",
    "#5f0f0a",
    (roll) =>
      spots(roll, 6, C, C, 42, 31)
        .map(
          ([x, y]) =>
            chunk(roll, x, y, 19, ["#7c3214", "#8b3d1b", "#6b270e"]) +
            circle(x + 5, y + 3, 5, "#f3e8d2", 'stroke="#c7b18b"'),
        )
        .join("") +
      flecks(roll, 20, C, C, 58, ["#ef7a3c"], 3) +
      leaves(roll, 5, C, C, 52, 7),
  ),
  "Jeera Rice": rice(
    ["#fbf6e6", "#ffffff", "#efe4c6", "#fdfaf0"],
    (roll) =>
      flecks(roll, 62, C, C, 62, ["#5d3a15", "#7d5222"], 2.6) +
      leaves(roll, 9, C, C, 54, 7),
    "copper",
  ),
  "Chole Bhature": (roll) =>
    plate(C, C, 86, "steel", 0.88) +
    bread(roll, 148, 98, 42, "#f7d596", "#c98a3c") +
    bread(roll, 156, 146, 32, "#f3cc86", "#c07f33") +
    bowl(
      roll,
      86,
      134,
      42,
      "copper",
      "#a85a22",
      "#5c2a0c",
      spots(roll, 19, 86, 134, 28, 9)
        .map(([x, y]) =>
          raised(
            circle(x, y, 5.6, pick(roll, ["#d79a4a", "#c88736", "#e4ae64"])),
          ),
        )
        .join("") + leaves(roll, 3, 86, 134, 22, 5),
    ) +
    onion(roll, 92, 70, 14) +
    chilli(roll, 118, 76, "#4b9a3b"),
  "Aloo Paratha": (roll) =>
    plate(C, C, 86, "steel", 0.9) +
    bread(roll, 106, 130, 53) +
    box(104, 122, 17, 15, 3, "#fbe58c", 12, 'filter="url(#low)"') +
    katori(
      roll,
      166,
      84,
      26,
      "#ffffff",
      "#e6e8e2",
      flecks(roll, 8, 166, 84, 14, ["#8a4a1a", "#4b9a3b"], 1.7),
    ) +
    chilli(roll, 170, 146, "#4b9a3b"),

  // Seafood
  "Fish Fry": (roll) =>
    plate(C, C, 86, "white", 0.88) +
    times(9, () => {
      const [x, y] = spot(roll, C, C, 58);
      return shape(
        blob(roll, x, y, roll(11, 17), 0.34, 8),
        pick(roll, ["#7dbb4c", "#98cc61"]),
      );
    }) +
    [
      [104, 1],
      [146, 0.86],
    ]
      .map(
        ([y, size]) =>
          `<g transform="translate(118 ${y}) rotate(-12) scale(${size})">${raised(`${shape("M-62 0C-40-31 18-29 42-4L66-20 60 1 66 22 42 6C18 30-40 30-62 0Z", "#c4621d")}${shape("M-54 0C-36-22 12-21 34-2 12 18-36 21-54 0Z", "#dc8433")}`)}${times(4, (i) => line(`M${-26 + i * 15}-14q7 14 0 28`, "#7d3209", 3.2))}${circle(-46, -3, 2.8, "#3a1605")}${flecks(roll, 20, -8, 0, 25, ["#8a2f0c", "#f2b566"], 1.7)}</g>`,
      )
      .join("") +
    lemon(roll, 170, 82, 15) +
    onion(roll, 70, 72, 13),
  "Prawn Curry": curry(
    "#ee9a35",
    "#c05a10",
    (roll) =>
      spots(roll, 7, C, C, 46, 32)
        .map(([x, y]) => prawn(roll, x, y, 17))
        .join("") +
      leaves(roll, 6, C, C, 54, 7) +
      chilli(roll, 120, 164),
    "clay",
  ),
  "Crab Masala": curry(
    "#c9531c",
    "#74200a",
    (roll) => {
      const claw = (flip) =>
        `<g transform="translate(120 122) scale(${flip} 1)">${raised(`${line("M26-10C44-20 48-30 45-40", "#d8431f", 9)}${shape("M45-36C30-46 36-62 50-61 42-54 48-49 53-52 56-60 62-58 61-48 60-38 52-33 45-36Z", "#e2532a")}${times(3, (i) => line(`M30 ${2 + i * 9}q18 ${i * 3} 26 ${8 + i * 7}`, "#d8431f", 5.4))}`)}</g>`;
      return `${flecks(roll, 26, C, C, 58, ["#f0a050", "#3d1206"], 2)}${claw(1)}${claw(-1)}${raised(oval(C, 126, 36, 27, "#e2532a"))}${oval(C - 8, 117, 19, 9, "#f58a5c", -10, 'opacity=".8"')}${circle(109, 101, 3.4, "#1c0a04")}${circle(131, 101, 3.4, "#1c0a04")}${leaves(roll, 5, C, 142, 40, 7)}`;
    },
    "clay",
  ),
  "Veg Thali": (roll) =>
    plate(C, C, 92, "steel", 0.93) +
    grains(roll, C, 128, 27, ["#fbf6e6", "#ffffff", "#efe4c6"], 90) +
    [
      ["#e8b23a", "#b97b14"],
      ["#d9622a", "#96300d"],
      ["#7ea544", "#456b1f"],
      ["#ffffff", "#e3e6df"],
      ["#8a3f1c", "#451607"],
    ]
      .map(([light, dark], i) => {
        const a = (i / 4 - 1) * Math.PI;
        const x = C + Math.cos(a) * 58;
        const y = C + 6 + Math.sin(a) * 58;
        return katori(
          roll,
          x,
          y,
          23,
          light,
          dark,
          i === 3 ? "" : flecks(roll, 6, x, y, 12, ["#f6e2ad", "#4b9a3b"], 2.4),
        );
      })
      .join("") +
    bread(roll, 98, 177, 21) +
    raised(circle(146, 176, 11, "#7a2f0e")) +
    oval(143, 172, 3.4, 2, "#fff", -30, 'opacity=".6"'),
};

// ── The table under it ────────────────────────────────────────────────────

const TABLES = {
  "South Indian": ["#2f7d43", "#1b5a2d"],
  Chinese: ["#b23a34", "#7c1f1c"],
  Biryani: ["#23706c", "#114746"],
  "Street Food": ["#3a76a8", "#1f4f78"],
  Healthy: ["#d9c9a5", "#b59f73"],
  Desserts: ["#a2486f", "#6d2546"],
  "North Indian": ["#6d3a26", "#3e1c10"],
  Seafood: ["#1f6384", "#0f3c56"],
};
const SOLD_BY = {
  "South Indian": [
    "Masala Dosa",
    "Mysore Masala Dosa",
    "Idli Sambar",
    "Medu Vada",
    "Rava Upma",
    "Lemon Rice",
    "Chettinad Chicken",
  ],
  Chinese: [
    "Veg Manchurian",
    "Kung Pao Chicken",
    "Chilli Paneer",
    "Schezwan Fried Rice",
    "Egg Fried Rice",
    "Veg Hakka Noodles",
  ],
  Biryani: [
    "Hyderabadi Chicken Biryani",
    "Mutton Biryani",
    "Egg Biryani",
    "Paneer Biryani",
    "Veg Dum Biryani",
  ],
  "Street Food": [
    "Pav Bhaji",
    "Vada Pav",
    "Dabeli",
    "Pani Puri",
    "Bhel Puri",
    "Chicken Kathi Roll",
  ],
  Healthy: [
    "Sprouts Chaat",
    "Paneer Tikka Salad",
    "Millet Khichdi",
    "Grilled Chicken Bowl",
    "Quinoa Salad",
  ],
  Desserts: [
    "Gulab Jamun",
    "Rasmalai",
    "Fruit Custard",
    "Peanut Chikki",
    "Chocolate Brownie",
  ],
  "North Indian": [
    "Butter Chicken",
    "Paneer Butter Masala",
    "Kadai Paneer",
    "Dal Makhani",
    "Rogan Josh",
    "Jeera Rice",
    "Chole Bhature",
    "Aloo Paratha",
  ],
  Seafood: ["Fish Fry", "Prawn Curry", "Crab Masala", "Veg Thali"],
};

function table(cuisine, roll) {
  const [light, dark] = TABLES[cuisine];
  const pattern = {
    // The veins of a banana leaf.
    "South Indian": () =>
      line("M-10 120H250", "#7fc06a", 5, 'opacity=".4"') +
      times(17, (i) =>
        line(
          `M${i * 16 - 20} 120q14-60 34-130M${i * 16 - 20} 120q14 60 34 130`,
          "#8fd07a",
          1.2,
          'opacity=".28"',
        ),
      ),
    // Planks.
    Healthy: () =>
      times(5, (i) =>
        line(`M-5 ${24 + i * 48}H245`, "#8d7748", 1.6, 'opacity=".5"'),
      ) +
      times(26, () =>
        line(
          `M${n(roll(-10, 220))} ${n(roll(0, 240))}h${n(roll(12, 60))}`,
          "#8d7748",
          0.9,
          'opacity=".3"',
        ),
      ),
  }[cuisine];
  // Woven cloth for the others.
  const cloth = () =>
    times(12, (i) =>
      line(`M${i * 22} 0V240M0 ${i * 22}H240`, "#fff", 0.9, 'opacity=".08"'),
    );
  return `<defs>${glow("t", light, dark)}</defs><rect width="240" height="240" fill="url(#t)"/>${(pattern ?? cloth)()}`;
}

const FILTERS = `<filter id="high" x="-20%" y="-20%" width="140%" height="150%"><feDropShadow dx="2" dy="6" stdDeviation="5" flood-opacity=".4"/></filter><filter id="low" x="-20%" y="-20%" width="140%" height="150%"><feDropShadow dx=".6" dy="1.6" stdDeviation="1.1" flood-opacity=".38"/></filter>`;

mkdirSync(OUT, { recursive: true });
let bytes = 0;
for (const [cuisine, names] of Object.entries(SOLD_BY))
  for (const name of names) {
    const roll = dice(name);
    ids = 0;
    // A little closer than the drawing board, so that the plate fills the picture.
    const svg = `<svg xmlns="http://www.w3.org/2000/svg" width="480" height="480" viewBox="20 20 200 200"><defs>${FILTERS}</defs>${table(cuisine, roll)}${DISHES[name](roll)}</svg>`;
    const file = `${OUT}${name.toLowerCase().replaceAll(" ", "-")}.webp`;
    const { size } = await sharp(Buffer.from(svg))
      .webp({ quality: 80 })
      .toFile(file);
    bytes += size;
  }
const drawn = Object.values(SOLD_BY).flat();
const missing = Object.keys(DISHES).filter((name) => !drawn.includes(name));
if (missing.length) throw new Error(`On no table: ${missing.join(", ")}`);
console.log(`${drawn.length} pictures, ${Math.round(bytes / 1024)} KB`);
