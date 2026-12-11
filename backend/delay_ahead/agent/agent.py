"""Delay Ahead chatbot agent: guardrail -> route -> act -> respond, with an LLM on Groq's API.

    agent = DelayAheadAgent("gate")          # or "planner"
    agent.chat("Is AA 1482 going to be late tomorrow?")
    # -> {"reply": str, "intent": "flight_risk" | "airport_summary" | "general",
    #     "data": dict | None, "refused": bool}

"data" is the raw tool result (see agent/tools.py). The UI can draw cards from it; its
"kind" key says which shape it has. "refused" matches POST /api/v1/assistant.
"""
from __future__ import annotations

import calendar
import json
import os
import re
from datetime import date, timedelta

from openai import APIConnectionError, AuthenticationError, BadRequestError, NotFoundError, OpenAI, OpenAIError

from delay_ahead.agent import prompts
from delay_ahead.agent.tools import flight_labels, get_airport_summary, get_flight_risk
from delay_ahead.api.aggregations import get_flight
from delay_ahead.api.assistant import guardrail
from delay_ahead.api.reference import AIRLINES, AIRPORTS
from delay_ahead.api.scoring import REPLAY_DATE
from delay_ahead.inference.explain import one_in
from delay_ahead.config import agent_config

INTENTS = ("flight_risk", "airport_summary", "general")
# "Which flights should I handle first?" asks for the network list, even with a flight open
_PRIORITY_RE = re.compile(r"\b(which flights|flights\b.*\bfirst|prioriti[sz]e\b.*\bflights|most urgent flights)\b", re.I)
# "this", "it", "why": the message is about the open flight, even if it says "which flights"
_THIS_FLIGHT_RE = re.compile(r"\b(this|it|why)\b", re.I)
_ACTIONS_RE = re.compile(r"\b(what should (i|we) do|do first|first steps?|next steps?|actions?|what to do)\b", re.I)

# --- Regex backup for the router ------------------------------------------------
# Codes like AS, US, HA are also English words: with a space, match upper case only; "aa1482" may be lower case
_FLIGHT_RE = re.compile(rf"\b({'|'.join(AIRLINES)})\s*-?\s*(\d{{1,4}})\b")
_JOINED_FLIGHT_RE = re.compile(rf"\b({'|'.join(AIRLINES)})-?(\d{{1,4}})\b", re.IGNORECASE)
# "Delta 2210", "American Eagle flight 3304": short names from reference.py, longest first
_AIRLINE_NAMES = {short.lower(): code for code, (_, short) in AIRLINES.items()} | {"virgin": "VX"}
_NAMED_FLIGHT_RE = re.compile(
    rf"\b({'|'.join(sorted(map(re.escape, _AIRLINE_NAMES), key=len, reverse=True))})"
    r"(?:\s+air\s*lines|\s+airlines|\s+airways)?(?:\s+flight)?\s*#?\s*(\d{1,4})\b",
    re.IGNORECASE)
# Airport names from reference.py, plus a few city names; longest first so "dallas love field" wins
_PLACE_NAMES = {name.lower(): code for code, name in AIRPORTS.items()} | {
    "chicago": "ORD", "dallas": "DFW", "houston": "IAH", "washington": "DCA", "new york": "JFK",
}
_PLACES = sorted(_PLACE_NAMES, key=len, reverse=True)
# "ZZ 9": looks like a flight but the airline code is unknown. Upper case only, so words
# like "on 18" are not read as flights.
_UNKNOWN_FLIGHT_RE = re.compile(r"\b([A-Z][A-Z0-9])\s*-?\s*(\d{1,4})\b")
_WHY_RE = re.compile(r"\b(why|how come|explain|reasons?)\b", re.IGNORECASE)
_FOLLOWUP_RE = re.compile(r"\s*(what|how)\s+about\b|\s*and\b|\s*same\b", re.IGNORECASE)


def regex_route(message: str) -> dict:
    """Find a flight number and an airport with plain regex. "unknown_airline" is set when
    the message has a flight like "ZZ 9" whose airline code is not in the data."""
    out = {"airline": None, "flight_number": None, "airport": None, "unknown_airline": None}
    m = _FLIGHT_RE.search(message) or _JOINED_FLIGHT_RE.search(message) or _NAMED_FLIGHT_RE.search(message)
    if m:
        code = m.group(1)
        out["airline"] = _AIRLINE_NAMES.get(code.lower(), code.upper())
        out["flight_number"] = m.group(2).lstrip("0") or "0"
    elif u := _UNKNOWN_FLIGHT_RE.search(message):
        out["unknown_airline"] = u.group(1)
    # Upper-case codes only ("sea" or "den" in normal text are not airports)
    codes = [c for c in re.findall(r"\b[A-Z]{3}\b", message) if c in AIRPORTS]
    if codes:
        out["airport"] = codes[0]
    else:
        low = message.lower()
        out["airport"] = next((_PLACE_NAMES[p] for p in _PLACES if re.search(rf"\b{re.escape(p)}\b", low)), None)
    return out


# --- Date words -> date ----------------------------------------------------------
_MONTHS = {name.lower(): i for i, name in enumerate(calendar.month_name) if name}
_MONTHS |= {name.lower(): i for i, name in enumerate(calendar.month_abbr) if name}
_MONTH_RE = "|".join(sorted(_MONTHS, key=len, reverse=True))
_WEEKDAYS = {name.lower(): i for i, name in enumerate(calendar.day_name)}


def parse_date_text(text: str | None, today: date) -> date | None:
    """Turn 'tomorrow', 'Friday', 'Dec 18', '12/18' or '2015-12-18' into a date.
    Dates without a year use today's year (the data covers one year only)."""
    if not text:
        return None
    t = text.lower()

    def make(month: int, day: int, year: int | None = None) -> date | None:
        try:
            return date(year or today.year, month, day)
        except ValueError:
            return None

    if "day after tomorrow" in t:
        return today + timedelta(days=2)
    if re.search(r"\btomorrow\b", t):
        return today + timedelta(days=1)
    if re.search(r"\byesterday\b", t):
        return today - timedelta(days=1)
    if re.search(r"\b(today|tonight|this (morning|afternoon|evening))\b", t):
        return today
    if m := re.search(r"\b(\d{4})-(\d{1,2})-(\d{1,2})\b", t):
        return make(int(m[2]), int(m[3]), int(m[1]))
    if m := re.search(r"\b(\d{1,2})/(\d{1,2})(?:/(\d{2,4}))?\b", t):
        year = int(m[3]) + (2000 if len(m[3]) == 2 else 0) if m[3] else None
        return make(int(m[1]), int(m[2]), year)
    if m := re.search(rf"\b({_MONTH_RE})\.?\s+(\d{{1,2}})(?:st|nd|rd|th)?\b", t):
        return make(_MONTHS[m[1]], int(m[2]))
    if m := re.search(rf"\b(\d{{1,2}})(?:st|nd|rd|th)?\s+(?:of\s+)?({_MONTH_RE})\b", t):
        return make(_MONTHS[m[2]], int(m[1]))
    for name, wd in _WEEKDAYS.items():
        if re.search(rf"\b{name}\b", t):
            ahead = (wd - today.weekday()) % 7
            if ahead == 0 and re.search(rf"\bnext\s+{name}\b", t):
                ahead = 7
            return today + timedelta(days=ahead)
    return None


def status() -> dict:
    """Whether the chat can use the LLM: checks the key and the model with a free model-list call."""
    cfg = agent_config()
    if not api_key():
        return {"mode": "rules", "reason": f"{cfg['api_key_env']} is not set (in the shell or .env)"}
    try:
        models = {m.id for m in DelayAheadAgent().client.models.list().data}
    except OpenAIError as e:
        return {"mode": "rules", "reason": f"{type(e).__name__}: {e}"[:300]}
    if cfg["model"] not in models:
        return {"mode": "rules", "reason": f"Model {cfg['model']} is not available with this key"}
    return {"mode": "ai", "model": cfg["model"]}


def api_key() -> str | None:
    """The LLM API key, from the environment variable named in the agent settings (never from a file)."""
    return os.environ.get(agent_config()["api_key_env"])


# --- The agent ---------------------------------------------------------------------
class DelayAheadAgent:
    def __init__(self, role: str | None = None, client: OpenAI | None = None,
                 today: date | None = None):
        self.cfg = agent_config()
        self.role = self._check_role(role or self.cfg["default_role"])
        # max_retries=0 so an unreachable API fails fast and the web app falls back to rule-based replies
        self.client = client or OpenAI(base_url=self.cfg["base_url"], api_key=api_key() or "missing",
                                       timeout=30, max_retries=0)
        self.today = today or REPLAY_DATE  # "Today" in the demo is a replay date
        self.gate_origin: str | None = None  # the gate agent's airport picked in the web app
        self.reset()

    # Public methods ---------------------------------------------------------------
    def set_role(self, role: str) -> None:
        """Switch between gate and planner. Memory is kept; reply style and actions change."""
        self.role = self._check_role(role)

    def focus(self, flight_id: str | None, on: date) -> None:
        """Make the flight open in the web app the subject of questions like "why is this flagged?"."""
        self.today = on
        f = get_flight(flight_id) if flight_id else None
        if f and (self.last_query or {}).get("flight_id") != flight_id:
            self.last_query = {"kind": "flight_risk", "airline": f["AIRLINE"], "flight_number": str(f["FLIGHT_NUMBER"]),
                               "date": on, "flight_id": flight_id}
            self.last_result = None

    def reset(self) -> None:
        """Forget the conversation and the remembered flight/result."""
        self.history: list[dict] = []
        self.last_query: dict | None = None   # Last flight or airport asked about, for "what about tomorrow?"
        self.last_result: dict | None = None  # Last tool result, for "why?"

    def chat(self, message: str) -> dict:
        message = message.strip()
        if not message:
            return self._out("Please type a question, e.g. \"Is AA 1482 late tomorrow?\"", "general", None)

        # Step 0: Guardrail (shared with POST /api/v1/assistant): no minutes, no rebooking
        if blocked := guardrail(message):
            return self._out(blocked, "general", None, refused=True)

        # Step 1: Route (LLM JSON, backed up by regex; regex only if the LLM is unreachable)
        error: OpenAIError | None = None
        try:
            llm_route = self._route_with_llm(message)
        except OpenAIError as e:
            llm_route, error = {}, e
        route = self._merge_routes(llm_route, message)

        # Step 2: Act (run the tool; no LLM needed)
        intent, data, explain = self._act(route, message)

        # "What should I do?" about one flight: only the fixed steps, so it does not repeat the risk explanation
        if data and data.get("found") and data["kind"] == "flight_risk" and _ACTIONS_RE.search(message):
            steps = "\n".join(f"{i}. {a}" for i, a in enumerate(data["recommended_actions"], 1))
            return self._out(f"For this {data['prediction']['risk_tier'].lower()}-risk flight, do these in order:\n{steps}", intent, data, error=error)

        # Step 3: Respond (LLM writes from the tool result only)
        if error is None:
            try:
                reply = self._respond(message, data, explain)
            except OpenAIError as e:
                error = e
        if error is not None:
            reply = self._offline_reply(error, data)
        else:
            self._remember(message, reply)

        # Fixed actions are appended by code, never written by the LLM
        if data and data.get("found") and not explain:
            reply = f"{reply}\n\n{self._actions_text(data)}"
        return self._out(reply, intent, data, error=error)

    # Step 1: Route ------------------------------------------------------------------
    def _route_with_llm(self, message: str) -> dict:
        args = dict(model=self.cfg["model"], messages=prompts.router_messages(message),
                    temperature=self.cfg["router_temperature"], max_tokens=120)
        try:
            resp = self.client.chat.completions.create(**args, response_format={"type": "json_object"})
        except BadRequestError:
            # JSON mode is not supported by every model; the parser below also reads JSON from plain text
            resp = self.client.chat.completions.create(**args)
        text = resp.choices[0].message.content or ""
        try:
            out = json.loads(text)
        except json.JSONDecodeError:
            m = re.search(r"\{.*\}", text, re.DOTALL)
            try:
                out = json.loads(m.group(0)) if m else {}
            except json.JSONDecodeError:
                out = {}
        return out if isinstance(out, dict) else {}

    @staticmethod
    def _merge_routes(llm: dict, message: str) -> dict:
        """Clean the LLM's JSON and fill or correct it with the regex results."""
        rx = regex_route(message)
        intent = llm.get("intent") if llm.get("intent") in INTENTS else "general"

        # Small models copy few-shot values: keep LLM values only if they appear in the message
        airline = str(llm.get("airline") or "").upper() or None
        number = re.sub(r"\D", "", str(llm.get("flight_number") or "")) or None
        if not (airline in AIRLINES and number and re.search(rf"(?<!\d){number}(?!\d)", message)):
            airline, number = None, None
        if rx["flight_number"]:
            airline, number = rx["airline"], rx["flight_number"]

        airport = str(llm.get("airport") or "").upper() or None
        if not (airport and len(airport) == 3 and re.search(rf"\b{re.escape(airport)}\b", message, re.IGNORECASE)):
            airport = None
        airport = rx["airport"] or airport

        if intent == "general" and (number or rx["unknown_airline"]):
            intent = "flight_risk"
        elif intent == "general" and airport:
            intent = "airport_summary"
        date_text = llm.get("date_text")
        if not (isinstance(date_text, str) and date_text.strip() and date_text.lower() in message.lower()):
            date_text = None
        return {"intent": intent, "airline": airline, "flight_number": number,
                "airport": airport, "unknown_airline": rx["unknown_airline"],
                "date_text": date_text}

    # Step 2: Act ------------------------------------------------------------------
    def _act(self, route: dict, message: str) -> tuple[str, dict | None, bool]:
        """Run the matching tool. Returns (intent, tool result or None, user asked why)."""
        day = parse_date_text(route["date_text"], self.today) or parse_date_text(message, self.today)
        intent, last = route["intent"], self.last_query
        explain = bool(_WHY_RE.search(message))

        # "What about tomorrow?": repeat the last question with the new date. The small model
        # sometimes picks another intent here, so a message with no new flight or airport
        # that starts like a follow-up counts too.
        no_new_subject = not (route["flight_number"] or route["airport"] or route["unknown_airline"])
        followup = (day is not None and last is not None and no_new_subject
                    and (intent == "general" or bool(_FOLLOWUP_RE.match(message))))
        if followup:
            intent = last["kind"]
        day = day or (last["date"] if last and no_new_subject else self.today)
        if _PRIORITY_RE.search(message) and not route["flight_number"] and not _THIS_FLIGHT_RE.search(message):
            intent = "airport_summary"
        # With a flight open in the app, a question without a subject is about that flight
        elif (intent == "general" and no_new_subject and last and last.get("flight_id")
                and not (explain and self.last_result)):
            intent = "flight_risk"

        if intent == "flight_risk":
            airline, number = route["airline"], route["flight_number"]
            if not number and route["unknown_airline"]:
                code = route["unknown_airline"]
                return intent, {"kind": "flight_risk", "found": False,
                                "message": f"{code} is not an airline code in the schedule. "
                                           "Use a code like AA (American) or DL (Delta).",
                                "suggested_flights": flight_labels()}, False
            flight_id = None
            if not number and last and last["kind"] == "flight_risk":
                airline, number, flight_id = last["airline"], last["flight_number"], last.get("flight_id")
            if not number:
                return intent, {"kind": "flight_risk", "found": False,
                                "message": "No flight number given. Ask for the airline code and number, e.g. AA 1482.",
                                "suggested_flights": flight_labels()}, False
            data = get_flight_risk(airline, number, day, self.role, flight_id)
            self.last_query = {"kind": intent, "airline": airline, "flight_number": number, "date": day, "flight_id": flight_id}

        elif intent == "airport_summary":
            airport = route["airport"]
            if followup and not airport:
                airport = last.get("airport")
            data = get_airport_summary(airport, day, self.role, self.gate_origin)
            self.last_query = {"kind": intent, "airport": airport, "date": day}

        else:
            # "Why?" explains the last result; anything else gets no data
            if explain and self.last_result:
                return "general", self.last_result, True
            return "general", None, False

        self.last_result = data if data.get("found") else None
        return intent, data, explain

    # Step 3: Respond ----------------------------------------------------------------
    def _respond(self, message: str, data: dict | None, explain: bool) -> str:
        # A "why?" or a not-found result gets the general style; found results get the per-kind style
        kind = data["kind"] if data and data.get("found") and not explain else None
        msgs = [{"role": "system", "content": prompts.responder_system(self.role, kind, self.today)}]
        if data is None:
            # Chat history only for general turns
            msgs += [*self.history, {"role": "system", "content": prompts.NO_TOOL_NOTE}]
        else:
            # Tool turns get no history: a 3B model copies old numbers from it.
            # Follow-ups are already resolved in code (last_query / last_result).
            # Actions are removed too; code appends the fixed list after the reply.
            visible = {k: v for k, v in data.items() if k != "recommended_actions"}
            msgs.append(prompts.tool_result_message(visible))
            if explain:
                msgs.append({"role": "system", "content": prompts.EXPLAIN_NOTE})
        msgs.append({"role": "user", "content": message})

        resp = self.client.chat.completions.create(
            model=self.cfg["model"],
            messages=msgs,
            temperature=self.cfg["responder_temperature"],
            max_tokens=self.cfg["max_reply_tokens"],
        )
        reply = (resp.choices[0].message.content or "").strip()
        if not reply:
            # E.g. a reasoning model that used the whole token limit; treated like an API error
            raise OpenAIError(f"The AI model returned an empty reply (finish_reason={getattr(resp.choices[0], 'finish_reason', None)}).")
        return reply

    def _remember(self, message: str, reply: str) -> None:
        """Keep only the last few turns so the small model stays focused."""
        self.history += [{"role": "user", "content": message}, {"role": "assistant", "content": reply}]
        self.history = self.history[max(len(self.history) - self.cfg["max_history_messages"], 0):]

    # Helpers --------------------------------------------------------------------------
    @staticmethod
    def _out(reply: str, intent: str, data: dict | None, refused: bool = False, error: OpenAIError | None = None) -> dict:
        return {"reply": reply, "intent": intent, "data": data, "refused": refused,
                "offline": error is not None, "error": f"{type(error).__name__}: {error}" if error else None}

    def _actions_text(self, data: dict) -> str:
        if data["kind"] == "flight_risk":
            return "Actions:\n" + "\n".join(f"- {a}" for a in data["recommended_actions"])
        # Airport summary: gate agents see the worst tier; planners see High and Medium
        actions = data["recommended_actions"]
        tiers = [t for t in ("High", "Medium", "Low") if t in actions]
        if self.role == "gate":
            tiers = tiers[:1]
        else:
            tiers = [t for t in tiers if t != "Low"] or tiers
        return "\n\n".join(f"Actions for {t}-risk flights:\n" + "\n".join(f"- {a}" for a in actions[t])
                         for t in tiers)

    def _offline_reply(self, error: OpenAIError, data: dict | None) -> str:
        if isinstance(error, APIConnectionError):
            msg = f"I can't reach the AI model at {self.cfg['base_url']} right now. Check the internet connection."
        elif isinstance(error, AuthenticationError):
            msg = f"The AI model rejected the API key. Set a valid key in the {self.cfg['api_key_env']} environment variable."
        elif isinstance(error, NotFoundError):
            msg = f"The model {self.cfg['model']} does not exist. Check `model` in the agent settings."
        else:
            msg = f"The AI model returned an error ({type(error).__name__}). Please try again."
        summary = _plain_summary(data)
        return f"{msg}\n\nHere is the prediction without the AI summary:\n{summary}" if summary else msg

    def _check_role(self, role: str) -> str:
        if role not in self.cfg["roles"]:
            raise ValueError(f"Unknown role {role!r}; use one of {self.cfg['roles']}")
        return role


def _plain_summary(data: dict | None) -> str | None:
    """Template text used when the LLM is unavailable."""
    if not data:
        return None
    if not data.get("found"):
        return data.get("message")
    if data["kind"] == "flight_risk":
        f, p = data["flight"], data["prediction"]
        lines = [f"{f['airline']} {f['flight_number']} {f['origin']}→{f['destination']} "
                 f"{f['scheduled_departure']} on {f['date']}: {p['risk_tier']} risk "
                 f"(about {one_in(p['delay_probability'])} flights like it late)"]
        return "\n".join(lines + [f"- {d['label']}" for d in p["top_drivers"]])
    c = data["counts_by_tier"]
    return (f"{data['scope']} on {data['date']}: {data['total_flights']} flights, "
            f"{c['High']} High, {c['Medium']} Medium, {c['Low']} Low")
