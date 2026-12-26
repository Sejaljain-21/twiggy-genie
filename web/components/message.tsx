import { rupees } from "@/lib/format";
import type { DishChoice, Message, Order, ToolTrace } from "@/lib/types";
import { Icon, Spice, VegMark } from "./icons";
import { OrderTicket } from "./order-ticket";
import { PreviewTicket } from "./preview-ticket";

type Props = {
  message: Message;
  isLast: boolean;
  // The server is waiting for a yes to the ticket in this message.
  isPending: boolean;
  isPlacing: boolean;
  busy: boolean;
  orders: Order[];
  onSay: (text: string) => void;
  onOrderChange: (order: Order) => void;
  onConfirm: () => void;
};

export function MessageView(props: Props) {
  const { message } = props;

  if (message.role === "user") {
    return (
      <p className="max-w-[85%] self-end rounded-2xl rounded-br-sm bg-steel px-4 py-2.5 whitespace-pre-wrap">
        {message.text}
      </p>
    );
  }

  const isEmpty = !message.text && !message.card && message.tools.length === 0;
  return (
    <article aria-label="Genie" className="grid gap-3">
      {message.tools.length > 0 && <Trace tools={message.tools} />}
      {isEmpty ? (
        <p className="waiting text-soft">
          Thinking<span>.</span>
          <span>.</span>
          <span>.</span>
        </p>
      ) : (
        message.text && <p className="whitespace-pre-wrap">{message.text}</p>
      )}
      <CardView {...props} />
    </article>
  );
}

function CardView({
  message: { card },
  isLast,
  isPending,
  isPlacing,
  busy,
  orders,
  onSay,
  onOrderChange,
  onConfirm,
}: Props) {
  switch (card?.type) {
    case "preview":
      return (
        <PreviewTicket
          preview={card.preview}
          isOpen={isPending}
          isPlacing={isPlacing}
          busy={busy}
          onConfirm={onConfirm}
        />
      );
    case "order": {
      // The card is a snapshot from when it was sent. The live order is newer.
      const { order_id } = card.order;
      const live = orders.find((order) => order.order_id === order_id);
      return (
        <OrderTicket order={live ?? card.order} onChange={onOrderChange} />
      );
    }
    case "choices":
      return (
        <div className="flex flex-wrap gap-2">
          {card.options.map((option) => (
            <button
              key={option}
              type="button"
              className="btn btn-plain"
              disabled={busy || !isLast}
              onClick={() => onSay(option)}
            >
              {option}
            </button>
          ))}
        </div>
      );
    case "dishes":
      return (
        <ul className="grid divide-y divide-line border-y border-line">
          {card.dishes.map((dish) => (
            <DishRow
              key={dish.dish_id}
              dish={dish}
              disabled={busy || !isLast}
              onAdd={() =>
                onSay(`Add ${dish.name} from ${dish.restaurant_name}`)
              }
            />
          ))}
        </ul>
      );
    default:
      return null;
  }
}

function DishRow({
  dish,
  disabled,
  onAdd,
}: {
  dish: DishChoice;
  disabled: boolean;
  onAdd: () => void;
}) {
  return (
    <li className="flex items-center gap-3 py-2.5">
      <div className="min-w-0 flex-1">
        <p className="flex items-baseline gap-2 leading-snug font-medium">
          <VegMark type={dish.veg_type} />
          {dish.name}
        </p>
        <p className="flex flex-wrap items-center gap-x-2 text-sm text-soft">
          {dish.restaurant_name}, {dish.eta_minutes} min
          <Spice level={dish.spice_level} />
        </p>
      </div>
      <span className="font-semibold">{rupees(dish.price)}</span>
      <button
        type="button"
        className="btn btn-plain"
        aria-label={`Add ${dish.name}`}
        disabled={disabled}
        onClick={onAdd}
      >
        Add
      </button>
    </li>
  );
}

const TRACE_ICONS = {
  running: null,
  ok: <Icon name="check" className="size-4 text-soft" />,
  refused: <Icon name="blocked" className="size-4 text-chilli" />,
};

// What Genie did, one line per tool call. Open a line to see what went in and
// what came back.
function Trace({ tools }: { tools: ToolTrace[] }) {
  return (
    <ul
      aria-label="What Genie did"
      className="grid border-l-2 border-line text-sm"
    >
      {tools.map((tool) => (
        <li key={tool.id}>
          <details className="group">
            <summary className="flex min-h-8 list-none items-center gap-2 py-1.5 pl-3 leading-snug pointer-coarse:min-h-11 [&::-webkit-details-marker]:hidden">
              <span className="grid size-4 place-items-center">
                {TRACE_ICONS[tool.status] ?? (
                  <span className="size-2 animate-pulse rounded-full bg-edge" />
                )}
              </span>
              <span className="min-w-0 flex-1">
                {tool.label}
                {tool.status !== "running" && (
                  <span
                    className={
                      tool.status === "refused" ? "text-chilli" : "text-soft"
                    }
                  >
                    {". "}
                    {tool.summary}
                  </span>
                )}
              </span>
              <Icon
                name="open"
                className="size-4 text-soft transition-transform group-open:rotate-90"
              />
            </summary>
            <dl className="mb-2 ml-9 grid grid-cols-[auto_1fr] gap-x-4 gap-y-1 rounded-md bg-steel p-3">
              <dt className="text-soft">Tool</dt>
              <dd>{tool.tool}</dd>
              {Object.entries(tool.args).map(([name, value]) => (
                <TraceArgument key={name} name={name} value={value} />
              ))}
              {tool.status !== "running" && (
                <>
                  <dt className="text-soft">Result</dt>
                  <dd>{tool.summary}</dd>
                  <dt className="text-soft">Took</dt>
                  <dd>{tool.ms} ms</dd>
                </>
              )}
            </dl>
          </details>
        </li>
      ))}
    </ul>
  );
}

function TraceArgument({ name, value }: { name: string; value: unknown }) {
  return (
    <>
      <dt className="text-soft">{name}</dt>
      <dd>{typeof value === "string" ? value : JSON.stringify(value)}</dd>
    </>
  );
}
