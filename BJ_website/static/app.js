(() => {
  "use strict";

  const TOKEN_KEY = "royale21_player_token";
  const LANG_KEY = "royale21_lang";
  const SOUND_KEY = "royale21_sound";
  const LAST_BET_KEY = "royale21_last_bet";

  const SUIT_META = {
    S: { symbol: "\u2660", red: false },
    H: { symbol: "\u2665", red: true },
    D: { symbol: "\u2666", red: true },
    C: { symbol: "\u2663", red: false },
  };

  const I18N = {
    en: {
      brandSubtitle: "Free-to-Play Virtual Coins",
      dealerLabel: "DEALER",
      playerDefault: "PLAYER",
      waitingDeal: "Cards dealt here",
      yourCards: "Your hand",
      currentBet: "Your Bet",
      coinsUnit: "coins",
      clearBtn: "Clear",
      maxBtn: "Max",
      dealBtn: "Deal",
      hitBtn: "Hit",
      standBtn: "Stand",
      doubleBtn: "Double",
      splitBtn: "Split",
      footerNote:
        "100% Free-to-Play Virtual Coins • No Real Money • Powered by your BlackJack.py engine",
      settingsTitle: "Table Settings & Rules",
      nicknameLabel: "Player Nickname (for Leaderboard)",
      saveBtn: "Save",
      ruleModeLabel: "Game Rules Mode",
      casinoModeTitle: "Casino Polish (3:2 Blackjack)",
      casinoModeDesc:
        "Natural 2-card Blackjack pays 3:2. Dealer checks for Blackjack immediately.",
      classicModeTitle: "Classic BlackJack.py (1:1)",
      classicModeDesc:
        "Exact 1:1 payouts from your original Python script. Dealer draws if you have a valid hand.",
      howToPlayTitle: "How Free Coins & Blackjack Work",
      leaderboardTitle: "Your Stats & Top Players",
      topPlayersTitle: "Top Free-Coin Players",
      recentHandsTitle: "Recent Hands",
      modeCasinoShort: "3:2 Casino",
      modeClassicShort: "1:1 Classic",
      feltCasino: "BLACKJACK PAYS 3 TO 2 • DEALER STANDS ON 17",
      feltClassic: "CLASSIC BLACKJACK.PY RULES • PAYS 1 TO 1 • DEALER STANDS ON 17",
      placeBetPrompt: "Place your bet with the chips below and press Deal",
      lowCoinsPrompt: "Out of coins! Claim your free +1,000 refill above",
      turnPrompt: "Your turn — choose your move below",
      pairPrompt: "Pair dealt! You can Split, Double, Hit, or Stand",
      dealerDrawing: "Dealer is revealing hand...",
      softPrefix: "Soft",
      bustBadge: "BUST",
      bjBadge: "BLACKJACK",
      handLabel: "Hand",
      yourHandLabel: "Your Hand",
      betTag: "Bet",
      doubledTag: "2×",
      rescueBtn: "Refill +1,000",
      bonusReadyBtn: "+250 Free Bonus",
      bonusWaitBtn: "Bonus in",
      outcomeLabels: {
        blackjack: "BLACKJACK",
        win: "WIN",
        lose: "LOSE",
        bust: "BUST",
        push: "PUSH",
      },
      bannerBlackjack: (net) => `BLACKJACK! +${net} coins`,
      bannerWin: (net) => `YOU WIN! +${net} coins`,
      bannerPush: "PUSH • Bet returned",
      bannerLose: (net) => `DEALER WINS (${net} coins)`,
      bannerBust: (net) => `BUST (${net} coins)`,
      bannerSplitNet: (net) =>
        net > 0
          ? `SPLIT SETTLED: +${net} coins`
          : net < 0
            ? `SPLIT SETTLED: ${net} coins`
            : "SPLIT SETTLED: EVEN (0)",
      statPlayed: "Hands Played",
      statWinRate: "Win Rate",
      statBlackjacks: "Blackjacks",
      statWon: "Total Returned",
      noLeaderboard: "Play a hand to appear on the leaderboard!",
      noHistory: "No completed hands yet.",
      youTag: "You",
      toastSavedNick: "Nickname updated!",
      toastSavedRule: "Table rules updated!",
      toastClaimedCoins: (amt) => `+${amt.toLocaleString()} free coins added!`,
      toastInvalidBet: "Select at least 5 coins to deal.",
      rulesBullets: [
        "Every player starts with 1,000 free virtual coins. No real money is ever used.",
        "If your balance drops below 5 coins, click Refill +1,000 anytime to keep playing for free.",
        "Claim +250 Free Bonus coins every 15 minutes from the top bar.",
        "Card values come directly from BlackJack.py: 2–10 face value, J/Q/K = 10, Ace = 11 or 1.",
        "Double doubles your bet and draws exactly one card. Split separates a matching pair into two hands.",
      ],
    },
    fr: {
      brandSubtitle: "Jetons Virtuels 100% Gratuits",
      dealerLabel: "CROUPIER",
      playerDefault: "JOUEUR",
      waitingDeal: "Cartes distribuées ici",
      yourCards: "Votre main",
      currentBet: "Votre Mise",
      coinsUnit: "jetons",
      clearBtn: "Effacer",
      maxBtn: "Max",
      dealBtn: "Distribuer",
      hitBtn: "Tirer",
      standBtn: "Rester",
      doubleBtn: "Doubler",
      splitBtn: "Séparer",
      footerNote:
        "Jetons Virtuels 100% Gratuits • Sans Argent Réel • Propulsé par votre moteur BlackJack.py",
      settingsTitle: "Paramètres & Règles",
      nicknameLabel: "Pseudo du joueur (pour le classement)",
      saveBtn: "Enregistrer",
      ruleModeLabel: "Mode de règles",
      casinoModeTitle: "Style Casino (Blackjack 3:2)",
      casinoModeDesc:
        "Le Blackjack naturel (2 cartes) paie 3:2. Le croupier vérifie le Blackjack immédiatement.",
      classicModeTitle: "Classique BlackJack.py (1:1)",
      classicModeDesc:
        "Gains exacts 1:1 de votre script Python original. Le croupier tire si une main est valide.",
      howToPlayTitle: "Jetons gratuits & Règles du jeu",
      leaderboardTitle: "Statistiques & Classement",
      topPlayersTitle: "Meilleurs Joueurs",
      recentHandsTitle: "Manches Récentes",
      modeCasinoShort: "Casino 3:2",
      modeClassicShort: "Classique 1:1",
      feltCasino: "LE BLACKJACK PAIE 3 POUR 2 • LE CROUPIER RESTE À 17",
      feltClassic: "RÈGLES BLACKJACK.PY • PAIE 1 POUR 1 • LE CROUPIER RESTE À 17",
      placeBetPrompt: "Placez votre mise avec les jetons ci-dessous puis Distribuer",
      lowCoinsPrompt: "Plus assez de jetons ! Rechargez +1 000 gratuits ci-dessus",
      turnPrompt: "À vous de jouer — choisissez votre action",
      pairPrompt: "Paire distribuée ! Vous pouvez Séparer, Doubler, Tirer ou Rester",
      dealerDrawing: "Le croupier révèle ses cartes...",
      softPrefix: "Souple",
      bustBadge: "DÉPASSÉ",
      bjBadge: "BLACKJACK",
      handLabel: "Main",
      yourHandLabel: "Votre Main",
      betTag: "Mise",
      doubledTag: "2×",
      rescueBtn: "Recharger +1 000",
      bonusReadyBtn: "+250 Bonus Gratuit",
      bonusWaitBtn: "Bonus dans",
      outcomeLabels: {
        blackjack: "BLACKJACK",
        win: "GAGNÉ",
        lose: "PERDU",
        bust: "DÉPASSÉ",
        push: "ÉGALITÉ",
      },
      bannerBlackjack: (net) => `BLACKJACK ! +${net} jetons`,
      bannerWin: (net) => `GAGNÉ ! +${net} jetons`,
      bannerPush: "ÉGALITÉ • Mise remboursée",
      bannerLose: (net) => `CROUPIER GAGNE (${net} jetons)`,
      bannerBust: (net) => `DÉPASSÉ (${net} jetons)`,
      bannerSplitNet: (net) =>
        net > 0
          ? `RÉSULTAT SPLIT : +${net} jetons`
          : net < 0
            ? `RÉSULTAT SPLIT : ${net} jetons`
            : "RÉSULTAT SPLIT : ÉGALITÉ (0)",
      statPlayed: "Manches jouées",
      statWinRate: "Taux de victoire",
      statBlackjacks: "Blackjacks",
      statWon: "Total remporté",
      noLeaderboard: "Jouez une manche pour apparaître au classement !",
      noHistory: "Aucune manche terminée.",
      youTag: "Vous",
      toastSavedNick: "Pseudo mis à jour !",
      toastSavedRule: "Règles mises à jour !",
      toastClaimedCoins: (amt) => `+${amt.toLocaleString()} jetons gratuits ajoutés !`,
      toastInvalidBet: "Misez au moins 5 jetons pour distribuer.",
      rulesBullets: [
        "Chaque joueur commence avec 1 000 jetons gratuits. Aucun argent réel n'est utilisé.",
        "Si votre solde passe sous 5 jetons, cliquez sur Recharger +1 000 gratuitement à tout moment.",
        "Réclamez +250 jetons bonus gratuits toutes les 15 minutes dans la barre supérieure.",
        "Les valeurs viennent de BlackJack.py : 2–10 valeur faciale, V/D/R = 10, As = 11 ou 1.",
        "Doubler double votre mise et tire exactement une carte. Séparer divise une paire en deux mains.",
      ],
    },
  };

  class SoundEffects {
    constructor() {
      this.enabled = localStorage.getItem(SOUND_KEY) !== "off";
      this.ctx = null;
    }

    toggle() {
      this.enabled = !this.enabled;
      localStorage.setItem(SOUND_KEY, this.enabled ? "on" : "off");
      return this.enabled;
    }

    _ensureCtx() {
      if (!this.enabled) return null;
      const AudioCtx = window.AudioContext || window.webkitAudioContext;
      if (!AudioCtx) return null;
      if (!this.ctx) {
        this.ctx = new AudioCtx();
      }
      if (this.ctx.state === "suspended") {
        this.ctx.resume().catch(() => {});
      }
      return this.ctx;
    }

    _tone(freq, duration, type = "sine", gainVal = 0.06, delay = 0) {
      const ctx = this._ensureCtx();
      if (!ctx) return;
      const now = ctx.currentTime + delay;
      const osc = ctx.createOscillator();
      const gain = ctx.createGain();
      osc.type = type;
      osc.frequency.setValueAtTime(freq, now);
      gain.gain.setValueAtTime(0.0001, now);
      gain.gain.exponentialRampToValueAtTime(gainVal, now + 0.015);
      gain.gain.exponentialRampToValueAtTime(0.0001, now + duration);
      osc.connect(gain);
      gain.connect(ctx.destination);
      osc.start(now);
      osc.stop(now + duration + 0.02);
    }

    chip() {
      this._tone(1180, 0.07, "triangle", 0.05);
      this._tone(1560, 0.05, "sine", 0.03, 0.025);
    }

    card() {
      this._tone(320, 0.06, "triangle", 0.045);
      this._tone(520, 0.05, "sine", 0.025, 0.02);
    }

    win() {
      this._tone(523.25, 0.14, "triangle", 0.06, 0);
      this._tone(659.25, 0.14, "triangle", 0.06, 0.09);
      this._tone(783.99, 0.22, "triangle", 0.07, 0.18);
    }

    blackjack() {
      this._tone(523.25, 0.12, "triangle", 0.07, 0);
      this._tone(659.25, 0.12, "triangle", 0.07, 0.08);
      this._tone(783.99, 0.14, "triangle", 0.07, 0.16);
      this._tone(1046.5, 0.3, "sine", 0.08, 0.24);
    }

    lose() {
      this._tone(240, 0.14, "sawtooth", 0.03, 0);
      this._tone(175, 0.22, "sawtooth", 0.03, 0.11);
    }
  }

  const sfx = new SoundEffects();

  const state = {
    lang: localStorage.getItem(LANG_KEY) === "fr" ? "fr" : "en",
    token: localStorage.getItem(TOKEN_KEY) || "",
    data: null,
    lastBet: Number(localStorage.getItem(LAST_BET_KEY)) || 10,
    stagedBet: Number(localStorage.getItem(LAST_BET_KEY)) || 10,
    lastRoundIdSettled: null,
    dealerVisibleCount: null,
    isRevealing: false,
    revealTimers: [],
    bonusSecondsLeft: 0,
    busy: false,
  };

  // DOM References
  const el = {
    coinBalance: document.getElementById("coinBalance"),
    coinDelta: document.getElementById("coinDelta"),
    claimCoinsBtn: document.getElementById("claimCoinsBtn"),
    claimCoinsLabel: document.getElementById("claimCoinsLabel"),
    langToggleBtn: document.getElementById("langToggleBtn"),
    langBadge: document.getElementById("langBadge"),
    soundToggleBtn: document.getElementById("soundToggleBtn"),
    soundOnIcon: document.getElementById("soundOnIcon"),
    soundOffIcon: document.getElementById("soundOffIcon"),
    leaderboardBtn: document.getElementById("leaderboardBtn"),
    settingsBtn: document.getElementById("settingsBtn"),
    feltRuleText: document.getElementById("feltRuleText"),
    dealerScorePill: document.getElementById("dealerScorePill"),
    dealerCards: document.getElementById("dealerCards"),
    tableBanner: document.getElementById("tableBanner"),
    playerHandsContainer: document.getElementById("playerHandsContainer"),
    bettingControls: document.getElementById("bettingControls"),
    playingControls: document.getElementById("playingControls"),
    stagedBetValue: document.getElementById("stagedBetValue"),
    ruleBadge: document.getElementById("ruleBadge"),
    clearBetBtn: document.getElementById("clearBetBtn"),
    doubleBetBtn: document.getElementById("doubleBetBtn"),
    maxBetBtn: document.getElementById("maxBetBtn"),
    dealBtn: document.getElementById("dealBtn"),
    hitBtn: document.getElementById("hitBtn"),
    standBtn: document.getElementById("standBtn"),
    doubleBtn: document.getElementById("doubleBtn"),
    splitBtn: document.getElementById("splitBtn"),
    toast: document.getElementById("toast"),
    settingsModal: document.getElementById("settingsModal"),
    leaderboardModal: document.getElementById("leaderboardModal"),
    nicknameInput: document.getElementById("nicknameInput"),
    saveNicknameBtn: document.getElementById("saveNicknameBtn"),
    rulesList: document.getElementById("rulesList"),
    personalStatsGrid: document.getElementById("personalStatsGrid"),
    leaderboardList: document.getElementById("leaderboardList"),
    historyList: document.getElementById("historyList"),
  };

  function t() {
    return I18N[state.lang];
  }

  function displayRank(rank) {
    if (rank === "?") return "?";
    if (state.lang === "en") {
      if (rank === "V") return "J";
      if (rank === "D") return "Q";
      if (rank === "R") return "K";
    }
    return rank;
  }

  function showToast(msg) {
    el.toast.textContent = msg;
    el.toast.classList.remove("hidden");
    clearTimeout(showToast._timer);
    showToast._timer = setTimeout(() => {
      el.toast.classList.add("hidden");
    }, 2600);
  }

  function showCoinDelta(delta) {
    if (!delta) return;
    el.coinDelta.textContent = delta > 0 ? `+${delta.toLocaleString()}` : `${delta.toLocaleString()}`;
    el.coinDelta.className = "coin-delta";
    void el.coinDelta.offsetWidth;
    el.coinDelta.classList.add(delta > 0 ? "show-up" : "show-down");
    clearTimeout(showCoinDelta._timer);
    showCoinDelta._timer = setTimeout(() => {
      el.coinDelta.className = "coin-delta";
    }, 1100);
  }

  async function api(path, method = "GET", body = null) {
    const headers = {};
    if (state.token) {
      headers["X-Player-Token"] = state.token;
    }
    if (body !== null) {
      headers["Content-Type"] = "application/json";
    }
    const res = await fetch(path, {
      method,
      headers,
      credentials: "same-origin",
      body: body !== null ? JSON.stringify(body) : undefined,
    });
    const payload = await res.json();
    if (!res.ok) {
      throw new Error(payload.message || "Request failed");
    }
    if (payload.player && payload.player.token) {
      state.token = payload.player.token;
      localStorage.setItem(TOKEN_KEY, state.token);
    }
    return payload;
  }

  function clearRevealTimers() {
    for (const id of state.revealTimers) {
      clearTimeout(id);
    }
    state.revealTimers = [];
    state.isRevealing = false;
    state.dealerVisibleCount = null;
  }

  function createCardElement(card) {
    const cardEl = document.createElement("div");
    if (card.rank === "?") {
      cardEl.className = "playing-card card-back";
      cardEl.setAttribute("aria-label", "Hidden card");
      return cardEl;
    }

    const suitInfo = SUIT_META[card.suit] || { symbol: "♠", red: false };
    const rankLabel = displayRank(card.rank);
    cardEl.className = `playing-card ${suitInfo.red ? "suit-red" : ""}`;
    cardEl.setAttribute("aria-label", `${rankLabel}${suitInfo.symbol}`);

    const cornerTL = document.createElement("div");
    cornerTL.className = "card-corner top-left";
    const rTL = document.createElement("span");
    rTL.className = "card-rank";
    rTL.textContent = rankLabel;
    const sTL = document.createElement("span");
    sTL.className = "card-suit-mini";
    sTL.textContent = suitInfo.symbol;
    cornerTL.append(rTL, sTL);

    const cornerBR = document.createElement("div");
    cornerBR.className = "card-corner bottom-right";
    const rBR = document.createElement("span");
    rBR.className = "card-rank";
    rBR.textContent = rankLabel;
    const sBR = document.createElement("span");
    sBR.className = "card-suit-mini";
    sBR.textContent = suitInfo.symbol;
    cornerBR.append(rBR, sBR);

    const center = document.createElement("div");
    center.className = "card-center";
    if (["V", "D", "R", "A"].includes(card.rank)) {
      const badge = document.createElement("div");
      badge.className = "card-court-badge";
      const letter = document.createElement("span");
      letter.className = "court-letter";
      letter.textContent = rankLabel;
      const suit = document.createElement("span");
      suit.className = "court-suit";
      suit.textContent = suitInfo.symbol;
      badge.append(letter, suit);
      center.appendChild(badge);
    } else {
      const hero = document.createElement("span");
      hero.className = "card-suit-hero";
      hero.textContent = suitInfo.symbol;
      center.appendChild(hero);
    }

    cardEl.append(cornerTL, center, cornerBR);
    return cardEl;
  }

  function applyTranslations() {
    const dict = t();
    document.documentElement.lang = state.lang;
    el.langBadge.textContent = state.lang.toUpperCase();

    document.querySelectorAll("[data-i18n]").forEach((node) => {
      const key = node.getAttribute("data-i18n");
      if (typeof dict[key] === "string") {
        node.textContent = dict[key];
      }
    });

    el.rulesList.innerHTML = "";
    dict.rulesBullets.forEach((line) => {
      const li = document.createElement("li");
      li.textContent = line;
      el.rulesList.appendChild(li);
    });
  }

  function syncSoundIcon() {
    el.soundOnIcon.classList.toggle("hidden", !sfx.enabled);
    el.soundOffIcon.classList.toggle("hidden", sfx.enabled);
  }

  function formatCountdown(seconds) {
    const mins = Math.floor(seconds / 60);
    const secs = seconds % 60;
    return `${mins}:${String(secs).padStart(2, "0")}`;
  }

  function renderEconomy(data) {
    const { player, economy, round } = data;
    el.coinBalance.textContent = player.coins.toLocaleString();

    const btn = el.claimCoinsBtn;
    btn.classList.remove("rescue-pulse");

    if (economy.can_rescue) {
      btn.disabled = false;
      btn.classList.add("rescue-pulse");
      el.claimCoinsLabel.textContent = t().rescueBtn;
    } else if (economy.can_claim_bonus) {
      btn.disabled = round && round.phase === "playing";
      el.claimCoinsLabel.textContent = t().bonusReadyBtn;
    } else {
      btn.disabled = true;
      el.claimCoinsLabel.textContent = `${t().bonusWaitBtn} ${formatCountdown(state.bonusSecondsLeft)}`;
    }
  }

  function computePartialDealerScore(cards) {
    let score = 0;
    let aces = 0;
    for (const c of cards) {
      if (["V", "D", "R"].includes(c.rank)) score += 10;
      else if (c.rank === "A") {
        score += 11;
        aces += 1;
      } else if (c.rank !== "?") {
        score += Number(c.rank);
      }
    }
    while (score > 21 && aces > 0) {
      score -= 10;
      aces -= 1;
    }
    return score;
  }

  function renderDealer(round) {
    el.dealerCards.innerHTML = "";
    if (!round) {
      el.dealerCards.classList.add("empty-slot");
      const ph = document.createElement("div");
      ph.className = "card-placeholder";
      ph.textContent = t().waitingDeal;
      el.dealerCards.appendChild(ph);
      el.dealerScorePill.classList.add("hidden");
      return;
    }

    el.dealerCards.classList.remove("empty-slot");
    const fullCards = round.dealer.cards;
    const countToShow =
      state.dealerVisibleCount !== null
        ? Math.min(state.dealerVisibleCount, fullCards.length)
        : fullCards.length;
    const visibleSlice = fullCards.slice(0, countToShow);

    visibleSlice.forEach((card) => {
      el.dealerCards.appendChild(createCardElement(card));
    });

    const showingScore =
      state.dealerVisibleCount !== null && countToShow < fullCards.length
        ? computePartialDealerScore(visibleSlice)
        : round.dealer.score;

    el.dealerScorePill.classList.remove("hidden", "score-bust", "score-bj");
    if (round.dealer.hole_hidden) {
      el.dealerScorePill.textContent = `${showingScore}+`;
    } else {
      el.dealerScorePill.textContent =
        showingScore > 21 ? `${t().bustBadge} ${showingScore}` : `${showingScore}`;
      if (showingScore > 21) el.dealerScorePill.classList.add("score-bust");
      else if (showingScore === 21 && visibleSlice.length === 2) {
        el.dealerScorePill.classList.add("score-bj");
      }
    }
  }

  function renderPlayerHands(data) {
    const { player, round } = data;
    el.playerHandsContainer.innerHTML = "";

    if (!round) {
      const box = document.createElement("div");
      box.className = "player-hand-box";
      const header = document.createElement("div");
      header.className = "zone-header";
      const lbl = document.createElement("span");
      lbl.className = "zone-label";
      lbl.textContent = player.nickname;
      header.appendChild(lbl);

      const row = document.createElement("div");
      row.className = "cards-row empty-slot";
      const ph = document.createElement("div");
      ph.className = "card-placeholder";
      ph.textContent = t().yourCards;
      row.appendChild(ph);

      box.append(header, row);
      el.playerHandsContainer.appendChild(box);
      return;
    }

    const isSplit = round.hands.length > 1;
    round.hands.forEach((hand, idx) => {
      const box = document.createElement("div");
      box.className = "player-hand-box";
      if (hand.is_active && !state.isRevealing) {
        box.classList.add("active-hand");
      }

      const header = document.createElement("div");
      header.className = "zone-header";

      const label = document.createElement("span");
      label.className = "zone-label";
      label.textContent = isSplit ? `${t().handLabel} ${idx + 1}` : player.nickname;

      const scorePill = document.createElement("span");
      scorePill.className = "score-pill";
      if (hand.score > 21) {
        scorePill.classList.add("score-bust");
        scorePill.textContent = `${t().bustBadge} ${hand.score}`;
      } else if (hand.outcome === "blackjack") {
        scorePill.classList.add("score-bj");
        scorePill.textContent = `${t().bjBadge} 21`;
      } else if (hand.soft && hand.score < 21) {
        scorePill.textContent = `${t().softPrefix} ${hand.score}`;
      } else {
        scorePill.textContent = `${hand.score}`;
      }
      header.append(label, scorePill);

      const cardsRow = document.createElement("div");
      cardsRow.className = "cards-row";
      hand.cards.forEach((c) => cardsRow.appendChild(createCardElement(c)));

      const metaRow = document.createElement("div");
      metaRow.className = "hand-meta-row";

      const betTag = document.createElement("span");
      betTag.className = "bet-tag";
      betTag.textContent = `${t().betTag}: ${hand.bet}${hand.doubled ? ` (${t().doubledTag})` : ""}`;
      metaRow.appendChild(betTag);

      if (round.phase === "finished" && !state.isRevealing && hand.outcome) {
        const out = document.createElement("span");
        out.className = `outcome-tag outcome-${hand.outcome}`;
        const labelText = t().outcomeLabels[hand.outcome] || hand.outcome.toUpperCase();
        const netStr = hand.net > 0 ? ` +${hand.net}` : hand.net < 0 ? ` ${hand.net}` : " 0";
        out.textContent = `${labelText}${netStr}`;
        metaRow.appendChild(out);
      }

      box.append(header, cardsRow, metaRow);
      el.playerHandsContainer.appendChild(box);
    });
  }

  function renderBanner(data) {
    const { player, economy, round } = data;
    const banner = el.tableBanner;
    banner.className = "table-banner";

    if (!round) {
      banner.classList.add("banner-neutral");
      banner.textContent = economy.can_rescue ? t().lowCoinsPrompt : t().placeBetPrompt;
      return;
    }

    if (round.phase === "playing") {
      banner.classList.add("banner-neutral");
      const activeHand = round.hands[round.active_hand_index];
      banner.textContent = activeHand && activeHand.can_split ? t().pairPrompt : t().turnPrompt;
      return;
    }

    if (state.isRevealing) {
      banner.classList.add("banner-neutral");
      banner.textContent = t().dealerDrawing;
      return;
    }

    if (round.hands.length > 1) {
      banner.classList.add(
        round.net > 0 ? "banner-win" : round.net < 0 ? "banner-lose" : "banner-push"
      );
      banner.textContent = t().bannerSplitNet(round.net);
      return;
    }

    const hand = round.hands[0];
    if (hand.outcome === "blackjack") {
      banner.classList.add("banner-bj");
      banner.textContent = t().bannerBlackjack(hand.net);
    } else if (hand.outcome === "win") {
      banner.classList.add("banner-win");
      banner.textContent = t().bannerWin(hand.net);
    } else if (hand.outcome === "push") {
      banner.classList.add("banner-push");
      banner.textContent = t().bannerPush;
    } else if (hand.outcome === "bust") {
      banner.classList.add("banner-lose");
      banner.textContent = t().bannerBust(hand.net);
    } else {
      banner.classList.add("banner-lose");
      banner.textContent = t().bannerLose(hand.net);
    }

    if (player.coins < economy.min_bet) {
      banner.textContent += ` • ${t().lowCoinsPrompt}`;
    }
  }

  function clampStagedBet(coins, minBet) {
    if (coins < minBet) {
      state.stagedBet = 0;
      return;
    }
    if (state.stagedBet < minBet) {
      state.stagedBet = Math.min(10, coins);
    } else if (state.stagedBet > coins) {
      state.stagedBet = coins;
    }
  }

  function renderControls(data) {
    const { player, economy, round } = data;
    const isPlaying = Boolean(round && round.phase === "playing");

    el.feltRuleText.textContent =
      player.rule_mode === "classic" ? t().feltClassic : t().feltCasino;
    el.ruleBadge.textContent =
      player.rule_mode === "classic" ? t().modeClassicShort : t().modeCasinoShort;

    if (isPlaying) {
      el.bettingControls.classList.add("hidden");
      el.playingControls.classList.remove("hidden");

      const activeHand = round.hands[round.active_hand_index];
      el.hitBtn.disabled = state.busy || !activeHand || !activeHand.can_hit;
      el.standBtn.disabled = state.busy || !activeHand || !activeHand.can_stand;
      el.doubleBtn.disabled = state.busy || !activeHand || !activeHand.can_double;
      el.splitBtn.disabled = state.busy || !activeHand || !activeHand.can_split;
      return;
    }

    el.playingControls.classList.add("hidden");
    el.bettingControls.classList.remove("hidden");

    clampStagedBet(player.coins, economy.min_bet);
    el.stagedBetValue.textContent = state.stagedBet.toLocaleString();

    const controlsLocked = state.busy || state.isRevealing;
    document.querySelectorAll(".chip").forEach((chipBtn) => {
      const val = Number(chipBtn.getAttribute("data-chip"));
      chipBtn.disabled =
        controlsLocked ||
        player.coins < economy.min_bet ||
        state.stagedBet >= player.coins ||
        (val > player.coins && state.stagedBet === 0);
    });

    el.clearBetBtn.disabled = controlsLocked || state.stagedBet === 0;
    el.doubleBetBtn.disabled = controlsLocked || player.coins < economy.min_bet;
    el.maxBetBtn.disabled = controlsLocked || player.coins < economy.min_bet;
    el.dealBtn.disabled =
      controlsLocked || state.stagedBet < economy.min_bet || state.stagedBet > player.coins;
  }

  function renderModals(data) {
    const { player, history, leaderboard } = data;
    if (document.activeElement !== el.nicknameInput) {
      el.nicknameInput.value = player.nickname;
    }
    const radio = document.querySelector(
      `input[name="ruleMode"][value="${player.rule_mode}"]`
    );
    if (radio) radio.checked = true;

    // Personal stats cards
    const s = player.stats;
    const statsItems = [
      [t().statPlayed, s.hands_played.toLocaleString()],
      [t().statWinRate, `${s.win_rate}%`],
      [t().statBlackjacks, s.blackjacks.toLocaleString()],
      [t().statWon, s.total_won.toLocaleString()],
    ];
    el.personalStatsGrid.innerHTML = "";
    statsItems.forEach(([label, val]) => {
      const card = document.createElement("div");
      card.className = "stat-card";
      const sp = document.createElement("span");
      sp.textContent = label;
      const st = document.createElement("strong");
      st.textContent = val;
      card.append(sp, st);
      el.personalStatsGrid.appendChild(card);
    });

    // Leaderboard
    el.leaderboardList.innerHTML = "";
    if (!leaderboard.length) {
      const empty = document.createElement("p");
      empty.className = "list-row-sub";
      empty.textContent = t().noLeaderboard;
      el.leaderboardList.appendChild(empty);
    } else {
      leaderboard.forEach((entry, idx) => {
        const row = document.createElement("div");
        const isMe = entry.player_id === player.id;
        row.className = `list-row ${isMe ? "is-me" : ""}`;

        const left = document.createElement("div");
        left.className = "list-row-left";
        const name = document.createElement("strong");
        name.textContent = `#${idx + 1} ${entry.nickname}${isMe ? ` (${t().youTag})` : ""}`;
        const sub = document.createElement("span");
        sub.className = "list-row-sub";
        sub.textContent = `${entry.hands_won}/${entry.hands_played} W • ${entry.blackjacks} BJ`;
        left.append(name, sub);

        const right = document.createElement("span");
        right.className = "mono text-gold";
        right.textContent = entry.coins.toLocaleString();

        row.append(left, right);
        el.leaderboardList.appendChild(row);
      });
    }

    // Recent History
    el.historyList.innerHTML = "";
    if (!history.length) {
      const empty = document.createElement("p");
      empty.className = "list-row-sub";
      empty.textContent = t().noHistory;
      el.historyList.appendChild(empty);
    } else {
      history.forEach((item) => {
        const row = document.createElement("div");
        row.className = "list-row";

        const left = document.createElement("div");
        left.className = "list-row-left";
        const mainText = document.createElement("strong");
        const outcomeBadges = item.summary
          .map((h) => t().outcomeLabels[h.outcome] || h.outcome)
          .join(" / ");
        mainText.textContent = outcomeBadges;

        const sub = document.createElement("span");
        sub.className = "list-row-sub";
        const scoresStr = item.summary.map((h) => `${h.score}`).join(" & ");
        const dealerScore = item.summary[0] ? item.summary[0].dealer_score : "-";
        sub.textContent = `${t().betTag}: ${item.total_bet} • ${scoresStr} vs ${dealerScore}`;
        left.append(mainText, sub);

        const right = document.createElement("span");
        right.className = `mono ${
          item.net > 0 ? "text-pos" : item.net < 0 ? "text-neg" : ""
        }`;
        right.textContent = item.net > 0 ? `+${item.net}` : `${item.net}`;

        row.append(left, right);
        el.historyList.appendChild(row);
      });
    }
  }

  function renderAll(data) {
    state.data = data;
    state.bonusSecondsLeft = data.economy.bonus_cooldown_seconds;
    renderEconomy(data);
    renderDealer(data.round);
    renderPlayerHands(data);
    renderBanner(data);
    renderControls(data);
    renderModals(data);
  }

  function celebrateRoundOutcome(round) {
    if (!round || round.phase !== "finished") return;
    if (round.round_id === state.lastRoundIdSettled) return;
    state.lastRoundIdSettled = round.round_id;

    const hasBj = round.hands.some((h) => h.outcome === "blackjack");
    if (hasBj) {
      sfx.blackjack();
    } else if (round.net > 0) {
      sfx.win();
    } else if (round.net < 0) {
      sfx.lose();
    }

    if (round.total_payout > 0) {
      showCoinDelta(round.total_payout);
    }
  }

  function applyServerState(nextData, animateDealer = false) {
    const prevRound = state.data ? state.data.round : null;
    const nextRound = nextData.round;

    clearRevealTimers();

    if (
      prevRound &&
      prevRound.phase === "playing" &&
      nextRound &&
      nextRound.phase === "finished"
    ) {
      state.stagedBet = Math.min(state.lastBet, nextData.player.coins);
    }

    if (
      animateDealer &&
      nextRound &&
      nextRound.phase === "finished" &&
      nextRound.round_id !== state.lastRoundIdSettled
    ) {
      const dealerTotal = nextRound.dealer.cards.length;
      const shouldStepReveal =
        prevRound &&
        prevRound.round_id === nextRound.round_id &&
        dealerTotal >= 2;

      if (shouldStepReveal && dealerTotal > 2) {
        state.isRevealing = true;
        state.dealerVisibleCount = 2;
        renderAll(nextData);

        for (let count = 3; count <= dealerTotal; count += 1) {
          const delay = (count - 2) * 320;
          const timerId = setTimeout(() => {
            state.dealerVisibleCount = count;
            sfx.card();
            if (count === dealerTotal) {
              state.isRevealing = false;
              state.dealerVisibleCount = null;
              celebrateRoundOutcome(nextRound);
            }
            renderAll(state.data);
          }, delay);
          state.revealTimers.push(timerId);
        }
        return;
      }
    }

    renderAll(nextData);
    if (nextRound && nextRound.phase === "finished") {
      celebrateRoundOutcome(nextRound);
    }
  }

  async function runAction(fn) {
    if (state.busy) return;
    state.busy = true;
    if (state.data) renderControls(state.data);
    try {
      await fn();
    } catch (err) {
      showToast(err.message || "Error");
    } finally {
      state.busy = false;
      if (state.data) renderControls(state.data);
    }
  }

  async function handleDeal() {
    if (!state.data) return;
    const { player, economy } = state.data;
    if (state.stagedBet < economy.min_bet || state.stagedBet > player.coins) {
      showToast(t().toastInvalidBet);
      return;
    }
    const betToPlace = state.stagedBet;
    state.lastBet = betToPlace;
    localStorage.setItem(LAST_BET_KEY, String(betToPlace));

    await runAction(async () => {
      sfx.card();
      showCoinDelta(-betToPlace);
      const next = await api("/api/game/deal", "POST", { bet: betToPlace });
      if (!next.round || next.round.phase !== "playing") {
        state.stagedBet = Math.min(betToPlace, next.player.coins);
      }
      applyServerState(next, false);
    });
  }

  async function handleMove(endpoint) {
    await runAction(async () => {
      sfx.card();
      const next = await api(endpoint, "POST", {});
      applyServerState(next, true);
    });
  }

  async function handleClaimCoins() {
    if (!state.data) return;
    const kind = state.data.economy.can_rescue ? "rescue" : "bonus";
    await runAction(async () => {
      const next = await api("/api/coins/refill", "POST", { kind });
      sfx.win();
      if (next.coin_grant) {
        showCoinDelta(next.coin_grant.amount);
        showToast(t().toastClaimedCoins(next.coin_grant.amount));
      }
      applyServerState(next, false);
    });
  }

  function openModal(modalEl) {
    modalEl.classList.remove("hidden");
  }

  function closeModal(modalEl) {
    modalEl.classList.add("hidden");
  }

  function bindEvents() {
    // Chips
    document.querySelectorAll(".chip").forEach((chipBtn) => {
      chipBtn.addEventListener("click", () => {
        if (!state.data || state.busy || state.isRevealing) return;
        const val = Number(chipBtn.getAttribute("data-chip"));
        const maxCoins = state.data.player.coins;
        if (state.stagedBet >= maxCoins) return;
        state.stagedBet = Math.min(maxCoins, state.stagedBet + val);
        sfx.chip();
        renderControls(state.data);
      });
    });

    el.clearBetBtn.addEventListener("click", () => {
      if (!state.data) return;
      state.stagedBet = 0;
      renderControls(state.data);
    });

    el.doubleBetBtn.addEventListener("click", () => {
      if (!state.data) return;
      const { player, economy } = state.data;
      const base = state.stagedBet > 0 ? state.stagedBet * 2 : economy.min_bet;
      state.stagedBet = Math.min(player.coins, base);
      sfx.chip();
      renderControls(state.data);
    });

    el.maxBetBtn.addEventListener("click", () => {
      if (!state.data) return;
      state.stagedBet = state.data.player.coins;
      sfx.chip();
      renderControls(state.data);
    });

    el.dealBtn.addEventListener("click", handleDeal);
    el.hitBtn.addEventListener("click", () => handleMove("/api/game/hit"));
    el.standBtn.addEventListener("click", () => handleMove("/api/game/stand"));
    el.doubleBtn.addEventListener("click", () => handleMove("/api/game/double"));
    el.splitBtn.addEventListener("click", () => handleMove("/api/game/split"));
    el.claimCoinsBtn.addEventListener("click", handleClaimCoins);

    // Language Switcher
    el.langToggleBtn.addEventListener("click", () => {
      state.lang = state.lang === "en" ? "fr" : "en";
      localStorage.setItem(LANG_KEY, state.lang);
      applyTranslations();
      if (state.data) renderAll(state.data);
    });

    // Sound Switcher
    el.soundToggleBtn.addEventListener("click", () => {
      sfx.toggle();
      syncSoundIcon();
    });

    // Modals
    el.settingsBtn.addEventListener("click", () => openModal(el.settingsModal));
    el.leaderboardBtn.addEventListener("click", async () => {
      openModal(el.leaderboardModal);
      try {
        const fresh = await api("/api/state");
        applyServerState(fresh, false);
      } catch (_) {}
    });

    document.querySelectorAll("[data-close-modal]").forEach((btn) => {
      btn.addEventListener("click", () => {
        const targetId = btn.getAttribute("data-close-modal");
        closeModal(document.getElementById(targetId));
      });
    });

    [el.settingsModal, el.leaderboardModal].forEach((backdrop) => {
      backdrop.addEventListener("click", (evt) => {
        if (evt.target === backdrop) closeModal(backdrop);
      });
    });

    // Save Nickname
    el.saveNicknameBtn.addEventListener("click", async () => {
      const nickname = el.nicknameInput.value.trim();
      await runAction(async () => {
        const next = await api("/api/player/profile", "POST", { nickname });
        applyServerState(next, false);
        showToast(t().toastSavedNick);
      });
    });

    // Switch Rule Mode
    document.querySelectorAll('input[name="ruleMode"]').forEach((radio) => {
      radio.addEventListener("change", async (evt) => {
        const ruleMode = evt.target.value;
        await runAction(async () => {
          try {
            const next = await api("/api/player/profile", "POST", { rule_mode: ruleMode });
            applyServerState(next, false);
            showToast(t().toastSavedRule);
          } catch (err) {
            if (state.data) renderModals(state.data);
            throw err;
          }
        });
      });
    });

    // Keyboard shortcuts
    document.addEventListener("keydown", (evt) => {
      if (evt.key === "Escape") {
        closeModal(el.settingsModal);
        closeModal(el.leaderboardModal);
        return;
      }
      const tag = (evt.target && evt.target.tagName) || "";
      if (tag === "INPUT" || tag === "TEXTAREA") return;
      if (!el.settingsModal.classList.contains("hidden")) return;
      if (!el.leaderboardModal.classList.contains("hidden")) return;
      if (!state.data || state.busy || state.isRevealing) return;

      const round = state.data.round;
      const isPlaying = Boolean(round && round.phase === "playing");
      const k = evt.key.toLowerCase();

      if (isPlaying) {
        const active = round.hands[round.active_hand_index];
        if ((k === "h" || k === "t") && active && active.can_hit) {
          evt.preventDefault();
          handleMove("/api/game/hit");
        } else if ((k === "s" || k === "r") && active && active.can_stand) {
          evt.preventDefault();
          handleMove("/api/game/stand");
        } else if (k === "d" && active && active.can_double) {
          evt.preventDefault();
          handleMove("/api/game/double");
        } else if (k === "p" && active && active.can_split) {
          evt.preventDefault();
          handleMove("/api/game/split");
        }
      } else if (evt.key === "Enter" || evt.key === " ") {
        if (!el.dealBtn.disabled) {
          evt.preventDefault();
          handleDeal();
        }
      }
    });
  }

  function startBonusTicker() {
    setInterval(() => {
      if (!state.data) return;
      if (state.bonusSecondsLeft > 0) {
        state.bonusSecondsLeft -= 1;
        if (state.bonusSecondsLeft === 0) {
          state.data.economy.can_claim_bonus = true;
        }
        renderEconomy(state.data);
      }
    }, 1000);
  }

  async function init() {
    applyTranslations();
    syncSoundIcon();
    bindEvents();
    startBonusTicker();

    try {
      const initial = await api("/api/state");
      if (initial.round && initial.round.phase === "finished") {
        state.lastRoundIdSettled = initial.round.round_id;
      }
      applyServerState(initial, false);
    } catch (err) {
      showToast(err.message || "Failed to connect to server");
    }
  }

  init();
})();
