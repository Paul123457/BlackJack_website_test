"""Blackjack hand classification, EV benchmark comparison, and wrong-choice analytics."""

from collections import defaultdict
from typing import Any, Callable, Dict, List, Optional, Tuple

from database import BlackjackDatabase, PlayerRecord
from ev_analyzer import ActionEVAnalyzer


def normalize_upcard_code(rank: str) -> str:
    """Return canonical language-neutral upcard group code ('10', 'A', or '2'..'9')."""
    r = str(rank).strip()
    if r in ("10", "V", "D", "R", "J", "Q", "K", "10 / Figure"):
        return "10"
    if r in ("A", "As"):
        return "A"
    return r


def normalize_legacy_hand_code(raw_label: str) -> str:
    """Convert legacy French labels or canonical codes into canonical hand codes."""
    s = str(raw_label).strip()
    if not s or s == "?":
        return "?"
    if s.startswith(("pair:", "soft:", "hard:")):
        return s
    if s.startswith("Paire de "):
        suffix = s[len("Paire de ") :].strip()
        return f"pair:{normalize_upcard_code(suffix)}"
    if s.endswith(" souple"):
        score_part = s[: -len(" souple")].strip()
        return f"soft:{score_part}"
    if s.endswith(" dur"):
        score_part = s[: -len(" dur")].strip()
        return f"hard:{score_part}"
    return s


def classify_starting_hand_code(
    cards: List[Dict[str, Any]],
    score_fn: Callable[[List[Dict[str, Any]]], int],
    soft_fn: Callable[[List[Dict[str, Any]]], bool],
) -> str:
    """Classify a 2-card starting hand using language-neutral codes."""
    if len(cards) < 2:
        return "?"
    r1, r2 = cards[0]["rank"], cards[1]["rank"]
    if r1 == r2:
        return f"pair:{normalize_upcard_code(r1)}"
    score = score_fn(cards[:2])
    prefix = "soft" if soft_fn(cards[:2]) else "hard"
    return f"{prefix}:{score}"


def classify_current_hand_code(
    cards: List[Dict[str, Any]],
    score_fn: Callable[[List[Dict[str, Any]]], int],
    soft_fn: Callable[[List[Dict[str, Any]]], bool],
) -> str:
    """Classify the player's current hand at decision time using language-neutral codes."""
    if not cards:
        return "?"
    if len(cards) == 2 and cards[0]["rank"] == cards[1]["rank"]:
        return f"pair:{normalize_upcard_code(cards[0]['rank'])}"
    score = score_fn(cards)
    prefix = "soft" if soft_fn(cards) else "hard"
    return f"{prefix}:{score}"


def _optimal_ev_and_win_prob(
    ev_analyzer: ActionEVAnalyzer, initial_cards: List[str], dealer_up_rank: str
) -> Tuple[float, float]:
    if len(initial_cards) < 2:
        return 0.0, ev_analyzer.theoretical_table_win_rate_pct() / 100.0
    p_vals = tuple(ActionEVAnalyzer.card_value(r) for r in initial_cards[:2])
    cur_total, _ = ActionEVAnalyzer.hand_total(p_vals)
    dealer_up_val = ActionEVAnalyzer.card_value(dealer_up_rank)
    if cur_total == 21:
        p_bj = (
            (4 / 13)
            if dealer_up_val == 11
            else ((1 / 13) if dealer_up_val == 10 else 0.0)
        )
        return round(1.5 * (1.0 - p_bj), 6), round(1.0 - p_bj, 6)
    res = ev_analyzer.evaluate_actions(
        player_ranks=initial_cards[:2],
        dealer_up_rank=dealer_up_rank,
        can_double=True,
        can_split=(initial_cards[0] == initial_cards[1]),
    )
    return float(res["best_ev_pct"]) / 100.0, float(res["optimal_win_prob"])


def _mistake_grouping_key(
    chosen_action: str,
    best_action: str,
    hand_cards: List[str],
    hand_score: int,
    is_soft: bool,
    dealer_upcard: str,
) -> str:
    """Language-neutral grouping key to aggregate identical repeated mistakes."""
    d_code = normalize_upcard_code(dealer_upcard)
    if chosen_action == "accept_insurance":
        return "accept_insurance|A"
    if len(hand_cards) == 2 and hand_cards[0] == hand_cards[1]:
        p_code = normalize_upcard_code(hand_cards[0])
        return f"{chosen_action}|{best_action}|pair:{p_code}|{d_code}"
    kind = "soft" if is_soft else "hard"
    return f"{chosen_action}|{best_action}|{kind}:{hand_score}|{d_code}"


def compute_analytics(
    db: BlackjackDatabase,
    ev_analyzer: ActionEVAnalyzer,
    player: Optional[PlayerRecord],
    session_start: Optional[int] = None,
) -> Dict[str, Any]:
    """Compute %-ranked loss breakdowns, EV Coach benchmark, and wrong-choice history."""
    theoretical_table_wr = ev_analyzer.theoretical_table_win_rate_pct()
    if player is None:
        return {
            "summary": {
                "total_hands": 0,
                "wins": 0,
                "losses": 0,
                "pushes": 0,
                "busts": 0,
                "blackjacks": 0,
                "loss_rate": 0.0,
                "bust_rate": 0.0,
                "net_balance": 0,
                "roi": 0.0,
                "avg_bet": 0.0,
                "biggest_win": 0,
                "biggest_loss": 0,
                "current_streak": 0,
                "best_win_streak": 0,
                "worst_loss_streak": 0,
            },
            "win_rate_benchmark": {
                "session_optimal_net": 0,
                "session_actual_net": 0,
                "session_net_diff": 0,
                "session_hands": 0,
                "player_win_rate": 0.0,
                "optimal_win_rate": theoretical_table_wr,
                "theoretical_table_win_rate": theoretical_table_wr,
                "win_rate_diff": 0.0,
                "total_decisions": 0,
                "optimal_decisions": 0,
                "decision_accuracy": 100.0,
                "avg_ev_diff_per_decision": 0.0,
            },
            "wrong_choice_history": {
                "total_wrong_choices": 0,
                "top_wrong_choices": [],
                "entries": [],
            },
            "worst_dealer_upcards": [],
            "worst_player_hands": [],
            "worst_matchups": [],
            "actions": {
                "double": {"played": 0, "wins": 0, "losses": 0, "net": 0},
                "split": {"played": 0, "wins": 0, "losses": 0, "net": 0},
                "insurance": {"played": 0, "wins": 0, "losses": 0, "net": 0},
            },
        }

    rows = db.get_recent_history(player.id, limit=None)
    chronological = list(reversed(rows))

    total_hands = 0
    wins = 0
    losses = 0
    pushes = 0
    busts = 0
    blackjacks = 0
    biggest_win = 0
    biggest_loss = 0

    cur_streak = 0
    best_win_streak = 0
    worst_loss_streak = 0

    optimal_win_probs: List[float] = []
    total_decisions = 0
    optimal_decisions = 0
    ev_diffs: List[float] = []

    wrong_choice_entries: List[Dict[str, Any]] = []
    top_wrong_map: Dict[str, Dict[str, Any]] = {}

    session_actual_net = 0
    session_optimal_net = 0
    session_rounds = 0
    session_cutoff = (session_start - 5) if session_start is not None else None

    dealer_stats: Dict[str, Dict[str, int]] = defaultdict(
        lambda: {"played": 0, "wins": 0, "losses": 0, "pushes": 0, "net": 0}
    )
    player_hand_stats: Dict[str, Dict[str, int]] = defaultdict(
        lambda: {"played": 0, "wins": 0, "losses": 0, "busts": 0, "net": 0}
    )
    matchup_stats: Dict[Tuple[str, str], Dict[str, int]] = defaultdict(
        lambda: {"played": 0, "wins": 0, "losses": 0, "net": 0}
    )
    actions = {
        "double": {"played": 0, "wins": 0, "losses": 0, "net": 0},
        "split": {"played": 0, "wins": 0, "losses": 0, "net": 0},
        "insurance": {"played": 0, "wins": 0, "losses": 0, "net": 0},
    }

    for r in chronological:
        r_net = int(r["net"])
        r_created = int(r.get("created_at", 0))
        in_session = session_cutoff is None or r_created >= session_cutoff
        if in_session:
            session_actual_net += r_net
            session_rounds += 1
            if r["summary"] and "coach_round_net" in r["summary"][0]:
                session_optimal_net += int(r["summary"][0]["coach_round_net"])
            else:
                first_h = r["summary"][0] if r["summary"] else {}
                b = int(first_h.get("bet", r["total_bet"]))
                init_b = (b // 2) if first_h.get("doubled") else b
                session_optimal_net += round(init_b * float(first_h.get("optimal_ev", 0.0)))

        if r_net > biggest_win:
            biggest_win = r_net
        if r_net < biggest_loss:
            biggest_loss = r_net

        if r_net > 0:
            cur_streak = cur_streak + 1 if cur_streak > 0 else 1
            best_win_streak = max(best_win_streak, cur_streak)
        elif r_net < 0:
            cur_streak = cur_streak - 1 if cur_streak < 0 else -1
            worst_loss_streak = min(worst_loss_streak, cur_streak)

        for h in r["summary"]:
            total_hands += 1
            out = h.get("outcome", "")
            net = int(h.get("net", 0))
            is_win = out in ("win", "blackjack")
            is_loss = out in ("lose", "bust")

            if is_win:
                wins += 1
            elif is_loss:
                losses += 1
            else:
                pushes += 1

            if out == "bust":
                busts += 1
            if out == "blackjack":
                blackjacks += 1

            raw_upcard = h.get("dealer_upcard")
            upcard_code = normalize_upcard_code(raw_upcard) if raw_upcard else None
            init_cards = h.get("initial_cards") or []

            if "optimal_win_prob" in h and h["optimal_win_prob"] is not None:
                optimal_win_probs.append(float(h["optimal_win_prob"]))
            elif upcard_code and len(init_cards) >= 2:
                _, opt_wp = _optimal_ev_and_win_prob(
                    ev_analyzer, init_cards, upcard_code
                )
                optimal_win_probs.append(opt_wp)

            for dec in h.get("decisions", []):
                total_decisions += 1
                ev_diff = float(dec.get("ev_diff_pct", 0.0))
                ev_diffs.append(ev_diff)
                if dec.get("is_optimal"):
                    optimal_decisions += 1
                else:
                    chosen_act = str(dec.get("chosen_action", ""))
                    best_act = str(dec.get("best_action", ""))
                    ev_loss_pct = round(max(0.0, -ev_diff), 2)
                    dec_cards = list(dec.get("hand_cards") or init_cards)
                    dec_score = int(
                        dec.get("hand_score")
                        if dec.get("hand_score") is not None
                        else h.get("score", 0)
                    )
                    dec_soft = bool(dec.get("is_soft", False))
                    raw_up = str(dec.get("dealer_upcard") or upcard_code or "?")
                    up_short = normalize_upcard_code(raw_up)

                    entry = {
                        "round_id": dec.get("round_id"),
                        "created_at": int(dec.get("created_at") or r_created),
                        "chosen_action": chosen_act,
                        "best_action": best_act,
                        "chosen_ev_pct": float(dec.get("chosen_ev_pct", 0.0)),
                        "best_ev_pct": float(dec.get("best_ev_pct", 0.0)),
                        "ev_diff_pct": round(ev_diff, 2),
                        "ev_loss_pct": ev_loss_pct,
                        "hand_cards": dec_cards,
                        "hand_score": dec_score,
                        "is_soft": dec_soft,
                        "dealer_upcard": up_short,
                        "bet": int(dec.get("bet", h.get("bet", 0))),
                        "outcome": out,
                        "hand_net": net,
                    }
                    wrong_choice_entries.append(entry)

                    group_key = _mistake_grouping_key(
                        chosen_action=chosen_act,
                        best_action=best_act,
                        hand_cards=dec_cards,
                        hand_score=dec_score,
                        is_soft=dec_soft,
                        dealer_upcard=up_short,
                    )
                    agg = top_wrong_map.get(group_key)
                    if agg is None:
                        agg = {
                            "chosen_action": chosen_act,
                            "best_action": best_act,
                            "hand_cards": list(dec_cards),
                            "hand_score": dec_score,
                            "is_soft": dec_soft,
                            "dealer_upcard": up_short,
                            "count": 0,
                            "total_ev_loss_pct": 0.0,
                        }
                        top_wrong_map[group_key] = agg
                    agg["count"] += 1
                    agg["total_ev_loss_pct"] = round(
                        agg["total_ev_loss_pct"] + ev_loss_pct, 2
                    )

            if upcard_code:
                ds = dealer_stats[upcard_code]
                ds["played"] += 1
                ds["net"] += net
                if is_win:
                    ds["wins"] += 1
                elif is_loss:
                    ds["losses"] += 1
                else:
                    ds["pushes"] += 1

            init_lbl = normalize_legacy_hand_code(h.get("initial_label", ""))
            if init_lbl and init_lbl != "?":
                ps = player_hand_stats[init_lbl]
                ps["played"] += 1
                ps["net"] += net
                if is_win:
                    ps["wins"] += 1
                elif is_loss:
                    ps["losses"] += 1
                if out == "bust":
                    ps["busts"] += 1

            if upcard_code and init_lbl and init_lbl != "?":
                ms = matchup_stats[(init_lbl, upcard_code)]
                ms["played"] += 1
                ms["net"] += net
                if is_win:
                    ms["wins"] += 1
                elif is_loss:
                    ms["losses"] += 1

            if h.get("doubled"):
                actions["double"]["played"] += 1
                actions["double"]["net"] += net
                if is_win:
                    actions["double"]["wins"] += 1
                elif is_loss:
                    actions["double"]["losses"] += 1

            if h.get("is_split"):
                actions["split"]["played"] += 1
                actions["split"]["net"] += net
                if is_win:
                    actions["split"]["wins"] += 1
                elif is_loss:
                    actions["split"]["losses"] += 1

            ins_b = int(h.get("insurance_bet", 0))
            if ins_b > 0:
                ins_n = int(h.get("insurance_net", 0))
                actions["insurance"]["played"] += 1
                actions["insurance"]["net"] += ins_n
                if ins_n > 0:
                    actions["insurance"]["wins"] += 1
                else:
                    actions["insurance"]["losses"] += 1

    worst_dealer = []
    for upcard, st in dealer_stats.items():
        loss_rate = round((st["losses"] / st["played"]) * 100, 1) if st["played"] else 0.0
        worst_dealer.append(
            {
                "upcard": upcard,
                "played": st["played"],
                "wins": st["wins"],
                "losses": st["losses"],
                "pushes": st["pushes"],
                "loss_rate": loss_rate,
                "net": st["net"],
            }
        )
    worst_dealer.sort(key=lambda x: (-x["loss_rate"], -x["losses"], x["net"]))

    worst_hands = []
    for label, st in player_hand_stats.items():
        loss_rate = round((st["losses"] / st["played"]) * 100, 1) if st["played"] else 0.0
        worst_hands.append(
            {
                "hand": label,
                "played": st["played"],
                "wins": st["wins"],
                "losses": st["losses"],
                "busts": st["busts"],
                "loss_rate": loss_rate,
                "net": st["net"],
            }
        )
    worst_hands.sort(key=lambda x: (-x["loss_rate"], -x["losses"], x["net"]))

    worst_matchups = []
    for (p_lbl, d_up), st in matchup_stats.items():
        if st["losses"] == 0:
            continue
        loss_rate = round((st["losses"] / st["played"]) * 100, 1) if st["played"] else 0.0
        worst_matchups.append(
            {
                "player_hand": p_lbl,
                "dealer_upcard": d_up,
                "played": st["played"],
                "losses": st["losses"],
                "wins": st["wins"],
                "loss_rate": loss_rate,
                "net": st["net"],
            }
        )
    worst_matchups.sort(key=lambda x: (-x["loss_rate"], -x["losses"], x["net"]))

    total_wrong_choices = len(wrong_choice_entries)
    top_wrong_choices = sorted(
        top_wrong_map.values(),
        key=lambda x: (-x["count"], -x["total_ev_loss_pct"]),
    )
    for item in top_wrong_choices:
        cnt = item["count"]
        item["avg_ev_loss_pct"] = (
            round(item["total_ev_loss_pct"] / cnt, 2) if cnt > 0 else 0.0
        )
        item["share_pct"] = (
            round((cnt / total_wrong_choices) * 100, 1)
            if total_wrong_choices > 0
            else 0.0
        )

    wrong_choice_entries.reverse()
    wrong_choice_history_payload = {
        "total_wrong_choices": total_wrong_choices,
        "top_wrong_choices": top_wrong_choices[:15],
        "entries": wrong_choice_entries[:100],
    }

    net_balance = player.total_won - player.total_wagered
    roi = (
        round((net_balance / player.total_wagered) * 100, 1)
        if player.total_wagered > 0
        else 0.0
    )
    avg_bet = round(player.total_wagered / total_hands, 1) if total_hands > 0 else 0.0
    bust_rate = round((busts / total_hands) * 100, 1) if total_hands > 0 else 0.0
    loss_rate_global = round((losses / total_hands) * 100, 1) if total_hands > 0 else 0.0

    player_wr = round((wins / total_hands) * 100, 2) if total_hands > 0 else 0.0
    optimal_hands_wr = (
        round((sum(optimal_win_probs) / len(optimal_win_probs)) * 100, 2)
        if optimal_win_probs
        else theoretical_table_wr
    )
    win_rate_diff = round(player_wr - optimal_hands_wr, 2) if total_hands > 0 else 0.0
    decision_accuracy = (
        round((optimal_decisions / total_decisions) * 100, 1)
        if total_decisions > 0
        else 100.0
    )
    avg_ev_diff = round(sum(ev_diffs) / len(ev_diffs), 2) if ev_diffs else 0.0

    return {
        "summary": {
            "total_hands": total_hands,
            "wins": wins,
            "losses": losses,
            "pushes": pushes,
            "busts": busts,
            "blackjacks": blackjacks,
            "loss_rate": loss_rate_global,
            "bust_rate": bust_rate,
            "net_balance": net_balance,
            "roi": roi,
            "avg_bet": avg_bet,
            "biggest_win": biggest_win,
            "biggest_loss": biggest_loss,
            "current_streak": cur_streak,
            "best_win_streak": best_win_streak,
            "worst_loss_streak": abs(worst_loss_streak),
        },
        "win_rate_benchmark": {
            "session_optimal_net": session_optimal_net,
            "session_actual_net": session_actual_net,
            "session_net_diff": session_actual_net - session_optimal_net,
            "session_hands": session_rounds,
            "player_win_rate": player_wr,
            "optimal_win_rate": optimal_hands_wr,
            "theoretical_table_win_rate": theoretical_table_wr,
            "win_rate_diff": win_rate_diff,
            "total_decisions": total_decisions,
            "optimal_decisions": optimal_decisions,
            "decision_accuracy": decision_accuracy,
            "avg_ev_diff_per_decision": avg_ev_diff,
        },
        "wrong_choice_history": wrong_choice_history_payload,
        "worst_dealer_upcards": worst_dealer[:6],
        "worst_player_hands": worst_hands[:6],
        "worst_matchups": worst_matchups[:5],
        "actions": actions,
    }