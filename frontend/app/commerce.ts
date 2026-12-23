export const cities = [
  "Bengaluru",
  "Chennai",
  "Delhi",
  "Hyderabad",
  "Mumbai",
  "Pune",
];
export const allergies = [
  "Peanut",
  "Dairy",
  "Egg",
  "Gluten",
  "Shellfish",
  "Soy",
  "Tree nut",
];
export const diets = ["Vegetarian", "Jain", "Eggetarian", "Non-vegetarian"];
export const stages = [
  "Order placed",
  "Accepted",
  "Preparing your food",
  "Out for delivery",
  "Delivered",
];
export type Cart = Record<number, number>;
export type Profile = {
  name: string;
  address: string;
  city: string;
  diet: string;
  avoid: string[];
  budget: number;
};

export type Chat = {
  safetyHold?: boolean;
  selection?: "replace";
  query: string;
  answer: string;
  results: number[];
  traces: string[];
  prompt?: string;
};
export const ids = (c: Cart) => Object.keys(c).map(Number);
export const count = (c: Cart) => Object.values(c).reduce((a, b) => a + b, 0);
export const dietCodes = ["veg", "jain", "eggetarian", "nonveg"];
export const centres: Record<string, number[]> = {
  Bengaluru: [12.9716, 77.5946],
  Chennai: [13.0827, 80.2707],
  Delhi: [28.6139, 77.209],
  Hyderabad: [17.385, 78.4867],
  Mumbai: [19.076, 72.8777],
  Pune: [18.5204, 73.8567],
};
export const initialProfile: Profile = {
  name: "",
  address: "",
  city: cities[0],
  diet: diets[0],
  avoid: [],
  budget: 500,
};
export type Account = {
  display_name: string | null;
  address: string | null;
  city: string;
  diet: string;
  allergens: string[];
  default_budget_paise: number;
};
export function profileOf(a: Account): Profile {
  return {
    name: a.display_name || "Guest",
    address: a.address || a.city,
    city: a.city,
    diet: diets[dietCodes.indexOf(a.diet)],
    avoid: allergies.filter((x) =>
      a.allergens.includes(x.toLowerCase().replace(" ", "_")),
    ),
    budget: a.default_budget_paise / 100,
  };
}
export type Meal = {
  name: string;
  shop: string;
  restaurant: string;
  price: number;
  time: number;
  spice: number;
  allergy: string;
  description: string;
  eligible: boolean;
  kind: string;
  unknown: boolean;
};
export type Meals = Record<number, Meal>;
type Venue = { name: string; restaurant_id: string; cuisine: string };
type Dish = {
  dish_id: string;
  name: string;
  price_paise: number;
  eta_minutes: number;
  spice_level: number;
  allergens: string[];
  eligible: boolean;
  veg_type: string;
  allergen_status: string;
  rating: number;
};
export type Menu = { restaurant: Venue; items: Dish[] };
export const dishId = (i: number) => "D" + String(i).padStart(4, "0");
export const indexOfDish = (id: string) => Number(id.slice(1));
export function catalogue(menus: Menu[]) {
  const meals: Meals = {},
    menu: number[] = [];
  for (const { restaurant: r, items } of menus)
    for (const d of items) {
      const i = indexOfDish(d.dish_id);
      meals[i] = {
        name: d.name,
        shop: r.name,
        restaurant: r.restaurant_id,
        price: d.price_paise / 100,
        time: d.eta_minutes,
        spice: d.spice_level,
        allergy: d.allergens.map((x) => x.replaceAll("_", " ")).join(", "),
        eligible: d.eligible,
        unknown: d.allergen_status !== "KNOWN",
        kind:
          d.veg_type === "veg"
            ? "Veg"
            : d.veg_type === "egg"
              ? "Egg"
              : "Non-veg",
        description: r.cuisine + " · " + d.rating + " / 5",
      };
      if (d.eligible) menu.push(i);
    }
  return { meals, menu };
}
type Line = {
  dish_id: string;
  quantity: number;
  name: string;
  unit_price_paise: number;
  line_total_paise: number;
};
export type Basket = {
  cart_version: number;
  total_paise: number;
  items: Line[];
  fees_paise: number;
};
export type Preview = Basket & {
  confirmation_id: string;
  expires_at: string;
  delivery_address: string;
  eta_minutes: number;
  restaurant: Venue;
};
export type Receipt = { order_id: string; status: string; total_paise: number };
export type History = Receipt & {
  items: Line[];
  restaurant: Venue;
  delivery_address: string;
};
export type GroupRoom = {
  id: string;
  host_user_id: string;
  host_name: string;
  status: "OPEN" | "CLOSED";
  is_host: boolean;
  members: { user_id: string; display_name: string; is_host: boolean }[];
  suggestions: {
    id: string;
    dish_id: string;
    name: string;
    quantity: number;
    status: "PENDING" | "ADDED" | "DECLINED";
    contributor_name: string;
  }[];
};
export const quantities = (b: Basket | History): Cart =>
  Object.fromEntries(b.items.map((x) => [indexOfDish(x.dish_id), x.quantity]));
export const stage = (o: History) =>
  ["PLACED", "ACCEPTED", "PREPARING", "OUT_FOR_DELIVERY", "DELIVERED"].indexOf(
    o.status,
  );
export class Failure extends Error {
  constructor(
    public status: number,
    public code: string,
    message: string,
    public details: Record<string, unknown>,
  ) {
    super(message);
  }
}
export async function api<T>(
  path: string,
  method = "GET",
  body?: unknown,
  stage = false,
): Promise<T> {
  const response = await fetch("/api/" + path, {
    method,
    cache: "no-store",
    headers: {
      "Content-Type": "application/json",
      "X-Twiggy": "web",
      ...(stage ? { "X-Stage-Over-Budget": "true" } : {}),
    },
    body: body === undefined ? undefined : JSON.stringify(body),
  });
  const data = response.status === 204 ? null : await response.json();
  if (!response.ok) {
    const e = data?.error;
    throw new Failure(
      response.status,
      e?.code,
      e?.details?.issues?.[0]?.message || e?.message || "Request failed",
      e?.details || {},
    );
  }
  return data;
}
export function artwork(name: string) {
  return [
    /paneer|tikka/i,
    /biryan|pulao/i,
    /dosa/i,
    /curry|masala|gravy|chicken|dal/i,
    /rice/i,
    /idli/i,
  ].findIndex((pattern) => pattern.test(name));
}
