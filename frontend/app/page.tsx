"use client";
import { sendTurn } from "./chat";
import { LiveOrders } from "./live-orders";
import { useVoiceChat, spokenReply } from "./voice";
import { useState, useEffect, useRef } from "react";
import {
  SquarePen,
  PanelRightClose,
  ArrowUp,
  Mic, Square,
  MapPin,
  ChevronDown,
  Clock3,
  ChevronLeft,
  Check,
  ShoppingBag,
  Users,
  Plus,
  Minus,
} from "lucide-react";
import {
  api,
  Failure,
  allergies,
  artwork,
  catalogue,
  centres,
  cities,
  count,
  dietCodes,
  diets,
  dishId,
  ids,
  initialProfile,
  profileOf,
  quantities,
  stage,
  stages,
  type Account,
  type Basket,
  type Cart,
  type Chat,
  type History,
  type GroupRoom,
  type Meals,
  type Menu,
  type Preview,
  type Receipt,
} from "./commerce";
function Logo() {
  return (
    <svg viewBox="0 0 44 44" aria-hidden="true">
      <path
        fill="currentColor"
        d="M2 20Q4 36 17 37L16 40H30L29 37Q40 34 42 20ZM10 17Q5 12 13 5Q9 12 16 17ZM21 17Q15 11 24 2Q19 12 27 17ZM34 2Q34 10 26 10Q34 10 34 18Q34 10 42 10Q34 10 34 2"
      />
      <path
        d="M14 26q7 10 16 0"
        stroke="#fffdf8"
        strokeWidth="2.7"
        fill="none"
        strokeLinecap="round"
      />
    </svg>
  );
}
function Photo({ name, size = "art" }: { name: string; size?: string }) {
  const i = artwork(name);
  if (i < 0)
    return (
      <span
        className={"photo " + size}
        role="img"
        aria-label={name}
        style={{
          backgroundImage: "none",
          backgroundColor: "#ffedc6",
          color: "#12233f",
          display: "grid",
          placeItems: "center",
        }}
      >
        <span style={{ width: "44%" }}>
          <Logo />
        </span>
      </span>
    );
  return (
    <span
      className={"photo " + size}
      role="img"
      aria-label={name}
      style={{ "--x": i % 2, "--y": Math.floor(i / 2) } as React.CSSProperties}
    />
  );
}
const initial = {
  profile: initialProfile,
  cart: {} as Cart,
  orders: [] as History[],
  chat: [] as Chat[],
  group: false,
  signed: false,
  meals: {} as Meals,
  menu: [] as number[],
  version: 0,
  cost: 0,
};
export default function Home() {
  const [state, set] = useState(initial);
  const {
    profile: p,
    cart,
    orders,
    chat,
    group,
    signed,
    meals,
    menu,
    cost,
    version,
  } = state;
  const patch = (x: Partial<typeof initial>) => set((s) => ({ ...s, ...x }));
  const [page, show] = useState("Sign in"),
    [dish, choose] = useState(0),
    [filter, filterBy] = useState(""),
    [text, type] = useState(""),
    [notice, tell] = useState(""),
    [pending, replace] = useState<Cart>({}),
    [orderId, track] = useState(""),
    [now, tick] = useState(0),
    [collapsed, setCollapsed] = useState(false),
    [from, origin] = useState("Genie");
  const [busy, setBusy] = useState(true),
    lock = useRef(false);
  const [quote, quoteSet] = useState<Preview>(),
    [challenge, setChallenge] = useState("");
  const [blocked, setBlocked] = useState(false);
  const [groupRoom, setGroupRoom] = useState<GroupRoom>();
  const [groupDish, setGroupDish] = useState(0);
  const [groupQuantity, setGroupQuantity] = useState(1);
  const voice = useVoiceChat(page === "Genie" && signed, async (text, lang) => {
    const reply = await ask(text, true);
    if (!reply) return;
    const dishes = reply.results.filter(i => meals[i]).map(i => meals[i].name + ", ₹" + meals[i].price + ".");
    return { words: spokenReply(reply.answer, dishes, lang), approval: !!reply.prompt };
  });
  const credentials = useRef<{ email: string; password: string } | null>(null);
  const [onboard, setup] = useState(false);
  const log = useRef<HTMLDivElement>(null),
    input = useRef<HTMLInputElement>(null),
    top = useRef<HTMLDivElement>(null);
  const items = ids(cart),
    active = orders.find((o) => o.order_id === orderId);
  const destination = quote?.delivery_address || p.address + ", " + p.city;
  function go(x: string) {
    if (!["Review order", "Extra confirmation"].includes(x)) {
      quoteSet(undefined);
      setChallenge("");
    }
    show(x);
    tell("");
    filterBy("");
    if (x !== page) top.current?.scrollIntoView({ block: "start" });
  }
  const conversation = useRef<string | undefined>(undefined);
  function reset() {
    conversation.current = undefined;
    credentials.current = null;
    set(initial);
    setup(false);
    setBlocked(false);
    type("");
    track("");
    replace({});
    setCollapsed(false);
    go("Sign in");
  }
  function report(e: unknown) {
    if (
      e instanceof Failure &&
      e.status === 401 &&
      e.message !== "Invalid email or password"
    ) {
      reset();
      tell("Please sign in again.");
      return;
    }
    tell(e instanceof Error ? e.message : "Please try again.");
  }
  async function run(fn: () => Promise<void>) {
    if (lock.current) return;
    lock.current = true;
    setBusy(true);
    tell("");
    try {
      await fn();
    } catch (e) {
      if (
        e instanceof Failure &&
        (e.code === "CART_VERSION_CHANGED" ||
          e.code?.startsWith("CONFIRMATION_"))
      ) {
        go("Cart");
        await refreshCart().catch(report);
      }
      report(e);
    } finally {
      lock.current = false;
      setBusy(false);
    }
  }
  function apply(b: Basket) {
    set((s) => ({
      ...s,
      meals: {
        ...s.meals,
        ...Object.fromEntries(
          b.items.map((line) => {
            const id = Number(line.dish_id.slice(1));
            return [
              id,
              {
                ...s.meals[id],
                name: line.name,
                price: line.unit_price_paise / 100,
              },
            ];
          }),
        ),
      },
      cart: quantities(b),
      version: b.cart_version,
      cost: b.total_paise / 100,
    }));
    setBlocked(false);
    quoteSet(undefined);
    setChallenge("");
    if (!items.length || !b.items.length) setCollapsed(false);
  }
  async function refreshCart() {
    try {
      apply(await api<Basket>("cart"));
    } catch (e) {
      if (!(e instanceof Failure) || ![403, 404, 409, 422].includes(e.status))
        throw e;
      patch({ cart: {}, cost: 0 });
      setBlocked(true);
    }
  }
  async function load(next = "Genie") {
    conversation.current = undefined;
    const account = await api<Account>("me");
    const [menus, orders] = await Promise.all([
      api<Menu[]>("restaurants/menus"),
      api<History[]>("orders"),
      refreshCart(),
    ]);
    patch({
      profile: profileOf(account),
      ...catalogue(menus),
      orders,
      signed: true,
      chat: [],
    });
    const invite = new URLSearchParams(window.location.search).get("group");
    if (invite) {
      let room: GroupRoom;
      try {
        room = await api<GroupRoom>("groups/" + invite + "/join", "POST");
      } catch (e) {
        if (!(e instanceof Failure) || e.status !== 409) throw e;
        room = await api<GroupRoom>("groups/" + invite);
      }
      setGroupRoom(room);
      patch({ group: true });
      go("Group order");
    } else go(next);
  }
  useEffect(() => {
    void run(async () => {
      try {
        await load();
      } catch (e) {
        if (!(e instanceof Failure && e.status === 401)) throw e;
      }
    });
  }, []);
  useEffect(() => {
    if (!signed || page !== "Group order" || !groupRoom) return;
    let active = true;
    const refresh = async () => {
      try {
        const room = await api<GroupRoom>("groups/" + groupRoom.id);
        if (active) setGroupRoom(room);
      } catch (e) {
        if (active) report(e);
      }
    };
    const timer = setInterval(() => void refresh(), 5000);
    return () => {
      active = false;
      clearInterval(timer);
    };
  }, [signed, page, groupRoom?.id]);
  useEffect(() => {
    if (log.current) log.current.scrollTop = log.current.scrollHeight;
  }, [chat, page]);
  useEffect(() => {
    if (!quote) return;
    tick(Date.now());
    const timer = setInterval(() => tick(Date.now()), 1000);
    return () => clearInterval(timer);
  }, [quote]);
  useEffect(() => {
    if (!signed || !["Tracking", "Cancel order", "Orders"].includes(page))
      return;
    let live = true;
    async function poll() {
      try {
        if (page === "Orders") {
          const orders = await api<History[]>("orders");
          if (live) patch({ orders });
        } else if (orderId) {
          const receipt = await api<Receipt>("orders/" + orderId + "/track");
          if (live)
            set((s) => ({
              ...s,
              orders: s.orders.map((o) =>
                o.order_id === orderId ? { ...o, ...receipt } : o,
              ),
            }));
        }
      } catch (e) {
        if (live) report(e);
      }
    }
    void poll();
    const timer = setInterval(poll, 5000);
    return () => {
      live = false;
      clearInterval(timer);
    };
  }, [page, orderId, signed]);
  function authenticate(f: FormData) {
    const data = {
      email: String(f.get("email")).trim(),
      password: String(f.get("password")),
    };
    if (page === "Create account") {
      const name = String(f.get("name")).trim();
      if (!name) return tell("Enter your first name.");
      credentials.current = data;
      setup(true);
      patch({ profile: { ...initialProfile, name } });
      go("Address");
      return;
    }
    void run(async () => {
      await api("auth/login", "POST", data);
      await load();
    });
  }
  function saveAddress(f: FormData) {
    const address = String(f.get("address")).trim(),
      city = String(f.get("city"));
    if (!address) return tell("Enter a delivery address.");
    if (onboard) {
      patch({ profile: { ...p, address, city } });
      go("Food preferences");
      return;
    }
    const [latitude, longitude] = centres[city];
    void run(async () => {
      await api("me/profile", "PATCH", {
        address,
        city,
        ...(p.city !== city ? { latitude, longitude } : {}),
      });
      await load(cost ? "Cart" : "Profile");
    });
  }
  function preferences(f: FormData) {
    const diet = dietCodes[diets.indexOf(String(f.get("diet")))],
      allergens = f
        .getAll("avoid")
        .map((x) => String(x).toLowerCase().replace(" ", "_")),
      budget = Number(f.get("budget"));
    void run(async () => {
      if (onboard) {
        const [latitude, longitude] = centres[p.city];
        try {
          await api("auth/signup", "POST", {
            ...credentials.current,
            profile: {
              diet,
              allergens,
              budget,
              latitude,
              longitude,
              address: p.address,
              city: p.city,
              display_name: p.name,
            },
          });
        } catch (e) {
          if (e instanceof Failure && e.status === 409) reset();
          throw e;
        }
        credentials.current = null;
        setup(false);
      } else await api("me/profile", "PATCH", { diet, allergens, budget });
      await load();
      tell("Preferences saved.");
    });
  }
  async function writeCart(path: string, method: string, body?: unknown) {
    try {
      apply(await api<Basket>(path, method, body));
    } catch (e) {
      if (!(
        e instanceof Failure &&
        e.code === "BUDGET_EXCEEDED" &&
        e.details.can_stage
      ))
        throw e;
      if (
        !window.confirm(
          "This exceeds your saved budget. Keep ₹" +
            Number(e.details.total_paise) / 100 +
            " in the cart for review?",
        )
      )
        return false;
      apply(await api<Basket>(path, method, body, true));
    }
    return true;
  }
  async function edit(i: number, n: number) {
    return writeCart("cart/items", "POST", {
      dish_id: dishId(i),
      expected_version: version,
      ...(n
        ? { operation: cart[i] ? "set" : "add", quantity: n }
        : { operation: "remove" }),
    });
  }
  function adjust(i: number, delta: number) {
    void run(async () => {
      await edit(i, cart[i] + delta);
    });
  }
  async function replaceCart(c: Cart) {
    if (
      await writeCart("cart", "PUT", {
        items: Object.fromEntries(ids(c).map((i) => [dishId(i), c[i]])),
        expected_version: version,
      })
    )
      go("Cart");
  }
  function request(c: Cart, reorder = false) {
    if (ids(c).some((i) => !meals[i]?.eligible)) return go("Allergy check");
    if (
      items.length &&
      (reorder || meals[items[0]].restaurant !== meals[ids(c)[0]].restaurant)
    ) {
      replace(c);
      go("Change restaurant");
      return;
    }
    const i = ids(c)[0];
    void run(async () => {
      if (reorder) return replaceCart(c);
      if (
        (await edit(i, c[i])) &&
        !["Discover", "Genie", "Restaurant", "Cart"].includes(page)
      )
        go("Cart");
    });
  }
  function review(approve = false) {
    if (!items.length) return go("Cart");
    void run(async () => {
      try {
        const q = await api<Preview>(
          "orders/preview",
          "POST",
          approve === true
            ? { approved_total_paise: Math.round(cost * 100) }
            : {},
        );
        apply(q);
        quoteSet(q);
        tick(Date.now());
        go("Review order");
      } catch (e) {
        if (
          e instanceof Failure &&
          e.code === "BUDGET_EXCEEDED" &&
          e.details.can_stage
        ) {
          apply(e.details as Basket);
          go("Budget approval");
          return;
        }
        throw e;
      }
    });
  }
  function place() {
    if (!quote || Date.parse(quote.expires_at) <= Date.now()) return go("Cart");
    void run(async () => {
      try {
        const receipt = await api<Receipt>("orders", "POST", {
          confirmation_id: quote.confirmation_id,
          ...(challenge ? { challenge_id: challenge } : {}),
          idempotency_key: crypto.randomUUID(),
        });
        track(receipt.order_id);
        patch({
          cart: {},
          cost: 0,
          version: 0,
          group: false,
          orders: [
            {
              ...receipt,
              items: quote.items,
              restaurant: quote.restaurant,
              delivery_address: quote.delivery_address,
            },
            ...orders,
          ],
        });
        go("Tracking");
      } catch (e) {
        if (
          e instanceof Failure &&
          e.code === "HIGH_VALUE_CONFIRMATION_REQUIRED"
        ) {
          setChallenge(String(e.details.challenge_id));
          go("Extra confirmation");
          return;
        }
        throw e;
      }
    });
  }
  function cancelOrder() {
    if (!active) return;
    void run(async () => {
      const result = await api<{ status: string }>(
        "orders/" + active.order_id + "/cancel",
        "POST",
        {},
      );
      patch({
        orders: orders.map((o) =>
          o === active ? { ...o, status: result.status } : o,
        ),
      });
      go("Tracking");
    });
  }
  async function ask(query: string, fromMic = false): Promise<Chat | undefined> {
    if (!query.trim() || lock.current) return;
    if (!fromMic) {
      voice.stop();
      type("");
    }
    go("Genie");
    let response: Chat | undefined;
    await run(async () => {
      let history = chat;
      async function send(message: string) {
        const update = (turn: Chat) =>
          patch({ chat: [...history, turn].slice(-10) });
        update({ query: message, answer: "", traces: [], results: [] });
        const turn = await sendTurn(
          message,
          conversation.current,
          (id, reply) => {
            conversation.current = id;
            update({
              ...reply,
              results: reply.results.filter((i) => meals[i]),
            });
          },
        );
        history = [
          ...history,
          { ...turn, results: turn.results.filter((i) => meals[i]) },
        ].slice(-10);
        return turn;
      }
      try {
        response = await send(query);
      } catch (e) {
        patch({ chat: history });
        throw e;
      } finally {
        const [orders] = await Promise.all([
          api<History[]>("orders"),
          refreshCart(),
        ]);
        patch({ orders });
      }
    });
    if (!fromMic) input.current?.focus();
    return response;
  }
  const button = (label: React.ReactNode, fn: () => void, cls = "link") => (
    <button type="button" className={cls} onClick={() => fn()}>
      {label}
    </button>
  );
  const link = (label: string, x = label, cls = "link") =>
    button(label, () => go(x), cls);
  const cta = (label: string, fn: () => void) => button(label, fn, "cta");
  const row = (a: React.ReactNode, b: React.ReactNode) => (
    <div className="line">
      <span>{a}</span>
      {b}
    </div>
  );
  function qty(i: number) {
    return (
      <span className="step">
        <button
          type="button"
          aria-label={"Decrease " + meals[i].name}
          onClick={() => adjust(i, -1)}
        >
          <Minus size={14} />
        </button>
        {cart[i]}
        <button
          type="button"
          disabled={cart[i] >= 99}
          aria-label={"Increase " + meals[i].name}
          onClick={() => adjust(i, 1)}
        >
          <Plus size={14} />
        </button>
      </span>
    );
  }
  function viewDish(i: number) {
    origin(page);
    choose(i);
    go("Dish details");
  }
  function cards(list: number[], conversational = false, swapping = false) {
    return (
      <div className="grid">
        {list.map((i) => {
          const m = meals[i];
          return (
            <article key={i}>
              <button
                className="art"
                aria-label={"View " + m.name}
                onClick={() => viewDish(i)}
              >
                <Photo name={m.name} />
              </button>
              <div className="info">
                <small>
                  {m.shop} · {m.time} min
                </small>
                {button(m.name, () => viewDish(i), "name")}
                <span className="tag">
                  <i
                    style={
                      m.kind === "Veg"
                        ? undefined
                        : { background: "#9a3412", borderColor: "#9a3412" }
                    }
                  />{" "}
                  {m.kind}　{m.spice > 2 ? "Spicy" : "Mild"}
                  {m.allergy ? " · " + m.allergy : ""}
                </span>
                {row(
                  <b>₹{m.price}</b>,
                  !meals[i].eligible
                    ? button("Check diet", () => viewDish(i))
                    : cart[i]
                      ? qty(i)
                      : button(
                          swapping ? "Swap" : "Add +",
                          () =>
                            conversational
                              ? ask(
                                  list.indexOf(i) === 0
                                    ? "Add the first one"
                                    : "Add the second one",
                                )
                              : request({ [i]: 1 }),
                          "add",
                        ),
                )}
              </div>
            </article>
          );
        })}
      </div>
    );
  }
  function lines(c: Cart, editable = false) {
    return ids(c).map((i) => (
      <div className="item" key={i}>
        <div className="row">
          <Photo name={meals[i].name} size="mini" />
          <div className="grow">
            <b>{meals[i].name}</b>
            <br />
            <small>{meals[i].shop}</small>
          </div>
        </div>
        {row(
          editable ? qty(i) : c[i] + " × ₹" + meals[i].price,
          <b>₹{c[i] * meals[i].price}</b>,
        )}
      </div>
    ));
  }
  function historyLines(o: History) {
    return o.items.map((line) => (
      <div className="item" key={line.dish_id}>
        <div className="row">
          <Photo name={line.name} size="mini" />
          <div className="grow">
            <b>{line.name}</b>
            <br />
            <small>{o.restaurant.name}</small>
          </div>
        </div>
        {row(
          line.quantity + " × ₹" + line.unit_price_paise / 100,
          <b>₹{line.line_total_paise / 100}</b>,
        )}
      </div>
    ));
  }
  function bill(editable = true) {
    return !items.length ? (
      <>
        <h3>Your cart is empty</h3>
        <p>Choose a dish to get started.</p>
        {link("Find food", "Discover", "cta")}
      </>
    ) : (
      <>
        {group && <b>Group cart · Shared link</b>}
        {lines(cart, editable)}
        <div className="rule">{row("Delivery", "Free")}</div>
        {row(<h3>Total</h3>, <h2>₹{cost}</h2>)}
        <div className="ship">
          <Clock3 size={22} />
          <div>
            <b>
              {quote?.eta_minutes ??
                Math.max(...items.map((i) => meals[i].time))}{" "}
              min delivery
            </b>
            <br />
            {destination}
          </div>
        </div>
        {editable && (
          <>
            {cta("Review order · ₹" + cost, review)}
            {button(
              <>
                <Users size={16} />
                {group ? "Manage group" : "Start a group order"}
              </>,
              () => go("Group order"),
            )}
          </>
        )}
      </>
    );
  }
  function content() {
    const m = meals[dish];
    switch (page) {
      case "Genie":
        return (
          <>
            <div className="chat-heading">
              <h1>Chat with Genie</h1>
              {button(
                <>
                  <SquarePen size={16} />
                  New chat
                </>,
                () => {
                  voice.stop();
                  conversation.current = undefined;
                  patch({ chat: [] });
                  type("");
                  input.current?.focus();
                },
                "new-chat",
              )}
            </div>
            <LiveOrders orders={orders}
              open={id => { track(id); go("Tracking"); }}
              expired={() => { reset(); tell("Please sign in again."); }}
              update={(id, status) => set(previous => ({
                ...previous,
                orders: previous.orders.map(order =>
                  order.order_id === id && order.status !== "CANCELLED" && order.status !== "DELIVERED"
                    ? {...order, status} : order),
              }))}
            />
            <div
              role="log"
              className="conversation"
              aria-label="Conversation"
              ref={log}
            >
              {!chat.length && (
                <div className="welcome">
                  <div className="mark">
                    <Logo />
                  </div>
                  <h2>What are you craving, {p.name}?</h2>
                  <p>Tell me a dish, a budget or how soon you’d like to eat.</p>
                </div>
              )}
              {chat.map(({ query, answer, results, traces }, index, list) => (
                <section className="turn" key={index}>
                  <div className="bubble">{query}</div>
                  <div className="row bot">
                    <div className="mark">
                      <Logo />
                    </div>
                    <div>
                      <h2>{answer || "Checking…"}</h2>
                      <details>
                        <summary>View meal checks</summary>
                        <small>
                          {traces.length
                            ? traces.map((trace, i) => (
                                <span key={i}>
                                  {trace}
                                  <br />
                                </span>
                              ))
                            : "No commerce tools called."}
                        </small>
                      </details>
                    </div>
                  </div>
                  {index !== list.length - 1 && results.length > 0 && (
                    <small>
                      {results.map((i) => meals[i].name).join(" · ")}
                    </small>
                  )}
                  {index === list.length - 1 &&
                    !!answer &&
                    !chat[index].safetyHold &&
                    !chat[index].prompt &&
                    (results.length
                      ? cards(results, true, chat[index].selection === "replace")
                      : link("Browse available dishes", "Discover"))}
                </section>
              ))}
            </div>
            <div className="compose">
              {voice.error && <small role="status">{voice.error}</small>}
              {voice.active ? (
                <div className="voice-bar">
                  <strong role="status">{voice.phase === "listening" ? "Listening…" : voice.phase === "thinking" ? "Thinking…" : "Genie is speaking…"}</strong>
                  <select aria-label="Voice language" value={voice.language} disabled={voice.phase !== "listening"}
                    onChange={e => voice.start(e.target.value)}>
                    <option value="hi-IN">Hinglish</option>
                    <option value="en-IN">English</option>
                  </select>
                </div>
              ) : chat.at(-1)?.safetyHold ? null : <div className="opts">
                {(chat.at(-1)?.prompt
                  ? [
                      chat.at(-1)?.prompt === "stage" ? "Stage cart" : chat.at(-1)?.prompt === "budget"
                        ? "Approve once"
                        : chat.at(-1)?.prompt === "cancel"
                          ? "Yes cancel order"
                          : "Yes",
                      "No",
                    ]
                  : chat.at(-1)?.selection === "replace"
                    ? ["First", ...(chat.at(-1)!.results.length > 1 ? ["Second"] : []), "No"]
                  : chat.at(-1)?.results.length || (chat.length && items.length)
                    ? [
                        count(cart) === 1 ? "Make it two" : "Show menu",
                        "Less spicy",
                        "Under ₹200",
                      ]
                    : ["Spicy", "Mild", "What should I eat now?", ...(orders.some(order => order.status !== "CANCELLED") ? ["My usual"] : [])]
                ).map((x) => (
                  <button className="chip" key={x} onClick={() => ask(x)}>
                    {x}
                  </button>
                ))}
              </div>}
              <form
                className="ask"
                onSubmit={(e) => {
                  e.preventDefault();
                  if (!voice.active) void ask(text);
                }}
              >
                <input
                  ref={input}
                  aria-label="Message Genie"
                  maxLength={2000}
                  required
                  readOnly={voice.active}
                  value={voice.active ? voice.draft : text}
                  onChange={(e) => type(e.target.value)}
                  placeholder={voice.active ? (voice.phase === "listening" ? "Speak now…" : "Voice chat active") : "Message Genie…"}
                />
                {voice.active ? (
                  <button type="button" className="voice-stop" aria-label="Stop voice chat"
                    onClick={() => voice.stop()}><Square size={15} fill="currentColor"/> Stop</button>
                ) : (
                  <>
                    <button type="button" aria-label="Voice order"
                      title="Start hands-free chat. Speech sends automatically through your browser’s speech service."
                      disabled={!!chat.at(-1)?.prompt}
                      onClick={() => voice.start()}>
                      <Mic size={20} />
                    </button>
                    <button className="send" aria-label="Send message">
                      <ArrowUp size={22} />
                    </button>
                  </>
                )}
              </form>
            </div>
          </>
        );
      case "Discover":
      case "Restaurant": {
        const list = menu.filter(
          (i) =>
            meals[i].eligible &&
            (page === "Discover" || meals[i].restaurant === m.restaurant) &&
            (!filter ||
              (filter === "Mild" && meals[i].spice < 3) ||
              (filter === "Spicy" && meals[i].spice >= 3) ||
              (filter === "Under ₹200" && meals[i].price < 200)),
        );
        return (
          <>
            <h1>{page === "Discover" ? "Explore " + p.city : m.shop}</h1>
            <div className="opts">
              {["All", "Spicy", "Mild", "Under ₹200"].map((x) => (
                <button
                  key={x}
                  aria-pressed={(filter || "All") === x}
                  className={
                    "chip " + ((filter || "All") === x ? "chosen" : "")
                  }
                  onClick={() => filterBy(x === "All" ? "" : x)}
                >
                  {x}
                </button>
              ))}
            </div>
            {list.length ? (
              cards(list)
            ) : (
              <>
                <p>No dishes match your filters.</p>
                {link("Check food preferences", "Food preferences")}
              </>
            )}
          </>
        );
      }
      case "Dish details":
        return (
          <>
            {button(
              <>
                <ChevronLeft size={17} />
                Back
              </>,
              () => go(from),
              "previous",
            )}
            <Photo name={m.name} size="big" />
            {row(<h2>{m.name}</h2>, <h2>₹{m.price}</h2>)}
            {link(m.shop + " · View menu", "Restaurant")}
            <p>{m.description}</p>
            <p>
              {m.kind} · {m.time} minutes · Spice {m.spice}/5
            </p>
            <p>
              {m.allergy
                ? "Contains " + m.allergy
                : m.unknown
                  ? "Allergen information unavailable"
                  : "No allergens listed"}
            </p>
            {m.eligible ? (
              cart[dish] ? (
                qty(dish)
              ) : (
                cta("Add to cart · ₹" + m.price, () => request({ [dish]: 1 }))
              )
            ) : (
              <div className="warn">
                This dish conflicts with your food preferences.
              </div>
            )}
          </>
        );
      case "Cart":
        return bill();
      case "Change restaurant":
        return (
          <>
            <p>
              Adding {meals[ids(pending)[0]].name} from{" "}
              {meals[ids(pending)[0]].shop} will replace your current cart.
            </p>
            {lines(pending)}
            {cta("Replace cart", () => {
              void run(() => replaceCart(pending));
            })}
            {link("Keep current cart", "Cart")}
          </>
        );
      case "Allergy check":
        return (
          <>
            <div className="warn">
              This meal is unavailable for your city, diet or budget. Your cart
              hasn’t changed.
            </div>
            {link("Find alternatives", "Discover", "cta")}
          </>
        );
      case "Budget approval":
      case "Extra confirmation":
      case "Review order":
        return (
          <>
            {bill(false)}
            {link("Edit delivery address", "Address")}
            {quote && now >= Date.parse(quote.expires_at) ? (
              <>
                <p>This preview expired.</p>
                {cta("Refresh preview", review)}
              </>
            ) : page === "Budget approval" ? (
              <>
                <div className="warn">
                  Your usual budget is ₹{p.budget}. Allow ₹{cost} for this order
                  only?
                </div>
                {cta("Approve once", () => review(true))}
              </>
            ) : page === "Extra confirmation" ? (
              <>
                <div className="warn">
                  This order exceeds ₹2,000. Please confirm once more.
                </div>
                {cta("Confirm ₹" + cost + " order", place)}
              </>
            ) : (
              cta("Yes, place order · ₹" + cost, place)
            )}
            {link("Edit cart", "Cart")}
          </>
        );
      case "Orders":
        return orders.length ? (
          orders.map((o) => (
            <section key={o.order_id} className="item rule">
              {row(
                "#" + o.order_id.slice(0, 8),
                button(
                  o.status === "CANCELLED" ? "Cancelled" : stages[stage(o)],
                  () => {
                    track(o.order_id);
                    go("Tracking");
                  },
                ),
              )}
              {historyLines(o)}
              {button(
                "Order again",
                () => request(quantities(o), true),
                "chip",
              )}
            </section>
          ))
        ) : (
          <>{link("Find your first meal", "Discover", "cta")}</>
        );
      case "Tracking":
      case "Cancel order": {
        if (!active) return link("View orders", "Orders");
        const k = stage(active);
        return (
          <>
            <small>
              #{active.order_id.slice(0, 8)} · {active.delivery_address}
            </small>
            <h2>
              {active.status === "CANCELLED" ? "Order cancelled" : stages[k]}
            </h2>
            {historyLines(active)}
            {row("Total", "₹" + active.total_paise / 100)}
            {page === "Cancel order" && k >= 0 && k < 2 ? (
              <>
                {link("Keep order", "Tracking", "cta")}
                {button("Yes, cancel order", cancelOrder)}
              </>
            ) : active.status === "CANCELLED" || k === 4 ? (
              cta("Order again", () => request(quantities(active), true))
            ) : (
              <>
                <small>Simulated delivery · live updates</small>
                {stages.map((s, i) => (
                  <div key={s} className={"row " + (i <= k ? "done" : "dim")}>
                    <Check size={17} />
                    {s}
                  </div>
                ))}
                {k < 2 && link("Cancel order", "Cancel order")}
              </>
            )}
            {link("View orders", "Orders")}
          </>
        );
      }
      case "Profile":
        return (
          <>
            <div className="row identity">
              <span aria-hidden="true">{p.name[0].toUpperCase()}</span>
              <h2>Hi, {p.name}</h2>
            </div>
            {row("Delivery address", link(p.address + " ›", "Address"))}
            {row("Food preferences", link(p.diet + " ›", "Food preferences"))}
            {row(
              "Usual budget",
              link("₹" + p.budget + " ›", "Food preferences"),
            )}
            {link("Your orders", "Orders", "cta")}
            {button(
              "Sign out",
              () =>
                void run(async () => {
                  await api("auth/logout", "POST");
                  reset();
                }),
            )}
          </>
        );
      case "Sign in":
      case "Create account":
        return (
          <form
            className="stack"
            onSubmit={(e) => {
              e.preventDefault();
              authenticate(new FormData(e.currentTarget));
            }}
          >
            <small>Sign in or register to save your cart and orders.</small>
            {page === "Create account" && (
              <label className="field">
                First name
                <input name="name" maxLength={36} required />
              </label>
            )}
            <label className="field">
              Email
              <input type="email" name="email" autoComplete="email" required />
            </label>
            <label className="field">
              Password
              <input
                type="password"
                name="password"
                minLength={page === "Create account" ? 8 : 1}
                autoComplete={
                  page === "Create account"
                    ? "new-password"
                    : "current-password"
                }
                required
              />
            </label>
            <button className="cta">{page}</button>
            {page === "Sign in" ? link("Create account") : link("Sign in")}
          </form>
        );
      case "Address":
        return (
          <form
            className="stack"
            onSubmit={(e) => {
              e.preventDefault();
              saveAddress(new FormData(e.currentTarget));
            }}
          >
            <label className="field">
              Street or neighbourhood
              <input
                required
                maxLength={100}
                name="address"
                defaultValue={p.address}
              />
            </label>
            <label className="field">
              City
              <select name="city" defaultValue={p.city}>
                {cities.map((x) => (
                  <option key={x}>{x}</option>
                ))}
              </select>
            </label>
            <button className="cta">Save address</button>
          </form>
        );
      case "Food preferences":
        return (
          <form
            className="stack"
            onSubmit={(e) => {
              e.preventDefault();
              preferences(new FormData(e.currentTarget));
            }}
          >
            <label className="field">
              Diet
              <select name="diet" defaultValue={p.diet}>
                {diets.map((x) => (
                  <option key={x}>{x}</option>
                ))}
              </select>
            </label>
            <b>Allergens to avoid</b>
            <div className="opts">
              {allergies.map((x) => (
                <label className="chip" key={x}>
                  <input
                    type="checkbox"
                    name="avoid"
                    defaultChecked={p.avoid.includes(x)}
                    value={x}
                  />{" "}
                  {x}
                </label>
              ))}
            </div>
            <label className="field">
              Usual budget in ₹
              <input
                required
                min={1}
                max={100000}
                type="number"
                name="budget"
                defaultValue={p.budget}
              />
            </label>
            <button className="cta">Save preferences</button>
          </form>
        );
      case "Group order":
        return (
          <>
            <p>Invite friends to suggest dishes. You review each suggestion and manage the final cart.</p>
            {!groupRoom ? cta("Create group link", () => void run(async () => {
              const room = await api<GroupRoom>("groups", "POST", {});
              setGroupRoom(room);
              patch({ group: true });
              window.history.replaceState(null, "", "/?group=" + room.id);
            })) : <>
              <div className="ship"><Users size={20} /><div><b>{groupRoom.host_name}’s group order</b><br />{groupRoom.members.length} participant{groupRoom.members.length === 1 ? "" : "s"} · {groupRoom.status === "OPEN" ? "Open for suggestions" : "Closed"}</div></div>
              <label className="field">Share this link<input readOnly value={typeof window === "undefined" ? "" : window.location.origin + "/?group=" + groupRoom.id} onFocus={(e) => e.currentTarget.select()} /></label>
              {groupRoom.is_host && groupRoom.status === "OPEN" && button("Copy invite link", () => void run(async () => {
                await navigator.clipboard.writeText(window.location.origin + "/?group=" + groupRoom.id);
                tell("Invite link copied.");
              }))}
              <h3>People in this group</h3>
              {groupRoom.members.map((m) => <p key={m.user_id}>{m.display_name}{m.is_host ? " · Host" : ""}</p>)}
              <h3>Dish suggestions</h3>
              {!groupRoom.suggestions.length && <p>No suggestions yet. Share the link so friends can join.</p>}
              {groupRoom.suggestions.map((s) => <div className="group-suggestion" key={s.id}><div><b>{s.name}</b><br /><small>{s.quantity} × · suggested by {s.contributor_name}</small></div>{s.status === "PENDING" && groupRoom.is_host ? button("Add to my cart", () => void run(async () => {
                const result = await api<{room: GroupRoom; cart: Basket}>("groups/" + groupRoom.id + "/suggestions/" + s.id + "/accept", "POST", {});
                setGroupRoom(result.room);
                apply(result.cart);
                tell(s.name + " added to your cart.");
              }), "add") : <span>{s.status === "ADDED" ? "Added" : s.status.toLowerCase()}</span>}</div>)}
              {groupRoom.status === "OPEN" && <form className="group-suggest-form" onSubmit={(e) => { e.preventDefault(); void run(async () => {
                if (!groupDish) throw new Error("Choose a dish first.");
                setGroupRoom(await api<GroupRoom>("groups/" + groupRoom.id + "/suggestions", "POST", {dish_id: dishId(groupDish), quantity: groupQuantity}));
                tell("Dish suggested to the group.");
              }); }}><label className="field">Suggest a dish<select value={groupDish} onChange={(e) => setGroupDish(Number(e.target.value))}><option value={0}>Choose from the available menu</option>{Object.entries(meals).filter(([,m]) => m.eligible).map(([i,m]) => <option key={i} value={i}>{m.name} · ₹{m.price}</option>)}</select></label><label className="field">Quantity<input type="number" min={1} max={99} value={groupQuantity} onChange={(e) => setGroupQuantity(Math.max(1, Number(e.target.value)))} /></label><button className="cta">Suggest dish</button></form>}
              {groupRoom.is_host && groupRoom.status === "OPEN" && button("Close suggestions", () => void run(async () => setGroupRoom(await api<GroupRoom>("groups/" + groupRoom.id + "/close", "POST", {}))))}
              {link("Review group cart", "Cart", "cta")}
            </>}
          </>
        );
    }
  }
  const wide = ["Genie", "Discover", "Restaurant", "Dish details"].includes(
    page,
  );
  return (
    <div
      id="tg"
      aria-busy={busy}
      inert={busy && !voice.active}
      onClickCapture={e => {
        if (busy && voice.active && !(e.target as Element).closest(".voice-stop")) {
          e.preventDefault();
          e.stopPropagation();
        }
      }}
      className={page === "Genie" ? "chat-page" : ""}
      ref={top}
    >
      <header>
        {button(
          <>
            <Logo />
            Twiggy Genie
          </>,
          () => (signed ? go("Genie") : reset()),
          "logo",
        )}
        {signed && (
          <>
            <nav>
              {["Genie", "Discover", "Orders"].map((x) => (
                <button
                  key={x}
                  onClick={() => go(x)}
                  className={page === x ? "active" : ""}
                >
                  {x}
                </button>
              ))}
              {button(
                <>
                  <ShoppingBag size={16} />
                  Cart ({count(cart)})
                </>,
                () => go("Cart"),
                wide ? "mobile" : "",
              )}
            </nav>
            <div className="row">
              {button(
                <>
                  <MapPin size={16} />
                  {p.address.slice(0, 16)}
                  <ChevronDown size={15} />
                </>,
                () => go("Address"),
                "place",
              )}
              {wide && (
                <button
                  className="cart-toggle"
                  aria-expanded={!!cost && !collapsed}
                  onClick={() => (cost ? setCollapsed(!collapsed) : go("Cart"))}
                >
                  <ShoppingBag size={17} />
                  Cart · {count(cart)}
                  {cost > 0 && <span>₹{cost}</span>}
                </button>
              )}
              <button
                className="avatar"
                aria-label="Profile"
                onClick={() => go("Profile")}
              >
                {p.name[0].toUpperCase()}
              </button>
            </div>
          </>
        )}
      </header>
      {blocked && signed && (
        <div className="warn" role="alert">
          Your saved cart no longer matches your profile or the current menu.{" "}
          {button(
            "Clear cart",
            () =>
              void run(async () => {
                apply(await api<Basket>("cart", "DELETE"));
              }),
          )}
        </div>
      )}
      {notice && (
        <div className="warn" role="status">
          {notice}
        </div>
      )}
      {wide ? (
        <div className={"layout" + (!cost || collapsed ? " no-cart" : "")}>
          <main>{content()}</main>
          {cost > 0 && !collapsed && (
            <aside aria-label="Cart">
              {row(
                <h2>Your cart</h2>,
                <div className="row">
                  {link("Edit", "Cart")}
                  <button
                    aria-label="Collapse cart"
                    onClick={() => setCollapsed(true)}
                  >
                    <PanelRightClose size={19} />
                  </button>
                </div>,
              )}
              {bill()}
            </aside>
          )}
        </div>
      ) : (
        <div className="sheet-stage" role="main">
          <section
            className="sheet"
            key={page}
            data-screen={page}
            aria-labelledby="screen-title"
          >
            {!signed && (
              <div className="mark">
                <Logo />
              </div>
            )}
            {onboard &&
              button(
                "Back",
                () => (page === "Food preferences" ? go("Address") : reset()),
                "previous",
              )}
            {signed &&
              button(
                <>
                  <ChevronLeft size={17} />
                  Back
                </>,
                () =>
                  go(
                    page === "Cancel order"
                      ? "Tracking"
                      : page === "Tracking"
                        ? "Orders"
                        : [
                              "Review order",
                              "Extra confirmation",
                              "Budget approval",
                              "Change restaurant",
                            ].includes(page)
                          ? "Cart"
                          : ["Address", "Food preferences"].includes(page)
                            ? "Profile"
                            : "Genie",
                  ),
                "previous",
              )}
            <h1 id="screen-title">
              {page === "Tracking"
                ? "Order status"
                : page === "Cancel order"
                  ? "Cancel your order?"
                  : page}
            </h1>
            {content()}
          </section>
        </div>
      )}
      <footer>
        Live menu · Simulated orders{" "}
        {signed &&
          button(
            "Refresh",
            () =>
              void run(async () => {
                await load();
              }),
          )}
      </footer>
    </div>
  );
}
