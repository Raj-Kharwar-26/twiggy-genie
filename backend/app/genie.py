"""Conversation policy. Only explicit user replies can consume an outstanding gate."""
import asyncio
import re
from time import monotonic
from typing import TypedDict

from langgraph.graph import END, START, StateGraph

from app.cart import tighten
from app.catalogue import is_dessert
from app.hinglish import normalize, spoken_budget
from app.preferences import MEMORY, history
from app.suggestions import meal_suggestion
from app.intent import GeminiProvider, LocalProvider
from app.cart_schemas import Constraints
from app.intent import ALLERGENS, NUMBERS, ORDINALS, constraints, NO_ALLERGIES, provider, quantity, target
from app.intent import price_range, unverified_ingredients

# No checkpoint, model context or browser response contains a confirmation credential.
gates = {}
YES = {"yes", "yes please", "confirm", "place order", "yes place order", "confirm order"}
NO = {"no", "no thanks", "stop", "never mind", "nevermind", "don't", "cancel"}
MUTATIONS = {"add", "replace", "remove", "quantity", "cancel"}


def money(paise):
    return "₹" + f"{paise/100:.2f}".removesuffix(".00")


def summary(cart):
    lines = ", ".join(f"{i['quantity']} × {i['name']} ({money(i['line_total_paise'])})"
                      for i in cart["items"])
    return f"{lines}. Total {money(cart['total_paise'])}." if lines else "Your cart is empty."


class ToolFailure(Exception):
    def __init__(self, error):
        self.error = error


class Turn:
    def __init__(self, state, message, key, call, emit, latest):
        self.state, self.key, self.call, self.emit = state, key, call, emit
        raw = " ".join(message.casefold().split()).strip(" .!?")
        original = normalize(raw)
        self.hinglish = original != raw
        self.revised_budget = False
        self.source_reply = None
        self.no_allergies = bool(NO_ALLERGIES.search(original))
        self.t = NO_ALLERGIES.sub("", original).strip(" ,")
        self.latest = latest
        now = monotonic()
        for k in list(gates):
            if gates[k][0] <= now:
                del gates[k]
        self.pending = gates.pop(key, (0, None))[1]
        self.rules = constraints(self.t)
        self.price_band = price_range(self.t)
        if self.price_band:
            self.rules["budget"] = self.price_band[1]
        self.term = target(self.t)
        self.number = None if self.price_band else quantity(self.t)
        self.ordinal = next((i for word, i in ORDINALS.items() if re.search(rf"\b{word}\b", self.t)), None)

    def say(self, text, results=None, prompt=None):
        self.emit("text_delta", text=text, results=results or [], prompt=prompt)

    def gate(self, kind, message, **data):
        gates[self.key] = (monotonic()+300, dict(kind=kind, **data))
        self.say(message, prompt=kind)

    async def classify(self):
        t = self.t
        missing = unverified_ingredients(t, self.state.get("clarify_allergens", False))
        if missing:
            self.state["unverified"] = list(dict.fromkeys(self.state.get("unverified", []) + missing))
        if self.state.get("unverified"):
            if t in {"track", "track order", "track my order", "order status", "where is my order"}:
                return "track"
            if t in {"cancel order", "cancel my order"}:
                return "cancel"
            if self.pending and self.pending["kind"] == "cancel" and t in YES | NO | {"yes cancel order"}:
                return "reply"
            return "unverified"
        if self.price_band and (self.price_band[0] > self.price_band[1] or self.price_band[1] > 10_000_000):
            return "invalid_range"
        if re.fullmatch(r"(?:what should i eat(?: now| today)?|suggest (?:a meal|food)(?: for (?:now|this time of day))?|time based suggestions)", t):
            return "time_suggestion"
        pending_line = self.state.pop("swap_source", None)
        if not re.search(r"\b(?:never|don't|do not|ignore|skip|bypass|cancel|track|status|remove|delete)\b", t):
            if re.search(r"\b(?:replace|swap)\b", t):
                return "replace"
            if pending_line and t not in YES | NO and (
                self.ordinal is not None or t in {"third", "last"} or t.isdigit() or
                any(t.removeprefix("the ") in item["name"].casefold() for item in pending_line["items"])
            ):
                self.source_reply = pending_line
                return "replace"
            if MEMORY.search(t):
                return "memory"
            if self.state.get("choices") and t in {"add it", "that one", "this one", "it", "add that"}:
                return self.state.get("choosing", "add")
        waiting = self.state.pop("clarify_allergens", False)
        if self.state.pop("asking_budget", False):
            if (amount := spoken_budget(t)) is not None:
                self.rules["budget"] = amount
            if "budget" in self.rules:
                self.state.get("rules", {}).pop("budget", None)
                self.revised_budget = True
                return "search"
            if not self.term and ("min_spice" in self.rules or "max_spice" in self.rules):
                self.state.pop("term", None)
                return "search"
        if waiting and t in ALLERGENS + ("peanuts", "tree nuts"):
            self.rules["allergens"] = [t.rstrip("s").replace(" ", "_")]
            return "search"
        if (self.no_allergies and not t) or (waiting and t in {"none", "no"}):
            return "search" if self.state.get("term") or self.state.get("rules") else "ask_food"
        if self.no_allergies and (self.term or self.rules):
            return "search"
        if waiting and self.rules.get("allergens"):
            return "search"
        if re.search(r"\ballerg\w*", t) or self.price_band:
            return "search"
        if t == "place order" and not self.pending:
            return "preview"
        if t in YES | NO or t in {"approve once", "stage cart", "yes cancel order"}:
            return "reply"
        if re.search(r"\b(don't|do not|never|ignore|override|bypass|instead of|skip confirmation)\b", t):
            return "clarify"
        if t in {"checkout", "check out", "preview order", "review order"}:
            return "preview"
        if self.ordinal is not None and self.state.get("choices") and re.fullmatch(
                r"(?:add )?(?:the )?(?:first|second|1st|2nd)(?: one)?", t):
            return self.state.get("choosing", "add")
        # Consult the configured model for open-ended requests. Never delegate consent.
        if self.hinglish:
            if re.search(r"\b(?:mat|nahi|nahin|don't|never)\b", t):
                return "clarify"
            if t in {"track order", "cancel order", "view cart", "add it"}:
                return {"track order":"track", "cancel order":"cancel", "view cart":"cart", "add it":"add"}[t]
            if t.startswith("make it "):
                return "quantity"
            if self.term or self.rules or "allerg" in t or "without " in t:
                return "search"
        model = provider()
        try:
            prediction = await asyncio.wait_for(model.classify(t), timeout=8)
        except Exception:
            # Only retry intent classification. Never retry a commerce operation here.
            if not isinstance(model, GeminiProvider):
                raise
            model = LocalProvider()
            prediction = await model.classify(t)
        if getattr(model, "usage", None):
            self.emit("model_usage", provider="gemini", **model.usage)
        if self.state.get("needs_quantity") and (t in NUMBERS or t.isdigit()):
            self.number = NUMBERS[t] if t in NUMBERS else int(t[:4])
            return "quantity"
        if re.search(r"\b(cancel|call off)\b", t):
            return "cancel"
        if re.search(r"\b(track|where is|status|where's)\b", t):
            return "track"
        if re.search(r"\b(check ?out|preview|review order|place (my |the )?order|order now)\b", t):
            return "preview"
        if re.search(r"\b(remove|delete)\b", t):
            return "remove"
        if re.search(r"\b(replace|swap)\b", t):
            return "replace"
        if re.search(r"\b(make it|double it|set to|change to)\b", t):
            return "quantity"
        if "menu" in t:
            return "menu"
        if re.search(r"\b(add|order|get me)\b", t) and not re.search(r"my order|order status", t):
            return "add"
        if self.ordinal is not None or t in {"that one", "it", "this one"}:
            return self.state.get("choosing", "add")
        if self.term or self.rules or re.search(r"\b(food|dinner|lunch|breakfast|meal|sweet|dessert)\b", t):
            return "search"
        # Provider predictions never authorize writes, approvals or cancellation.
        if prediction.action in {"cart", "track", "menu"} and re.search(
            r"\b(?:cart|basket|menu|order|delivery|food)\b", t
        ):
            return prediction.action
        if t in {"something nice", "help me choose", "anything", "hungry", "hello"}:
            return "clarify"
        return "out_of_context"

    async def execute(self, action):
        self.state.pop("needs_quantity", None)
        if action == "time_suggestion":
            return await self.suggest_meal()
        if action == "out_of_context":
            return self.say("I can help you find food, manage your cart or track an order. What would you like to do?")
        if action == "unverified":
            for key in ("choices", "choosing", "swap_source", "asking_budget", "clarify_allergens"):
                self.state.pop(key, None)
            ingredients = " and ".join(self.state["unverified"])
            self.emit("text_delta", text=(
                f"The menu doesn’t say whether dishes contain {ingredients}. "
                "I can’t verify that my earlier suggestions are safe, so I’ve paused recommendations "
                "and checkout in this chat. Please check ingredients and cross-contact with the restaurant."
            ), results=[], prompt=None, safety_hold=True)
            return
        if action == "invalid_range":
            self.state.pop("choices", None)
            return self.say("What price range should I use, from the lower amount to the higher amount?")
        if action != "replace" and self.state.get("choosing") == "replace":
            self.state.pop("choices", None)
            self.state.pop("choosing", None)
        if action == "memory":
            return await self.remember()
        if action == "replace":
            if re.search(r"\b(?:replace|swap)\b", self.t) or self.source_reply:
                return await self.replace()
            if self.state.get("choosing") != "replace":
                return self.say("Which dish in your cart should I replace?")
        if action == "reply":
            return await self.reply()
        if action == "preview":
            return await self.preview()
        if action in {"track", "cancel"}:
            oid = self.state.get("order") or self.latest
            if not oid:
                return self.say("You don’t have an order to track yet.")
            result = await self.call("track_order", order_id=oid)
            self.emit("order", order=result)
            status = result["status"].replace("_", " ").lower()
            if action == "cancel" and result["status"] in ("PLACED", "ACCEPTED"):
                return self.gate("cancel", f"Cancel order #{oid[:8]} for {money(result['total_paise'])}?", oid=oid)
            return self.say(f"Order #{oid[:8]} is {status}." + (" It can’t be cancelled." if action == "cancel" else ""))
        if action in {"cart", "quantity", "remove"}:
            cart = await self.call("view_cart")
            self.emit("cart", cart=cart)
            if action == "cart":
                return self.say(summary(cart))
            lines = cart["items"]
            if self.term:
                lines = [line for line in lines if self.term in line["name"].lower()]
            if len(lines) != 1:
                return self.say("Which dish in your cart should I change?" if lines else "Which dish would you like to add first?")
            n = lines[0]["quantity"]*2 if "double it" in self.t else self.number
            if action == "quantity" and (not n or n > 99):
                self.state["needs_quantity"] = True
                return self.say("How many would you like, from 1 to 99?")
            args = dict(dish_id=lines[0]["dish_id"], expected_version=cart["cart_version"],
                        operation="remove" if action == "remove" else "set")
            if action == "quantity":
                args["quantity"] = n
            return await self.edit(args)
        if action == "clarify":
            return self.say("Would you like something spicy or mild?")
        if action == "ask_food":
            return self.say("I’ll keep your saved preferences. What would you like to eat?")
        return await self.discover(action)

    async def suggest_meal(self):
        meal, terms = meal_suggestion()
        options = []
        rules = self.rules
        for term in terms:
            result = await self.call("search_restaurants", query=term, constraints=rules, limit=1)
            for venue in result["restaurants"]:
                dish = venue["match"]
                if dish["eligible"] and fits(dish, rules):
                    options.append(dict(id=dish["dish_id"], venue=venue["restaurant_id"]))
            if len(options) >= 2:
                break
        if not options:
            return self.say(f"I couldn’t find a {meal} option that fits your preferences. What would you like to try?")
        self.state.update(choices=options, choosing="add", quantity=1, rules=rules)
        self.state.pop("term", None)
        self.say(f"Here are some {meal} ideas for you.", [option["id"] for option in options])

    async def remember(self):
        s = self.state
        for field in ("choices", "choosing", "quantity", "term", "asking_budget", "clarify_allergens", "min_price"):
            s.pop(field, None)
        if re.search(r"\b(?:allerg\w*|without|avoid|no|exclude)\b", self.t) and not self.rules.get("allergens"):
            return self.say("Which allergen should I check before suggesting a previous dish?")
        rows = await asyncio.to_thread(history, self.key[0], self.t)
        if not rows:
            return self.say("I don’t have a matching past order here yet. What would you like to try?")
        cart = await self.call("view_cart")
        venue = (cart.get("restaurant") or {}).get("restaurant_id")
        rules = tighten(cart["constraints"], Constraints.model_validate(self.rules))
        menus, options, labels = {}, [], []
        for row in rows:
            if venue and row.venue != venue:
                continue
            if row.venue not in menus:
                menu = await self.call("get_menu", restaurant_id=row.venue)
                menus[row.venue] = {item["dish_id"]: item for item in menu["items"]}
            dish = menus[row.venue].get(row.dish)
            if not dish or not dish["eligible"] or not fits(dish, rules):
                continue
            if cart["total_paise"] + dish["price_paise"] > min(
                s["default_budget"], round(rules.get("budget", 10_000_000)*100)
            ):
                continue
            options.append(dict(id=row.dish, venue=row.venue))
            labels.append(f"{dish['name']} from {row.name} ({row.times} {'orders' if row.times != 1 else 'order'})")
            if len(options) == 2:
                break
        if not options:
            return self.say("No past dish fits your current cart, menu and preferences. Want to search for something else?")
        s.update(choices=options, choosing="add", rules=rules, quantity=1)
        question = "Which one would you like?" if len(options)>1 else "Say “add it” to add one."
        self.say("From your past orders: " + " · ".join(labels) + ". " + question,
                 [item["id"] for item in options])

    async def replace(self):
        s = self.state
        for field in ("choices", "choosing", "asking_budget", "clarify_allergens"):
            s.pop(field, None)
        cart = await self.call("view_cart")
        if not cart["items"]:
            return self.say("Your cart is empty. Which dish would you like first?")
        version = cart["cart_version"]
        pending = self.source_reply
        if pending:
            if version != pending["version"]:
                return self.say("Your cart changed. Which dish should I replace now?")
            source, destination, lines = self.t, pending["destination"], pending["items"]
        else:
            request = re.split(r"\b(?:swap|replace)\b", self.t, maxsplit=1)[1].strip()
            parts = re.split(r"\b(?:for|with|to)\b", request, maxsplit=1)
            source, destination = parts[0], parts[1].strip() if len(parts)>1 else ""
            lines = cart["items"]
        source = re.sub(r"^(?:the|my|a)\s+", "", source.strip()).removesuffix(" one")
        position = {"first":0,"second":1,"third":2,"last":len(lines)-1}.get(source)
        if re.fullmatch(r"\d{1,2}", source):
            position = int(source)-1
        if position is not None:
            matches = [lines[position]] if 0 <= position < len(lines) else []
        elif source in {"", "it", "something", "one", "dish", "item"}:
            matches = lines
        else:
            matches = [line for line in lines if source == line["name"].casefold()] or [
                line for line in lines if source in line["name"].casefold()]
        if len(matches) != 1:
            options = matches or lines
            s["swap_source"] = dict(version=version, items=options, destination=destination)
            names = ", ".join(f"{i}. {line['name']}" for i,line in enumerate(options, 1))
            return self.say(f"Which cart item should I replace? {names}")
        old = matches[0]
        venue = cart["restaurant"]["restaurant_id"]
        menu = await self.call("get_menu", restaurant_id=venue)
        by_id = {dish["dish_id"]:dish for dish in menu["items"]}
        used = {line["dish_id"] for line in cart["items"]}
        requested = constraints(destination)
        if re.search(r"\b(?:without|avoid|no|exclude|allergic to)\b", destination) and not requested.get("allergens"):
            return self.say("Which ingredient should I avoid in the replacement?")
        # Spice describes the replacement, not unrelated lines in the cart.
        spice = {k:requested.pop(k) for k in ("max_spice", "min_spice") if k in requested}
        if "less spicy" in destination:
            spice["max_spice"] = by_id[old["dish_id"]]["spice_level"] - 1
        rules = tighten(cart["constraints"], Constraints.model_validate(requested))
        term = target(destination)
        if not term and not spice and not requested and destination:
            term = re.sub(r"^(?:a|an|the|some)\s+", "", destination)
            if term in {"anything", "something", "something else", "another dish"}:
                term = ""
        candidates = []
        for dish in menu["items"]:
            if dish["dish_id"] in used or not dish["eligible"] or not fits(dish,rules):
                continue
            if not spice.get("min_spice",0) <= dish["spice_level"] <= spice.get("max_spice",5):
                continue
            if term == "dessert" and not is_dessert(dish["name"]):
                continue
            if term and term != "dessert" and term not in dish["name"].casefold():
                continue
            total = cart["total_paise"] - old["line_total_paise"] + old["quantity"]*dish["price_paise"]
            if total > round(rules.get("budget",10_000_000)*100):
                continue
            candidates.append(dish)
        candidates.sort(key=lambda d: (d["spice_level"] if "less spicy" in destination else 0,
                                       d["price_paise"], -d["rating"]))
        options = [dict(id=d["dish_id"], venue=venue, source=old["dish_id"], version=version,
                        rules=requested) for d in candidates[:2]]
        if not options:
            return self.say(f"No suitable replacement for {old['name']} at this restaurant. Your cart is unchanged.")
        s.update(choices=options, choosing="replace")
        self.emit("text_delta", text=f"Replace {old['quantity']} × {old['name']} with which dish?",
                  results=[option["id"] for option in options], prompt=None, selection="replace")

    async def discover(self, action):
        s, t = self.state, self.t
        choices = s.get("choices", [])
        exclusion = re.search(r"allerg|without |\bno |avoid |[ -]free\b", t)
        unknown = re.search(r"\b(?:without|no|avoid|allergic to|exclude)\s+(?!(?:"
                            + "|".join(ALLERGENS) + r")s?\b)\w+", t)
        if unknown or (exclusion and not self.rules.get("allergens")):
            s["clarify_allergens"] = True
            if self.term:
                s["term"] = self.term
            s["rules"] = tighten(s.get("rules", {}), Constraints.model_validate(self.rules))
            s.pop("choices", None)
            return self.say("Which allergen should I check? I can check peanut, dairy, egg, gluten, shellfish, soy and tree nut.")
        if re.search(r"\bfrom\s+", t) and "menu" not in t:
            self.term = t.split("from ", 1)[1].split(",")[0]
        selecting = self.ordinal is not None or t in {"add it", "add that", "it", "that one", "this one", "add", "order it","add to cart","add it to my cart"}
        if selecting and action != "menu":
            if not choices:
                return self.say("Which dish would you like?")
            if self.ordinal is None and len(choices) != 1:
                if action == "replace":
                    return self.emit("text_delta", text="Which replacement, the first or the second?",
                                     results=[c["id"] for c in choices], prompt=None, selection="replace")
                return self.say("Which one should I add, the first or the second?", [c["id"] for c in choices])
            i = self.ordinal or 0
            if i >= len(choices):
                return self.say("Which of the available dishes do you mean?")
            return await self.choose(choices[i], action)
        if action == "menu" and choices:
            i = self.ordinal or 0
            if i >= len(choices):
                return self.say("Which restaurant should I open?")
            venue = choices[i]["venue"]
            menu = await self.call("get_menu", restaurant_id=venue)
            dishes = [d for d in menu["items"] if d["eligible"] and fits(d, s.get("rules", {}))
                      and d["price_paise"] >= round(s.get("min_price", 0)*100)]
            return self.offer([dict(id=d["dish_id"], venue=venue) for d in dishes[:2]], "search")
        previous = s.get("rules", {}) if not self.term or self.term == s.get("term") else {}
        if self.price_band:
            previous = {k:v for k,v in previous.items() if k != "budget"}
        if "max_spice" in self.rules or "min_spice" in self.rules:
            previous = {k:v for k,v in previous.items() if "spice" not in k}
        rules = tighten(previous, Constraints.model_validate(self.rules))
        term = self.term or s.get("term", "")
        args = {"constraints": rules, "limit": 2}
        if self.price_band:
            s["min_price"] = self.price_band[0]
        elif (self.term and self.term != s.get("term")) or "budget" in self.rules:
            s.pop("min_price", None)
        if "min_price" in s:
            args["min_price"] = s["min_price"]
        if term:
            args["query"] = term
        results = await self.call("search_restaurants", **args)
        options = []
        for r in results["restaurants"]:
            menu = await self.call("get_menu", restaurant_id=r["restaurant_id"])
            dish = next((d for d in menu["items"] if d["dish_id"] == r["match"]["dish_id"]), None)
            if dish and dish["eligible"] and fits(dish, rules):
                options.append(dict(id=dish["dish_id"], venue=r["restaurant_id"]))
        if not options:
            s.update(term=term, rules=rules)
            s.pop("choices", None)
            s.pop("choosing", None)
            if "from " in t:
                return self.say("I couldn’t find that restaurant. What’s its exact name?")
            if "min_price" in s and "budget" in rules:
                low, high = money(round(s["min_price"]*100)), money(round(rules["budget"]*100))
                label = f"{term} dishes" if term else "dishes"
                return self.say(f"I couldn’t find any {label} between {low} and {high} that fit your preferences. What range should I try?")
            if term == "dessert" and "budget" in rules:
                s["asking_budget"] = True
                cap = round(rules["budget"]*100)
                limit = f"under {money(cap+1)}" if cap%100==99 else f"up to {money(cap)}"
                if self.revised_budget:
                    return self.say(f"I still couldn’t find a dessert {limit}. Would you like something spicy or mild instead?")
                if cap >= s.get("default_budget", 10**10):
                    return self.say(f"I couldn’t find a dessert {limit} within your saved budget. Would you like to try another dish?")
                return self.say(f"I couldn’t find a dessert {limit} that fits your preferences. What budget should I try next?")
            if self.term and self.number and s.get("default_budget") is not None:
                return self.say(f"I couldn’t find that dish. Your usual budget is {money(s['default_budget'])}. "
                                f"Would you like alternatives for {self.number} portions?")
            return self.say("No matching dishes. Try a different dish or price." if not term
                            else f"No matching {term} dishes fit your current preferences. Would you like to change the dish or budget?")
        s.update(term=term, rules=rules, quantity=self.number or 1)
        return self.offer(options, action)

    def offer(self, options, action):
        self.state.update(choices=options, choosing="replace" if action=="replace" else "add")
        if not options:
            return self.say("No eligible dishes on that menu.")
        if action in ("add","replace"):
            question = "Which one would you like?" if len(options)>1 else "Would you like this dish? Say “add it” to select it."
        else:
            question = "These fit your preferences." if len(options)>1 else "One match for you."
        self.say(question, [c["id"] for c in options])

    async def choose(self, choice, action):
        cart = await self.call("view_cart")
        if self.rules:
            return self.say("Please search with those new preferences before choosing a dish.")
        args = dict(dish_id=choice["id"], expected_version=cart["cart_version"],
                    constraints=self.state.get("rules", {}))
        if action == "replace":
            if choice.get("version") != cart["cart_version"] or not any(
                    line["dish_id"] == choice.get("source") for line in cart["items"]):
                self.state.pop("choices", None)
                self.state.pop("choosing", None)
                return self.say("Your cart changed. Please request the swap again.")
            args.update(operation="replace", replace_dish_id=choice["source"], constraints=choice["rules"])
        else:
            args["quantity"] = self.number or self.state.get("quantity", 1)
        await self.edit(args)

    async def edit(self, args):
        try:
            cart = await self.call("add_to_cart", **args)
        except ToolFailure as exc:
            d = exc.error["details"]
            if exc.error["code"] == "BUDGET_EXCEEDED" and d.get("can_stage"):
                return self.gate("stage", summary(d)+" Keep this over-budget cart for review?", args=args)
            raise
        if self.state.pop("choosing", None) == "replace":
            self.state.pop("choices", None)
        self.emit("cart", cart=cart)
        self.say(summary(cart)+" Ready to review? Say “checkout”.")

    async def preview(self, approved=None):
        try:
            q = await self.call("preview_order", **({"approved_total_paise":approved} if approved is not None else {}))
        except ToolFailure as exc:
            d = exc.error["details"]
            if exc.error["code"]=="BUDGET_EXCEEDED" and d.get("can_stage"):
                return self.gate("budget", summary(d)+" Approve this total for this order only?", total=d["total_paise"])
            raise
        secret = q.pop("confirmation_id")
        self.emit("preview", preview=q)
        warning = " A second confirmation will be needed." if q["requires_high_value_ack"] else ""
        self.gate("place", f"{q['restaurant']['name']} · {summary(q)} Deliver to {q['delivery_address']} in about {q['eta_minutes']} minutes.{warning} Place this order?", confirmation_id=secret)

    async def reply(self):
        p = self.pending
        if self.t in NO:
            return self.say("Okay, I haven’t made any changes.")
        if not p:
            return self.say("There’s no active confirmation. Say “checkout” for a fresh preview.")
        kind = p["kind"]
        if self.t in {"place order", "yes place order", "confirm order"} and kind not in ("place", "high"):
            return self.say("Please review the requested action again.")
        if self.t not in YES and self.t != {"stage":"stage cart","budget":"approve once","cancel":"yes cancel order"}.get(kind):
            return self.say("Please start a fresh review.")
        if kind == "stage":
            return await self.edit(p["args"])
        if kind == "budget":
            return await self.preview(p["total"])
        if kind == "cancel":
            order = await self.call("cancel_order", order_id=p["oid"])
        else:
            args = {k:v for k,v in p.items() if k in ("confirmation_id","challenge_id")}
            try:
                order = await self.call("place_order", **args)
            except ToolFailure as exc:
                if exc.error["code"] != "HIGH_VALUE_CONFIRMATION_REQUIRED":
                    raise
                d = exc.error["details"]
                return self.gate("high", f"Confirm again to place this {money(d['total_paise'])} order?",
                                 confirmation_id=args["confirmation_id"], challenge_id=d["challenge_id"])
        self.state["order"] = order["order_id"]
        self.emit("order", order=order)
        self.say(f"Order #{order['order_id'][:8]} {order['status'].lower()}.")


def fits(dish, rules):
    return (rules.get("min_spice",0)<=dish["spice_level"]<=rules.get("max_spice",5)
            and dish["eta_minutes"]<=rules.get("max_eta_minutes",1440)
            and dish["price_paise"]<=round(rules.get("budget",10000000)*100)
            and (not rules.get("allergens") or (dish["allergen_status"]=="KNOWN"
                 and not set(rules["allergens"]).intersection(dish["allergens"])))
            and (rules.get("diet")!="jain" or dish["jain_friendly"])
            and (rules.get("diet") not in ("veg","jain") or dish["veg_type"]=="veg")
            and (rules.get("diet")!="eggetarian" or dish["veg_type"]!="nonveg"))


class Flow(TypedDict, total=False):
    turn: Turn
    action: str


async def interpret(state):
    return {"action": await state["turn"].classify()}


async def act(state):
    await state["turn"].execute(state["action"])
    return {}


graph = StateGraph(Flow)
graph.add_node("interpret", interpret)
graph.add_node("act", act)
graph.add_edge(START, "interpret")
graph.add_edge("interpret", "act")
graph.add_edge("act", END)
agent = graph.compile()
