"""Stationary Blackjack probability and exact expected value (EV) analyzer."""

from functools import lru_cache
from typing import Any, Dict, List, Tuple

from BlackJack import cartes

# Derive the unique 13 card ranks directly from BlackJack.py's deck definition.
UNIQUE_RANKS: Tuple[str, ...] = tuple(dict.fromkeys(cartes))

STATIONARY_PROBS: Tuple[Tuple[int, float], ...] = (
    (2, 1 / 13),
    (3, 1 / 13),
    (4, 1 / 13),
    (5, 1 / 13),
    (6, 1 / 13),
    (7, 1 / 13),
    (8, 1 / 13),
    (9, 1 / 13),
    (10, 4 / 13),
    (11, 1 / 13),
)


@lru_cache(maxsize=None)
def _dealer_raw_probs(
    total: int, is_soft: bool, hit_soft_17: bool
) -> Tuple[float, float, float, float, float, float]:
    """Unconditioned dealer terminal probabilities: (17, 18, 19, 20, 21, bust)."""
    if total > 21:
        return (0.0, 0.0, 0.0, 0.0, 0.0, 1.0)
    if total > 17 or (total == 17 and (not is_soft or not hit_soft_17)):
        res = [0.0] * 6
        res[total - 17] = 1.0
        return tuple(res)  # type: ignore[return-value]

    acc = [0.0] * 6
    for card_val, p in STATIONARY_PROBS:
        nt = total + card_val
        ns = is_soft or (card_val == 11)
        if nt > 21 and ns:
            nt -= 10
            ns = is_soft and (card_val == 11)
        sub = _dealer_raw_probs(nt, ns, hit_soft_17)
        for i in range(6):
            acc[i] += p * sub[i]
    return tuple(acc)  # type: ignore[return-value]


@lru_cache(maxsize=None)
def _dealer_conditioned_probs(
    dealer_up_val: int, hit_soft_17: bool
) -> Tuple[float, float, float, float, float, float]:
    """Dealer terminal probabilities conditioned on no natural Blackjack."""
    raw = list(_dealer_raw_probs(dealer_up_val, dealer_up_val == 11, hit_soft_17))
    p_bj = (4 / 13) if dealer_up_val == 11 else ((1 / 13) if dealer_up_val == 10 else 0.0)
    if p_bj > 0.0:
        norm = 1.0 - p_bj
        raw[4] = max(0.0, raw[4] - p_bj)
        raw = [v / norm for v in raw]
    return tuple(raw)  # type: ignore[return-value]


@lru_cache(maxsize=None)
def _stand_ev_and_win_cached(
    total: int, dealer_up_val: int, hit_soft_17: bool
) -> Tuple[float, float]:
    if total > 21:
        return -1.0, 0.0
    p17, p18, p19, p20, p21, pbust = _dealer_conditioned_probs(dealer_up_val, hit_soft_17)
    win_p = pbust
    lose_p = 0.0
    for d_tot, p in ((17, p17), (18, p18), (19, p19), (20, p20), (21, p21)):
        if total > d_tot:
            win_p += p
        elif total < d_tot:
            lose_p += p
    return (win_p - lose_p), win_p


@lru_cache(maxsize=None)
def _best_hit_stand_cached(
    total: int, is_soft: bool, dealer_up_val: int, hit_soft_17: bool
) -> Tuple[float, float]:
    if total > 21:
        return -1.0, 0.0
    st_ev, st_win = _stand_ev_and_win_cached(total, dealer_up_val, hit_soft_17)
    if total == 21:
        return st_ev, st_win

    hit_ev = 0.0
    hit_win = 0.0
    for c_val, p in STATIONARY_PROBS:
        nt = total + c_val
        ns = is_soft or (c_val == 11)
        if nt > 21 and ns:
            nt -= 10
            ns = is_soft and (c_val == 11)
        ev_next, win_next = _best_hit_stand_cached(nt, ns, dealer_up_val, hit_soft_17)
        hit_ev += p * ev_next
        hit_win += p * win_next

    if hit_ev > st_ev:
        return hit_ev, hit_win
    return st_ev, st_win


@lru_cache(maxsize=8)
def _theoretical_table_win_rate_cached(
    hit_soft_17: bool, double_after_split: bool
) -> float:
    analyzer = ActionEVAnalyzer(
        hit_soft_17=hit_soft_17, double_after_split=double_after_split
    )
    total_win_p = 0.0
    count = 0
    for r1 in UNIQUE_RANKS:
        for r2 in UNIQUE_RANKS:
            for d in UNIQUE_RANKS:
                res = analyzer.evaluate_actions(
                    [r1, r2], d, can_double=True, can_split=(r1 == r2)
                )
                total_win_p += res["optimal_win_prob"]
                count += 1
    return round((total_win_p / count) * 100, 2)


class ActionEVAnalyzer:
    """
    Computes exact expected value (EV in %) and optimal win probability using
    classical stationary Blackjack probabilities (infinite deck / no card counting).
    """

    def __init__(self, hit_soft_17: bool = False, double_after_split: bool = True) -> None:
        self.hit_soft_17 = hit_soft_17
        self.das = double_after_split

    @staticmethod
    def card_value(rank: str) -> int:
        r = str(rank).strip()
        if r in ("10", "V", "D", "R", "J", "Q", "K", "10 / Figure"):
            return 10
        if r in ("A", "As"):
            return 11
        return int(r)

    @staticmethod
    def hand_total(values: Tuple[int, ...]) -> Tuple[int, bool]:
        total = sum(values)
        aces = values.count(11)
        while total > 21 and aces > 0:
            total -= 10
            aces -= 1
        return total, (aces > 0)

    def _double_ev_and_win(
        self, cur_total: int, cur_soft: bool, dealer_up_val: int
    ) -> Tuple[float, float]:
        ev_double = 0.0
        win_double = 0.0
        for c_val, p in STATIONARY_PROBS:
            nt = cur_total + c_val
            ns = cur_soft or (c_val == 11)
            if nt > 21 and ns:
                nt -= 10
            st_e, st_w = _stand_ev_and_win_cached(nt, dealer_up_val, self.hit_soft_17)
            ev_double += p * (2.0 * st_e)
            win_double += p * st_w
        return ev_double, win_double

    def evaluate_actions(
        self,
        player_ranks: List[str],
        dealer_up_rank: str,
        can_double: bool = True,
        can_split: bool = False,
    ) -> Dict[str, Any]:
        """Evaluate EV (%) and optimal win probability for all legal actions."""
        dealer_up_val = self.card_value(dealer_up_rank)
        p_vals = tuple(self.card_value(r) for r in player_ranks)
        cur_total, cur_soft = self.hand_total(p_vals)

        # 1. STAND
        ev_stand, win_stand = _stand_ev_and_win_cached(
            cur_total, dealer_up_val, self.hit_soft_17
        )

        # 2. HIT
        ev_hit = 0.0
        win_hit = 0.0
        for c_val, p in STATIONARY_PROBS:
            nt = cur_total + c_val
            ns = cur_soft or (c_val == 11)
            if nt > 21 and ns:
                nt -= 10
                ns = cur_soft and (c_val == 11)
            ev_n, win_n = _best_hit_stand_cached(nt, ns, dealer_up_val, self.hit_soft_17)
            ev_hit += p * ev_n
            win_hit += p * win_n

        actions_ev: Dict[str, float] = {"stand": ev_stand, "hit": ev_hit}
        actions_win_prob: Dict[str, float] = {"stand": win_stand, "hit": win_hit}

        # 3. DOUBLE (2x bet -> EV expressed in % of initial bet)
        if can_double and len(player_ranks) == 2:
            ev_double, win_double = self._double_ev_and_win(
                cur_total, cur_soft, dealer_up_val
            )
            actions_ev["double"] = ev_double
            actions_win_prob["double"] = win_double

        # 4. SPLIT (2 hands played -> total EV = sum of EVs of both hands)
        # Casino rule for split Aces: 1 card dealt per Ace, immediate stand.
        if can_split and len(player_ranks) == 2 and player_ranks[0] == player_ranks[1]:
            split_val = p_vals[0]
            single_hand_ev = 0.0
            single_hand_win = 0.0

            for c_val, p in STATIONARY_PROBS:
                nt, ns = self.hand_total((split_val, c_val))
                if split_val == 11:
                    e_h, w_h = _stand_ev_and_win_cached(
                        nt, dealer_up_val, self.hit_soft_17
                    )
                else:
                    e_h, w_h = _best_hit_stand_cached(
                        nt, ns, dealer_up_val, self.hit_soft_17
                    )
                    if self.das:
                        e_dbl, w_dbl = self._double_ev_and_win(nt, ns, dealer_up_val)
                        if e_dbl > e_h:
                            e_h, w_h = e_dbl, w_dbl
                single_hand_ev += p * e_h
                single_hand_win += p * w_h

            actions_ev["split"] = 2.0 * single_hand_ev
            # Probability of winning at least one split hand (per-hand avg approximation)
            actions_win_prob["split"] = single_hand_win

        best_action = max(actions_ev, key=lambda k: actions_ev[k])

        # Unconditional win probability from initial deal (accounting for dealer natural BJ)
        p_bj = (4 / 13) if dealer_up_val == 11 else ((1 / 13) if dealer_up_val == 10 else 0.0)
        if len(player_ranks) == 2 and cur_total == 21:
            uncond_win_prob = 1.0 - p_bj
        else:
            uncond_win_prob = (1.0 - p_bj) * actions_win_prob[best_action]

        return {
            "best_action": best_action,
            "best_ev_pct": round(actions_ev[best_action] * 100, 2),
            "optimal_win_prob": uncond_win_prob,
            "all_evs_pct": {k: round(v * 100, 2) for k, v in actions_ev.items()},
        }

    def theoretical_table_win_rate_pct(self) -> float:
        """Exact long-run win rate (%) of a player strictly following the EV table."""
        return _theoretical_table_win_rate_cached(self.hit_soft_17, self.das)