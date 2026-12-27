"""A simple Tycoon player, used for simulations and tests (and by play-test bots).

It buys what it can afford while keeping a cash cushion, bids up to roughly
what a property is worth, builds where it's Chair, floats a few shares when
it's short of cash, and makes and judges trades with a "fair value" yardstick.
"""
from __future__ import annotations

from .board import GROUP_LOTS, SHARES, SPACES, build_cost, share_price
from .engine import BANK, TycoonError


def share_value(g, idx) -> int:
    return g.value(idx) // SHARES


def side_value(g, side) -> int:
    v = side.get("cash", 0) + 60 * side.get("passes", 0)
    for key, k in side.get("shares", {}).items():
        v += share_value(g, int(key)) * k
    return v


def district_bonus(g, pid, side) -> int:
    """Extra worth to ``pid`` of receiving these shares: closer to chairing a district."""
    bonus = 0
    for key, k in side.get("shares", {}).items():
        sp = SPACES[int(key)]
        if sp["kind"] != "lot":
            continue
        lots = GROUP_LOTS[sp["group"]]
        mine = sum(g.held(pid, i) for i in lots)
        need = SHARES * len(lots) if g.classic else SHARES * len(lots) // 2 + 1
        if mine < need <= mine + k:
            bonus += sp["price"]  # this deal hands them the Chair
    return bonus


def judge_trade(g, pid, t) -> bool:
    give, get = (t["get"], t["give"]) if t["to"] == pid else (t["give"], t["get"])
    gain = side_value(g, get) + district_bonus(g, pid, get)
    loss = side_value(g, give) + district_bonus(g, t["from"] if t["to"] == pid else t["to"], give) // 2
    return gain >= loss * 1.1


def pick_trade(g, pid, rng):
    """Try to buy the shares that would make us a district's Chair."""
    me = g.players[pid]
    for gi, lots in GROUP_LOTS.items():
        if any(g.prop(i) is None for i in lots):
            continue
        mine = sum(g.held(pid, i) for i in lots)
        need = SHARES * len(lots) if g.classic else SHARES * len(lots) // 2 + 1
        if mine == 0 or mine >= need or (g.classic and (need - mine > SHARES or g.built_in(gi))):
            continue
        short = need - mine
        for i in lots:
            for h, n in g.prop(i)["shares"].items():
                if h in (pid, BANK) or g.players[h]["bankrupt"]:
                    continue
                k = min(n, short)
                price = int(share_value(g, i) * k * rng.uniform(1.2, 1.8))
                if price <= me["cash"] - 100:
                    return h, {"cash": price}, {"shares": {str(i): k}}
    return None


def act(g, rng) -> None:
    """Make one sensible move for the player on turn (or close nothing if an auction runs)."""
    pid = g.current
    p = g.players[pid]
    if g.phase == "roll":
        if p["audit"]:
            if p["passes"]:
                g.use_pass(pid)
            elif p["cash"] > 300 and rng.random() < 0.6:
                g.pay_fine(pid)
        try_build(g, pid, rng)
        g.roll(pid, rng)
    elif g.phase == "buy":
        price = SPACES[g.pending_buy]["price"]
        if p["cash"] - price >= 150 and rng.random() < 0.9:
            g.buy(pid)
        else:
            g.decline(pid, rng.choice(["open", "blind"]))
    elif g.phase == "manage":
        if g.classic:
            settle_mortgages(g, pid)
        elif p["cash"] < 150 and rng.random() < 0.3:
            float_some(g, pid, rng)
            if g.auction:
                return
        if g.again:
            g.roll(pid, rng)
        else:
            g.end_turn(pid)
    elif g.phase == "debt":
        if p["cash"] >= g.debt["amount"]:
            g.pay_debt(pid, rng)
            return
        if not g.classic and rng.random() < 0.3 and float_some(g, pid, rng):
            return
        g._liquidate(pid, g.debt["amount"])
        if p["cash"] >= g.debt["amount"]:
            g.pay_debt(pid, rng)
        else:
            g.go_bankrupt(pid)


def settle_mortgages(g, pid) -> None:
    for key, pr in g.props.items():
        if pr.get("mortgaged") and g.owner(int(key)) == pid and g.players[pid]["cash"] > 400 + SPACES[int(key)]["price"]:
            g.redeem(pid, int(key))


def try_build(g, pid, rng) -> None:
    p = g.players[pid]
    if g.classic:
        for gi, lots in GROUP_LOTS.items():
            while g.chair(gi) == pid and p["cash"] - build_cost(SPACES[lots[0]]["price"]) > 200:
                try:
                    g.build(pid, min(lots, key=lambda i: g.prop(i)["level"]))
                except TycoonError:
                    break
        return
    for gi, lots in GROUP_LOTS.items():
        if g.chair(gi) != pid:
            continue
        for i in sorted(lots, key=lambda i: -g.held(pid, i)):
            cost = build_cost(SPACES[i]["price"])
            while g.prop(i)["level"] < 5 and p["cash"] - cost > 250 and g.held(pid, i) >= 5:
                g.build(pid, i)
            if rng.random() < 0.3:
                return


def float_some(g, pid, rng) -> bool:
    owned = [i for i in (int(k) for k in g.props) if g.held(pid, i) >= 4]
    if not owned:
        return False
    i = rng.choice(owned)
    try:
        g.float_shares(pid, i, min(3, g.held(pid, i)), rng.choice(["open", "blind"]))
        return True
    except TycoonError:
        return False


def bid_for(g, pid, rng) -> int | None:
    """What this bot would bid in the running auction (None: stay out)."""
    a = g.auction
    cash = g.players[pid]["cash"]
    worth = share_price(SPACES[a["prop"]]["price"]) * a["shares"]
    limit = min(cash - 100, int(worth * rng.uniform(0.5, 1.15)))
    if a["mode"] == "blind":
        return max(0, limit)
    floor = a["high"]["amount"] + rng.choice([1, 5, 10, 25]) if a["high"] else max(1, worth // 3)
    return floor if floor <= limit else None
