"""Blackjack web engine, SQLite persistence, and detailed hand analytics."""

from collections import defaultdict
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


def _normalize_upcard(rank: str) -> str:
    """Normalize dealer upcard rank for analytics grouping."""
    if rank in ("10", "V", "D", "R"):
        return "10 / Figure"
    if rank == "A":
        return "As"
    return rank


def _classify_starting_hand(cards: List[Dict[str, str]]) -> str:
    """Classify a player's 2-card starting hand for analytics."""
    if len(cards) < 2:
        return "?"
    r1, r2 = cards[0]["rank"], cards[1]["rank"]
    if r1 == r2:
        pair_name = "As" if r1 == "A" else ("10 / Figure" if r1 in ("10", "V", "D", "R") else r1)
        return f"Paire de {pair_name}"
    score = score_cards(cards[:2])
    if is_soft_hand(cards[:2]):
        return f"{score} souple"
    return f"{score} dur"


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

    def get_recent_history(self, player_id: int, limit: int = 20) -> List[Dict[str, Any]]:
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
    """Server-authoritative Blackjack game service with free-coin economy & analytics."""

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
                        "Le pseudo doit contenir entre 2 et 20 caractères.",
                    )
                player.nickname = cleaned

            if rule_mode is not None and rule_mode not in ALLOWED_RULE_MODES:
                raise GameError("invalid_rule_mode", "Mode de règles non supporté.")

            player.rule_mode = "casino"
            self.db.update_player(player)
            return player, self._build_client_payload(player, round_state)

    def claim_free_coins(
        self, token: Optional[str], kind: str = "auto"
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
            payload = self._build_client_payload(player, round_state)
            payload["coin_grant"] = {"amount": granted, "kind": granted_kind}
            return player, payload

    def deal(self, token: Optional[str], bet: Any) -> Tuple[PlayerRecord, Dict[str, Any]]:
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
                "outcome": None,
                "payout": 0,
                "net": 0,
            }

            round_state: Dict[str, Any] = {
                "round_id": secrets.token_hex(8),
                "rule_mode": "casino",
                "phase": "playing",
                "deck": deck,
                "dealer": dealer_cards,
                "dealer_initial_count": 2,
                "hands": [hand],
                "active_hand_index": 0,
                "initial_bet": bet_amount,
                "insurance_offer": 0,
                "insurance_bet": 0,
                "insurance_payout": 0,
                "insurance_outcome": None,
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
            return player, self._build_client_payload(player, round_state)

    def resolve_insurance(
        self, token: Optional[str], accept: bool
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
            if accept:
                if player.coins < offer:
                    raise GameError(
                        "insufficient_coins",
                        "Jetons insuffisants pour prendre l'assurance.",
                    )
                player.coins -= offer
                round_state["insurance_bet"] = offer
                player.total_wagered += offer

            p_score = score_cards(round_state["hands"][0]["cards"])
            d_score = score_cards(round_state["dealer"])
            history_entry: Optional[Dict[str, Any]] = None

            if d_score == 21:
                # Dealer has natural Blackjack -> Insurance pays 2:1 (3x total returned)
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
                # Dealer does not have Blackjack -> Insurance bet is lost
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

            # Allowed strictly when the hand has 2 cards (so the drawn card is the 3rd card),
            # both on regular hands and on split hands (Double After Split).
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
                raise GameError("cannot_split", "Un seul split par manche est autorisé.")
            hand = round_state["hands"][0]
            if len(hand["cards"]) != 2 or (
                hand["cards"][0]["rank"] != hand["cards"][1]["rank"]
            ):
                raise GameError(
                    "cannot_split",
                    "Vous ne pouvez séparer qu'une paire identique.",
                )
            if player.coins < hand["bet"]:
                raise GameError(
                    "insufficient_coins",
                    "Jetons insuffisants pour séparer la paire.",
                )

            base_bet = hand["bet"]
            player.coins -= base_bet

            first_card, second_card = hand["cards"][0], hand["cards"][1]
            hand_one_cards = [first_card, round_state["deck"].pop()]
            hand_two_cards = [second_card, round_state["deck"].pop()]

            round_state["hands"] = [
                {
                    "cards": hand_one_cards,
                    "initial_cards": [c["rank"] for c in hand_one_cards],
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
                    "initial_cards": [c["rank"] for c in hand_two_cards],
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

        round_state["phase"] = "finished"
        round_state["deck"] = []
        dealer_upcard = _normalize_upcard(round_state["dealer"][0]["rank"])
        initial_label = _classify_starting_hand(hand["cards"][:2])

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
                    "initial_cards": [c["rank"] for c in hand["cards"][:2]],
                    "initial_label": initial_label,
                    "doubled": False,
                    "is_split": False,
                    "insurance_bet": ins_bet,
                    "insurance_net": ins_net,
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
        ins_bet = int(round_state.get("insurance_bet", 0))
        ins_payout = int(round_state.get("insurance_payout", 0))
        ins_net = ins_payout - ins_bet

        has_live_hand = any(score_cards(h["cards"]) <= 21 for h in hands)
        if has_live_hand:
            while score_cards(dealer_cards) < 17:
                dealer_cards.append(round_state["deck"].pop())

        dealer_score = score_cards(dealer_cards)
        dealer_upcard = _normalize_upcard(dealer_cards[0]["rank"])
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
                }
            )

        player.coins += (total_payout - ins_payout)
        player.total_wagered += (total_bet - ins_bet)
        player.total_won += (total_payout - ins_payout)

        round_state["phase"] = "finished"
        round_state["deck"] = []

        return {
            "rule_mode": "casino",
            "total_bet": total_bet,
            "total_payout": total_payout,
            "net": total_payout - total_bet,
            "summary": summary,
        }

    def _compute_analytics(self, player: PlayerRecord) -> Dict[str, Any]:
        """Compute detailed loss/win breakdowns by dealer upcard, starting hand, and action."""
        rows = self.db.get_recent_history(player.id, limit=500)
        # Rows come newest-first; reverse for chronological streak computation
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
        worst_dealer.sort(key=lambda x: (-x["losses"], -x["loss_rate"], x["net"]))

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
        worst_hands.sort(key=lambda x: (-x["losses"], -x["loss_rate"], x["net"]))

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
        worst_matchups.sort(key=lambda x: (-x["losses"], -x["loss_rate"], x["net"]))

        net_balance = player.total_won - player.total_wagered
        roi = round((net_balance / player.total_wagered) * 100, 1) if player.total_wagered > 0 else 0.0
        avg_bet = round(player.total_wagered / total_hands, 1) if total_hands > 0 else 0.0
        bust_rate = round((busts / total_hands) * 100, 1) if total_hands > 0 else 0.0
        loss_rate_global = round((losses / total_hands) * 100, 1) if total_hands > 0 else 0.0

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
        self, player: PlayerRecord, round_state: Optional[Dict[str, Any]]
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
                # Double allowed on 2 cards (drawing the 3rd card), including after a Split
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
            "analytics": self._compute_analytics(player),
            "history": self.db.get_recent_history(player.id, limit=20),
            "leaderboard": self.db.get_leaderboard(),
        }