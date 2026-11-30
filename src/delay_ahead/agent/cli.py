"""Terminal tester for the chatbot agent.

    python -m delay_ahead.agent.cli

Commands: /role (switch role), /reset (clear memory), exit
"""
from __future__ import annotations

from delay_ahead.agent.agent import DelayAheadAgent

BADGES = {"Low": "🟢", "Medium": "🟡", "High": "🔴"}
ROLE_CHOICES = {"1": "gate", "gate": "gate", "gate_agent": "gate", "2": "planner", "planner": "planner"}


def ask_role(current: str | None = None) -> str:
    while True:
        text = input("Role? [1] gate agent  [2] planner: ").strip().lower()
        if not text and current:
            return current
        if text in ROLE_CHOICES:
            return ROLE_CHOICES[text]
        print("Please type 1 or 2.")


def badge(data: dict | None) -> str | None:
    """One-line risk badge for a tool result."""
    if not data or not data.get("found"):
        return None
    if data["kind"] == "flight_risk":
        p, f = data["prediction"], data["flight"]
        return (f"{BADGES[p['risk_tier']]} {p['risk_tier'].upper()} {p['delay_probability']:.0%}  "
                f"{f['airline']} {f['flight_number']} {f['origin']}→{f['destination']} {f['date']}")
    c = data["counts_by_tier"]
    return (f"{data['scope']} {data['date']}:  🔴 {c['High']}  🟡 {c['Medium']}  🟢 {c['Low']}"
            f"  ({data['total_flights']} flights)")


def main() -> None:
    print("Delay Ahead chatbot (terminal tester). Commands: /role, /reset, exit")
    agent = DelayAheadAgent(ask_role())
    print(f"Role: {agent.role}. Demo date: {agent.today:%A %Y-%m-%d}.")
    print("Try \"Is AA 1482 late?\" or \"How does ORD look tomorrow?\"\n")

    while True:
        try:
            message = input("you> ").strip()
        except (EOFError, KeyboardInterrupt):
            print()
            break
        if message.lower() in {"exit", "quit", "/exit"}:
            break
        if message.startswith("/role"):
            arg = message.removeprefix("/role").strip().lower()
            agent.set_role(ROLE_CHOICES.get(arg) or ask_role(agent.role))
            print(f"Role: {agent.role}\n")
            continue
        if message == "/reset":
            agent.reset()
            print("Memory cleared.\n")
            continue

        result = agent.chat(message)
        if line := badge(result["data"]):
            print(line)
        tag = "refused" if result["refused"] else result["intent"]
        print(f"bot [{tag}]> {result['reply']}\n")


if __name__ == "__main__":
    main()
