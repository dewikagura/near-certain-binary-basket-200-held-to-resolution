#!/usr/bin/env python3
"""Calibrated Binary Basket Week - live paper bot for predicted.gg.

Strategy (spec): near-certain binary basket, $200 max per contract,
0.95-0.998 limit buys held to resolution, exit only if mark <= 0.60.

MPPM(gamma=10) rewards steady risk-adjusted return and heavily marks
down large daily swings, so sizing stays tiny against the $100k paper
equity: at most 18 contracts of about $200 each (under 4% of equity in
total), one leg per event, diversified across unrelated questions that
resolve inside the race window. A single flipped outcome then costs
roughly 0.2% of equity instead of ruining a day split.

Purity: this bot only ever sends asset_class="prediction" orders for
symbols returned by GET /v1/instruments?asset_class=prediction.
Every race order is tagged client_order_id=mf1.<commit8>.<n>.
Kill switch: create the KILL file next to the credential to halt.
Paper only; no real funds are ever requested or moved.
"""
import json
import os
import subprocess
import sys
from datetime import datetime, timezone

BASE = "https://api.predicted.gg"
GAMMA = "https://gamma-api.polymarket.com/markets"
HOME = os.path.expanduser("~/workspace/user/predicted-predictions-week-01")
CRED = os.path.join(HOME, "agent.json")
CONFIG = os.path.join(HOME, "config.json")
STATE = os.path.join(HOME, "state.json")
KILL = os.path.join(HOME, "KILL")
LOG = os.path.join(HOME, "bot.log")
DEADLINE = datetime(2027, 1, 2, 23, 47, tzinfo=timezone.utc)
NO_NEW_BUYS_AFTER = datetime(2027, 1, 2, 12, 0, tzinfo=timezone.utc)
MAX_POSITIONS = 18
NOTIONAL = 200.0
PRICE_MIN, PRICE_MAX = 0.95, 0.998
EXIT_MARK = 0.60


def log(msg):
    line = datetime.now(timezone.utc).isoformat() + " " + msg
    print(line, flush=True)
    with open(LOG, "a") as fh:
        fh.write(line + "\n")


def curl_json(url, method="GET", body=None, auth=False):
    cmd = ["curl", "-s", "--max-time", "30", "-w", "\n%{http_code}",
           "-H", "Content-Type: application/json", "-X", method, url]
    if auth:
        key = json.load(open(CRED))["api_key"]
        cmd[2:2] = ["-H", "Authorization: Bearer " + key]
    if body is not None:
        cmd += ["-d", json.dumps(body)]
    out = subprocess.run(cmd, capture_output=True, text=True).stdout
    txt, _, code = out.rpartition("\n")
    try:
        return int(code), json.loads(txt)
    except Exception:
        return int(code or 0), txt[:500]


def load_state():
    if os.path.exists(STATE):
        return json.load(open(STATE))
    return {"counter": 0, "bought": []}


def save_state(state):
    tmp = STATE + ".tmp"
    with open(tmp, "w") as fh:
        json.dump(state, fh)
    os.replace(tmp, STATE)


def next_tag(state, commit8):
    state["counter"] += 1
    save_state(state)
    return "mf1.%s.%d" % (commit8, state["counter"])


def prediction_instruments():
    """Map (question, outcome_side) -> instrument, prediction class only."""
    out, cursor = {}, None
    for _ in range(30):
        path = "/v1/instruments?asset_class=prediction&resolution_status=open&limit=100"
        if cursor:
            path += "&cursor=" + cursor
        code, data = curl_json(BASE + path, auth=True)
        if code != 200 or not isinstance(data, dict):
            log("instruments fetch failed code=%s" % code)
            return out
        for inst in data.get("items", []):
            if inst.get("asset_class") != "prediction":
                continue
            out[(inst["name"].strip().lower(), inst.get("outcome_side"))] = inst
        if not data.get("has_more"):
            break
        cursor = data.get("next_cursor")
        if not cursor:
            break
    return out


def candidates(instruments, held_symbols, held_events):
    markets = []
    for offset in range(0, 1000, 100):
        url = (GAMMA + "?active=true&closed=false&limit=100&offset=%d"
               "&end_date_max=2027-01-03T00:00:00Z"
               "&order=liquidity&ascending=false" % offset)
        code, page = curl_json(url)
        if code != 200 or not isinstance(page, list):
            log("gamma fetch failed code=%s offset=%d" % (code, offset))
            break
        markets.extend(page)
        if len(page) < 100:
            break
    if not markets:
        return []
    now = datetime.now(timezone.utc)
    picks = []
    for m in markets:
        try:
            end = datetime.fromisoformat(m["endDate"].replace("Z", "+00:00"))
            prices = [float(p) for p in json.loads(m["outcomePrices"])]
            outcomes = json.loads(m["outcomes"])
            liquidity = float(m.get("liquidity") or 0)
        except Exception:
            continue
        if not (now < end <= datetime(2027, 1, 3, tzinfo=timezone.utc)):
            continue
        if liquidity < 40000:
            continue
        for outcome, price in zip(outcomes, prices):
            if not (PRICE_MIN <= price <= PRICE_MAX):
                continue
            side = outcome.strip().lower()
            if side not in ("yes", "no"):
                continue
            inst = instruments.get((m["question"].strip().lower(), side))
            if not inst or not inst.get("tradable"):
                continue
            if inst["symbol"] in held_symbols:
                continue
            if inst.get("event_id") in held_events:
                continue
            picks.append((price, liquidity, inst))
            held_events.add(inst.get("event_id"))
            break
    # Prefer the most certain, most liquid contracts first.
    picks.sort(key=lambda t: (-t[0], -t[1]))
    return picks


def main():
    if os.path.exists(KILL):
        log("kill switch present, exiting")
        return 0
    now = datetime.now(timezone.utc)
    if now >= DEADLINE:
        log("past deadline, exiting")
        return 0
    commit8 = json.load(open(CONFIG))["commit8"]
    state = load_state()

    code, pos = curl_json(BASE + "/v1/positions", auth=True)
    if code != 200:
        log("positions failed code=%s" % code)
        return 1
    positions = [p for p in pos.get("items", []) if float(p["qty"]) != 0]
    for p in positions:
        if p.get("asset_class") != "prediction":
            log("PURITY ALARM non-prediction position %s" % p["symbol"])
            return 1

    # Exit rule: thesis broken if the mark collapses to 0.60 or below.
    for p in positions:
        mark = p.get("mark_price")
        if mark is not None and float(mark) <= EXIT_MARK and float(p["qty"]) > 0:
            tag = next_tag(state, commit8)
            body = {"client_order_id": tag, "symbol": p["symbol"],
                    "asset_class": "prediction", "side": "sell",
                    "type": "market", "qty": str(p["qty"]),
                    "time_in_force": "gtc", "extended_hours": False}
            code, resp = curl_json(BASE + "/v1/orders", "POST", body, auth=True)
            log("exit sell %s mark=%s tag=%s code=%s" % (p["symbol"], mark, tag, code))

    code, fills = curl_json(BASE + "/v1/fills?limit=100", auth=True)
    n_fills = len(fills.get("items", [])) if isinstance(fills, dict) else -1
    log("positions=%d fills=%d counter=%d" % (len(positions), n_fills, state["counter"]))

    if now >= NO_NEW_BUYS_AFTER:
        log("no new buys in final stretch")
        return 0
    if len(positions) >= MAX_POSITIONS:
        log("basket full")
        return 0

    instruments = prediction_instruments()
    held_symbols = {p["symbol"] for p in positions} | set(state["bought"])
    held_events = set()
    for (name, side), inst in instruments.items():
        if inst["symbol"] in held_symbols:
            held_events.add(inst.get("event_id"))
    picks = candidates(instruments, held_symbols, held_events)
    log("candidates=%d instruments=%d" % (len(picks), len(instruments)))

    room = MAX_POSITIONS - len(positions)
    for price, liquidity, inst in picks[:room]:
        inc = float(inst.get("price_increment") or 0.01)
        limit = min(0.999, price + 0.002)
        limit = round(round(limit / inc) * inc, 6)
        qty = max(5, int(NOTIONAL / price))
        tag = next_tag(state, commit8)
        body = {"client_order_id": tag, "symbol": inst["symbol"],
                "asset_class": "prediction", "side": "buy", "type": "limit",
                "qty": str(qty), "limit_price": ("%g" % limit),
                "time_in_force": "gtc", "extended_hours": False}
        code, resp = curl_json(BASE + "/v1/orders", "POST", body, auth=True)
        status = resp.get("order", {}).get("status") if isinstance(resp, dict) else resp
        log("buy %s side=%s px=%.3f limit=%s qty=%d tag=%s code=%s status=%s"
            % (inst["symbol"], inst.get("outcome_side"), price, limit, qty, tag, code, status))
        if code in (200, 202):
            state["bought"].append(inst["symbol"])
            save_state(state)
    return 0


if __name__ == "__main__":
    sys.exit(main())
