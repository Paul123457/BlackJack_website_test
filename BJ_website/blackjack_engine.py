"""Server-authoritative Blackjack game engine and EV Coach duel simulator."""

from collections import OrderedDict
import secrets
import threading
import time
from typing import Any, Dict, List, Optional, Tuple

from BlackJack import calculer_score
from analytics import (
    classify_current_hand_code,
    classify_starting_hand_code,
    compute_analytics,
    normalize_upcard_code,
)
from database import BlackjackDatabase, PlayerRecord, STARTING_COINS
from ev_analyzer import ActionEVAnalyzer, UNIQUE_RANKS

SUITS: Tuple[str, ...] = ("S", "H", "D", "C")
NUM_DECKS = 6
MAX_SPLIT_HANDS = 4  # Standard casino rule: up to 3 splits (4 hands total)
MIN_BET = 5
RESCUE_TARGET_COINS = 1000
BONUS_COINS = 250
BONUS_COOLDOWN_SECONDS = 900  # 15 minutes
MAX_PLAYER_LOCKS = 4096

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


class _PlayerLockPool:
    """Bounded LRU pool of per-player locks to prevent unbounded memory growth."""

    def __init__(self, max_entries: int = MAX_PLAYER_LOCKS) -> None:
        self._max_entries = max_entries
        self._locks: "OrderedDict[int, threading.Lock]" = OrderedDict()
        self._guard = threading.Lock()

    def get(self, player_id: int) -> threading.Lock:
        with self._guard:
            lock = self._locks.get(player_id)
            if lock is not None:
                self._locks.move_to_end(player_id)
                return lock
            lock = threading.Lock()
            self._locks[player_id] = lock
            if len(self._locks) > self._max_entries:
                for oldest_id, oldest_lock in list(self._locks.items()):
                    if oldest_id != player_id and not oldest_lock.locked():
                        del self._locks[oldest_id]
                        break
            return lock


class BlackjackEngine:
    """Server-authoritative Blackjack game service with EV coach & analytics."""

    def __init__(self, db: BlackjackDatabase) -> None:
        self.db = db
        self.ev_analyzer = ActionEVAnalyzer(hit_soft_17=False, double_after_split=True)
        self._lock_pool = _PlayerLockPool()

    def _lock_for(self, player_id: int) -> threading.Lock:
        return self._lock_pool.get(player_id)

    def _record_decision(
        self,
        round_state: Dict[str, Any],
        hand: Dict[str, Any],
        chosen_action: str,
    ) -> Dict[str, Any]:
        """Evaluate chosen action against stationary EV table and record feedback."""
        player_ranks = [c["rank"] for c in hand["cards"]]
        dealer_up_rank = round_state["dealer"][0]["rank"]
        is_split_aces = bool(hand.get("is_split_aces", False))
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

        feedback: Dict[str, Any] = {
            "chosen_action": chosen_action,
            "chosen_ev_pct": chosen_ev_pct,
            "best_action": best_action,
            "best_ev_pct": best_ev_pct,
            "ev_diff_pct": ev_diff_pct,
            "is_optimal": is_optimal,
            "all_evs_pct": all_evs,
            "round_id": round_state.get("round_id"),
            "hand_cards": list(player_ranks),
            "hand_score": hand_score,
            "is_soft": hand_soft,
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
        round_state["last_ev_feedback"] = feedback
        round_state.setdefault("decisions", []).append(feedback)
        return feedback

    def _record_insurance_decision(
        self,
        round_state: Dict[str, Any],
        accept: bool,
    ) -> Dict[str, Any]:
        """Evaluate Insurance decision against stationary 6-deck casino math (-7.69% EV)."""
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

        feedback: Dict[str, Any] = {
            "chosen_action": chosen_action,
            "chosen_ev_pct": chosen_ev_pct,
            "best_action": best_action,
            "best_ev_pct": best_ev_pct,
            "ev_diff_pct": ev_diff_pct,
            "is_optimal": is_optimal,
            "all_evs_pct": all_evs,
            "round_id": round_state.get("round_id"),
            "hand_cards": list(player_ranks),
            "hand_score": hand_score,
            "is_soft": hand_soft,
            "hand_label": classify_current_hand_code(
                hand["cards"], score_cards, is_soft_hand
            ),
            "starting_label": classify_starting_hand_code(
                hand["cards"], score_cards, is_soft_hand
            ),
            "dealer_upcard": normalize_upcard_code(dealer_up_rank),
            "bet": int(round_state.get("insurance_offer", 0)),
            "created_at": int(time.time()),
        }
        round_state["last_ev_feedback"] = feedback
        round_state.setdefault("decisions", []).append(feedback)
        return feedback

    def get_state(self, token: Optional[str]) -> Tuple[Optional[PlayerRecord], Dict[str, Any]]:
        """Return current player state without creating orphan DB rows for anonymous visitors."""
        player = self.db.get_player_by_token(token)
        if player is None:
            return None, self._build_guest_payload()
        with self._lock_for(player.id):
            refreshed = self.db.get_player_by_id(player.id)
            if refreshed is None:
                return None, self._build_guest_payload()
            round_state = self.db.get_round_state(refreshed.id)
            return refreshed, self._build_client_payload(refreshed, round_state)

    def get_analytics(
        self, token: Optional[str], session_start: Optional[int] = None
    ) -> Dict[str, Any]:
        """Compute analytics on demand (off the gameplay hot path)."""
        player = self.db.get_player_by_token(token)
        analytics = compute_analytics(
            self.db, self.ev_analyzer, player, session_start=session_start
        )
        return {
            "analytics": analytics,
            "wrong_choice_history": analytics["wrong_choice_history"],
        }

    def update_profile(
        self,
        token: Optional[str],
        nickname: Optional[str] = None,
    ) -> Tuple[PlayerRecord, Dict[str, Any]]:
        player = self.db.get_or_create_player(token)
        with self._lock_for(player.id):
            player = self.db.get_player_by_id(player.id) or player
            round_state = self.db.get_round_state(player.id)

            if nickname is not None:
                cleaned = " ".join(nickname.strip().split())
                if not (2 <= len(cleaned) <= 20):
                    raise GameError(
                        "invalid_nickname",
                        "Nickname must be between 2 and 20 characters.",
                    )
                player.nickname = cleaned

            self.db.update_player(player)
            return player, self._build_client_payload(player, round_state)

    def claim_free_coins(
        self,
        token: Optional[str],
        kind: str = "bonus",
    ) -> Tuple[PlayerRecord, Dict[str, Any]]:
        player = self.db.get_or_create_player(token)
        with self._lock_for(player.id):
            player = self.db.get_player_by_id(player.id) or player
            round_state = self.db.get_round_state(player.id)
            if round_state and round_state["phase"] in ("playing", "insurance"):
                raise GameError(
                    "round_in_progress",
                    "Finish the current round before claiming free coins.",
                )

            now = int(time.time())
            if kind == "rescue" and player.coins < MIN_BET:
                granted = RESCUE_TARGET_COINS
                player.coins += granted
                player.refills_claimed += 1
                granted_kind = "rescue"
            elif kind == "bonus":
                remaining = self._bonus_cooldown_remaining(player, now)
                if remaining > 0:
                    raise GameError(
                        "bonus_cooldown",
                        f"Bonus available in {remaining} seconds.",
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

    def deal(
        self,
        token: Optional[str],
        bet: Any,
    ) -> Tuple[PlayerRecord, Dict[str, Any]]:
        player = self.db.get_or_create_player(token)
        with self._lock_for(player.id):
            player = self.db.get_player_by_id(player.id) or player
            existing = self.db.get_round_state(player.id)
            if existing and existing["phase"] in ("playing", "insurance"):
                raise GameError("round_in_progress", "A round is already in progress.")

            bet_amount = self._validate_bet(bet, player.coins)
            player.coins -= bet_amount

            deck = build_shuffled_deck()
            player_cards = [deck.pop(), deck.pop()]
            dealer_cards = [deck.pop(), deck.pop()]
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
                "phase": "playing",
                "deck": deck,
                "shoe_sequence": shoe_sequence,
                "initial_player_cards": [dict(c) for c in player_cards],
                "initial_dealer_cards": [dict(c) for c in dealer_cards],
                "dealer": dealer_cards,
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
        self,
        token: Optional[str],
        accept: bool,
    ) -> Tuple[PlayerRecord, Dict[str, Any]]:
        player = self.db.get_or_create_player(token)
        with self._lock_for(player.id):
            player = self.db.get_player_by_id(player.id) or player
            round_state = self.db.get_round_state(player.id)
            if round_state is None or round_state["phase"] != "insurance":
                raise GameError(
                    "no_insurance_offer",
                    "No insurance offer is currently active.",
                )

            offer = int(round_state.get("insurance_offer", 0))
            if accept and player.coins < offer:
                raise GameError(
                    "insufficient_coins",
                    "Insufficient coins to take insurance.",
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
                round_state["insurance_outcome"] = (
                    "lose" if (accept and offer > 0) else "declined"
                )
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
            player = self.db.get_player_by_id(player.id) or player
            round_state = self._require_active_round(player.id)
            hand = round_state["hands"][round_state["active_hand_index"]]

            self._record_decision(round_state, hand, "hit")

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
            player = self.db.get_player_by_id(player.id) or player
            round_state = self._require_active_round(player.id)
            hand = round_state["hands"][round_state["active_hand_index"]]

            self._record_decision(round_state, hand, "stand")
            hand["status"] = "stood"

            history_entry = self._advance_or_finish(player, round_state)
            self.db.save_round_and_player(player, round_state, history_entry)
            return player, self._build_client_payload(player, round_state)

    def double(
        self,
        token: Optional[str],
        double_face_down: bool = False,
    ) -> Tuple[PlayerRecord, Dict[str, Any]]:
        player = self.db.get_or_create_player(token)
        with self._lock_for(player.id):
            player = self.db.get_player_by_id(player.id) or player
            round_state = self._require_active_round(player.id)
            hand = round_state["hands"][round_state["active_hand_index"]]

            if hand.get("is_split_aces"):
                raise GameError(
                    "cannot_double",
                    "Cannot double down on split Aces.",
                )
            if len(hand["cards"]) != 2:
                raise GameError(
                    "cannot_double",
                    "Double down is only allowed on 2-card hands.",
                )
            if player.coins < hand["bet"]:
                raise GameError(
                    "insufficient_coins",
                    "Insufficient coins to double down.",
                )

            self._record_decision(round_state, hand, "double")

            player.coins -= hand["bet"]
            hand["bet"] *= 2
            hand["doubled"] = True

            drawn_card = dict(round_state["deck"].pop())
            drawn_card["is_double_card"] = True
            drawn_card["face_down"] = bool(double_face_down)
            hand["cards"].append(drawn_card)

            score = score_cards(hand["cards"])
            hand["status"] = "busted" if score > 21 else "stood"

            history_entry = self._advance_or_finish(player, round_state)
            self.db.save_round_and_player(player, round_state, history_entry)
            return player, self._build_client_payload(player, round_state)

    def split(self, token: Optional[str]) -> Tuple[PlayerRecord, Dict[str, Any]]:
        player = self.db.get_or_create_player(token)
        with self._lock_for(player.id):
            player = self.db.get_player_by_id(player.id) or player
            round_state = self._require_active_round(player.id)

            active_idx = int(round_state["active_hand_index"])
            hand = round_state["hands"][active_idx]

            if len(round_state["hands"]) >= MAX_SPLIT_HANDS:
                raise GameError(
                    "cannot_split",
                    f"Maximum of {MAX_SPLIT_HANDS} hands reached for this round.",
                )
            if len(hand["cards"]) != 2 or (
                hand["cards"][0]["rank"] != hand["cards"][1]["rank"]
            ):
                raise GameError(
                    "cannot_split",
                    "You can only split a matching pair.",
                )
            if hand.get("is_split_aces"):
                raise GameError(
                    "cannot_split",
                    "Re-splitting Aces is not allowed.",
                )
            if player.coins < hand["bet"]:
                raise GameError(
                    "insufficient_coins",
                    "Insufficient coins to split this pair.",
                )

            self._record_decision(round_state, hand, "split")

            base_bet = hand["bet"]
            player.coins -= base_bet

            first_card, second_card = hand["cards"][0], hand["cards"][1]
            is_ace_split = first_card["rank"] == "A"
            hand_one_cards = [first_card, round_state["deck"].pop()]
            hand_two_cards = [second_card, round_state["deck"].pop()]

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
            return player, self._build_client_payload(player, round_state)

    def _validate_bet(self, bet: Any, available_coins: int) -> int:
        if isinstance(bet, bool) or not isinstance(bet, int):
            raise GameError("invalid_bet", "Bet must be an integer.")
        if bet < MIN_BET:
            raise GameError("invalid_bet", f"Minimum bet is {MIN_BET} coins.")
        if bet > available_coins:
            raise GameError("insufficient_coins", "Insufficient coins for this bet.")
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

    def _simulate_ev_coach_round(
        self,
        initial_player_cards: List[Dict[str, Any]],
        initial_dealer_cards: List[Dict[str, Any]],
        shoe_sequence: List[Dict[str, Any]],
        base_bet: int,
    ) -> int:
        """
        Simulate the EV Coach in parallel on the exact same deal, remaining shoe sequence,
        initial bet, and casino rules, always choosing the optimal EV action.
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

                break

            h_idx += 1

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
        dealer_upcard = normalize_upcard_code(raw_dealer_up)
        init_cards = [c["rank"] for c in hand["cards"][:2]]
        initial_label = classify_starting_hand_code(
            hand["cards"][:2], score_cards, is_soft_hand
        )
        opt_ev, opt_win_prob = self._optimal_ev_and_win_prob_for_start(
            init_cards, raw_dealer_up
        )

        return {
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

        coach_round_net = self._simulate_ev_coach_round(
            initial_player_cards=round_state.get("initial_player_cards") or hands[0]["cards"][:2],
            initial_dealer_cards=round_state.get("initial_dealer_cards") or dealer_cards[:2],
            shoe_sequence=round_state.get("shoe_sequence", []),
            base_bet=initial_bet,
        )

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
        dealer_upcard = normalize_upcard_code(raw_dealer_up)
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
                    "initial_label": classify_starting_hand_code(
                        hand["cards"][:2], score_cards, is_soft_hand
                    ),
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

    def _build_guest_payload(self) -> Dict[str, Any]:
        """Lightweight initial payload before an unauthenticated visitor takes an action."""
        return {
            "player": None,
            "economy": {
                "min_bet": MIN_BET,
                "starting_coins": STARTING_COINS,
                "rescue_target": RESCUE_TARGET_COINS,
                "bonus_amount": BONUS_COINS,
                "can_rescue": False,
                "can_claim_bonus": True,
                "bonus_cooldown_seconds": 0,
            },
            "round": None,
            "history": [],
            "leaderboard": self.db.get_leaderboard(),
        }

    def _build_client_payload(
        self,
        player: PlayerRecord,
        round_state: Optional[Dict[str, Any]],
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

        return {
            "player": {
                "id": player.id,
                "nickname": player.nickname,
                "coins": player.coins,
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
            "history": self.db.get_recent_history(player.id, limit=20),
            "leaderboard": self.db.get_leaderboard(),
        }