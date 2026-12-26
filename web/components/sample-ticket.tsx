import { Ticket, TicketHead, TicketLines, TicketTotal } from "./ticket";

// The landing page shows the real ticket, printing what the example asks for.
export function SampleTicket() {
  return (
    <figure className="mx-auto w-full max-w-sm">
      <figcaption className="pb-6 text-lg">
        <span className="sr-only">Example. Someone says: </span>
        “Kuch spicy under ₹300, no peanuts. I’m vegetarian.”
      </figcaption>
      <div className="overflow-hidden px-5 pt-3">
        <div className="feeds">
          <Ticket isPrinting>
            <TicketHead
              restaurant={{
                restaurant_id: "R085",
                name: "Sweet Corner 85",
                cuisine: "South Indian",
              }}
              note="Not ordered yet"
            />
            <TicketLines
              items={[
                {
                  dish_id: "D2114",
                  name: "Mysore Masala Dosa",
                  quantity: 1,
                  unit_price: 272,
                  line_total: 272,
                  veg_type: "veg",
                  spice_level: 4,
                  added_by: null,
                },
              ]}
            />
            <TicketTotal total={272} />
            <p className="mt-1 text-sm text-soft">
              For this order: vegetarian only and no peanut.
            </p>
            <p className="ticket-cut mt-4 pt-4 font-semibold">
              Place this order for ₹272?
            </p>
          </Ticket>
        </div>
      </div>
      <div className="printer px-3 pb-6" />
    </figure>
  );
}
