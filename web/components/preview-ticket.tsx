import { clock, rupees } from "@/lib/format";
import type { Preview } from "@/lib/types";
import { Ticket, TicketHead, TicketLines, TicketTotal } from "./ticket";

// The ticket waiting for a yes. Only the one the server is waiting on has a
// button. Older ones stay readable, but there is nothing left to press.
export function PreviewTicket({
  preview,
  isOpen,
  isPlacing,
  busy,
  onConfirm,
}: {
  preview: Preview;
  isOpen: boolean;
  isPlacing: boolean;
  busy: boolean;
  onConfirm: () => void;
}) {
  const isSecond = preview.is_second_confirmation;
  const total = rupees(preview.total);

  return (
    <div className={isOpen ? "" : "opacity-80"}>
      <Ticket isSecondCopy={isSecond}>
        <TicketHead
          restaurant={preview.restaurant}
          note={isOpen ? "Not ordered yet" : "No longer open"}
        />
        <TicketLines items={preview.items} />
        <TicketTotal total={preview.total} />
        <div className="mt-1 text-sm text-soft">
          <p>
            To {preview.deliver_to}, in about {preview.eta_minutes} minutes.
          </p>
          {preview.warnings.map((warning) => (
            <p key={warning} className="font-medium text-ink">
              {warning}
            </p>
          ))}
        </div>
        {isOpen && (
          <div className="ticket-cut mt-4 pt-4">
            {isSecond && (
              <p className="font-stretch-expanded pb-3 text-2xl leading-tight font-extrabold">
                {total} is a big order.
              </p>
            )}
            <button
              type="button"
              className={`btn w-full text-lg ${isSecond ? "btn-ink" : "btn-main"}`}
              disabled={busy}
              onClick={onConfirm}
            >
              {isPlacing
                ? "Asking the kitchen"
                : isSecond
                  ? `Yes, spend ${total}`
                  : `Place order for ${total}`}
            </button>
            <p className="mt-2 text-sm text-soft">
              Or just say yes. Open until {clock(preview.expires_at)}.
            </p>
          </div>
        )}
      </Ticket>
    </div>
  );
}
