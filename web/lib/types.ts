// The HTTP contract with the API. Money is whole rupees, times are ISO 8601 in UTC.

export type Diet = "veg" | "jain" | "eggetarian" | "nonveg";
export type VegType = "veg" | "egg" | "nonveg";

export type User = {
  id: string;
  name: string;
  // Demo people have none.
  email: string | null;
  is_demo: boolean;
  diet: Diet;
  allergens: string[];
  budget: number | null;
  city: string;
  area: string;
  address: string;
};

export type Options = {
  diets: { id: Diet; label: string }[];
  allergens: { id: string; label: string }[];
  cities: { name: string; areas: string[] }[];
};

export type Dish = {
  dish_id: string;
  name: string;
  price: number;
  veg_type: VegType;
  jain_friendly: boolean;
  spice_level: number;
  allergens: string[];
  prep_minutes: number;
  eta_minutes: number;
  rating: number;
};

export type RestaurantName = {
  restaurant_id: string;
  name: string;
  cuisine: string;
};

export type Restaurant = RestaurantName & {
  rating: number;
  is_open: boolean;
  distance_km: number;
};

// Every restaurant of a city. The numbers and dishes are the ones that are left
// for this person. A place with nothing for them has none.
export type Nearby = {
  restaurants: ShopCard[];
  dishes: string[];
  filters: string[];
};

export type ShopCard = Restaurant & {
  dishes_for_you: number;
  known_for: string[];
  price_from: number | null;
  eta_from: number | null;
  eta_to: number | null;
};

// What one person can order right now. Their diet and allergies are applied.
export type Search = {
  message: string;
  restaurants: (Restaurant & {
    matching_dishes: Dish[];
    more_dishes: number;
  })[];
  filters: string[];
  hidden: string[];
  // Dishes that come close, when nothing matched.
  alternatives: (DishChoice & { cuisine: string })[];
};

// Everything one restaurant sells, with the reasons against a dish.
export type Menu = {
  message: string;
  restaurant: Restaurant;
  dishes: MenuDish[];
};

export type MenuDish = Dish & { can_order: boolean; blocked_by: string[] };

export type CartItem = {
  line_id: number;
  dish_id: string;
  name: string;
  quantity: number;
  unit_price: number;
  line_total: number;
  veg_type: VegType;
  spice_level: number;
  allergens: string[];
  added_by: string | null;
};

export type Cart = {
  restaurant: (RestaurantName & { is_open: boolean }) | null;
  items: CartItem[];
  item_count: number;
  total: number;
  eta_minutes: number | null;
  budget: number | null;
  over_budget: boolean;
  order_rules: { diet: Diet | null; avoid: string[] };
  problems: { dish_id: string; name: string; reason: string }[];
  group: Group | null;
};

export type Preview = {
  confirmation_id: string;
  expires_at: string;
  restaurant: RestaurantName;
  items: CartItem[];
  item_count: number;
  total: number;
  eta_minutes: number;
  deliver_to: string;
  budget: number | null;
  over_budget: boolean;
  requires_second_confirmation: boolean;
  is_second_confirmation: boolean;
  warnings: string[];
  question: string;
};

export type OrderStatus =
  | "PLACED"
  | "ACCEPTED"
  | "PREPARING"
  | "OUT_FOR_DELIVERY"
  | "DELIVERED"
  | "CANCELLED";

export type OrderItem = Pick<
  CartItem,
  "dish_id" | "name" | "quantity" | "unit_price" | "line_total" | "added_by"
>;

export type Order = {
  order_id: string;
  status: OrderStatus;
  restaurant: RestaurantName;
  items: OrderItem[];
  total: number;
  deliver_to: string;
  eta_minutes: number;
  placed_at: string;
  arrives_at: string;
  can_cancel: boolean;
  cancel_until: string;
  sim_speed: number;
  steps: { status: OrderStatus; at: string; done: boolean }[];
  next_change_at: string | null;
};

export type Usual = {
  dish_id: string;
  name: string;
  veg_type: VegType;
  restaurant_id: string;
  restaurant_name: string;
  times: number;
  last_ordered_at: string;
  price: number;
  can_order_now: boolean;
};

export type OrderHistory = { orders: Order[]; usual: Usual[] };

export type ToolTrace = {
  id: string;
  tool: string;
  label: string;
  status: "running" | "ok" | "refused";
  summary: string;
  args: Record<string, unknown>;
  ms: number;
};

export type DishChoice = Dish & {
  restaurant_id: string;
  restaurant_name: string;
};

export type Card =
  | { type: "preview"; preview: Preview }
  | { type: "order"; order: Order }
  | { type: "choices"; options: string[] }
  | { type: "dishes"; dishes: DishChoice[] };

export type Message = {
  id: number;
  role: "user" | "assistant";
  text: string;
  tools: ToolTrace[];
  card: Card | null;
  created_at: string;
};

export type Pending = { confirmation_id: string; message_id: number };

export type Chat = {
  chat_id: string;
  messages: Message[];
  pending: Pending | null;
  planner: { kind: "model" | "rules"; name: string };
};

export type PastChat = { chat_id: string; title: string; said_at: string };

export type LiveState = { cart: Cart; orders: Order[] };

export type Connection = {
  id: string;
  label: string;
  kind: "token" | "oauth";
  created_at: string;
  last_used_at: string | null;
  expires_at: string;
};

export type Connections = { mcp_url: string; connections: Connection[] };

export type NewConnection = {
  id: string;
  label: string;
  token: string;
  expires_at: string;
};

export type AssistantCall = {
  id: number;
  client: string;
  tool: string;
  ok: boolean;
  error: string | null;
  summary: string;
  at: string;
  ms: number;
};

export type Suggestions = {
  headline: string;
  suggestions: { label: string; prompt: string }[];
};

export type Group = {
  code: string;
  url: string;
  expires_at: string;
  guests: { name: string }[];
};

export type GroupPage = {
  host_name: string;
  restaurant: RestaurantName;
  closed: boolean;
  expires_at: string;
  me: { name: string } | null;
  dishes: (Dish & { can_order: boolean; note: string | null })[];
  my_items: Omit<OrderItem, "added_by">[];
};

export type ConsentRequest = {
  client_name: string;
  redirect_host: string;
  is_local: boolean;
};
