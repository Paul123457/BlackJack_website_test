"""Online multiplayer Blackjack tables (public + private rooms) with timed phases."""

from dataclasses import dataclass, field
import secrets
import threading
import time
from typing import Any, Dict, List, Optional, Tuple

from analytics import (
    classify_current_hand_code,
    classify_starting_hand_code,
    normalize_upcard_code,
)
from blackjack_engine import (
    GameError,
    MAX_SPLIT_HANDS,
    MIN_BET,
    _compute_blackjack_payout,
    build_shuffled_deck,
    is_soft_hand,
    score_cards,
)
from database import BlackjackDatabase, PlayerRecord
from ev_analyzer import ActionEVAnalyzer

MAX_SEATS = 5
PUBLIC_TABLE_ID = "PUBLIC"

BETTING_SECONDS = 8.0
INSURANCE_SECONDS = 6.0
ACTION_SECONDS = 6.0
FINISHED_PAUSE_SECONDS = 3.0
DISCONNECT_TIMEOUT_SECONDS = 10.0
SERVER_GRACE_SECONDS = 0.5
MAX_IDLE_ROUNDS = 2
MAX_PRIVATE_TABLES = 200


@dataclass
class TableSeat:
    """Represents a player seated at a multiplayer Blackjack table."""

    seat_index: int
    player_id: int
    nickname: str
    coins: int
    staged_bet: int = 0
    idle_rounds: int = 0
    last_seen_mono: float = field(default_factory=time.monotonic)


@dataclass
class MultiplayerTable:
    """Shared multiplayer Blackjack table state."""

    table_id: str
    is_private: bool
    seats: List[Optional[TableSeat]] = field(default_factory=lambda: [None] * MAX_SEATS)
    phase: str = "idle"  # idle | betting | insurance | playing | finished
    phase_started_at: Optional[float] = None
    phase_ends_at: Optional[float] = None
    turn_started_at: Optional[float] = None
    turn_expires_at: Optional[float] = None
    round_state: Optional[Dict[str, Any]] = None
    lock: threading.RLock = field(default_factory=threading.RLock)
    empty_since_mono: Optional[float] = field(default_factory=time.monotonic)


class MultiplayerManager:
    """Manages the public table and private rooms with synchronized server timers."""

    def __init__(self, db: BlackjackDatabase) -> None:
        self.db = db
        self.ev_analyzer = ActionEVAnalyzer(hit_soft_17=False, double_after_split=True)
        self._guard = threading.RLock()
        self._public_table = MultiplayerTable(table_id=PUBLIC_TABLE_ID, is_private=False)
        self._private_tables: Dict[str, MultiplayerTable] = {}
        self._player_table_map: Dict[int, str] = {}

    def _normalize_table_id(self, raw_id: Optional[str]) -> str:
        if not raw_id:
            return PUBLIC_TABLE_ID
        cleaned = "".join(ch for ch in str(raw_id).strip().upper() if ch.isalnum())
        return cleaned or PUBLIC_TABLE_ID

    def _get_table(self, table_id: Optional[str]) -> MultiplayerTable:
        tid = self._normalize_table_id(table_id)
        if tid == PUBLIC_TABLE_ID:
            return self._public_table
        with self._guard:
            table = self._private_tables.get(tid)
            if table is None:
                raise GameError("table_not_found", "Private room not found.", 404)
            return table

    def _create_private_table(self) -> MultiplayerTable:
        now = time.monotonic()
        with self._guard:
            # Prune stale empty private rooms if needed
            if len(self._private_tables) >= MAX_PRIVATE_TABLES:
                for code, tbl in list(self._private_tables.items()):
                    if (
                        all(s is None for s in tbl.seats)
                        and tbl.empty_since_mono is not None
                        and (now - tbl.empty_since_mono) > 120.0
                    ):
                        del self._private_tables[code]
                if len(self._private_tables) >= MAX_PRIVATE_TABLES:
                    raise GameError(
                        "too_many_rooms",
                        "Maximum active private rooms reached. Try again shortly.",
                        503,
                    )

            alphabet = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"
            while True:
                code = "".join(secrets.choice(alphabet) for _ in range(6))
                if code != PUBLIC_TABLE_ID and code not in self._private_tables:
                    break
            table = MultiplayerTable(table_id=code, is_private=True)
            self._private_tables[code] = table
            return table

    def _remove_player_from_other_tables(self, player_id: int, keep_table_id: str) -> None:
        with self._guard:
            prev_tid = self._player_table_map.get(player_id)
        if prev_tid and prev_tid != keep_table_id:
            try:
                prev_table = self._get_table(prev_tid)
                with prev_table.lock:
                    self._remove_seat_locked(prev_table, player_id, time.monotonic())
            except GameError:
                pass

    def join_table(
        self,
        token: Optional[str],
        table_id: Optional[str] = None,
        create_private: bool = False,
    ) -> Tuple[PlayerRecord, Dict[str, Any]]:
        player = self.db.get_or_create_player(token)
        if create_private:
            table = self._create_private_table()
        else:
            table = self._get_table(table_id)

        self._remove_player_from_other_tables(player.id, table.table_id)
        now = time.monotonic()

        with table.lock:
            self._advance_table_locked(table, now)
            existing_seat = self._find_seat_by_player(table, player.id)
            if existing_seat is not None:
                existing_seat.last_seen_mono = now
                existing_seat.nickname = player.nickname
                existing_seat.coins = player.coins
            else:
                free_idx = next(
                    (idx for idx, s in enumerate(table.seats) if s is None), None
                )
                if free_idx is None:
                    raise GameError(
                        "table_full",
                        "This table is full (5/5 seats).",
                        409,
                    )
                default_bet = MIN_BET if player.coins >= MIN_BET else 0
                table.seats[free_idx] = TableSeat(
                    seat_index=free_idx,
                    player_id=player.id,
                    nickname=player.nickname,
                    coins=player.coins,
                    staged_bet=default_bet,
                    last_seen_mono=now,
                )
                table.empty_since_mono = None
                with self._guard:
                    self._player_table_map[player.id] = table.table_id

            self._advance_table_locked(table, now)
            return player, self._serialize_table_locked(table, player.id, now)

    def leave_table(
        self, token: Optional[str], table_id: Optional[str] = None
    ) -> Dict[str, Any]:
        player = self.db.get_player_by_token(token)
        if player is None:
            return {"ok": True}

        with self._guard:
            mapped_tid = self._player_table_map.get(player.id)
        target_tid = self._normalize_table_id(table_id) if table_id else mapped_tid
        if not target_tid:
            return {"ok": True}

        try:
            table = self._get_table(target_tid)
        except GameError:
            with self._guard:
                self._player_table_map.pop(player.id, None)
            return {"ok": True}

        now = time.monotonic()
        with table.lock:
            self._remove_seat_locked(table, player.id, now)
            self._advance_table_locked(table, now)
        return {"ok": True}

    def get_table_state(
        self, token: Optional[str], table_id: Optional[str] = None
    ) -> Tuple[Optional[PlayerRecord], Dict[str, Any]]:
        player = self.db.get_player_by_token(token)
        tid = table_id
        if not tid and player is not None:
            with self._guard:
                tid = self._player_table_map.get(player.id)
        table = self._get_table(tid)
        now = time.monotonic()

        with table.lock:
            if player is not None:
                seat = self._find_seat_by_player(table, player.id)
                if seat is not None:
                    seat.last_seen_mono = now
                    refreshed = self.db.get_player_by_id(player.id)
                    if refreshed is not None:
                        player = refreshed
                        seat.nickname = refreshed.nickname
                        seat.coins = refreshed.coins
            self._advance_table_locked(table, now)
            payload = self._serialize_table_locked(
                table, player.id if player is not None else None, now
            )
            return player, payload

    def place_bet(
        self, token: Optional[str], table_id: Optional[str], bet: Any
    ) -> Tuple[PlayerRecord, Dict[str, Any]]:
        player = self.db.get_or_create_player(token)
        table = self._get_table(table_id)
        now = time.monotonic()

        with table.lock:
            self._advance_table_locked(table, now)
            seat = self._require_seat(table, player.id, now)
            if table.phase != "betting":
                raise GameError(
                    "betting_closed",
                    "Betting is closed while a hand is in progress.",
                )

            refreshed = self.db.get_player_by_id(player.id) or player
            seat.coins = refreshed.coins

            if isinstance(bet, bool) or not isinstance(bet, int):
                raise GameError("invalid_bet", "Bet must be an integer.")
            if bet != 0 and bet < MIN_BET:
                raise GameError("invalid_bet", f"Minimum bet is {MIN_BET} coins.")
            if bet > refreshed.coins:
                raise GameError("insufficient_coins", "Insufficient coins for this bet.")

            seat.staged_bet = bet
            seat.idle_rounds = 0
            return refreshed, self._serialize_table_locked(table, refreshed.id, now)

    def submit_insurance(
        self, token: Optional[str], table_id: Optional[str], accept: bool
    ) -> Tuple[PlayerRecord, Dict[str, Any]]:
        player = self.db.get_or_create_player(token)
        table = self._get_table(table_id)
        now = time.monotonic()

        with table.lock:
            self._advance_table_locked(table, now)
            seat = self._require_seat(table, player.id, now)
            if table.phase != "insurance" or table.round_state is None:
                raise GameError(
                    "no_insurance_offer",
                    "No insurance offer is currently active.",
                )

            seat_entry = self._find_round_seat(table.round_state, seat.seat_index)
            if seat_entry is None:
                raise GameError("not_in_round", "You are sitting out this round.")
            if seat_entry["insurance_decided"]:
                raise GameError(
                    "insurance_already_decided",
                    "Insurance choice already submitted.",
                )

            offer = int(seat_entry["insurance_offer"])
            refreshed = self.db.get_player_by_id(player.id) or player
            if accept and refreshed.coins < offer:
                raise GameError(
                    "insufficient_coins",
                    "Insufficient coins to take insurance.",
                )

            self._record_insurance_decision(table.round_state, seat_entry, accept)
            seat_entry["insurance_decided"] = True
            if accept and offer > 0:
                refreshed.coins -= offer
                refreshed.total_wagered += offer
                seat_entry["insurance_bet"] = offer
                seat.coins = refreshed.coins
                self.db.update_player(refreshed)

            self._advance_table_locked(table, now)
            return refreshed, self._serialize_table_locked(table, refreshed.id, now)

    def submit_action(
        self,
        token: Optional[str],
        table_id: Optional[str],
        action: str,
        double_face_down: bool = False,
    ) -> Tuple[PlayerRecord, Dict[str, Any]]:
        player = self.db.get_or_create_player(token)
        table = self._get_table(table_id)
        now = time.monotonic()

        with table.lock:
            self._advance_table_locked(table, now)
            seat = self._require_seat(table, player.id, now)
            if table.phase != "playing" or table.round_state is None:
                raise GameError("no_active_round", "No active hand in progress.")

            rs = table.round_state
            active_seat_pos = int(rs["active_seat_pos"])
            seat_entries = rs["seat_entries"]
            if active_seat_pos >= len(seat_entries):
                raise GameError("not_your_turn", "It is not your turn.")

            seat_entry = seat_entries[active_seat_pos]
            if seat_entry["seat_index"] != seat.seat_index:
                raise GameError("not_your_turn", "It is not your turn.")

            hand_idx = int(rs["active_hand_index"])
            hand = seat_entry["hands"][hand_idx]
            if hand["status"] != "playing":
                raise GameError("not_your_turn", "This hand is already finished.")

            refreshed = self.db.get_player_by_id(player.id) or player
            act = str(action).strip().lower()

            if act == "hit":
                self._record_decision(rs, seat_entry, hand, "hit")
                hand["cards"].append(rs["deck"].pop())
                sc = score_cards(hand["cards"])
                if sc > 21:
                    hand["status"] = "busted"
                elif sc == 21:
                    hand["status"] = "stood"
                else:
                    # Reset 6s action timer for the next card decision
                    table.turn_started_at = now
                    table.turn_expires_at = now + ACTION_SECONDS

            elif act == "stand":
                self._record_decision(rs, seat_entry, hand, "stand")
                hand["status"] = "stood"

            elif act == "double":
                if hand.get("is_split_aces"):
                    raise GameError("cannot_double", "Cannot double down on split Aces.")
                if len(hand["cards"]) != 2:
                    raise GameError(
                        "cannot_double",
                        "Double down is only allowed on 2-card hands.",
                    )
                if refreshed.coins < hand["bet"]:
                    raise GameError(
                        "insufficient_coins",
                        "Insufficient coins to double down.",
                    )
                self._record_decision(rs, seat_entry, hand, "double")
                refreshed.coins -= hand["bet"]
                seat.coins = refreshed.coins
                self.db.update_player(refreshed)

                hand["bet"] *= 2
                hand["doubled"] = True
                drawn = dict(rs["deck"].pop())
                drawn["is_double_card"] = True
                drawn["face_down"] = bool(double_face_down)
                hand["cards"].append(drawn)
                sc = score_cards(hand["cards"])
                hand["status"] = "busted" if sc > 21 else "stood"

            elif act == "split":
                if len(seat_entry["hands"]) >= MAX_SPLIT_HANDS:
                    raise GameError(
                        "cannot_split",
                        f"Maximum of {MAX_SPLIT_HANDS} hands reached.",
                    )
                if len(hand["cards"]) != 2 or (
                    hand["cards"][0]["rank"] != hand["cards"][1]["rank"]
                ):
                    raise GameError(
                        "cannot_split",
                        "You can only split a matching pair.",
                    )
                if hand.get("is_split_aces"):
                    raise GameError("cannot_split", "Re-splitting Aces is not allowed.")
                if refreshed.coins < hand["bet"]:
                    raise GameError(
                        "insufficient_coins",
                        "Insufficient coins to split this pair.",
                    )

                self._record_decision(rs, seat_entry, hand, "split")
                base_bet = hand["bet"]
                refreshed.coins -= base_bet
                seat.coins = refreshed.coins
                self.db.update_player(refreshed)

                c1, c2 = hand["cards"][0], hand["cards"][1]
                is_ace_split = c1["rank"] == "A"
                h1_cards = [c1, rs["deck"].pop()]
                h2_cards = [c2, rs["deck"].pop()]
                h1_status = (
                    "stood"
                    if (is_ace_split or score_cards(h1_cards) >= 21)
                    else "playing"
                )
                h2_status = (
                    "stood"
                    if (is_ace_split or score_cards(h2_cards) >= 21)
                    else "playing"
                )
                seat_entry["hands"][hand_idx : hand_idx + 1] = [
                    {
                        "cards": h1_cards,
                        "initial_cards": [c["rank"] for c in h1_cards],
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
                        "cards": h2_cards,
                        "initial_cards": [c["rank"] for c in h2_cards],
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
                # Reset 6s action timer after split
                table.turn_started_at = now
                table.turn_expires_at = now + ACTION_SECONDS
            else:
                raise GameError("invalid_action", "Unknown table action.")

            self._advance_playing_turn_locked(table, now)
            return refreshed, self._serialize_table_locked(table, refreshed.id, now)

    # ------------------------------------------------------------------
    # Internal state machine helpers (caller MUST hold table.lock)
    # ------------------------------------------------------------------

    @staticmethod
    def _find_seat_by_player(
        table: MultiplayerTable, player_id: int
    ) -> Optional[TableSeat]:
        for seat in table.seats:
            if seat is not None and seat.player_id == player_id:
                return seat
        return None

    @staticmethod
    def _find_round_seat(
        round_state: Dict[str, Any], seat_index: int
    ) -> Optional[Dict[str, Any]]:
        for entry in round_state.get("seat_entries", []):
            if entry["seat_index"] == seat_index:
                return entry
        return None

    def _require_seat(
        self, table: MultiplayerTable, player_id: int, now: float
    ) -> TableSeat:
        seat = self._find_seat_by_player(table, player_id)
        if seat is None:
            raise GameError("not_seated", "Join the table first.")
        seat.last_seen_mono = now
        return seat

    def _remove_seat_locked(
        self, table: MultiplayerTable, player_id: int, now: float
    ) -> None:
        for idx, seat in enumerate(table.seats):
            if seat is not None and seat.player_id == player_id:
                table.seats[idx] = None
                with self._guard:
                    if self._player_table_map.get(player_id) == table.table_id:
                        del self._player_table_map[player_id]

                # If a round is underway, auto-resolve their active actions so table never stalls
                if table.round_state is not None:
                    entry = self._find_round_seat(table.round_state, idx)
                    if entry is not None:
                        if table.phase == "insurance" and not entry["insurance_decided"]:
                            entry["insurance_decided"] = True
                        if table.phase == "playing":
                            for h in entry["hands"]:
                                if h["status"] == "playing":
                                    h["status"] = "stood"
                            self._advance_playing_turn_locked(table, now)
                break

        if all(s is None for s in table.seats):
            table.empty_since_mono = now
            table.phase = "idle"
            table.phase_started_at = None
            table.phase_ends_at = None
            table.turn_started_at = None
            table.turn_expires_at = None
            table.round_state = None

    def _advance_table_locked(self, table: MultiplayerTable, now: float) -> None:
        # 1. Kick any player silent for > 10.0s (disconnected / tab closed)
        for seat in list(table.seats):
            if seat is not None and (now - seat.last_seen_mono) > DISCONNECT_TIMEOUT_SECONDS:
                self._remove_seat_locked(table, seat.player_id, now)

        has_players = any(s is not None for s in table.seats)
        if not has_players:
            table.phase = "idle"
            table.round_state = None
            return

        # 2. Idle -> start 8s betting countdown
        if table.phase == "idle":
            table.phase = "betting"
            table.phase_started_at = now
            table.phase_ends_at = now + BETTING_SECONDS
            table.round_state = None
            return

        # 3. Betting -> Deal when 8s timer expires
        if table.phase == "betting":
            if table.phase_ends_at is not None and now >= table.phase_ends_at:
                self._deal_multiplayer_round_locked(table, now)
            return

        # 4. Insurance -> Resolve when all decided OR 6s timer expires (+0.5s grace)
        if table.phase == "insurance" and table.round_state is not None:
            entries = table.round_state["seat_entries"]
            all_decided = all(e["insurance_decided"] for e in entries)
            expired = (
                table.phase_ends_at is not None
                and now >= (table.phase_ends_at + SERVER_GRACE_SECONDS)
            )
            if all_decided or expired:
                self._resolve_insurance_phase_locked(table, now)
            return

        # 5. Playing -> Auto-stand active hand if 6s action timer expires (+0.5s grace)
        if table.phase == "playing" and table.round_state is not None:
            if (
                table.turn_expires_at is not None
                and now >= (table.turn_expires_at + SERVER_GRACE_SECONDS)
            ):
                rs = table.round_state
                pos = int(rs["active_seat_pos"])
                h_idx = int(rs["active_hand_index"])
                if pos < len(rs["seat_entries"]):
                    hands = rs["seat_entries"][pos]["hands"]
                    if h_idx < len(hands) and hands[h_idx]["status"] == "playing":
                        hands[h_idx]["status"] = "stood"
                self._advance_playing_turn_locked(table, now)
            return

        # 6. Finished -> After 3s result pause, start next 8s betting window
        if table.phase == "finished":
            if table.phase_ends_at is not None and now >= table.phase_ends_at:
                table.round_state = None
                table.turn_started_at = None
                table.turn_expires_at = None
                table.phase = "betting"
                table.phase_started_at = now
                table.phase_ends_at = now + BETTING_SECONDS
                for seat in table.seats:
                    if seat is not None:
                        refreshed = self.db.get_player_by_id(seat.player_id)
                        if refreshed is not None:
                            seat.coins = refreshed.coins
                            seat.nickname = refreshed.nickname
                        if seat.staged_bet > seat.coins:
                            seat.staged_bet = seat.coins if seat.coins >= MIN_BET else 0

    def _deal_multiplayer_round_locked(
        self, table: MultiplayerTable, now: float
    ) -> None:
        active_seats: List[Tuple[TableSeat, PlayerRecord, int]] = []

        for seat in list(table.seats):
            if seat is None:
                continue
            refreshed = self.db.get_player_by_id(seat.player_id)
            if refreshed is None:
                self._remove_seat_locked(table, seat.player_id, now)
                continue
            seat.coins = refreshed.coins
            seat.nickname = refreshed.nickname

            bet = seat.staged_bet
            if bet > refreshed.coins:
                bet = refreshed.coins if refreshed.coins >= MIN_BET else 0
                seat.staged_bet = bet

            if bet < MIN_BET:
                seat.idle_rounds += 1
                if seat.idle_rounds >= MAX_IDLE_ROUNDS:
                    self._remove_seat_locked(table, seat.player_id, now)
                continue

            seat.idle_rounds = 0
            active_seats.append((seat, refreshed, bet))

        if not active_seats:
            if any(s is not None for s in table.seats):
                table.phase = "betting"
                table.phase_started_at = now
                table.phase_ends_at = now + BETTING_SECONDS
            else:
                table.phase = "idle"
                table.phase_started_at = None
                table.phase_ends_at = None
            return

        deck = build_shuffled_deck()
        seat_entries: List[Dict[str, Any]] = []

        for seat, player, bet in active_seats:
            player.coins -= bet
            seat.coins = player.coins
            self.db.update_player(player)

            p_cards = [deck.pop(), deck.pop()]
            ins_offer = max(1, bet // 2)
            seat_entries.append(
                {
                    "seat_index": seat.seat_index,
                    "player_id": player.id,
                    "nickname": player.nickname,
                    "initial_bet": bet,
                    "insurance_offer": ins_offer,
                    "insurance_decided": player.coins < ins_offer,
                    "insurance_bet": 0,
                    "insurance_payout": 0,
                    "insurance_outcome": None,
                    "last_ev_feedback": None,
                    "decisions": [],
                    "hands": [
                        {
                            "cards": p_cards,
                            "initial_cards": [c["rank"] for c in p_cards],
                            "bet": bet,
                            "status": "playing",
                            "doubled": False,
                            "is_split": False,
                            "is_split_aces": False,
                            "outcome": None,
                            "payout": 0,
                            "net": 0,
                        }
                    ],
                }
            )

        dealer_cards = [deck.pop(), deck.pop()]
        dealer_upcard = dealer_cards[0]["rank"]
        d_score = score_cards(dealer_cards)

        round_state: Dict[str, Any] = {
            "round_id": secrets.token_hex(8),
            "deck": deck,
            "dealer": dealer_cards,
            "seat_entries": seat_entries,
            "active_seat_pos": 0,
            "active_hand_index": 0,
        }
        table.round_state = round_state

        if dealer_upcard == "A":
            for entry in seat_entries:
                if entry["insurance_decided"]:
                    entry["insurance_outcome"] = "declined"
            table.phase = "insurance"
            table.phase_started_at = now
            table.phase_ends_at = now + INSURANCE_SECONDS
            return

        if d_score == 21:
            self._finish_multiplayer_round_locked(table, now)
            return

        # Mark any player natural 21s as blackjack
        for entry in seat_entries:
            h0 = entry["hands"][0]
            if score_cards(h0["cards"]) == 21:
                h0["status"] = "blackjack"

        self._start_or_finish_playing_locked(table, now)

    def _resolve_insurance_phase_locked(
        self, table: MultiplayerTable, now: float
    ) -> None:
        rs = table.round_state
        if rs is None:
            return
        dealer_cards = rs["dealer"]
        d_score = score_cards(dealer_cards)

        for entry in rs["seat_entries"]:
            if not entry["insurance_decided"]:
                entry["insurance_decided"] = True
            ins_bet = int(entry["insurance_bet"])
            if d_score == 21:
                if ins_bet > 0:
                    ins_payout = ins_bet * 3
                    entry["insurance_payout"] = ins_payout
                    entry["insurance_outcome"] = "win"
                    player = self.db.get_player_by_id(entry["player_id"])
                    if player is not None:
                        player.coins += ins_payout
                        player.total_won += ins_payout
                        self.db.update_player(player)
                        seat = self._find_seat_by_player(table, player.id)
                        if seat is not None:
                            seat.coins = player.coins
                else:
                    entry["insurance_outcome"] = "declined"
            else:
                entry["insurance_outcome"] = "lose" if ins_bet > 0 else "declined"

        if d_score == 21:
            self._finish_multiplayer_round_locked(table, now)
            return

        for entry in rs["seat_entries"]:
            h0 = entry["hands"][0]
            if score_cards(h0["cards"]) == 21:
                h0["status"] = "blackjack"

        self._start_or_finish_playing_locked(table, now)

    def _start_or_finish_playing_locked(
        self, table: MultiplayerTable, now: float
    ) -> None:
        rs = table.round_state
        if rs is None:
            return
        for s_pos, entry in enumerate(rs["seat_entries"]):
            for h_idx, hand in enumerate(entry["hands"]):
                if hand["status"] == "playing":
                    rs["active_seat_pos"] = s_pos
                    rs["active_hand_index"] = h_idx
                    table.phase = "playing"
                    table.phase_started_at = now
                    table.phase_ends_at = None
                    table.turn_started_at = now
                    table.turn_expires_at = now + ACTION_SECONDS
                    return

        self._finish_multiplayer_round_locked(table, now)

    def _advance_playing_turn_locked(
        self, table: MultiplayerTable, now: float
    ) -> None:
        rs = table.round_state
        if rs is None:
            return
        cur_pos = int(rs["active_seat_pos"])
        entries = rs["seat_entries"]

        for s_pos in range(cur_pos, len(entries)):
            start_h = int(rs["active_hand_index"]) if s_pos == cur_pos else 0
            for h_idx in range(start_h, len(entries[s_pos]["hands"])):
                if entries[s_pos]["hands"][h_idx]["status"] == "playing":
                    rs["active_seat_pos"] = s_pos
                    rs["active_hand_index"] = h_idx
                    # If we moved to a new hand/seat, reset the 6s action timer
                    if s_pos != cur_pos or h_idx != int(rs["active_hand_index"]):
                        table.turn_started_at = now
                        table.turn_expires_at = now + ACTION_SECONDS
                    elif table.turn_expires_at is None:
                        table.turn_started_at = now
                        table.turn_expires_at = now + ACTION_SECONDS
                    return

        self._finish_multiplayer_round_locked(table, now)

    def _finish_multiplayer_round_locked(
        self, table: MultiplayerTable, now: float
    ) -> None:
        rs = table.round_state
        if rs is None:
            return

        dealer_cards = rs["dealer"]
        # Reveal any face-down Double Down cards
        for entry in rs["seat_entries"]:
            for hand in entry["hands"]:
                for card in hand["cards"]:
                    if card.get("face_down"):
                        card["face_down"] = False

        # Dealer draws to 17 if any non-blackjack, non-busted player hand is live
        needs_dealer_draw = any(
            score_cards(h["cards"]) <= 21 and h["status"] != "blackjack"
            for entry in rs["seat_entries"]
            for h in entry["hands"]
        )
        if needs_dealer_draw:
            while score_cards(dealer_cards) < 17:
                dealer_cards.append(rs["deck"].pop())

        dealer_score = score_cards(dealer_cards)
        dealer_natural_bj = dealer_score == 21 and len(dealer_cards) == 2
        raw_dealer_up = dealer_cards[0]["rank"]
        dealer_upcard = normalize_upcard_code(raw_dealer_up)

        for entry in rs["seat_entries"]:
            player = self.db.get_player_by_id(entry["player_id"])
            if player is None:
                continue

            ins_bet = int(entry["insurance_bet"])
            ins_payout = int(entry["insurance_payout"])
            ins_net = ins_payout - ins_bet

            total_hand_bet = 0
            total_hand_payout = 0
            summary = []

            for idx, hand in enumerate(entry["hands"]):
                bet = int(hand["bet"])
                p_score = score_cards(hand["cards"])
                total_hand_bet += bet
                is_natural = (
                    not hand.get("is_split")
                    and len(hand["cards"]) == 2
                    and p_score == 21
                )

                if p_score > 21:
                    outcome = "bust"
                    payout = 0
                elif is_natural and dealer_natural_bj:
                    outcome = "push"
                    payout = bet
                elif is_natural:
                    outcome = "blackjack"
                    payout = _compute_blackjack_payout(bet)
                    player.blackjacks += 1
                    player.hands_won += 1
                elif dealer_natural_bj:
                    outcome = "lose"
                    payout = 0
                elif dealer_score > 21 or p_score > dealer_score:
                    outcome = "win"
                    payout = 2 * bet
                    player.hands_won += 1
                elif p_score < dealer_score:
                    outcome = "lose"
                    payout = 0
                else:
                    outcome = "push"
                    payout = bet

                hand["status"] = "blackjack" if outcome == "blackjack" else "stood"
                hand["outcome"] = outcome
                hand["payout"] = payout
                hand["net"] = payout - bet
                total_hand_payout += payout
                player.hands_played += 1

                init_cards = hand.get("initial_cards") or [
                    c["rank"] for c in hand["cards"][:2]
                ]
                summary.append(
                    {
                        "outcome": outcome,
                        "score": p_score,
                        "dealer_score": dealer_score,
                        "dealer_upcard": dealer_upcard,
                        "initial_cards": init_cards,
                        "initial_label": classify_starting_hand_code(
                            hand["cards"][:2], score_cards, is_soft_hand
                        ),
                        "doubled": bool(hand.get("doubled", False)),
                        "is_split": bool(hand.get("is_split", False)),
                        "insurance_bet": ins_bet if idx == 0 else 0,
                        "insurance_net": ins_net if idx == 0 else 0,
                        "bet": bet,
                        "net": hand["net"],
                        "decisions": entry.get("decisions", []) if idx == 0 else [],
                    }
                )

            player.coins += total_hand_payout
            player.total_wagered += total_hand_bet
            player.total_won += total_hand_payout

            seat = self._find_seat_by_player(table, player.id)
            if seat is not None:
                seat.coins = player.coins

            round_total_bet = total_hand_bet + ins_bet
            round_total_payout = total_hand_payout + ins_payout
            round_net = round_total_payout - round_total_bet
            entry["total_bet"] = round_total_bet
            entry["total_payout"] = round_total_payout
            entry["net"] = round_net

            # Persist player stats & round history in SQLite
            dummy_state = {"phase": "finished"}
            self.db.save_round_and_player(
                player,
                dummy_state,
                {
                    "total_bet": round_total_bet,
                    "total_payout": round_total_payout,
                    "net": round_net,
                    "summary": summary,
                },
            )

        rs["deck"] = []
        table.phase = "finished"
        table.phase_started_at = now
        table.phase_ends_at = now + FINISHED_PAUSE_SECONDS
        table.turn_started_at = None
        table.turn_expires_at = None

    def _record_decision(
        self,
        rs: Dict[str, Any],
        seat_entry: Dict[str, Any],
        hand: Dict[str, Any],
        chosen_action: str,
    ) -> None:
        player_ranks = [c["rank"] for c in hand["cards"]]
        dealer_up_rank = rs["dealer"][0]["rank"]
        is_split_aces = bool(hand.get("is_split_aces", False))
        can_double = (len(hand["cards"]) == 2) and (not is_split_aces)
        can_split = (
            len(seat_entry["hands"]) < MAX_SPLIT_HANDS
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
        is_optimal = (chosen_action == best_action) or (
            abs(chosen_ev_pct - best_ev_pct) < 1e-6
        )
        ev_diff_pct = round(chosen_ev_pct - best_ev_pct, 2)

        feedback = {
            "chosen_action": chosen_action,
            "chosen_ev_pct": chosen_ev_pct,
            "best_action": best_action,
            "best_ev_pct": best_ev_pct,
            "ev_diff_pct": ev_diff_pct,
            "is_optimal": is_optimal,
            "all_evs_pct": all_evs,
            "round_id": rs.get("round_id"),
            "hand_cards": list(player_ranks),
            "hand_score": score_cards(hand["cards"]),
            "is_soft": is_soft_hand(hand["cards"]),
            "hand_label": classify_current_hand_code(
                hand["cards"], score_cards, is_soft_hand
            ),
            "starting_label": classify_starting_hand_code(
                hand["cards"], score_cards, is_soft_hand
            ),
            "dealer_upcard": normalize_upcard_code(dealer_up_rank),
            "bet": int(hand.get("bet", 0)),
            "created_at": int(time.time()),
        }
        seat_entry["last_ev_feedback"] = feedback
        seat_entry.setdefault("decisions", []).append(feedback)

    def _record_insurance_decision(
        self,
        rs: Dict[str, Any],
        seat_entry: Dict[str, Any],
        accept: bool,
    ) -> None:
        hand = seat_entry["hands"][0]
        player_ranks = [c["rank"] for c in hand["cards"]]
        dealer_up_rank = rs["dealer"][0]["rank"]
        chosen_action = "accept_insurance" if accept else "decline_insurance"
        ins_ev_pct = round(((4 / 13) * 2.0 + (9 / 13) * (-1.0)) * 100, 2)
        all_evs = {"decline_insurance": 0.0, "accept_insurance": ins_ev_pct}
        chosen_ev_pct = all_evs[chosen_action]

        feedback = {
            "chosen_action": chosen_action,
            "chosen_ev_pct": chosen_ev_pct,
            "best_action": "decline_insurance",
            "best_ev_pct": 0.0,
            "ev_diff_pct": round(chosen_ev_pct, 2),
            "is_optimal": not accept,
            "all_evs_pct": all_evs,
            "round_id": rs.get("round_id"),
            "hand_cards": list(player_ranks),
            "hand_score": score_cards(hand["cards"]),
            "is_soft": is_soft_hand(hand["cards"]),
            "hand_label": classify_current_hand_code(
                hand["cards"], score_cards, is_soft_hand
            ),
            "starting_label": classify_starting_hand_code(
                hand["cards"], score_cards, is_soft_hand
            ),
            "dealer_upcard": normalize_upcard_code(dealer_up_rank),
            "bet": int(seat_entry.get("insurance_offer", 0)),
            "created_at": int(time.time()),
        }
        seat_entry["last_ev_feedback"] = feedback
        seat_entry.setdefault("decisions", []).append(feedback)

    def _serialize_table_locked(
        self,
        table: MultiplayerTable,
        viewer_player_id: Optional[int],
        now: float,
    ) -> Dict[str, Any]:
        rs = table.round_state
        is_active_phase = table.phase in ("insurance", "playing")

        dealer_view = None
        if rs is not None:
            dealer_cards = rs["dealer"]
            if is_active_phase:
                visible_dealer = [dealer_cards[0], {"rank": "?", "suit": "?"}]
                d_score = score_cards([dealer_cards[0]])
                d_soft = is_soft_hand([dealer_cards[0]])
            else:
                visible_dealer = dealer_cards
                d_score = score_cards(dealer_cards)
                d_soft = is_soft_hand(dealer_cards)
            dealer_view = {
                "cards": visible_dealer,
                "score": d_score,
                "soft": d_soft,
                "hole_hidden": is_active_phase,
            }

        seats_view: List[Dict[str, Any]] = []
        my_seat_index: Optional[int] = None
        my_entry: Optional[Dict[str, Any]] = None

        for idx, seat in enumerate(table.seats):
            if seat is None:
                seats_view.append({"seat_index": idx, "occupied": False})
                continue

            is_me = viewer_player_id is not None and seat.player_id == viewer_player_id
            if is_me:
                my_seat_index = idx

            entry = self._find_round_seat(rs, idx) if rs is not None else None
            if is_me and entry is not None:
                my_entry = entry

            is_seat_turn = False
            hands_view = []
            if rs is not None and entry is not None:
                active_pos = int(rs.get("active_seat_pos", 0))
                is_seat_turn = (
                    table.phase == "playing"
                    and active_pos < len(rs["seat_entries"])
                    and rs["seat_entries"][active_pos]["seat_index"] == idx
                )

                for h_idx, hand in enumerate(entry["hands"]):
                    is_hand_active = (
                        is_seat_turn and h_idx == int(rs.get("active_hand_index", 0))
                    )
                    is_split_aces = bool(hand.get("is_split_aces", False))
                    can_double = (
                        is_hand_active
                        and not is_split_aces
                        and len(hand["cards"]) == 2
                        and seat.coins >= hand["bet"]
                    )
                    can_split = (
                        is_hand_active
                        and not is_split_aces
                        and len(entry["hands"]) < MAX_SPLIT_HANDS
                        and len(hand["cards"]) == 2
                        and hand["cards"][0]["rank"] == hand["cards"][1]["rank"]
                        and seat.coins >= hand["bet"]
                    )

                    vis_cards = []
                    known_cards = []
                    has_hidden = False
                    for c in hand["cards"]:
                        is_dbl = bool(c.get("is_double_card", False))
                        if is_active_phase and c.get("face_down"):
                            has_hidden = True
                            vis_cards.append(
                                {
                                    "rank": "?",
                                    "suit": "?",
                                    "is_double_card": is_dbl,
                                    "face_down": True,
                                }
                            )
                        else:
                            known_cards.append(c)
                            vis_cards.append(
                                {
                                    "rank": c["rank"],
                                    "suit": c["suit"],
                                    "is_double_card": is_dbl,
                                    "face_down": False,
                                }
                            )

                    hands_view.append(
                        {
                            "cards": vis_cards,
                            "score": score_cards(known_cards),
                            "soft": is_soft_hand(known_cards),
                            "has_hidden_card": has_hidden,
                            "bet": hand["bet"],
                            "status": hand["status"],
                            "doubled": hand["doubled"],
                            "is_split": hand["is_split"],
                            "outcome": hand["outcome"],
                            "payout": hand["payout"],
                            "net": hand["net"],
                            "is_active": is_hand_active,
                            "can_hit": is_hand_active,
                            "can_stand": is_hand_active,
                            "can_double": can_double,
                            "can_split": can_split,
                        }
                    )

            seats_view.append(
                {
                    "seat_index": idx,
                    "occupied": True,
                    "player_id": seat.player_id,
                    "nickname": seat.nickname,
                    "coins": seat.coins,
                    "is_me": is_me,
                    "staged_bet": seat.staged_bet,
                    "in_round": entry is not None,
                    "is_turn": is_seat_turn,
                    "insurance_decided": (
                        bool(entry["insurance_decided"]) if entry is not None else False
                    ),
                    "insurance_offer": (
                        int(entry["insurance_offer"]) if entry is not None else 0
                    ),
                    "hands": hands_view,
                    "total_bet": int(entry.get("total_bet", 0)) if entry else 0,
                    "total_payout": int(entry.get("total_payout", 0)) if entry else 0,
                    "net": int(entry.get("net", 0)) if entry else 0,
                }
            )

        # Compute remaining timer seconds for the active phase or turn
        phase_remaining = 0.0
        phase_total = 0.0
        if table.phase == "betting" and table.phase_ends_at is not None:
            phase_remaining = max(0.0, table.phase_ends_at - now)
            phase_total = BETTING_SECONDS
        elif table.phase == "insurance" and table.phase_ends_at is not None:
            phase_remaining = max(0.0, table.phase_ends_at - now)
            phase_total = INSURANCE_SECONDS
        elif table.phase == "finished" and table.phase_ends_at is not None:
            phase_remaining = max(0.0, table.phase_ends_at - now)
            phase_total = FINISHED_PAUSE_SECONDS

        turn_remaining = 0.0
        turn_total = 0.0
        if table.phase == "playing" and table.turn_expires_at is not None:
            turn_remaining = max(0.0, table.turn_expires_at - now)
            turn_total = ACTION_SECONDS

        viewer_player = (
            self.db.get_player_by_id(viewer_player_id)
            if viewer_player_id is not None
            else None
        )

        return {
            "table": {
                "table_id": table.table_id,
                "is_private": table.is_private,
                "max_seats": MAX_SEATS,
                "occupied_count": sum(1 for s in table.seats if s is not None),
                "phase": table.phase,
                "round_id": rs["round_id"] if rs is not None else None,
                "phase_remaining": round(phase_remaining, 2),
                "phase_total": phase_total,
                "turn_remaining": round(turn_remaining, 2),
                "turn_total": turn_total,
                "dealer": dealer_view,
                "seats": seats_view,
                "my_seat_index": my_seat_index,
                "my_last_ev_feedback": (
                    my_entry.get("last_ev_feedback") if my_entry is not None else None
                ),
            },
            "player": (
                {
                    "id": viewer_player.id,
                    "nickname": viewer_player.nickname,
                    "coins": viewer_player.coins,
                }
                if viewer_player is not None
                else None
            ),
            "leaderboard": self.db.get_leaderboard(),
        }