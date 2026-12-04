"""Blackjack web engine and SQLite coin persistence backed by BlackJack.py."""

from dataclasses import dataclass
import json
from pathlib import Path
import secrets
import sqlite3
import threading
import time
from typing import Any, Dict, List, Optional, Tuple

from BlackJack import calculer_score, cartes

SUITS: Tuple[str, ...] = ("S", "H", "D", "C")
MIN_BET = 5
STARTING_COINS = 1000
RESCUE_TARGET_COINS = 1000
BONUS_COINS = 250
BONUS_COOLDOWN_SECONDS = 900  # 15 minutes
ALLOWED_RULE_MODES = ("casino", "classic")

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


def build_shuffled_deck() -> List[Dict[str, str]]:
    """Build and shuffle a 52-card deck using ranks from BlackJack.py."""
    deck = [{"rank": rank, "suit": suit} for suit in SUITS for rank in UNIQUE_RANKS]
    _RNG.shuffle(deck)
    return deck


def score_cards(cards: List[Dict[str, str]]) -> int:
    """Delegate hand scoring directly to BlackJack.calculer_score."""
    return calculer_score([card["rank"] for card in cards])


def is_soft_hand(cards: List[Dict[str, str]]) -> bool:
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
            rule_mode=row["rule_mode"],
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
                    rule_mode = ?,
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
                    player.rule_mode,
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
                        history_entry["rule_mode"],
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
                    rule_mode = ?,
                    refills_claimed = ?,
                    last_bonus_at = ?,
                    updated_at = ?
                WHERE id = ?
                """,
                (
                    player.nickname,
                    player.coins,
                    player.rule_mode,
                    player.refills_claimed,
                    player.last_bonus_at,
                    now,
                    player.id,
                ),
            )

    def get_recent_history(self, player_id: int, limit: int = 12) -> List[Dict[str, Any]]:
        with self._lock:
            rows = self._conn.execute(
                """
                SELECT id, rule_mode, total_bet, total_payout, net, summary_json, created_at
                FROM round_history
                WHERE player_id = ?
                ORDER BY id DESC
                LIMIT ?
                """,
                (player_id, limit),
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
    """Server-authoritative Blackjack game service with free-coin economy."""

    def __init__(self, db: BlackjackDatabase) -> None:
        self.db = db
        self._player_locks: Dict[int, threading.Lock] = {}
        self._locks_guard = threading.Lock()

    def _lock_for(self, player_id: int) -> threading.Lock:
        with self._locks_guard:
            lock = self._player_locks.get(player_id)
            if lock is None:
                lock = threading.Lock()
                self._player_locks[player_id] = lock
            return lock

    def get_state(self, token: Optional[str]) -> Tuple[PlayerRecord, Dict[str, Any]]:
        player = self.db.get_or_create_player(token)
        with self._lock_for(player.id):
            player = self.db.get_or_create_player(player.token)
            round_state = self.db.get_round_state(player.id)
            return player, self._build_client_payload(player, round_state)

    def update_profile(
        self,
        token: Optional[str],
        nickname: Optional[str] = None,
        rule_mode: Optional[str] = None,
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
                        "Nickname must be between 2 and 20 characters.",
                    )
                player.nickname = cleaned

            if rule_mode is not None:
                if rule_mode not in ALLOWED_RULE_MODES:
                    raise GameError("invalid_rule_mode", "Unsupported rule mode.")
                if round_state and round_state["phase"] == "playing":
                    raise GameError(
                        "round_in_progress",
                        "Finish the current hand before changing rules.",
                    )
                player.rule_mode = rule_mode

            self.db.update_player(player)
            return player, self._build_client_payload(player, round_state)

    def claim_free_coins(
        self, token: Optional[str], kind: str = "auto"
    ) -> Tuple[PlayerRecord, Dict[str, Any]]:
        player = self.db.get_or_create_player(token)
        with self._lock_for(player.id):
            player = self.db.get_or_create_player(player.token)
            round_state = self.db.get_round_state(player.id)
            if round_state and round_state["phase"] == "playing":
                raise GameError(
                    "round_in_progress",
                    "Finish the current hand before claiming free coins.",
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
                        f"Free bonus available in {remaining} seconds.",
                    )
                granted = BONUS_COINS
                player.coins += granted
                player.last_bonus_at = now
                player.refills_claimed += 1
                granted_kind = "bonus"
            else:
                raise GameError("invalid_refill_kind", "Invalid coin refill request.")

            self.db.update_player(player)
            payload = self._build_client_payload(player, round_state)
            payload["coin_grant"] = {"amount": granted, "kind": granted_kind}
            return player, payload

    def deal(self, token: Optional[str], bet: Any) -> Tuple[PlayerRecord, Dict[str, Any]]:
        player = self.db.get_or_create_player(token)
        with self._lock_for(player.id):
            player = self.db.get_or_create_player(player.token)
            existing = self.db.get_round_state(player.id)
            if existing and existing["phase"] == "playing":
                raise GameError("round_in_progress", "Current hand is still active.")

            bet_amount = self._validate_bet(bet, player.coins)
            player.coins -= bet_amount

            deck = build_shuffled_deck()
            player_cards = [deck.pop(), deck.pop()]
            dealer_cards = [deck.pop(), deck.pop()]

            p_score = score_cards(player_cards)
            d_score = score_cards(dealer_cards)

            hand = {
                "cards": player_cards,
                "bet": bet_amount,
                "status": "playing",
                "doubled": False,
                "is_split": False,
                "outcome": None,
                "payout": 0,
                "net": 0,
            }

            round_state: Dict[str, Any] = {
                "round_id": secrets.token_hex(8),
                "rule_mode": player.rule_mode,
                "phase": "playing",
                "deck": deck,
                "dealer": dealer_cards,
                "dealer_initial_count": 2,
                "hands": [hand],
                "active_hand_index": 0,
                "initial_bet": bet_amount,
            }

            history_entry: Optional[Dict[str, Any]] = None

            if player.rule_mode == "casino" and (p_score == 21 or d_score == 21):
                history_entry = self._settle_natural_blackjack(
                    player, round_state, p_score == 21, d_score == 21
                )
            elif p_score >= 21:
                # Classic BlackJack.py mode (or impossible >21 on 2 cards): auto-stand at 21.
                hand["status"] = "stood"
                history_entry = self._finish_round(player, round_state)

            self.db.save_round_and_player(player, round_state, history_entry)
            return player, self._build_client_payload(player, round_state)

    def hit(self, token: Optional[str]) -> Tuple[PlayerRecord, Dict[str, Any]]:
        player = self.db.get_or_create_player(token)
        with self._lock_for(player.id):
            player = self.db.get_or_create_player(player.token)
            round_state = self._require_active_round(player.id)
            hand = round_state["hands"][round_state["active_hand_index"]]

            hand["cards"].append(round_state["deck"].pop())
            score = score_cards(hand["cards"])

            if score > 21:
                hand["status"] = "busted"
            elif score == 21:
                hand["status"] = "stood"

            history_entry = self._advance_or_finish(player, round_state)
            self.db.save_round_and_player(player, round_state, history_entry)
            return player, self._build_client_payload(player, round_state)

    def stand(self, token: Optional[str]) -> Tuple[PlayerRecord, Dict[str, Any]]:
        player = self.db.get_or_create_player(token)
        with self._lock_for(player.id):
            player = self.db.get_or_create_player(player.token)
            round_state = self._require_active_round(player.id)
            hand = round_state["hands"][round_state["active_hand_index"]]
            hand["status"] = "stood"

            history_entry = self._advance_or_finish(player, round_state)
            self.db.save_round_and_player(player, round_state, history_entry)
            return player, self._build_client_payload(player, round_state)

    def double(self, token: Optional[str]) -> Tuple[PlayerRecord, Dict[str, Any]]:
        player = self.db.get_or_create_player(token)
        with self._lock_for(player.id):
            player = self.db.get_or_create_player(player.token)
            round_state = self._require_active_round(player.id)
            hand = round_state["hands"][round_state["active_hand_index"]]

            if len(hand["cards"]) != 2:
                raise GameError(
                    "cannot_double",
                    "Double down is only allowed on your first two cards.",
                )
            if player.coins < hand["bet"]:
                raise GameError(
                    "insufficient_coins",
                    "Not enough coins to double your bet.",
                )

            player.coins -= hand["bet"]
            hand["bet"] *= 2
            hand["doubled"] = True
            hand["cards"].append(round_state["deck"].pop())

            score = score_cards(hand["cards"])
            hand["status"] = "busted" if score > 21 else "stood"

            history_entry = self._advance_or_finish(player, round_state)
            self.db.save_round_and_player(player, round_state, history_entry)
            return player, self._build_client_payload(player, round_state)

    def split(self, token: Optional[str]) -> Tuple[PlayerRecord, Dict[str, Any]]:
        player = self.db.get_or_create_player(token)
        with self._lock_for(player.id):
            player = self.db.get_or_create_player(player.token)
            round_state = self._require_active_round(player.id)

            if len(round_state["hands"]) != 1:
                raise GameError("cannot_split", "Only one split per round is allowed.")
            hand = round_state["hands"][0]
            if len(hand["cards"]) != 2 or (
                hand["cards"][0]["rank"] != hand["cards"][1]["rank"]
            ):
                raise GameError("cannot_split", "You can only split a matching pair.")
            if player.coins < hand["bet"]:
                raise GameError(
                    "insufficient_coins",
                    "Not enough coins to match the bet for a split.",
                )

            base_bet = hand["bet"]
            player.coins -= base_bet

            first_card, second_card = hand["cards"][0], hand["cards"][1]
            hand_one_cards = [first_card, round_state["deck"].pop()]
            hand_two_cards = [second_card, round_state["deck"].pop()]

            round_state["hands"] = [
                {
                    "cards": hand_one_cards,
                    "bet": base_bet,
                    "status": "stood" if score_cards(hand_one_cards) >= 21 else "playing",
                    "doubled": False,
                    "is_split": True,
                    "outcome": None,
                    "payout": 0,
                    "net": 0,
                },
                {
                    "cards": hand_two_cards,
                    "bet": base_bet,
                    "status": "stood" if score_cards(hand_two_cards) >= 21 else "playing",
                    "doubled": False,
                    "is_split": True,
                    "outcome": None,
                    "payout": 0,
                    "net": 0,
                },
            ]
            round_state["active_hand_index"] = 0

            history_entry = self._advance_or_finish(player, round_state)
            self.db.save_round_and_player(player, round_state, history_entry)
            return player, self._build_client_payload(player, round_state)

    def _validate_bet(self, bet: Any, available_coins: int) -> int:
        if isinstance(bet, bool) or not isinstance(bet, int):
            raise GameError("invalid_bet", "Bet must be a whole number of coins.")
        if bet < MIN_BET:
            raise GameError("invalid_bet", f"Minimum bet is {MIN_BET} coins.")
        if bet > available_coins:
            raise GameError("insufficient_coins", "Not enough free coins for that bet.")
        return bet

    def _require_active_round(self, player_id: int) -> Dict[str, Any]:
        round_state = self.db.get_round_state(player_id)
        if round_state is None or round_state["phase"] != "playing":
            raise GameError("no_active_round", "Deal a new hand first.")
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

    def _settle_natural_blackjack(
        self,
        player: PlayerRecord,
        round_state: Dict[str, Any],
        player_bj: bool,
        dealer_bj: bool,
    ) -> Dict[str, Any]:
        hand = round_state["hands"][0]
        bet = hand["bet"]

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

        round_state["phase"] = "finished"
        round_state["deck"] = []
        return {
            "rule_mode": round_state["rule_mode"],
            "total_bet": bet,
            "total_payout": payout,
            "net": payout - bet,
            "summary": [
                {
                    "outcome": hand["outcome"],
                    "score": score_cards(hand["cards"]),
                    "dealer_score": score_cards(round_state["dealer"]),
                    "bet": bet,
                    "net": hand["net"],
                }
            ],
        }

    def _finish_round(
        self, player: PlayerRecord, round_state: Dict[str, Any]
    ) -> Dict[str, Any]:
        hands = round_state["hands"]
        dealer_cards = round_state["dealer"]

        # Match BlackJack.py: dealer only draws if at least one player hand <= 21.
        has_live_hand = any(score_cards(h["cards"]) <= 21 for h in hands)
        if has_live_hand:
            while score_cards(dealer_cards) < 17:
                dealer_cards.append(round_state["deck"].pop())

        dealer_score = score_cards(dealer_cards)
        total_bet = 0
        total_payout = 0
        summary = []

        for hand in hands:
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
            summary.append(
                {
                    "outcome": outcome,
                    "score": p_score,
                    "dealer_score": dealer_score,
                    "bet": bet,
                    "net": hand["net"],
                }
            )

        player.coins += total_payout
        player.total_wagered += total_bet
        player.total_won += total_payout

        round_state["phase"] = "finished"
        round_state["deck"] = []

        return {
            "rule_mode": round_state["rule_mode"],
            "total_bet": total_bet,
            "total_payout": total_payout,
            "net": total_payout - total_bet,
            "summary": summary,
        }

    @staticmethod
    def _bonus_cooldown_remaining(player: PlayerRecord, now: Optional[int] = None) -> int:
        if player.last_bonus_at == 0:
            return 0
        current = int(time.time()) if now is None else now
        elapsed = current - player.last_bonus_at
        return max(0, BONUS_COOLDOWN_SECONDS - elapsed)

    def _build_client_payload(
        self, player: PlayerRecord, round_state: Optional[Dict[str, Any]]
    ) -> Dict[str, Any]:
        bonus_cooldown = self._bonus_cooldown_remaining(player)
        in_progress = bool(round_state and round_state["phase"] == "playing")

        serialized_round = None
        if round_state is not None:
            is_playing = round_state["phase"] == "playing"
            dealer_cards = round_state["dealer"]
            if is_playing:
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
                can_double = (
                    is_active
                    and len(hand["cards"]) == 2
                    and player.coins >= hand["bet"]
                )
                can_split = (
                    is_active
                    and len(round_state["hands"]) == 1
                    and len(hand["cards"]) == 2
                    and hand["cards"][0]["rank"] == hand["cards"][1]["rank"]
                    and player.coins >= hand["bet"]
                )
                hands_view.append(
                    {
                        "cards": hand["cards"],
                        "score": score_cards(hand["cards"]),
                        "soft": is_soft_hand(hand["cards"]),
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

            total_bet = sum(h["bet"] for h in round_state["hands"])
            total_payout = sum(h["payout"] for h in round_state["hands"])
            serialized_round = {
                "round_id": round_state["round_id"],
                "rule_mode": round_state["rule_mode"],
                "phase": round_state["phase"],
                "dealer": {
                    "cards": visible_dealer,
                    "score": dealer_score,
                    "soft": dealer_soft,
                    "hole_hidden": is_playing,
                    "initial_count": round_state.get("dealer_initial_count", 2),
                },
                "hands": hands_view,
                "active_hand_index": round_state["active_hand_index"],
                "total_bet": total_bet,
                "total_payout": total_payout,
                "net": total_payout - total_bet if not is_playing else 0,
            }

        win_rate = (
            round((player.hands_won / player.hands_played) * 100, 1)
            if player.hands_played > 0
            else 0.0
        )

        return {
            "player": {
                "id": player.id,
                "token": player.token,
                "nickname": player.nickname,
                "coins": player.coins,
                "rule_mode": player.rule_mode,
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
            "history": self.db.get_recent_history(player.id),
            "leaderboard": self.db.get_leaderboard(),
        }
