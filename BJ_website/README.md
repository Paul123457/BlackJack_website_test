# Royale 21 — Free Online Blackjack Website

A free-to-play online Blackjack website powered directly by your Python game logic in [`BlackJack.py`](BlackJack.py).

## Features

- **Powered by `BlackJack.py`**: The web backend imports `cartes` and `calculer_score` directly from `BlackJack.py` (while keeping `python3 BlackJack.py` runnable in the terminal).
- **100% Free Virtual Coins**:
  - Every new visitor starts with **1,000 free coins**.
  - **Free Rescue Refill (`+1,000`)**: Whenever a player's balance drops below 5 coins, they can refill immediately at no cost.
  - **Free Bonus (`+250`)**: Claimable every 15 minutes.
  - **SQLite Persistence**: Balances, player nicknames, stats, recent hands, and leaderboard rankings persist in `data/blackjack.db`.
- **Full Blackjack Gameplay**:
  - Card suits (`♠ ♥ ♦ ♣`), chip betting (`5`, `10`, `25`, `50`, `100`), **Hit**, **Stand**, **Double Down**, and **Split** on pairs.
  - Switchable rules in **Settings**: **Casino Polish (3:2 Blackjack)** or **Classic `BlackJack.py` (1:1)**.
- **Bilingual EN / FR Interface**: Instant toggle between English (`J/Q/K/A`) and French (`V/D/R/A`).
- **Zero External Dependencies**: Runs purely on Python 3.9+ standard library (`http.server` + `sqlite3`).

## Run Locally

```bash
python3 server.py
```

Then open [http://localhost:8000](http://localhost:8000) in your browser.

To run the original terminal game:

```bash
python3 BlackJack.py
```

## Run Tests

```bash
BLACKJACK_QUIET=1 python3 -m unittest discover -s tests -v
```

## Deploy Online (Railway / Render / Fly.io)

1. Push this project folder to a Git repository.
2. Create a Python Web Service on **Railway** or **Render**:
   - **Start Command**: `python3 server.py` (also defined in `Procfile`)
   - **Health Check Path**: `/api/health`
3. Optional environment variables:
   - `PORT`: Listening port (provided automatically by Railway/Render, defaults to `8000`)
   - `BLACKJACK_DB_PATH`: Path for SQLite database (defaults to `data/blackjack.db`; mount a persistent volume if you want player coins & leaderboard saved across redeploys)
