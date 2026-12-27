# Twiggy Genie, the web app

Built with Next.js 16, React 19 and Tailwind CSS 4. It keeps no data of its own. Every page reads from the API in
`../api`, and the browser reaches the API through this app, so both live at one address.

## Run it

Start the API first. Then:

    npm install
    npm run dev

Open http://localhost:3000.

`API_URL` says where the API is. Without it, that is http://127.0.0.1:8010. A build writes the address into the
rewrites, so it has to be set for `npm run build` as well as for the server that runs afterwards.

The build makes a small server in `.next/standalone`. It needs the browser's files next to it:

    npm run build
    cp -r .next/static .next/standalone/.next/
    npm start

The fonts are downloaded from Google during the build. Visitors get them from here.

## Where things are

- `app/` has one folder for each page. Pages read their data on the server.
- `app/menu/` is the menu to look through: the restaurants of the city first, then one restaurant's dishes. The filters
  are in the address, so a filtered list can be sent to someone. `components/menu-frame.tsx` holds the bar with the cart.
- `public/dishes/` has one drawing for each kind of dish, because the dataset has no photos.
  `node scripts/draw-dishes.mjs` draws them again.
- `components/ticket.tsx` is the kitchen ticket. The cart, the question before an order and the order itself are all
  drawn on it.
- `lib/use-chat.ts` sends a message to Genie and reads the answer while it is being written.
- `lib/use-live.ts` keeps the cart and the orders as the server has them, whoever changes them.
- `lib/types.ts` is the contract with the API.

## Good to know

- An order shows as placed only when the server has sent it. The button on a ticket works only while the server is
  waiting for an answer to that ticket.
- Next.js compresses what it passes on, and that holds a stream back until a block is full. The API marks its streams
  `Cache-Control: no-transform` to prevent it.
- `npm run build` also checks the types. `npm run lint` checks the rest.
