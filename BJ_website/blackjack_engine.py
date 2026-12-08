"""Blackjack web engine, SQLite persistence, classical EV coach, and hand analytics."""

from collections import defaultdict
from dataclasses import dataclass
from functools import lru_cache
import json
from pathlib import Path
import secrets
import sqlite3
import threading
import time
from typing import Any, Dict, List, Optional, Tuple

from BlackJack import calculer_score, cartes

SUITS: Tuple[str, ...] = ("S", "H", "D", "C")
NUM_DECKS = 6
MAX_SPLIT_HANDS = 4  # Standard casino rule: up to 3 splits (4 hands total)
MIN_BET = 5
STARTING_COINS = 1000
RESCUE_TARGET_COINS = 1000
BONUS_COINS = 250
BONUS_COOLDOWN_SECONDS = 900  # 15 minutes
ALLOWED_RULE_MODES = ("casino",)

# Derive the unique 13 card ranks directly from BlackJack.py's deck definition.
UNIQUE_RANKS: Tuple[str, ...] = tuple(dict.fromkeys(cartes))

_RNG = secrets.SystemRandom()


class GameError(Exception):
    """Domain error raised for invalid player actions or game state."""

    def __init__(self, code: str, message: str, status_code: int = 400) -> None:
        super().__init__(message)
        self.code = code
        self.message = message
        self.status_code = status_code


def build_shuffled_deck() -> List[Dict[str, Any]]:
    """Build and shuffle a 6-deck casino shoe (312 cards, CSM fresh shuffle per round)."""
    deck: List[Dict[str, Any]] = [
        {"rank": rank, "suit": suit}
        for _ in range(NUM_DECKS)
        for suit in SUITS
        for rank in UNIQUE_RANKS
    ]
    _RNG.shuffle(deck)
    return deck


def score_cards(cards: List[Dict[str, Any]]) -> int:
    """Delegate hand scoring directly to BlackJack.calculer_score."""
    return calculer_score([card["rank"] for card in cards])


def is_soft_hand(cards: List[Dict[str, Any]]) -> bool:
    """Return True if the hand currently counts an Ace as 11."""
    if not any(card["rank"] == "A" for card in cards):
        return False
    raw_without_ace_bonus = 0
    for card in cards:
        rank = card["rank"]
        if rank in ("V", "D", "R"):
            raw_without_ace_bonus += 10
        elif rank == "A":
            raw_without_ace_bonus += 1
        else:
            raw_without_ace_bonus += int(rank)
    return raw_without_ace_bonus + 10 == score_cards(cards)


def _compute_blackjack_payout(bet: int) -> int:
    """Return total coins returned for a 3:2 natural Blackjack (rounded up to int)."""
    return bet + (bet * 3 + 1) // 2


def _normalize_upcard(rank: str) -> str:
    """Normalize dealer upcard rank for analytics grouping."""
    if rank in ("10", "V", "D", "R"):
        return "10 / Figure"
    if rank == "A":
        return "As"
    return rank


def _display_rank_short(rank: str) -> str:
    """Compact rank label for situation strings (e.g., '10', 'A', '8')."""
    if rank in ("10", "V", "D", "R"):
        return "10"
    return str(rank)


def _classify_starting_hand(cards: List[Dict[str, Any]]) -> str:
    """Classify a player's 2-card starting hand for analytics."""
    if len(cards) < 2:
        return "?"
    r1, r2 = cards[0]["rank"], cards[1]["rank"]
    if r1 == r2:
        pair_name = (
            "As" if r1 == "A" else ("10 / Figure" if r1 in ("10", "V", "D", "R") else r1)
        )
        return f"Paire de {pair_name}"
    score = score_cards(cards[:2])
    if is_soft_hand(cards[:2]):
        return f"{score} souple"
    return f"{score} dur"


def _classify_current_hand(cards: List[Dict[str, Any]]) -> str:
    """Classify the hand at the exact moment a decision is made."""
    if not cards:
        return "?"
    score = score_cards(cards)
    if len(cards) == 2 and cards[0]["rank"] == cards[1]["rank"]:
        r1 = cards[0]["rank"]
        pair_name = (
            "As" if r1 == "A" else ("10 / Figure" if r1 in ("10", "V", "D", "R") else r1)
        )
        return f"Paire de {pair_name} ({score})"
    return f"{score} souple" if is_soft_hand(cards) else f"{score} dur"


def _describe_spot(
    hand_cards: List[str],
    hand_score: int,
    is_soft: bool,
    dealer_upcard: str,
) -> Tuple[str, Optional[str]]:
    """
    Build a concise spot label (e.g. '16 vs 10', 'pair of 8 vs 6', 'soft 17 vs A')
    and, if the hand is a starting pair, the pair rank label (e.g. '8', 'A').
    """
    d_disp = _display_rank_short(dealer_upcard)
    if len(hand_cards) == 2 and hand_cards[0] == hand_cards[1]:
        pair_disp = _display_rank_short(hand_cards[0])
        return f"pair of {pair_disp} vs {d_disp}", pair_disp
    prefix = "soft " if is_soft else ""
    return f"{prefix}{hand_score} vs {d_disp}", None


def _format_wrong_choice_sentence(
    chosen_action: str,
    best_action: str,
    hand_cards: List[str],
    hand_score: int,
    is_soft: bool,
    dealer_upcard: str,
) -> str:
    """
    Format a clear human-readable description of a wrong choice, such as:
    - 'Stayed with 16 vs 10 (statistically supposed to hit)'
    - 'Did not split a pair of 8 vs 6 (statistically supposed to split)'
    - 'Took Insurance vs A (statistically supposed to decline insurance: -7.69% EV)'
    """
    if chosen_action == "accept_insurance":
        return (
            "Took Insurance vs A (statistically supposed to decline insurance: "
            "-7.69% EV because dealer only has a 10-value hole card 4/13 of the time)"
        )

    spot, pair_rank = _describe_spot(hand_cards, hand_score, is_soft, dealer_upcard)

    if chosen_action == "stand":
        verb = "Stayed"
    elif chosen_action == "hit":
        verb = "Hit"
    elif chosen_action == "double":
        verb = "Doubled"
    elif chosen_action == "split":
        verb = "Split"
    else:
        verb = f"Chose {chosen_action}"

    if best_action == "split" and pair_rank is not None:
        d_disp = _display_rank_short(dealer_upcard)
        return f"Did not split a pair of {pair_rank} vs {d_disp} (statistically supposed to split)"

    if chosen_action != "split" and pair_rank is not None:
        d_disp = _display_rank_short(dealer_upcard)
        return (
            f"{verb} on pair of {pair_rank} vs {d_disp} "
            f"(statistically supposed to {best_action})"
        )

    return f"{verb} with {spot} (statistically supposed to {best_action})"


class ActionEVAnalyzer:
    """
    Computes exact expected value (EV in %) and optimal win probability using
    classical stationary Blackjack probabilities (infinite deck / no card counting).
    Depends strictly on the player's hand, the dealer's upcard, and fixed table rules.
    """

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

    @lru_cache(maxsize=None)
    def _dealer_outcome_probs(self, dealer_up_val: int) -> Dict[str, float]:
        """Exact stationary dealer probabilities: {17, 18, 19, 20, 21, 'bust'}."""

        @lru_cache(maxsize=None)
        def _recurse(total: int, is_soft: bool) -> Tuple[float, float, float, float, float, float]:
            if total > 21:
                return (0.0, 0.0, 0.0, 0.0, 0.0, 1.0)
            if total > 17 or (total == 17 and (not is_soft or not self.hit_soft_17)):
                res = [0.0] * 6
                res[total - 17] = 1.0
                return tuple(res)

            acc = [0.0] * 6
            for card_val, p in self.STATIONARY_PROBS:
                nt = total + card_val
                ns = is_soft or (card_val == 11)
                if nt > 21 and ns:
                    nt -= 10
                    ns = is_soft and (card_val == 11)
                sub = _recurse(nt, ns)
                for i in range(6):
                    acc[i] += p * sub[i]
            return tuple(acc)

        res = _recurse(dealer_up_val, dealer_up_val == 11)
        d_probs = {
            "17": res[0],
            "18": res[1],
            "19": res[2],
            "20": res[3],
            "21": res[4],
            "bust": res[5],
        }

        # Classical conditioning: dealer checked for natural Blackjack and does not have it
        p_bj = (4 / 13) if dealer_up_val == 11 else ((1 / 13) if dealer_up_val == 10 else 0.0)
        if p_bj > 0.0:
            norm = 1.0 - p_bj
            d_probs["21"] = max(0.0, d_probs["21"] - p_bj)
            d_probs = {k: v / norm for k, v in d_probs.items()}

        return d_probs

    @lru_cache(maxsize=None)
    def _stand_ev_and_win(self, total: int, dealer_up_val: int) -> Tuple[float, float]:
        if total > 21:
            return -1.0, 0.0
        d_cond = self._dealer_outcome_probs(dealer_up_val)
        win_p = d_cond["bust"]
        lose_p = 0.0
        for d_tot in (17, 18, 19, 20, 21):
            p = d_cond[str(d_tot)]
            if total > d_tot:
                win_p += p
            elif total < d_tot:
                lose_p += p
        return (win_p - lose_p), win_p

    @lru_cache(maxsize=None)
    def _best_hit_stand(
        self, total: int, is_soft: bool, dealer_up_val: int
    ) -> Tuple[float, float]:
        if total > 21:
            return -1.0, 0.0
        st_ev, st_win = self._stand_ev_and_win(total, dealer_up_val)
        if total == 21:
            return st_ev, st_win

        hit_ev = 0.0
        hit_win = 0.0
        for c_val, p in self.STATIONARY_PROBS:
            nt = total + c_val
            ns = is_soft or (c_val == 11)
            if nt > 21 and ns:
                nt -= 10
                ns = is_soft and (c_val == 11)
            ev_next, win_next = self._best_hit_stand(nt, ns, dealer_up_val)
            hit_ev += p * ev_next
            hit_win += p * win_next

        if hit_ev > st_ev:
            return hit_ev, hit_win
        return st_ev, st_win

    def _double_ev_and_win(
        self, cur_total: int, cur_soft: bool, dealer_up_val: int
    ) -> Tuple[float, float]:
        ev_double = 0.0
        win_double = 0.0
        for c_val, p in self.STATIONARY_PROBS:
            nt = cur_total + c_val
            ns = cur_soft or (c_val == 11)
            if nt > 21 and ns:
                nt -= 10
            st_e, st_w = self._stand_ev_and_win(nt, dealer_up_val)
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
        ev_stand, win_stand = self._stand_ev_and_win(cur_total, dealer_up_val)

        # 2. HIT
        ev_hit = 0.0
        win_hit = 0.0
        for c_val, p in self.STATIONARY_PROBS:
            nt = cur_total + c_val
            ns = cur_soft or (c_val == 11)
            if nt > 21 and ns:
                nt -= 10
                ns = cur_soft and (c_val == 11)
            ev_n, win_n = self._best_hit_stand(nt, ns, dealer_up_val)
            ev_hit += p * ev_n
            win_hit += p * win_n

        actions_ev: Dict[str, float] = {"stand": ev_stand, "hit": ev_hit}
        actions_win_prob: Dict[str, float] = {"stand": win_stand, "hit": win_hit}

        # 3. DOUBLE (2x bet -> EV expressed in % of initial bet)
        if can_double and len(player_ranks) == 2:
            ev_double, win_double = self._double_ev_and_win(cur_total, cur_soft, dealer_up_val)
            actions_ev["double"] = ev_double
            actions_win_prob["double"] = win_double

        # 4. SPLIT (2 hands played -> total EV = sum of EVs of both hands)
        # Casino rule for split Aces: 1 card dealt per Ace, immediate stand (no hit, no double).
        if can_split and len(player_ranks) == 2 and player_ranks[0] == player_ranks[1]:
            split_val = p_vals[0]
            single_hand_ev = 0.0
            single_hand_win = 0.0

            for c_val, p in self.STATIONARY_PROBS:
                nt, ns = self.hand_total((split_val, c_val))
                if split_val == 11:
                    e_h, w_h = self._stand_ev_and_win(nt, dealer_up_val)
                else:
                    e_h, w_h = self._best_hit_stand(nt, ns, dealer_up_val)
                    if self.das:
                        e_dbl, w_dbl = self._double_ev_and_win(nt, ns, dealer_up_val)
                        if e_dbl > e_h:
                            e_h, w_h = e_dbl, w_dbl
                single_hand_ev += p * e_h
                single_hand_win += p * w_h

            actions_ev["split"] = 2.0 * single_hand_ev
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

    @lru_cache(maxsize=1)
    def theoretical_table_win_rate_pct(self) -> float:
        """Exact long-run win rate (%) of a player strictly following the EV table."""
        total_win_p = 0.0
        count = 0
        for r1 in UNIQUE_RANKS:
            for r2 in UNIQUE_RANKS:
                for d in UNIQUE_RANKS:
                    res = self.evaluate_actions(
                        [r1, r2], d, can_double=True, can_split=(r1 == r2)
                    )
                    total_win_p += res["optimal_win_prob"]
                    count += 1
        return round((total_win_p / count) * 100, 2)


@dataclass
class PlayerRecord:
    """Persistent player profile and free-coin wallet."""

    id: int
    token: str
    nickname: str
    coins: int
    rule_mode: str
    total_wagered: int
    total_won: int
    hands_played: int
    hands_won: int
    blackjacks: int
    refills_claimed: int
    last_bonus_at: int
    created_at: int
    updated_at: int


class BlackjackDatabase:
    """Thread-safe SQLite store for players, active rounds, and recent history."""

    def __init__(self, db_path: Path) -> None:
        self.db_path = Path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.RLock()
        self._conn = sqlite3.connect(str(self.db_path), check_same_thread=False)
        self._conn.row_factory = sqlite3.Row
        self._init_schema()

    def _init_schema(self) -> None:
        with self._lock, self._conn:
            self._conn.execute("PRAGMA journal_mode=WAL;")
            self._conn.execute(
                """
                CREATE TABLE IF NOT EXISTS players (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    token TEXT NOT NULL UNIQUE,
                    nickname TEXT NOT NULL,
                    coins INTEGER NOT NULL,
                    rule_mode TEXT NOT NULL DEFAULT 'casino',
                    total_wagered INTEGER NOT NULL DEFAULT 0,
                    total_won INTEGER NOT NULL DEFAULT 0,
                    hands_played INTEGER NOT NULL DEFAULT 0,
                    hands_won INTEGER NOT NULL DEFAULT 0,
                    blackjacks INTEGER NOT NULL DEFAULT 0,
                    refills_claimed INTEGER NOT NULL DEFAULT 0,
                    last_bonus_at INTEGER NOT NULL DEFAULT 0,
                    created_at INTEGER NOT NULL,
                    updated_at INTEGER NOT NULL
                )
                """
            )
            self._conn.execute(
                """
                CREATE TABLE IF NOT EXISTS active_rounds (
                    player_id INTEGER PRIMARY KEY,
                    state_json TEXT NOT NULL,
                    updated_at INTEGER NOT NULL,
                    FOREIGN KEY (player_id) REFERENCES players(id) ON DELETE CASCADE
                )
                """
            )
            self._conn.execute(
                """
                CREATE TABLE IF NOT EXISTS round_history (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    player_id INTEGER NOT NULL,
                    rule_mode TEXT NOT NULL,
                    total_bet INTEGER NOT NULL,
                    total_payout INTEGER NOT NULL,
                    net INTEGER NOT NULL,
                    summary_json TEXT NOT NULL,
                    created_at INTEGER NOT NULL,
                    FOREIGN KEY (player_id) REFERENCES players(id) ON DELETE CASCADE
                )
                """
            )
            self._conn.execute(
                "CREATE INDEX IF NOT EXISTS idx_history_player_time "
                "ON round_history(player_id, created_at DESC, id DESC)"
            )
            self._conn.execute(
                "CREATE INDEX IF NOT EXISTS idx_players_coins ON players(coins DESC, id ASC)"
            )

    def close(self) -> None:
        with self._lock:
            self._conn.close()

    @staticmethod
    def _row_to_player(row: sqlite3.Row) -> PlayerRecord:
        return PlayerRecord(
            id=row["id"],
            token=row["token"],
            nickname=row["nickname"],
            coins=row["coins"],
            rule_mode="casino",
            total_wagered=row["total_wagered"],
            total_won=row["total_won"],
            hands_played=row["hands_played"],
            hands_won=row["hands_won"],
            blackjacks=row["blackjacks"],
            refills_claimed=row["refills_claimed"],
            last_bonus_at=row["last_bonus_at"],
            created_at=row["created_at"],
            updated_at=row["updated_at"],
        )

    def get_or_create_player(self, token: Optional[str]) -> PlayerRecord:
        now = int(time.time())
        with self._lock:
            if token:
                row = self._conn.execute(
                    "SELECT * FROM players WHERE token = ?", (token,)
                ).fetchone()
                if row is not None:
                    return self._row_to_player(row)

            new_token = secrets.token_urlsafe(24)
            default_nick = f"Player-{secrets.token_hex(2).upper()}"
            with self._conn:
                cur = self._conn.execute(
                    """
                    INSERT INTO players (
                        token, nickname, coins, rule_mode, created_at, updated_at
                    ) VALUES (?, ?, ?, 'casino', ?, ?)
                    """,
                    (new_token, default_nick, STARTING_COINS, now, now),
                )
                row = self._conn.execute(
                    "SELECT * FROM players WHERE id = ?", (cur.lastrowid,)
                ).fetchone()
            return self._row_to_player(row)

    def get_round_state(self, player_id: int) -> Optional[Dict[str, Any]]:
        with self._lock:
            row = self._conn.execute(
                "SELECT state_json FROM active_rounds WHERE player_id = ?", (player_id,)
            ).fetchone()
            if row is None:
                return None
            return json.loads(row["state_json"])

    def save_round_and_player(
        self,
        player: PlayerRecord,
        round_state: Dict[str, Any],
        history_entry: Optional[Dict[str, Any]] = None,
    ) -> None:
        now = int(time.time())
        state_json = json.dumps(round_state, separators=(",", ":"))
        with self._lock, self._conn:
            self._conn.execute(
                """
                UPDATE players SET
                    nickname = ?,
                    coins = ?,
                    rule_mode = 'casino',
                    total_wagered = ?,
                    total_won = ?,
                    hands_played = ?,
                    hands_won = ?,
                    blackjacks = ?,
                    refills_claimed = ?,
                    last_bonus_at = ?,
                    updated_at = ?
                WHERE id = ?
                """,
                (
                    player.nickname,
                    player.coins,
                    player.total_wagered,
                    player.total_won,
                    player.hands_played,
                    player.hands_won,
                    player.blackjacks,
                    player.refills_claimed,
                    player.last_bonus_at,
                    now,
                    player.id,
                ),
            )
            self._conn.execute(
                """
                INSERT INTO active_rounds (player_id, state_json, updated_at)
                VALUES (?, ?, ?)
                ON CONFLICT(player_id) DO UPDATE SET
                    state_json = excluded.state_json,
                    updated_at = excluded.updated_at
                """,
                (player.id, state_json, now),
            )
            if history_entry is not None:
                self._conn.execute(
                    """
                    INSERT INTO round_history (
                        player_id, rule_mode, total_bet, total_payout, net, summary_json, created_at
                    ) VALUES (?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        player.id,
                        "casino",
                        history_entry["total_bet"],
                        history_entry["total_payout"],
                        history_entry["net"],
                        json.dumps(history_entry["summary"], separators=(",", ":")),
                        now,
                    ),
                )

    def update_player(self, player: PlayerRecord) -> None:
        now = int(time.time())
        with self._lock, self._conn:
            self._conn.execute(
                """
                UPDATE players SET
                    nickname = ?,
                    coins = ?,
                    rule_mode = 'casino',
                    refills_claimed = ?,
                    last_bonus_at = ?,
                    updated_at = ?
                WHERE id = ?
                """,
                (
                    player.nickname,
                    player.coins,
                    player.refills_claimed,
                    player.last_bonus_at,
                    now,
                    player.id,
                ),
            )

    def get_recent_history(
        self, player_id: int, limit: Optional[int] = 20
    ) -> List[Dict[str, Any]]:
        sql_limit = -1 if limit is None else limit
        with self._lock:
            rows = self._conn.execute(
                """
                SELECT id, rule_mode, total_bet, total_payout, net, summary_json, created_at
                FROM round_history
                WHERE player_id = ?
                ORDER BY id DESC
                LIMIT ?
                """,
                (player_id, sql_limit),
            ).fetchall()
        results: List[Dict[str, Any]] = []
        for row in rows:
            results.append(
                {
                    "id": row["id"],
                    "rule_mode": row["rule_mode"],
                    "total_bet": row["total_bet"],
                    "total_payout": row["total_payout"],
                    "net": row["net"],
                    "summary": json.loads(row["summary_json"]),
                    "created_at": row["created_at"],
                }
            )
        return results

    def get_leaderboard(self, limit: int = 10) -> List[Dict[str, Any]]:
        with self._lock:
            rows = self._conn.execute(
                """
                SELECT id, nickname, coins, hands_played, hands_won, blackjacks
                FROM players
                WHERE hands_played > 0 OR coins != ?
                ORDER BY coins DESC, hands_won DESC, id ASC
                LIMIT ?
                """,
                (STARTING_COINS, limit),
            ).fetchall()
        return [
            {
                "player_id": row["id"],
                "nickname": row["nickname"],
                "coins": row["coins"],
                "hands_played": row["hands_played"],
                "hands_won": row["hands_won"],
                "blackjacks": row["blackjacks"],
            }
            for row in rows
        ]


class BlackjackEngine:
    """Server-authoritative Blackjack game service with EV coach & analytics."""

    def __init__(self, db: BlackjackDatabase) -> None:
        self.db = db
        self.ev_analyzer = ActionEVAnalyzer(hit_soft_17=False, double_after_split=True)
        self._player_locks: Dict[int, threading.Lock] = {}
        self._locks_guard = threading.Lock()

    def _lock_for(self, player_id: int) -> threading.Lock:
        with self._locks_guard:
            lock = self._player_locks.get(player_id)
            if lock is None:
                lock = threading.Lock()
                self._player_locks[player_id] = lock
            return lock

    def _record_decision(
        self,
        player: PlayerRecord,
        round_state: Dict[str, Any],
        hand: Dict[str, Any],
        chosen_action: str,
    ) -> Dict[str, Any]:
        """
        Evaluate chosen action against classical EV table (assuming unlimited bankroll
        so going all-in still penalizes missed doubles/splits) and store feedback.
        """
        player_ranks = [c["rank"] for c in hand["cards"]]
        dealer_up_rank = round_state["dealer"][0]["rank"]
        is_split_aces = bool(hand.get("is_split_aces", False))
        # Bankroll-independent eligibility for EV Coach evaluation
        can_double = (len(hand["cards"]) == 2) and (not is_split_aces)
        can_split = (
            len(round_state["hands"]) < MAX_SPLIT_HANDS
            and len(hand["cards"]) == 2
            and hand["cards"][0]["rank"] == hand["cards"][1]["rank"]
            and (not is_split_aces)
        )

        analysis = self.ev_analyzer.evaluate_actions(
            player_ranks=player_ranks,
            dealer_up_rank=dealer_up_rank,
            can_double=can_double,
            can_split=can_split,
        )
        all_evs = analysis["all_evs_pct"]
        chosen_ev_pct = all_evs.get(chosen_action, analysis["best_ev_pct"])
        best_action = analysis["best_action"]
        best_ev_pct = analysis["best_ev_pct"]
        is_optimal = (chosen_action == best_action) or (abs(chosen_ev_pct - best_ev_pct) < 1e-6)
        ev_diff_pct = round(chosen_ev_pct - best_ev_pct, 2)
        hand_score = score_cards(hand["cards"])
        hand_soft = is_soft_hand(hand["cards"])
        spot, _ = _describe_spot(player_ranks, hand_score, hand_soft, dealer_up_rank)
        wrong_choice_text = (
            None
            if is_optimal
            else _format_wrong_choice_sentence(
                chosen_action=chosen_action,
                best_action=best_action,
                hand_cards=player_ranks,
                hand_score=hand_score,
                is_soft=hand_soft,
                dealer_upcard=dealer_up_rank,
            )
        )

        feedback: Dict[str, Any] = {
            "chosen_action": chosen_action,
            "chosen_ev_pct": chosen_ev_pct,
            "best_action": best_action,
            "best_ev_pct": best_ev_pct,
            "ev_diff_pct": ev_diff_pct,
            "is_optimal": is_optimal,
            "all_evs_pct": all_evs,
            "explanation": None,
            "round_id": round_state.get("round_id"),
            "hand_cards": list(player_ranks),
            "hand_score": hand_score,
            "is_soft": hand_soft,
            "spot": spot,
            "description": wrong_choice_text,
            "hand_label": _classify_current_hand(hand["cards"]),
            "starting_label": _classify_starting_hand(hand["cards"]),
            "dealer_upcard": dealer_up_rank,
            "dealer_upcard_normalized": _normalize_upcard(dealer_up_rank),
            "bet": int(hand.get("bet", 0)),
            "created_at": int(time.time()),
        }
        round_state["last_ev_feedback"] = feedback
        round_state.setdefault("decisions", []).append(feedback)
        return feedback

    def _record_insurance_decision(
        self,
        round_state: Dict[str, Any],
        accept: bool,
    ) -> Dict[str, Any]:
        """
        Evaluate Insurance decision against stationary 6-deck casino math:
        Taking insurance pays 2:1 when dealer has a 10-value hole card (p = 4/13)
        and loses 1x insurance bet otherwise (p = 9/13):
        EV = (4/13)*(+2) + (9/13)*(-1) = -1/13 = -7.69% of the insurance bet.
        """
        hand = round_state["hands"][0]
        player_ranks = [c["rank"] for c in hand["cards"]]
        dealer_up_rank = round_state["dealer"][0]["rank"]
        hand_score = score_cards(hand["cards"])
        hand_soft = is_soft_hand(hand["cards"])

        chosen_action = "accept_insurance" if accept else "decline_insurance"
        best_action = "decline_insurance"
        ins_ev_pct = round(((4 / 13) * 2.0 + (9 / 13) * (-1.0)) * 100, 2)  # -7.69%
        all_evs = {
            "decline_insurance": 0.0,
            "accept_insurance": ins_ev_pct,
        }
        chosen_ev_pct = all_evs[chosen_action]
        best_ev_pct = 0.0
        is_optimal = not accept
        ev_diff_pct = round(chosen_ev_pct - best_ev_pct, 2)

        explanation_fr = (
            "L'assurance a une espérance de gain négative (-7,69%) sans comptage : "
            "le croupier n'a un 10 caché que 4 fois sur 13 (30,8%) pour un gain de 2:1, "
            "soit une perte moyenne de 1 jeton tous les 13 jetons misés."
        )
        wrong_choice_text = (
            None
            if is_optimal
            else _format_wrong_choice_sentence(
                chosen_action=chosen_action,
                best_action=best_action,
                hand_cards=player_ranks,
                hand_score=hand_score,
                is_soft=hand_soft,
                dealer_upcard=dealer_up_rank,
            )
        )

        feedback: Dict[str, Any] = {
            "chosen_action": chosen_action,
            "chosen_ev_pct": chosen_ev_pct,
            "best_action": best_action,
            "best_ev_pct": best_ev_pct,
            "ev_diff_pct": ev_diff_pct,
            "is_optimal": is_optimal,
            "all_evs_pct": all_evs,
            "explanation": explanation_fr,
            "round_id": round_state.get("round_id"),
            "hand_cards": list(player_ranks),
            "hand_score": hand_score,
            "is_soft": hand_soft,
            "spot": "Insurance vs A",
            "description": wrong_choice_text,
            "hand_label": _classify_current_hand(hand["cards"]),
            "starting_label": _classify_starting_hand(hand["cards"]),
            "dealer_upcard": dealer_up_rank,
            "dealer_upcard_normalized": _normalize_upcard(dealer_up_rank),
            "bet": int(round_state.get("insurance_offer", 0)),
            "created_at": int(time.time()),
        }
        round_state["last_ev_feedback"] = feedback
        round_state.setdefault("decisions", []).append(feedback)
        return feedback

    def get_state(
        self, token: Optional[str], session_start: Optional[int] = None
    ) -> Tuple[PlayerRecord, Dict[str, Any]]:
        player = self.db.get_or_create_player(token)
        with self._lock_for(player.id):
            player = self.db.get_or_create_player(player.token)
            round_state = self.db.get_round_state(player.id)
            return player, self._build_client_payload(
                player, round_state, session_start=session_start
            )

    def update_profile(
        self,
        token: Optional[str],
        nickname: Optional[str] = None,
        rule_mode: Optional[str] = None,
        session_start: Optional[int] = None,
    ) -> Tuple[PlayerRecord, Dict[str, Any]]:
        player = self.db.get_or_create_player(token)
        with self._lock_for(player.id):
            player = self.db.get_or_create_player(player.token)
            round_state = self.db.get_round_state(player.id)

            if nickname is not None:
                cleaned = " ".join(nickname.strip().split())
                if not (2 <= len(cleaned) <= 20):
                    raise GameError(
                        "invalid_nickname",
                        "Le pseudo doit contenir entre 2 et 20 caractères.",
                    )
                player.nickname = cleaned

            if rule_mode is not None and rule_mode not in ALLOWED_RULE_MODES:
                raise GameError("invalid_rule_mode", "Mode de règles non supporté.")

            player.rule_mode = "casino"
            self.db.update_player(player)
            return player, self._build_client_payload(
                player, round_state, session_start=session_start
            )

    def claim_free_coins(
        self,
        token: Optional[str],
        kind: str = "auto",
        session_start: Optional[int] = None,
    ) -> Tuple[PlayerRecord, Dict[str, Any]]:
        player = self.db.get_or_create_player(token)
        with self._lock_for(player.id):
            player = self.db.get_or_create_player(player.token)
            round_state = self.db.get_round_state(player.id)
            if round_state and round_state["phase"] in ("playing", "insurance"):
                raise GameError(
                    "round_in_progress",
                    "Terminez la manche en cours avant de réclamer des jetons.",
                )

            now = int(time.time())
            granted = 0
            granted_kind = ""

            if kind in ("auto", "rescue") and player.coins < MIN_BET:
                granted = RESCUE_TARGET_COINS
                player.coins += granted
                player.refills_claimed += 1
                granted_kind = "rescue"
            elif kind in ("auto", "bonus"):
                remaining = self._bonus_cooldown_remaining(player, now)
                if remaining > 0:
                    raise GameError(
                        "bonus_cooldown",
                        f"Bonus disponible dans {remaining} secondes.",
                    )
                granted = BONUS_COINS
                player.coins += granted
                player.last_bonus_at = now
                player.refills_claimed += 1
                granted_kind = "bonus"
            else:
                raise GameError("invalid_refill_kind", "Demande de recharge invalide.")

            self.db.update_player(player)
            payload = self._build_client_payload(
                player, round_state, session_start=session_start
            )
            payload["coin_grant"] = {"amount": granted, "kind": granted_kind}
            return player, payload

    def deal(
        self,
        token: Optional[str],
        bet: Any,
        session_start: Optional[int] = None,
    ) -> Tuple[PlayerRecord, Dict[str, Any]]:
        player = self.db.get_or_create_player(token)
        with self._lock_for(player.id):
            player = self.db.get_or_create_player(player.token)
            existing = self.db.get_round_state(player.id)
            if existing and existing["phase"] in ("playing", "insurance"):
                raise GameError("round_in_progress", "Une manche est déjà en cours.")

            bet_amount = self._validate_bet(bet, player.coins)
            player.coins -= bet_amount

            deck = build_shuffled_deck()
            player_cards = [deck.pop(), deck.pop()]
            dealer_cards = [deck.pop(), deck.pop()]
            # Save the ordered remaining shoe (next card to draw is index 0) for EV Coach duel replay
            shoe_sequence = [dict(c) for c in reversed(deck)]

            p_score = score_cards(player_cards)
            d_score = score_cards(dealer_cards)
            dealer_upcard = dealer_cards[0]["rank"]
            insurance_offer = max(1, bet_amount // 2)

            hand = {
                "cards": player_cards,
                "initial_cards": [c["rank"] for c in player_cards],
                "bet": bet_amount,
                "status": "playing",
                "doubled": False,
                "is_split": False,
                "is_split_aces": False,
                "outcome": None,
                "payout": 0,
                "net": 0,
            }

            round_state: Dict[str, Any] = {
                "round_id": secrets.token_hex(8),
                "rule_mode": "casino",
                "phase": "playing",
                "deck": deck,
                "shoe_sequence": shoe_sequence,
                "initial_player_cards": [dict(c) for c in player_cards],
                "initial_dealer_cards": [dict(c) for c in dealer_cards],
                "dealer": dealer_cards,
                "dealer_initial_count": 2,
                "hands": [hand],
                "active_hand_index": 0,
                "initial_bet": bet_amount,
                "insurance_offer": 0,
                "insurance_bet": 0,
                "insurance_payout": 0,
                "insurance_outcome": None,
                "last_ev_feedback": None,
                "decisions": [],
            }

            history_entry: Optional[Dict[str, Any]] = None

            # Offer Insurance when dealer shows an Ace and player can afford half-bet
            if dealer_upcard == "A" and player.coins >= insurance_offer:
                round_state["phase"] = "insurance"
                round_state["insurance_offer"] = insurance_offer
            elif p_score == 21 or d_score == 21:
                history_entry = self._settle_natural_blackjack(
                    player, round_state, p_score == 21, d_score == 21
                )

            self.db.save_round_and_player(player, round_state, history_entry)
            return player, self._build_client_payload(
                player, round_state, session_start=session_start
            )

    def resolve_insurance(
        self,
        token: Optional[str],
        accept: bool,
        session_start: Optional[int] = None,
    ) -> Tuple[PlayerRecord, Dict[str, Any]]:
        player = self.db.get_or_create_player(token)
        with self._lock_for(player.id):
            player = self.db.get_or_create_player(player.token)
            round_state = self.db.get_round_state(player.id)
            if round_state is None or round_state["phase"] != "insurance":
                raise GameError(
                    "no_insurance_offer",
                    "Aucune assurance n'est proposée actuellement.",
                )

            offer = int(round_state.get("insurance_offer", 0))
            if accept and player.coins < offer:
                raise GameError(
                    "insufficient_coins",
                    "Jetons insuffisants pour prendre l'assurance.",
                )

            self._record_insurance_decision(round_state, accept)

            if accept:
                player.coins -= offer
                round_state["insurance_bet"] = offer
                player.total_wagered += offer

            p_score = score_cards(round_state["hands"][0]["cards"])
            d_score = score_cards(round_state["dealer"])
            history_entry: Optional[Dict[str, Any]] = None

            if d_score == 21:
                if accept and offer > 0:
                    ins_payout = offer * 3
                    round_state["insurance_payout"] = ins_payout
                    round_state["insurance_outcome"] = "win"
                    player.coins += ins_payout
                    player.total_won += ins_payout
                else:
                    round_state["insurance_outcome"] = "declined"

                history_entry = self._settle_natural_blackjack(
                    player, round_state, p_score == 21, True
                )
            else:
                if accept and offer > 0:
                    round_state["insurance_outcome"] = "lose"
                else:
                    round_state["insurance_outcome"] = "declined"

                if p_score == 21:
                    history_entry = self._settle_natural_blackjack(
                        player, round_state, True, False
                    )
                else:
                    round_state["phase"] = "playing"

            self.db.save_round_and_player(player, round_state, history_entry)
            return player, self._build_client_payload(
                player, round_state, session_start=session_start
            )

    def hit(
        self, token: Optional[str], session_start: Optional[int] = None
    ) -> Tuple[PlayerRecord, Dict[str, Any]]:
        player = self.db.get_or_create_player(token)
        with self._lock_for(player.id):
            player = self.db.get_or_create_player(player.token)
            round_state = self._require_active_round(player.id)
            hand = round_state["hands"][round_state["active_hand_index"]]

            # Evaluate EV decision BEFORE drawing
            self._record_decision(player, round_state, hand, "hit")

            hand["cards"].append(round_state["deck"].pop())
            score = score_cards(hand["cards"])

            if score > 21:
                hand["status"] = "busted"
            elif score == 21:
                hand["status"] = "stood"

            history_entry = self._advance_or_finish(player, round_state)
            self.db.save_round_and_player(player, round_state, history_entry)
            return player, self._build_client_payload(
                player, round_state, session_start=session_start
            )

    def stand(
        self, token: Optional[str], session_start: Optional[int] = None
    ) -> Tuple[PlayerRecord, Dict[str, Any]]:
        player = self.db.get_or_create_player(token)
        with self._lock_for(player.id):
            player = self.db.get_or_create_player(player.token)
            round_state = self._require_active_round(player.id)
            hand = round_state["hands"][round_state["active_hand_index"]]

            # Evaluate EV decision BEFORE standing
            self._record_decision(player, round_state, hand, "stand")

            hand["status"] = "stood"

            history_entry = self._advance_or_finish(player, round_state)
            self.db.save_round_and_player(player, round_state, history_entry)
            return player, self._build_client_payload(
                player, round_state, session_start=session_start
            )

    def double(
        self,
        token: Optional[str],
        double_face_down: bool = False,
        session_start: Optional[int] = None,
    ) -> Tuple[PlayerRecord, Dict[str, Any]]:
        player = self.db.get_or_create_player(token)
        with self._lock_for(player.id):
            player = self.db.get_or_create_player(player.token)
            round_state = self._require_active_round(player.id)
            hand = round_state["hands"][round_state["active_hand_index"]]

            if hand.get("is_split_aces"):
                raise GameError(
                    "cannot_double",
                    "Impossible de doubler sur un As séparé (règle casino).",
                )
            if len(hand["cards"]) != 2:
                raise GameError(
                    "cannot_double",
                    "Vous pouvez doubler uniquement pour recevoir votre 3e carte.",
                )
            if player.coins < hand["bet"]:
                raise GameError(
                    "insufficient_coins",
                    "Jetons insuffisants pour doubler la mise.",
                )

            # Evaluate EV decision BEFORE doubling
            self._record_decision(player, round_state, hand, "double")

            player.coins -= hand["bet"]
            hand["bet"] *= 2
            hand["doubled"] = True

            drawn_card = round_state["deck"].pop()
            drawn_card["is_double_card"] = True
            drawn_card["face_down"] = bool(double_face_down)
            hand["cards"].append(drawn_card)

            score = score_cards(hand["cards"])
            hand["status"] = "busted" if score > 21 else "stood"

            history_entry = self._advance_or_finish(player, round_state)
            self.db.save_round_and_player(player, round_state, history_entry)
            return player, self._build_client_payload(
                player, round_state, session_start=session_start
            )

    def split(
        self, token: Optional[str], session_start: Optional[int] = None
    ) -> Tuple[PlayerRecord, Dict[str, Any]]:
        player = self.db.get_or_create_player(token)
        with self._lock_for(player.id):
            player = self.db.get_or_create_player(player.token)
            round_state = self._require_active_round(player.id)

            active_idx = int(round_state["active_hand_index"])
            hand = round_state["hands"][active_idx]

            if len(round_state["hands"]) >= MAX_SPLIT_HANDS:
                raise GameError(
                    "cannot_split",
                    f"Maximum de {MAX_SPLIT_HANDS} mains atteint pour cette donne.",
                )
            if len(hand["cards"]) != 2 or (
                hand["cards"][0]["rank"] != hand["cards"][1]["rank"]
            ):
                raise GameError(
                    "cannot_split",
                    "Vous ne pouvez séparer qu'une paire identique.",
                )
            if hand.get("is_split_aces"):
                raise GameError(
                    "cannot_split",
                    "Impossible de re-séparer des As (règle casino).",
                )
            if player.coins < hand["bet"]:
                raise GameError(
                    "insufficient_coins",
                    "Jetons insuffisants pour séparer la paire.",
                )

            # Evaluate EV decision BEFORE splitting
            self._record_decision(player, round_state, hand, "split")

            base_bet = hand["bet"]
            player.coins -= base_bet

            first_card, second_card = hand["cards"][0], hand["cards"][1]
            is_ace_split = first_card["rank"] == "A"
            hand_one_cards = [first_card, round_state["deck"].pop()]
            hand_two_cards = [second_card, round_state["deck"].pop()]

            # Casino rule: split Aces receive strictly 1 card each and immediately stand
            h1_status = (
                "stood"
                if (is_ace_split or score_cards(hand_one_cards) >= 21)
                else "playing"
            )
            h2_status = (
                "stood"
                if (is_ace_split or score_cards(hand_two_cards) >= 21)
                else "playing"
            )

            new_hands = [
                {
                    "cards": hand_one_cards,
                    "initial_cards": [c["rank"] for c in hand_one_cards],
                    "bet": base_bet,
                    "status": h1_status,
                    "doubled": False,
                    "is_split": True,
                    "is_split_aces": is_ace_split,
                    "outcome": None,
                    "payout": 0,
                    "net": 0,
                },
                {
                    "cards": hand_two_cards,
                    "initial_cards": [c["rank"] for c in hand_two_cards],
                    "bet": base_bet,
                    "status": h2_status,
                    "doubled": False,
                    "is_split": True,
                    "is_split_aces": is_ace_split,
                    "outcome": None,
                    "payout": 0,
                    "net": 0,
                },
            ]
            round_state["hands"][active_idx : active_idx + 1] = new_hands
            round_state["active_hand_index"] = active_idx

            history_entry = self._advance_or_finish(player, round_state)
            self.db.save_round_and_player(player, round_state, history_entry)
            return player, self._build_client_payload(
                player, round_state, session_start=session_start
            )

    def _validate_bet(self, bet: Any, available_coins: int) -> int:
        if isinstance(bet, bool) or not isinstance(bet, int):
            raise GameError("invalid_bet", "La mise doit être un nombre entier.")
        if bet < MIN_BET:
            raise GameError("invalid_bet", f"La mise minimale est de {MIN_BET} jetons.")
        if bet > available_coins:
            raise GameError("insufficient_coins", "Jetons insuffisants pour cette mise.")
        return bet

    def _require_active_round(self, player_id: int) -> Dict[str, Any]:
        round_state = self.db.get_round_state(player_id)
        if round_state is None or round_state["phase"] != "playing":
            raise GameError("no_active_round", "Distribuez une nouvelle main d'abord.")
        return round_state

    def _advance_or_finish(
        self, player: PlayerRecord, round_state: Dict[str, Any]
    ) -> Optional[Dict[str, Any]]:
        hands = round_state["hands"]
        for idx in range(round_state["active_hand_index"], len(hands)):
            if hands[idx]["status"] == "playing":
                round_state["active_hand_index"] = idx
                return None
        return self._finish_round(player, round_state)

    def _simulate_ev_coach_round(
        self,
        initial_player_cards: List[Dict[str, Any]],
        initial_dealer_cards: List[Dict[str, Any]],
        shoe_sequence: List[Dict[str, Any]],
        base_bet: int,
    ) -> int:
        """
        Simulate the EV Coach in parallel on the exact same deal, remaining shoe sequence,
        initial bet, and game rules (hit, stand, double, split, 3:2 BJ, dealer to 17),
        always choosing the statistically optimal EV action—even if the human player
        stood early or busted on a hit. Returns the EV Coach's exact net coin outcome.
        """
        p_cards = [dict(c) for c in initial_player_cards]
        d_cards = [dict(c) for c in initial_dealer_cards]
        shoe = [dict(c) for c in shoe_sequence]
        draw_idx = 0

        def draw_card() -> Dict[str, Any]:
            nonlocal draw_idx
            if draw_idx < len(shoe):
                c = shoe[draw_idx]
                draw_idx += 1
                return c
            return {"rank": "10", "suit": "S"}

        p_score = score_cards(p_cards)
        d_score = score_cards(d_cards)

        # Natural Blackjack check (exact same 3:2 rules)
        if p_score == 21 or d_score == 21:
            if p_score == 21 and d_score == 21:
                return 0
            if p_score == 21:
                return _compute_blackjack_payout(base_bet) - base_bet
            return -base_bet

        dealer_up_rank = d_cards[0]["rank"]
        sim_hands: List[Dict[str, Any]] = [
            {"cards": p_cards, "bet": base_bet, "is_split": False, "is_split_aces": False}
        ]

        h_idx = 0
        while h_idx < len(sim_hands):
            hand = sim_hands[h_idx]
            if hand.get("is_split_aces"):
                h_idx += 1
                continue

            while True:
                sc = score_cards(hand["cards"])
                if sc >= 21:
                    break

                can_double = (len(hand["cards"]) == 2) and (not hand.get("is_split_aces"))
                can_split = (
                    len(sim_hands) < MAX_SPLIT_HANDS
                    and len(hand["cards"]) == 2
                    and hand["cards"][0]["rank"] == hand["cards"][1]["rank"]
                    and not hand.get("is_split_aces")
                )
                analysis = self.ev_analyzer.evaluate_actions(
                    player_ranks=[c["rank"] for c in hand["cards"]],
                    dealer_up_rank=dealer_up_rank,
                    can_double=can_double,
                    can_split=can_split,
                )
                best_act = analysis["best_action"]

                if best_act == "split" and can_split:
                    c1, c2 = hand["cards"][0], hand["cards"][1]
                    is_ace_split = c1["rank"] == "A"
                    split_pair = [
                        {
                            "cards": [c1, draw_card()],
                            "bet": base_bet,
                            "is_split": True,
                            "is_split_aces": is_ace_split,
                        },
                        {
                            "cards": [c2, draw_card()],
                            "bet": base_bet,
                            "is_split": True,
                            "is_split_aces": is_ace_split,
                        },
                    ]
                    sim_hands[h_idx : h_idx + 1] = split_pair
                    hand = sim_hands[h_idx]
                    if is_ace_split:
                        break
                    continue

                if best_act == "double" and can_double:
                    hand["bet"] *= 2
                    hand["cards"].append(draw_card())
                    break

                if best_act == "hit":
                    hand["cards"].append(draw_card())
                    continue

                # stand
                break

            h_idx += 1

        # Dealer draws to >= 17 from the remaining shoe if any simulated hand didn't bust
        if any(score_cards(h["cards"]) <= 21 for h in sim_hands):
            while score_cards(d_cards) < 17:
                d_cards.append(draw_card())

        final_d_score = score_cards(d_cards)
        coach_net = 0
        for h in sim_hands:
            sc = score_cards(h["cards"])
            b = h["bet"]
            if sc > 21:
                coach_net -= b
            elif final_d_score > 21 or sc > final_d_score:
                coach_net += b
            elif sc < final_d_score:
                coach_net -= b
        return coach_net

    def _optimal_ev_and_win_prob_for_start(
        self, initial_cards: List[str], dealer_up_rank: str
    ) -> Tuple[float, float]:
        if len(initial_cards) < 2:
            return 0.0, self.ev_analyzer.theoretical_table_win_rate_pct() / 100.0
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
        res = self.ev_analyzer.evaluate_actions(
            player_ranks=initial_cards[:2],
            dealer_up_rank=dealer_up_rank,
            can_double=True,
            can_split=(initial_cards[0] == initial_cards[1]),
        )
        return float(res["best_ev_pct"]) / 100.0, float(res["optimal_win_prob"])

    def _settle_natural_blackjack(
        self,
        player: PlayerRecord,
        round_state: Dict[str, Any],
        player_bj: bool,
        dealer_bj: bool,
    ) -> Dict[str, Any]:
        hand = round_state["hands"][0]
        bet = hand["bet"]
        ins_bet = int(round_state.get("insurance_bet", 0))
        ins_payout = int(round_state.get("insurance_payout", 0))
        ins_net = ins_payout - ins_bet

        if player_bj and dealer_bj:
            hand["status"] = "blackjack"
            hand["outcome"] = "push"
            payout = bet
        elif player_bj:
            hand["status"] = "blackjack"
            hand["outcome"] = "blackjack"
            payout = _compute_blackjack_payout(bet)
            player.blackjacks += 1
            player.hands_won += 1
        else:
            hand["status"] = "stood"
            hand["outcome"] = "lose"
            payout = 0

        hand["payout"] = payout
        hand["net"] = payout - bet
        player.coins += payout
        player.total_wagered += bet
        player.total_won += payout
        player.hands_played += 1

        total_bet = bet + ins_bet
        total_payout = payout + ins_payout
        total_net = total_payout - total_bet

        coach_round_net = self._simulate_ev_coach_round(
            initial_player_cards=round_state.get("initial_player_cards") or hand["cards"][:2],
            initial_dealer_cards=round_state.get("initial_dealer_cards") or round_state["dealer"][:2],
            shoe_sequence=round_state.get("shoe_sequence", []),
            base_bet=bet,
        )

        round_state["phase"] = "finished"
        round_state["deck"] = []
        raw_dealer_up = round_state["dealer"][0]["rank"]
        dealer_upcard = _normalize_upcard(raw_dealer_up)
        init_cards = [c["rank"] for c in hand["cards"][:2]]
        initial_label = _classify_starting_hand(hand["cards"][:2])
        opt_ev, opt_win_prob = self._optimal_ev_and_win_prob_for_start(
            init_cards, raw_dealer_up
        )

        return {
            "rule_mode": "casino",
            "total_bet": total_bet,
            "total_payout": total_payout,
            "net": total_net,
            "summary": [
                {
                    "outcome": hand["outcome"],
                    "score": score_cards(hand["cards"]),
                    "dealer_score": score_cards(round_state["dealer"]),
                    "dealer_upcard": dealer_upcard,
                    "initial_cards": init_cards,
                    "initial_label": initial_label,
                    "doubled": False,
                    "is_split": False,
                    "insurance_bet": ins_bet,
                    "insurance_net": ins_net,
                    "bet": bet,
                    "net": hand["net"],
                    "coach_round_net": coach_round_net,
                    "optimal_ev": round(opt_ev, 6),
                    "optimal_win_prob": round(opt_win_prob, 6),
                    "decisions": round_state.get("decisions", []),
                }
            ],
        }

    def _finish_round(
        self, player: PlayerRecord, round_state: Dict[str, Any]
    ) -> Dict[str, Any]:
        hands = round_state["hands"]
        dealer_cards = round_state["dealer"]
        ins_bet = int(round_state.get("insurance_bet", 0))
        ins_payout = int(round_state.get("insurance_payout", 0))
        ins_net = ins_payout - ins_bet
        initial_bet = int(round_state.get("initial_bet") or hands[0]["bet"])

        # Simulate EV Coach in parallel on the exact same deal & remaining shoe
        coach_round_net = self._simulate_ev_coach_round(
            initial_player_cards=round_state.get("initial_player_cards") or hands[0]["cards"][:2],
            initial_dealer_cards=round_state.get("initial_dealer_cards") or dealer_cards[:2],
            shoe_sequence=round_state.get("shoe_sequence", []),
            base_bet=initial_bet,
        )

        # Reveal any face-down doubled cards once player actions are complete
        for hand in hands:
            for card in hand["cards"]:
                if card.get("face_down"):
                    card["face_down"] = False

        has_live_hand = any(score_cards(h["cards"]) <= 21 for h in hands)
        if has_live_hand:
            while score_cards(dealer_cards) < 17:
                dealer_cards.append(round_state["deck"].pop())

        dealer_score = score_cards(dealer_cards)
        raw_dealer_up = dealer_cards[0]["rank"]
        dealer_upcard = _normalize_upcard(raw_dealer_up)
        total_bet = ins_bet
        total_payout = ins_payout
        summary = []

        for idx, hand in enumerate(hands):
            bet = hand["bet"]
            p_score = score_cards(hand["cards"])
            total_bet += bet

            if p_score > 21:
                outcome = "bust"
                payout = 0
            elif dealer_score > 21:
                outcome = "win"
                payout = 2 * bet
                player.hands_won += 1
            elif p_score > dealer_score:
                outcome = "win"
                payout = 2 * bet
                player.hands_won += 1
            elif p_score < dealer_score:
                outcome = "lose"
                payout = 0
            else:
                outcome = "push"
                payout = bet

            hand["outcome"] = outcome
            hand["payout"] = payout
            hand["net"] = payout - bet

            total_payout += payout
            player.hands_played += 1
            init_cards = hand.get("initial_cards") or [c["rank"] for c in hand["cards"][:2]]
            opt_ev, opt_win_prob = self._optimal_ev_and_win_prob_for_start(
                init_cards, raw_dealer_up
            )

            summary.append(
                {
                    "outcome": outcome,
                    "score": p_score,
                    "dealer_score": dealer_score,
                    "dealer_upcard": dealer_upcard,
                    "initial_cards": init_cards,
                    "initial_label": _classify_starting_hand(hand["cards"][:2]),
                    "doubled": bool(hand.get("doubled", False)),
                    "is_split": bool(hand.get("is_split", False)),
                    "insurance_bet": ins_bet if idx == 0 else 0,
                    "insurance_net": ins_net if idx == 0 else 0,
                    "bet": bet,
                    "net": hand["net"],
                    "coach_round_net": coach_round_net if idx == 0 else 0,
                    "optimal_ev": round(opt_ev, 6),
                    "optimal_win_prob": round(opt_win_prob, 6),
                    "decisions": round_state.get("decisions", []) if idx == 0 else [],
                }
            )

        player.coins += total_payout - ins_payout
        player.total_wagered += total_bet - ins_bet
        player.total_won += total_payout - ins_payout

        round_state["phase"] = "finished"
        round_state["deck"] = []

        return {
            "rule_mode": "casino",
            "total_bet": total_bet,
            "total_payout": total_payout,
            "net": total_payout - total_bet,
            "summary": summary,
        }

    def _compute_analytics(
        self, player: PlayerRecord, session_start: Optional[int] = None
    ) -> Dict[str, Any]:
        """Compute %-ranked loss breakdowns, EV Coach benchmark, and wrong choice history."""
        rows = self.db.get_recent_history(player.id, limit=None)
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

                upcard = h.get("dealer_upcard")
                init_cards = h.get("initial_cards") or []

                if (
                    "optimal_win_prob" in h
                    and h["optimal_win_prob"] is not None
                ):
                    optimal_win_probs.append(float(h["optimal_win_prob"]))
                elif upcard and len(init_cards) >= 2:
                    _, opt_wp = self._optimal_ev_and_win_prob_for_start(
                        init_cards, upcard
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
                        raw_up = str(dec.get("dealer_upcard") or upcard or "?")
                        spot_lbl, _ = _describe_spot(
                            dec_cards, dec_score, dec_soft, raw_up
                        )
                        description = dec.get("description") or _format_wrong_choice_sentence(
                            chosen_action=chosen_act,
                            best_action=best_act,
                            hand_cards=dec_cards,
                            hand_score=dec_score,
                            is_soft=dec_soft,
                            dealer_upcard=raw_up,
                        )
                        entry = {
                            "round_id": dec.get("round_id"),
                            "created_at": int(dec.get("created_at") or r_created),
                            "description": description,
                            "spot": dec.get("spot") or spot_lbl,
                            "chosen_action": chosen_act,
                            "best_action": best_act,
                            "chosen_ev_pct": float(dec.get("chosen_ev_pct", 0.0)),
                            "best_ev_pct": float(dec.get("best_ev_pct", 0.0)),
                            "ev_diff_pct": round(ev_diff, 2),
                            "ev_loss_pct": ev_loss_pct,
                            "hand_cards": dec_cards,
                            "hand_score": dec_score,
                            "dealer_upcard": _display_rank_short(raw_up),
                            "bet": int(dec.get("bet", h.get("bet", 0))),
                            "outcome": out,
                            "hand_net": net,
                        }
                        wrong_choice_entries.append(entry)

                        agg = top_wrong_map.get(description)
                        if agg is None:
                            agg = {
                                "description": description,
                                "spot": entry["spot"],
                                "chosen_action": chosen_act,
                                "best_action": best_act,
                                "count": 0,
                                "total_ev_loss_pct": 0.0,
                            }
                            top_wrong_map[description] = agg
                        agg["count"] += 1
                        agg["total_ev_loss_pct"] = round(
                            agg["total_ev_loss_pct"] + ev_loss_pct, 2
                        )

                if upcard:
                    ds = dealer_stats[upcard]
                    ds["played"] += 1
                    ds["net"] += net
                    if is_win:
                        ds["wins"] += 1
                    elif is_loss:
                        ds["losses"] += 1
                    else:
                        ds["pushes"] += 1

                init_lbl = h.get("initial_label")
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

                if upcard and init_lbl and init_lbl != "?":
                    ms = matchup_stats[(init_lbl, upcard)]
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
            key=lambda x: (-x["count"], -x["total_ev_loss_pct"], x["description"]),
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

        theoretical_table_wr = self.ev_analyzer.theoretical_table_win_rate_pct()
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

    @staticmethod
    def _bonus_cooldown_remaining(player: PlayerRecord, now: Optional[int] = None) -> int:
        if player.last_bonus_at == 0:
            return 0
        current = int(time.time()) if now is None else now
        elapsed = current - player.last_bonus_at
        return max(0, BONUS_COOLDOWN_SECONDS - elapsed)

    def _build_client_payload(
        self,
        player: PlayerRecord,
        round_state: Optional[Dict[str, Any]],
        session_start: Optional[int] = None,
    ) -> Dict[str, Any]:
        bonus_cooldown = self._bonus_cooldown_remaining(player)
        in_progress = bool(round_state and round_state["phase"] in ("playing", "insurance"))

        serialized_round = None
        if round_state is not None:
            phase = round_state["phase"]
            is_active_phase = phase in ("playing", "insurance")
            is_playing = phase == "playing"
            dealer_cards = round_state["dealer"]
            if is_active_phase:
                visible_dealer = [dealer_cards[0], {"rank": "?", "suit": "?"}]
                dealer_score = score_cards([dealer_cards[0]])
                dealer_soft = is_soft_hand([dealer_cards[0]])
            else:
                visible_dealer = dealer_cards
                dealer_score = score_cards(dealer_cards)
                dealer_soft = is_soft_hand(dealer_cards)

            hands_view = []
            for idx, hand in enumerate(round_state["hands"]):
                is_active = is_playing and idx == round_state["active_hand_index"]
                is_split_aces = bool(hand.get("is_split_aces", False))
                can_double = (
                    is_active
                    and not is_split_aces
                    and len(hand["cards"]) == 2
                    and player.coins >= hand["bet"]
                )
                can_split = (
                    is_active
                    and not is_split_aces
                    and len(round_state["hands"]) < MAX_SPLIT_HANDS
                    and len(hand["cards"]) == 2
                    and hand["cards"][0]["rank"] == hand["cards"][1]["rank"]
                    and player.coins >= hand["bet"]
                )

                visible_hand_cards: List[Dict[str, Any]] = []
                known_cards: List[Dict[str, Any]] = []
                has_hidden_card = False
                for c in hand["cards"]:
                    is_dbl_card = bool(c.get("is_double_card", False))
                    if is_active_phase and c.get("face_down"):
                        has_hidden_card = True
                        visible_hand_cards.append(
                            {
                                "rank": "?",
                                "suit": "?",
                                "is_double_card": is_dbl_card,
                                "face_down": True,
                            }
                        )
                    else:
                        known_cards.append(c)
                        visible_hand_cards.append(
                            {
                                "rank": c["rank"],
                                "suit": c["suit"],
                                "is_double_card": is_dbl_card,
                                "face_down": False,
                            }
                        )

                hands_view.append(
                    {
                        "cards": visible_hand_cards,
                        "score": score_cards(known_cards),
                        "soft": is_soft_hand(known_cards),
                        "has_hidden_card": has_hidden_card,
                        "bet": hand["bet"],
                        "status": hand["status"],
                        "doubled": hand["doubled"],
                        "is_split": hand["is_split"],
                        "outcome": hand["outcome"],
                        "payout": hand["payout"],
                        "net": hand["net"],
                        "is_active": is_active,
                        "can_hit": is_active,
                        "can_stand": is_active,
                        "can_double": can_double,
                        "can_split": can_split,
                    }
                )

            ins_bet = int(round_state.get("insurance_bet", 0))
            ins_payout = int(round_state.get("insurance_payout", 0))
            total_bet = sum(h["bet"] for h in round_state["hands"]) + ins_bet
            total_payout = sum(h["payout"] for h in round_state["hands"]) + ins_payout
            serialized_round = {
                "round_id": round_state["round_id"],
                "rule_mode": "casino",
                "phase": phase,
                "insurance": {
                    "offered": phase == "insurance",
                    "offer_cost": int(round_state.get("insurance_offer", 0)),
                    "bet": ins_bet,
                    "payout": ins_payout,
                    "outcome": round_state.get("insurance_outcome"),
                },
                "dealer": {
                    "cards": visible_dealer,
                    "score": dealer_score,
                    "soft": dealer_soft,
                    "hole_hidden": is_active_phase,
                    "initial_count": round_state.get("dealer_initial_count", 2),
                },
                "hands": hands_view,
                "active_hand_index": round_state["active_hand_index"],
                "total_bet": total_bet,
                "total_payout": total_payout,
                "net": total_payout - total_bet if not is_active_phase else 0,
                "last_ev_feedback": round_state.get("last_ev_feedback"),
            }

        win_rate = (
            round((player.hands_won / player.hands_played) * 100, 1)
            if player.hands_played > 0
            else 0.0
        )
        analytics = self._compute_analytics(player, session_start=session_start)

        return {
            "player": {
                "id": player.id,
                "token": player.token,
                "nickname": player.nickname,
                "coins": player.coins,
                "rule_mode": "casino",
                "stats": {
                    "total_wagered": player.total_wagered,
                    "total_won": player.total_won,
                    "hands_played": player.hands_played,
                    "hands_won": player.hands_won,
                    "blackjacks": player.blackjacks,
                    "win_rate": win_rate,
                    "refills_claimed": player.refills_claimed,
                },
            },
            "economy": {
                "min_bet": MIN_BET,
                "starting_coins": STARTING_COINS,
                "rescue_target": RESCUE_TARGET_COINS,
                "bonus_amount": BONUS_COINS,
                "can_rescue": (not in_progress) and player.coins < MIN_BET,
                "can_claim_bonus": (not in_progress) and bonus_cooldown == 0,
                "bonus_cooldown_seconds": bonus_cooldown,
            },
            "round": serialized_round,
            "analytics": analytics,
            "wrong_choice_history": analytics["wrong_choice_history"],
            "history": self.db.get_recent_history(player.id, limit=20),
            "leaderboard": self.db.get_leaderboard(),
        }
