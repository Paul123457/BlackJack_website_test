"""Thread-safe SQLite persistence for Blackjack players, active rounds, and history."""

from dataclasses import dataclass
import json
from pathlib import Path
import secrets
import sqlite3
import threading
import time
from typing import Any, Dict, List, Optional

STARTING_COINS = 1000


@dataclass
class PlayerRecord:
    """Persistent player profile and free-coin wallet."""

    id: int
    token: str
    nickname: str
    coins: int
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
    """Thread-safe SQLite store for players, active rounds, and round history."""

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
            self._conn.execute("PRAGMA synchronous=NORMAL;")
            self._conn.execute("PRAGMA busy_timeout=5000;")
            self._conn.execute("PRAGMA foreign_keys=ON;")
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
                    rule_mode TEXT NOT NULL DEFAULT 'casino',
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

    def get_player_by_token(self, token: Optional[str]) -> Optional[PlayerRecord]:
        if not token:
            return None
        with self._lock:
            row = self._conn.execute(
                "SELECT * FROM players WHERE token = ?", (token,)
            ).fetchone()
            return self._row_to_player(row) if row is not None else None

    def get_player_by_id(self, player_id: int) -> Optional[PlayerRecord]:
        with self._lock:
            row = self._conn.execute(
                "SELECT * FROM players WHERE id = ?", (player_id,)
            ).fetchone()
            return self._row_to_player(row) if row is not None else None

    def get_or_create_player(self, token: Optional[str]) -> PlayerRecord:
        now = int(time.time())
        with self._lock:
            if token:
                existing = self.get_player_by_token(token)
                if existing is not None:
                    return existing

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
                    ) VALUES (?, 'casino', ?, ?, ?, ?, ?)
                    """,
                    (
                        player.id,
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
                SELECT id, total_bet, total_payout, net, summary_json, created_at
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