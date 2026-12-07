"""Unit and HTTP integration tests for the Blackjack web backend."""

import http.cookiejar
import json
from pathlib import Path
import sys
import tempfile
import threading
import unittest
from unittest.mock import patch
import urllib.error
import urllib.request

ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

import BlackJack  # noqa: E402
from blackjack_engine import (  # noqa: E402
    BONUS_COINS,
    MIN_BET,
    RESCUE_TARGET_COINS,
    STARTING_COINS,
    BlackjackDatabase,
    BlackjackEngine,
    GameError,
)
from server import create_server  # noqa: E402


def _c(rank: str, suit: str = "S") -> dict:
    return {"rank": rank, "suit": suit}


class TestBlackjackEngine(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp_dir = tempfile.TemporaryDirectory()
        self.db_path = Path(self.tmp_dir.name) / "test_bj.db"
        self.db = BlackjackDatabase(self.db_path)
        self.engine = BlackjackEngine(self.db)

    def tearDown(self) -> None:
        self.db.close()
        self.tmp_dir.cleanup()

    def test_reuses_blackjack_py_scoring(self) -> None:
        self.assertEqual(len(BlackJack.cartes), 52)
        self.assertEqual(BlackJack.calculer_score(["A", "R"]), 21)
        self.assertEqual(BlackJack.calculer_score(["A", "A", "9"]), 21)
        self.assertEqual(BlackJack.calculer_score(["V", "D", "5"]), 25)

    def test_initial_state_and_bet_validation(self) -> None:
        player, state = self.engine.get_state(None)
        self.assertEqual(state["player"]["coins"], STARTING_COINS)
        self.assertIsNone(state["round"])

        for bad_bet in (0, 4, -10, 10.5, True, "10", 5000):
            with self.assertRaises(GameError):
                self.engine.deal(player.token, bad_bet)

    def test_hole_card_hidden_while_playing_then_revealed(self) -> None:
        player, _ = self.engine.get_state(None)
        # Note: deck pops from the end: player gets [-1, -2], dealer gets [-3, -4]
        rigged_deck = [
            _c("8", "C"),  # extra draw if needed
            _c("9", "D"),  # dealer draw -> 19
            _c("6", "H"),  # dealer[1] hidden hole -> 16
            _c("10", "S"),  # dealer[0] visible
            _c("9", "S"),  # player[1] -> 19
            _c("10", "H"),  # player[0]
        ]
        with patch("blackjack_engine.build_shuffled_deck", return_value=rigged_deck):
            _, state = self.engine.deal(player.token, 50)

        self.assertEqual(state["player"]["coins"], 950)
        self.assertEqual(state["round"]["phase"], "playing")
        self.assertTrue(state["round"]["dealer"]["hole_hidden"])
        self.assertEqual(state["round"]["dealer"]["cards"][1]["rank"], "?")

        _, final_state = self.engine.stand(player.token)
        self.assertEqual(final_state["round"]["phase"], "finished")
        self.assertFalse(final_state["round"]["dealer"]["hole_hidden"])
        self.assertEqual(final_state["round"]["dealer"]["score"], 25)  # 10 + 6 + 9
        self.assertEqual(final_state["round"]["hands"][0]["outcome"], "win")
        self.assertEqual(final_state["player"]["coins"], 1050)

    def test_natural_blackjack_casino_vs_classic_mode(self) -> None:
        player, _ = self.engine.get_state(None)
        rigged_casino = [
            _c("7", "C"),
            _c("10", "D"),  # dealer[1] -> 18
            _c("8", "S"),   # dealer[0]
            _c("R", "H"),   # player[1] -> 21
            _c("A", "S"),   # player[0]
        ]
        with patch("blackjack_engine.build_shuffled_deck", return_value=rigged_casino):
            _, state = self.engine.deal(player.token, 100)

        self.assertEqual(state["round"]["phase"], "finished")
        self.assertEqual(state["round"]["hands"][0]["outcome"], "blackjack")
        self.assertEqual(state["round"]["hands"][0]["net"], 150)
        self.assertEqual(state["player"]["coins"], 1150)

        # Classic BlackJack.py mode pays 1:1
        self.engine.update_profile(player.token, rule_mode="classic")
        rigged_classic = [
            _c("7", "C"),
            _c("10", "D"),  # dealer[1] -> 18
            _c("8", "S"),   # dealer[0]
            _c("R", "H"),   # player[1] -> 21
            _c("A", "S"),   # player[0]
        ]
        with patch("blackjack_engine.build_shuffled_deck", return_value=rigged_classic):
            _, classic_state = self.engine.deal(player.token, 100)

        self.assertEqual(classic_state["round"]["phase"], "finished")
        self.assertEqual(classic_state["round"]["hands"][0]["outcome"], "win")
        self.assertEqual(classic_state["round"]["hands"][0]["net"], 100)
        self.assertEqual(classic_state["player"]["coins"], 1250)

    def test_double_down_and_bust(self) -> None:
        player, _ = self.engine.get_state(None)
        rigged = [
            _c("R", "C"),   # double draw -> 21 -> actually 5+6+10 = 21! Let's make 10+6+10=26 bust
            _c("7", "D"),   # dealer[1]
            _c("10", "S"),  # dealer[0]
            _c("6", "H"),   # player[1]
            _c("10", "D"),  # player[0]
        ]
        with patch("blackjack_engine.build_shuffled_deck", return_value=rigged):
            _, state = self.engine.deal(player.token, 100)
        self.assertTrue(state["round"]["hands"][0]["can_double"])

        _, after_double = self.engine.double(player.token)
        self.assertEqual(after_double["round"]["phase"], "finished")
        self.assertEqual(after_double["round"]["hands"][0]["bet"], 200)
        self.assertEqual(after_double["round"]["hands"][0]["outcome"], "bust")
        # Dealer did not draw because player busted
        self.assertEqual(len(after_double["round"]["dealer"]["cards"]), 2)
        self.assertEqual(after_double["player"]["coins"], 800)

    def test_split_pair_plays_both_hands(self) -> None:
        player, _ = self.engine.get_state(None)
        rigged = [
            _c("8", "C"),   # dealer draw -> 18? Wait: dealer starts 10+6=16, draws 2 -> 18
            _c("2", "D"),   # dealer draw
            _c("10", "H"),  # hand 2 second card -> 18
            _c("R", "S"),   # hand 1 second card -> 18? Let's make 8+10=18 & 8+9=17? Let's trace pops!
        ]
        # Stack pops from right (end):
        # 1. player[0] = 8S
        # 2. player[1] = 8H
        # 3. dealer[0] = 10S
        # 4. dealer[1] = 7D (17 -> dealer stands!)
        # 5. split hand 1 draw = 10C (18)
        # 6. split hand 2 draw = 9C (17)
        # 7. hit hand 1 = 3S (21 -> auto-stands & moves to hand 2!)
        rigged = [
            _c("3", "S"),   # hand 1 hit -> 21
            _c("9", "C"),   # hand 2 split card -> 17
            _c("10", "C"),  # hand 1 split card -> 18
            _c("7", "D"),   # dealer[1] -> 17
            _c("10", "S"),  # dealer[0]
            _c("8", "H"),   # player[1]
            _c("8", "S"),   # player[0]
        ]
        with patch("blackjack_engine.build_shuffled_deck", return_value=rigged):
            _, state = self.engine.deal(player.token, 100)
        self.assertTrue(state["round"]["hands"][0]["can_split"])

        _, split_state = self.engine.split(player.token)
        self.assertEqual(split_state["player"]["coins"], 800)
        self.assertEqual(len(split_state["round"]["hands"]), 2)
        self.assertEqual(split_state["round"]["active_hand_index"], 0)
        self.assertFalse(split_state["round"]["hands"][0]["can_split"])

        # Hit hand 1 -> reaches 21 -> auto-stands and activates hand 2
        _, after_hit = self.engine.hit(player.token)
        self.assertEqual(after_hit["round"]["phase"], "playing")
        self.assertEqual(after_hit["round"]["active_hand_index"], 1)

        # Stand hand 2 (17 vs dealer 17 -> push) while hand 1 (21 vs 17 -> win)
        _, final_state = self.engine.stand(player.token)
        self.assertEqual(final_state["round"]["phase"], "finished")
        self.assertEqual(final_state["round"]["hands"][0]["outcome"], "win")
        self.assertEqual(final_state["round"]["hands"][1]["outcome"], "push")
        self.assertEqual(final_state["player"]["coins"], 1100)

    def test_free_coin_rescue_and_bonus_cooldown_and_persistence(self) -> None:
        player, _ = self.engine.get_state(None)

        # Claim initial bonus (+250)
        _, after_bonus = self.engine.claim_free_coins(player.token, kind="bonus")
        self.assertEqual(after_bonus["player"]["coins"], STARTING_COINS + BONUS_COINS)

        # Second immediate bonus blocked by cooldown
        with self.assertRaises(GameError) as ctx:
            self.engine.claim_free_coins(player.token, kind="bonus")
        self.assertEqual(ctx.exception.code, "bonus_cooldown")

        # Lose all coins to test rescue refill
        rigged = [
            _c("9", "C"),
            _c("R", "D"),   # dealer[1] -> 20
            _c("10", "S"),  # dealer[0]
            _c("5", "H"),   # player[1] -> 15
            _c("10", "H"),  # player[0]
        ]
        with patch("blackjack_engine.build_shuffled_deck", return_value=rigged):
            self.engine.deal(player.token, STARTING_COINS + BONUS_COINS)
        _, broke_state = self.engine.stand(player.token)
        self.assertEqual(broke_state["player"]["coins"], 0)
        self.assertTrue(broke_state["economy"]["can_rescue"])

        _, rescued = self.engine.claim_free_coins(player.token, kind="rescue")
        self.assertEqual(rescued["player"]["coins"], RESCUE_TARGET_COINS)

        # Re-open DB from disk to verify persistence
        self.db.close()
        self.db = BlackjackDatabase(self.db_path)
        reloaded_engine = BlackjackEngine(self.db)
        _, reloaded_state = reloaded_engine.get_state(player.token)
        self.assertEqual(reloaded_state["player"]["coins"], RESCUE_TARGET_COINS)
        self.assertEqual(reloaded_state["player"]["stats"]["hands_played"], 1)


class TestHTTPServer(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp_dir = tempfile.TemporaryDirectory()
        self.db_path = Path(self.tmp_dir.name) / "http_bj.db"
        self.server = create_server(host="127.0.0.1", port=0, db_path=self.db_path)
        self.port = self.server.server_address[1]
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()

        self.jar = http.cookiejar.CookieJar()
        self.opener = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(self.jar))

    def tearDown(self) -> None:
        self.server.shutdown()
        self.server.engine.db.close()
        self.server.server_close()
        self.tmp_dir.cleanup()

    def _request(self, path: str, method: str = "GET", body: dict = None) -> tuple:
        url = f"http://127.0.0.1:{self.port}{path}"
        data = json.dumps(body).encode("utf-8") if body is not None else None
        headers = {"Content-Type": "application/json"} if body is not None else {}
        req = urllib.request.Request(url, data=data, headers=headers, method=method)
        with self.opener.open(req) as resp:
            return resp.status, resp.read().decode("utf-8")

    def test_full_http_round_and_static_security(self) -> None:
        status, html = self._request("/")
        self.assertEqual(status, 200)
        self.assertIn("Royale 21", html)

        status, health_raw = self._request("/api/health")
        self.assertEqual(status, 200)
        self.assertEqual(json.loads(health_raw), {"ok": True})

        _, state_raw = self._request("/api/state")
        state = json.loads(state_raw)
        self.assertEqual(state["player"]["coins"], 1000)
        self.assertTrue(len(list(self.jar)) >= 1)

        _, nick_raw = self._request(
            "/api/player/profile", method="POST", body={"nickname": "PaulEDHEC"}
        )
        self.assertEqual(json.loads(nick_raw)["player"]["nickname"], "PaulEDHEC")

        _, deal_raw = self._request("/api/game/deal", method="POST", body={"bet": 25})
        deal_state = json.loads(deal_raw)
        if deal_state["round"]["phase"] == "playing":
            _, stand_raw = self._request("/api/game/stand", method="POST", body={})
            stand_state = json.loads(stand_raw)
            self.assertEqual(stand_state["round"]["phase"], "finished")

        _, board_raw = self._request("/api/leaderboard")
        board = json.loads(board_raw)["leaderboard"]
        self.assertTrue(any(p["nickname"] == "PaulEDHEC" for p in board))

        # Path traversal should return 404
        with self.assertRaises(urllib.error.HTTPError) as err:
            self._request("/../BlackJack.py")
        self.assertEqual(err.exception.code, 404)

    def test_dual_stack_localhost_and_ipv4(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            srv = create_server(host="0.0.0.0", port=0, db_path=Path(tmp) / "dual.db")
            port = srv.server_address[1]
            t = threading.Thread(target=srv.serve_forever, daemon=True)
            t.start()
            try:
                for host in ("localhost", "127.0.0.1"):
                    with urllib.request.urlopen(f"http://{host}:{port}/api/health") as resp:
                        self.assertEqual(resp.status, 200)
                        self.assertEqual(json.loads(resp.read().decode("utf-8")), {"ok": True})
            finally:
                srv.shutdown()
                srv.engine.db.close()
                srv.server_close()


if __name__ == "__main__":
    unittest.main()
