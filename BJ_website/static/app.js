(() => {
  "use strict";

  const LANG_KEY = "royale21_lang";
  const SOUND_KEY = "royale21_sound";
  const EV_COACH_KEY = "royale21_ev_coach";
  const DOUBLE_FACEDOWN_KEY = "royale21_double_facedown";
  const SESSION_START_KEY = "classicbj_session_start";

  function getSessionStart() {
    let val = sessionStorage.getItem(SESSION_START_KEY);
    if (!val) {
      val = String(Math.floor(Date.now() / 1000));
      sessionStorage.setItem(SESSION_START_KEY, val);
    }
    return Number(val);
  }

  const SUIT_META = {
    S: { symbol: "♠", red: false },
    H: { symbol: "♥", red: true },
    D: { symbol: "♦", red: true },
    C: { symbol: "♣", red: false },
  };

  const ERROR_MESSAGES = {
    fr: {
      invalid_nickname: "Le pseudo doit contenir entre 2 et 20 caractères.",
      round_in_progress: "Terminez la manche en cours avant cette action.",
      bonus_cooldown: "Le bonus n'est pas encore disponible.",
      invalid_refill_kind: "Demande de recharge invalide.",
      no_insurance_offer: "Aucune assurance n'est proposée actuellement.",
      insufficient_coins: "Jetons insuffisants pour cette action.",
      cannot_double: "Impossible de doubler sur cette main.",
      cannot_split: "Impossible de séparer cette main.",
      invalid_bet: "La mise minimale est de 5 jetons.",
      no_active_round: "Distribuez une nouvelle main d'abord.",
      table_not_found: "Table privée introuvable.",
      table_full: "Cette table est complète (5/5 joueurs).",
      betting_closed: "Les mises sont fermées pendant la manche.",
      not_your_turn: "Ce n'est pas votre tour de jouer.",
      not_in_round: "Vous êtes en attente pour cette manche.",
      not_seated: "Vous n'êtes plus assis à cette table.",
      server_error: "Erreur inattendue du serveur.",
    },
    en: {
      invalid_nickname: "Nickname must be between 2 and 20 characters.",
      round_in_progress: "Finish the current round first.",
      bonus_cooldown: "Free bonus is still on cooldown.",
      invalid_refill_kind: "Invalid coin refill request.",
      no_insurance_offer: "No insurance offer is currently active.",
      insufficient_coins: "Insufficient coins for this action.",
      cannot_double: "Cannot double down on this hand.",
      cannot_split: "Cannot split this hand.",
      invalid_bet: "Minimum bet is 5 coins.",
      no_active_round: "Deal a new hand first.",
      table_not_found: "Private room not found.",
      table_full: "This table is full (5/5 players).",
      betting_closed: "Betting is closed while a hand is in progress.",
      not_your_turn: "It is not your turn.",
      not_in_round: "You are sitting out this round.",
      not_seated: "You are no longer seated at this table.",
      server_error: "Unexpected server error.",
    },
  };

  const I18N = {
    fr: {
      soloModeBtn: "Solo",
      multiModeBtn: "Multijoueur",
      copyCodeBtn: "Copier le code",
      publicTableBtn: "Table Publique",
      createPrivateBtn: "Créer Table Privée",
      joinBtn: "Rejoindre",
      mpPublicRoomLabel: "TABLE PUBLIQUE",
      mpPrivateRoomLabel: (code) => `PRIVÉE : ${code}`,
      mpSeatsLabel: (count, max) => `${count}/${max} joueurs`,
      mpConfirmBetBtn: "Valider Mise",
      mpBetLockedBadge: (amt) => `Mise validée : ${amt}`,
      mpSittingOutBadge: "En attente (0 mise)",
      mpEmptySeatLabel: "Siège libre",
      mpTimerBetting: "Temps pour miser",
      mpTimerInsurance: "Temps pour l'assurance",
      mpTimerResults: "Prochaine donne dans",
      mpTurnTimerTag: (sec) => `${sec.toFixed(1)}s`,
      mpWaitingOtherTurn: (nick) => `Tour de ${nick}...`,
      mpYourTurnBanner: "À VOTRE TOUR ! (6s par action)",
      mpInsuranceDoneBanner: "Choix d'assurance enregistré — en attente des autres joueurs...",
      mpBettingBanner: "Placez votre mise avant la fin du chrono (8s) !",
      mpCodeCopied: (code) => `Code de salle copié : ${code}`,
      dealerLabel: "CROUPIER",
      playerDefault: "JOUEUR",
      waitingDeal: "Cartes distribuées ici",
      yourCards: "Votre main",
      currentBet: "Votre Mise",
      coinsUnit: "jetons",
      officialRulesTag: "Règles Officielles 3:2",
      clearBtn: "Effacer",
      maxBtn: "Max",
      dealBtn: "Distribuer",
      hitBtn: "Tirer",
      standBtn: "Rester",
      doubleBtn: "Doubler (3e)",
      splitBtn: "Séparer",
      hitKbd: "Espace",
      standKbd: "Entrée",
      doubleKbd: "D",
      splitKbd: "↓",
      evCoachHudLabel: "EV Coach",
      analyticsBtnLabel: "Analyse",
      footerNote:
        "Jetons Virtuels 100% Gratuits • Sans Argent Réel • Règles Officielles du Blackjack",
      settingsTitle: "Paramètres & Règles Officielles",
      nicknameLabel: "Pseudo du joueur (pour le classement)",
      saveBtn: "Enregistrer",
      doubleFaceDownTitle: "Double Face Down (Carte cachée)",
      doubleFaceDownDesc:
        "Distribue la 3e carte d'un Double face cachée jusqu'à la fin du tour",
      howToPlayTitle: "Règles Officielles du Blackjack",
      leaderboardTitle: "Analyse des Parties & Classement",
      tabAnalytics: "Analyse détaillée",
      tabHistory: "Historique",
      tabWrongChoices: "Historique des erreurs",
      topWrongChoicesTitle: "Top des mauvais choix (les plus fréquents)",
      topWrongChoicesDesc: "Classés par nombre de fois où tu as commis chaque erreur",
      wrongChoicesLogTitle: "Historique chronologique des erreurs",
      wrongChoicesLogDesc: "Toutes tes décisions sous-optimales récentes",
      kpiTotalMistakes: "Total mauvais choix",
      kpiUniqueMistakes: "Types d'erreurs distincts",
      kpiTopMistakeCount: "Erreur la plus fréquente",
      noWrongChoicesYet: "Aucun mauvais choix enregistré — jeu parfait jusqu'ici !",
      mistakeTimesLabel: (n) => `${n} fois`,
      mistakeShareSub: (share, avgLoss) =>
        `${share}% des erreurs • Perte EV moy. : -${avgLoss}%`,
      mistakeEntrySub: (cardsStr, dealerCard, chosenAct, chosenEv, bestAct, bestEv) =>
        `Main [${cardsStr}] vs ${dealerCard} • ${chosenAct} (${chosenEv}%) au lieu de ${bestAct} (${bestEv}%)`,
      tabRanking: "Classement",
      topPlayersTitle: "Meilleurs Joueurs",
      recentHandsTitle: "Dernières manches jouées",
      worstDealerTitle: "Cartes du croupier les plus perdantes (%)",
      worstDealerDesc: "Classées par % de défaite face à la carte visible du croupier",
      worstPlayerHandsTitle: "Tes mains de départ les plus perdantes (%)",
      worstPlayerHandsDesc: "Classées par % de défaite selon ta main initiale",
      worstMatchupsTitle: "Pires duels par % (Ta main vs Croupier)",
      actionsStatsTitle: "Bilan Double, Split & Assurance",
      benchmarkTitle: "Comparaison vs Coach EV (Mêmes donnes & mises)",
      benchmarkDesc:
        "Résultat net du Coach EV s'il avait misé exactement comme toi et pris la décision statistiquement optimale à chaque coup",
      benchOptimalSessionNet: "Solde net Coach EV (session)",
      benchActualSessionSub: (net, hands) =>
        `Ton solde session : ${net >= 0 ? "+" : ""}${net.toLocaleString()} (${hands} ${hands > 1 ? "donnes" : "donne"})`,
      benchOptimalWr: "Win Rate Tableau EV",
      benchDiffWr: "Différence Win Rate",
      benchAccuracy: "Décisions optimales",
      benchTheoryRef: (pct) => `Réf. théorique table : ${pct}%`,
      benchAvgEvLoss: (diff) => `Écart EV moyen/coup : ${diff >= 0 ? "+" : ""}${diff}%`,
      feltOfficial: "LE BLACKJACK PAIE 3 POUR 2 • LE CROUPIER RESTE À 17 • ASSURANCE 2:1",
      placeBetPrompt: "Placez votre mise avec les jetons ci-dessous puis Distribuer",
      lowCoinsPrompt: "Plus assez de jetons ! Rechargez +1 000 gratuits ci-dessus",
      turnPrompt: "À vous de jouer — choisissez votre action",
      pairPrompt: "Paire distribuée ! Vous pouvez Séparer, Doubler, Tirer ou Rester",
      insurancePrompt: "As du croupier ! Choisissez de prendre ou refuser l'assurance",
      insuranceTitle: "Le croupier montre un As — Prendre l'assurance ?",
      insuranceSub: (cost) =>
        `Coût : ${cost} jetons (moitié de la mise) • Paie 2:1 si le croupier a Blackjack`,
      acceptInsuranceLabel: (cost) => `Assurer (${cost})`,
      declineInsuranceBtn: "Refuser",
      dealerHoleFlipping: "Le croupier retourne sa carte cachée...",
      dealerDrawing: "Le croupier tire une carte...",
      softPrefix: "Souple",
      bustBadge: "DÉPASSÉ",
      bjBadge: "BLACKJACK",
      handLabel: "Main",
      betTag: "Mise",
      doubledTag: "Doublé 2×",
      rescueBtn: "Recharger +1 000",
      bonusReadyBtn: "+250 Bonus Gratuit",
      bonusWaitBtn: "Bonus dans",
      dealerCardTitle: (upcard) => `Croupier : ${upcard}`,
      dealerLossesSub: (losses, played) => `${losses} défaites / ${played} manches`,
      handLossesSub: (losses, busts, played) =>
        `${losses} défaites (${busts} busts) / ${played} manches`,
      matchupLossesSub: (losses, played) => `${losses} défaites sur ${played} manches`,
      actionBreakdownSub: (played, wins, losses) =>
        `${played} fois • ${wins} gagnées / ${losses} perdues`,
      winLossShort: (wins, losses) => `${wins}V / ${losses}D`,
      historyDealerTag: (upcard) => `Croupier : ${upcard}`,
      insuranceExplanation:
        "L'assurance a une espérance de gain négative (-7,69%) sans comptage : le croupier n'a un 10 caché que 4 fois sur 13 (30,8%) pour un gain de 2:1, soit une perte moyenne de 1 jeton tous les 13 jetons misés.",
      actionNames: {
        hit: "Tirer (Hit)",
        stand: "Rester (Stand)",
        double: "Doubler (Double)",
        split: "Séparer (Split)",
        accept_insurance: "Prendre l'assurance",
        decline_insurance: "Refuser l'assurance",
      },
      evGoodTitle: (chosenLabel, chosenEv) =>
        `Bonne décision (${chosenLabel}) : ${chosenEv}% d'espérance de gain (choix optimal).`,
      evBadTitle: (chosenLabel, chosenEv, bestLabel, bestEv) =>
        `Mauvaise décision : tu as fait ${chosenLabel} (${chosenEv}% d'espérance de gain) alors qu'il fallait faire ${bestLabel} (${bestEv}% d'espérance de gain).`,
      outcomeLabels: {
        blackjack: "BLACKJACK",
        win: "GAGNÉ",
        lose: "PERDU",
        bust: "DÉPASSÉ",
        push: "ÉGALITÉ",
      },
      heroTitleBj: "BLACKJACK NATUREL !",
      heroTitleWin: "VICTOIRE !",
      heroTitlePush: "ÉGALITÉ",
      heroTitleBust: "DÉPASSÉ (BUST)",
      heroTitleLose: "DÉFAITE",
      heroTitleSplitWin: "MANCHE GAGNÉE (SPLIT)",
      heroTitleSplitLose: "MANCHE PERDUE (SPLIT)",
      heroTitleSplitEven: "MANCHE NEUTRE (SPLIT)",
      heroSubReturned: (payout) => `Gain total crédité : ${payout} jetons`,
      heroSubPush: "Votre mise vous a été intégralement remboursée",
      heroSubLose: "Le croupier remporte cette manche",
      kpiHands: "Manches jouées",
      kpiWinRate: "Taux de victoire",
      kpiNetBalance: "Bilan net total",
      kpiBustRate: "Taux de dépassement",
      kpiBlackjacks: "Blackjacks (3:2)",
      kpiStreaks: "Série / Record",
      noAnalyticsYet: "Joue quelques manches pour débloquer l'analyse détaillée.",
      noLeaderboard: "Joue une manche pour apparaître au classement !",
      noHistory: "Aucune manche terminée.",
      youTag: "Vous",
      toastSavedNick: "Pseudo mis à jour !",
      toastClaimedCoins: (amt) => `+${amt.toLocaleString("fr-FR")} jetons gratuits ajoutés !`,
      toastInvalidBet: "Misez au moins 5 jetons pour distribuer.",
      actionDoubleName: "Double Down (3e carte)",
      actionSplitName: "Split (Paires séparées)",
      actionInsuranceName: "Assurance (As croupier)",
      rulesBullets: [
        "Chaque joueur démarre avec 1 000 jetons virtuels gratuits (recharge gratuite +1 000 si votre solde passe sous 5 jetons, et +250 toutes les 15 minutes).",
        "Mode Multijoueur : jusqu'à 5 joueurs par table (Publique ou Privée par code), 8s pour miser, 6s pour l'assurance, 6s par action et 3s de pause entre les donnes.",
        "Le Blackjack naturel (As + 10/V/D/R sur les 2 premières cartes) paie 3 pour 2 (3:2).",
        "Assurance : lorsque la carte visible du croupier est un As, vous pouvez miser la moitié de votre mise initiale ; l'assurance paie 2:1 si le croupier a Blackjack.",
        "Doubler (3e carte) : disponible uniquement lorsque vous avez 2 cartes en main pour recevoir une unique 3e carte, y compris après un Split.",
        "Sabot casino de 6 jeux (312 cartes) avec mélange automatique continu (CSM) à chaque donne.",
        "Séparer (Split) : permet de diviser une paire identique jusqu'à 4 mains maximum (3 splits). Sur une paire d'As séparée, une seule carte est distribuée par As.",
        "Le croupier tire jusqu'à atteindre au moins 17 et s'arrête sur tous les 17 (S17).",
      ],
    },
    en: {
      soloModeBtn: "Solo",
      multiModeBtn: "Multiplayer",
      copyCodeBtn: "Copy Code",
      publicTableBtn: "Public Table",
      createPrivateBtn: "Create Private Room",
      joinBtn: "Join",
      mpPublicRoomLabel: "PUBLIC TABLE",
      mpPrivateRoomLabel: (code) => `PRIVATE: ${code}`,
      mpSeatsLabel: (count, max) => `${count}/${max} players`,
      mpConfirmBetBtn: "Set Bet",
      mpBetLockedBadge: (amt) => `Bet set: ${amt}`,
      mpSittingOutBadge: "Sitting out (0 bet)",
      mpEmptySeatLabel: "Open Seat",
      mpTimerBetting: "Betting closes in",
      mpTimerInsurance: "Insurance closes in",
      mpTimerResults: "Next hand in",
      mpTurnTimerTag: (sec) => `${sec.toFixed(1)}s`,
      mpWaitingOtherTurn: (nick) => `${nick}'s turn...`,
      mpYourTurnBanner: "YOUR TURN! (6s per action)",
      mpInsuranceDoneBanner: "Insurance submitted — waiting for other seats...",
      mpBettingBanner: "Set your bet before the 8s countdown ends!",
      mpCodeCopied: (code) => `Room code copied: ${code}`,
      dealerLabel: "DEALER",
      playerDefault: "PLAYER",
      waitingDeal: "Cards dealt here",
      yourCards: "Your hand",
      currentBet: "Your Bet",
      coinsUnit: "coins",
      officialRulesTag: "Official 3:2 Rules",
      clearBtn: "Clear",
      maxBtn: "Max",
      dealBtn: "Deal",
      hitBtn: "Hit",
      standBtn: "Stand",
      doubleBtn: "Double (3rd)",
      splitBtn: "Split",
      hitKbd: "Space",
      standKbd: "Enter",
      doubleKbd: "D",
      splitKbd: "↓",
      evCoachHudLabel: "EV Coach",
      analyticsBtnLabel: "Analytics",
      footerNote:
        "100% Free Virtual Coins • No Real Money • Official Casino Blackjack Rules",
      settingsTitle: "Settings & Official Rules",
      nicknameLabel: "Player Nickname (for Leaderboard)",
      saveBtn: "Save",
      doubleFaceDownTitle: "Double Face Down",
      doubleFaceDownDesc:
        "Deals the 3rd card on a Double Down face-down until the round ends",
      howToPlayTitle: "Official Blackjack Rules",
      leaderboardTitle: "Game Analytics & Leaderboard",
      tabAnalytics: "Detailed Analytics",
      tabHistory: "History",
      tabWrongChoices: "Wrong Choices",
      topWrongChoicesTitle: "Top Wrong Choices (Most Repeated)",
      topWrongChoicesDesc: "Ranked by how many times you made each mistake",
      wrongChoicesLogTitle: "Wrong Choices History",
      wrongChoicesLogDesc: "Chronological log of your recent suboptimal decisions",
      kpiTotalMistakes: "Total Wrong Choices",
      kpiUniqueMistakes: "Distinct Mistake Types",
      kpiTopMistakeCount: "Most Repeated Mistake",
      noWrongChoicesYet: "No wrong choices recorded yet — optimal play so far!",
      mistakeTimesLabel: (n) => `${n}×`,
      mistakeShareSub: (share, avgLoss) =>
        `${share}% of mistakes • Avg EV loss: -${avgLoss}%`,
      mistakeEntrySub: (cardsStr, dealerCard, chosenAct, chosenEv, bestAct, bestEv) =>
        `Hand [${cardsStr}] vs ${dealerCard} • ${chosenAct} (${chosenEv}%) instead of ${bestAct} (${bestEv}%)`,
      tabRanking: "Leaderboard",
      topPlayersTitle: "Top Players",
      recentHandsTitle: "Recent Hands",
      worstDealerTitle: "Deadliest Dealer Upcards (%)",
      worstDealerDesc: "Ranked by loss % against each dealer upcard",
      worstPlayerHandsTitle: "Your Most Losing Starting Hands (%)",
      worstPlayerHandsDesc: "Ranked by loss % for each initial 2-card hand",
      worstMatchupsTitle: "Worst Matchups by % (Your Hand vs Dealer)",
      actionsStatsTitle: "Double, Split & Insurance Breakdown",
      benchmarkTitle: "Benchmark vs EV Coach (Same Deals & Bets)",
      benchmarkDesc:
        "Net balance of the EV Coach betting the exact same amount as you and choosing the statistically optimal move every time",
      benchOptimalSessionNet: "EV Coach Net Balance (session)",
      benchActualSessionSub: (net, hands) =>
        `Your session net: ${net >= 0 ? "+" : ""}${net.toLocaleString()} (${hands} ${hands === 1 ? "game" : "games"})`,
      benchOptimalWr: "EV Table Win Rate",
      benchDiffWr: "Win Rate Difference",
      benchAccuracy: "Optimal Decisions",
      benchTheoryRef: (pct) => `Long-run table ref: ${pct}%`,
      benchAvgEvLoss: (diff) => `Avg EV diff/move: ${diff >= 0 ? "+" : ""}${diff}%`,
      feltOfficial: "BLACKJACK PAYS 3 TO 2 • DEALER STANDS ON 17 • INSURANCE PAYS 2:1",
      placeBetPrompt: "Place your bet with the chips below and press Deal",
      lowCoinsPrompt: "Out of coins! Claim your free +1,000 refill above",
      turnPrompt: "Your turn — choose your move below",
      pairPrompt: "Pair dealt! You can Split, Double, Hit, or Stand",
      insurancePrompt: "Dealer shows an Ace! Accept or decline Insurance below",
      insuranceTitle: "Dealer shows an Ace — Take Insurance?",
      insuranceSub: (cost) =>
        `Cost: ${cost} coins (half bet) • Pays 2:1 if Dealer has Blackjack`,
      acceptInsuranceLabel: (cost) => `Insure (${cost})`,
      declineInsuranceBtn: "No Thanks",
      dealerHoleFlipping: "Dealer is turning over hole card...",
      dealerDrawing: "Dealer is drawing a card...",
      softPrefix: "Soft",
      bustBadge: "BUST",
      bjBadge: "BLACKJACK",
      handLabel: "Hand",
      betTag: "Bet",
      doubledTag: "Doubled 2×",
      rescueBtn: "Refill +1,000",
      bonusReadyBtn: "+250 Free Bonus",
      bonusWaitBtn: "Bonus in",
      dealerCardTitle: (upcard) => `Dealer: ${upcard}`,
      dealerLossesSub: (losses, played) => `${losses} losses / ${played} hands`,
      handLossesSub: (losses, busts, played) =>
        `${losses} losses (${busts} busts) / ${played} hands`,
      matchupLossesSub: (losses, played) => `${losses} losses out of ${played} hands`,
      actionBreakdownSub: (played, wins, losses) =>
        `${played}× • ${wins} won / ${losses} lost`,
      winLossShort: (wins, losses) => `${wins}W / ${losses}L`,
      historyDealerTag: (upcard) => `Dealer: ${upcard}`,
      insuranceExplanation:
        "Insurance has a negative expected value (-7.69%) without card counting: the dealer only has a 10-value hole card 4 out of 13 times (30.8%) for a 2:1 payout, losing 1 unit per 13 wagered on average.",
      actionNames: {
        hit: "Hit",
        stand: "Stand",
        double: "Double",
        split: "Split",
        accept_insurance: "Take Insurance",
        decline_insurance: "Decline Insurance",
      },
      evGoodTitle: (chosenLabel, chosenEv) =>
        `Good decision (${chosenLabel}): ${chosenEv}% expected value (optimal move).`,
      evBadTitle: (chosenLabel, chosenEv, bestLabel, bestEv) =>
        `Bad decision: you chose ${chosenLabel} (${chosenEv}% expected value) when you should have chosen ${bestLabel} (${bestEv}% expected value).`,
      outcomeLabels: {
        blackjack: "BLACKJACK",
        win: "WIN",
        lose: "LOSE",
        bust: "BUST",
        push: "PUSH",
      },
      heroTitleBj: "NATURAL BLACKJACK!",
      heroTitleWin: "YOU WIN!",
      heroTitlePush: "PUSH",
      heroTitleBust: "BUST",
      heroTitleLose: "DEALER WINS",
      heroTitleSplitWin: "SPLIT WON!",
      heroTitleSplitLose: "SPLIT LOST",
      heroTitleSplitEven: "SPLIT EVEN",
      heroSubReturned: (payout) => `Total payout credited: ${payout} coins`,
      heroSubPush: "Your original bet was returned",
      heroSubLose: "The house wins this round",
      kpiHands: "Hands Played",
      kpiWinRate: "Win Rate",
      kpiNetBalance: "Total Net Balance",
      kpiBustRate: "Bust Rate",
      kpiBlackjacks: "Blackjacks (3:2)",
      kpiStreaks: "Streak / Best",
      noAnalyticsYet: "Play a few hands to unlock detailed analytics.",
      noLeaderboard: "Play a hand to appear on the leaderboard!",
      noHistory: "No completed hands yet.",
      youTag: "You",
      toastSavedNick: "Nickname updated!",
      toastClaimedCoins: (amt) => `+${amt.toLocaleString("en-US")} free coins added!`,
      toastInvalidBet: "Select at least 5 coins to deal.",
      actionDoubleName: "Double Down (3rd card)",
      actionSplitName: "Split Pairs",
      actionInsuranceName: "Insurance (Dealer Ace)",
      rulesBullets: [
        "Every player starts with 1,000 free virtual coins (free +1,000 rescue refill below 5 coins, plus +250 every 15 minutes).",
        "Multiplayer Mode: up to 5 seats per table (Public or Private room code), 8s to place bets, 6s for insurance, 6s per action, and a 3s pause between rounds.",
        "Natural Blackjack (Ace + 10/J/Q/K on your first 2 cards) pays 3 to 2 (3:2).",
        "Insurance: when the dealer shows an Ace, you may insure up to half your bet; pays 2:1 if the dealer has Blackjack.",
        "Double Down (3rd card): available strictly on 2-card hands to draw one final 3rd card, including after a Split.",
        "6-deck casino shoe (312 cards) with continuous automatic shuffling (CSM) every round.",
        "Split: separate matching pairs up to 4 hands maximum (3 splits). Split Aces receive strictly 1 card each with no hitting, doubling, or re-splitting.",
        "Dealer draws until reaching at least 17 and stands on all 17s (S17).",
      ],
    },
  };

  class SoundEffects {
    constructor() {
      this.enabled = localStorage.getItem(SOUND_KEY) !== "off";
      this.ctx = null;
      this.noiseBuffer = null;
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
      if (!this.noiseBuffer && this.ctx) {
        const sampleRate = this.ctx.sampleRate;
        const length = Math.floor(sampleRate * 0.35);
        const buffer = this.ctx.createBuffer(1, length, sampleRate);
        const data = buffer.getChannelData(0);
        for (let i = 0; i < length; i += 1) {
          data[i] = Math.random() * 2 - 1;
        }
        this.noiseBuffer = buffer;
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
      this._tone(1180, 0.07, "triangle", 0.06);
      this._tone(1560, 0.05, "sine", 0.04, 0.025);
    }

    card(intensity = 1.0) {
      const ctx = this._ensureCtx();
      if (!ctx || !this.noiseBuffer) return;
      const now = ctx.currentTime;

      const slideSrc = ctx.createBufferSource();
      slideSrc.buffer = this.noiseBuffer;
      const slideFilter = ctx.createBiquadFilter();
      slideFilter.type = "bandpass";
      slideFilter.Q.setValueAtTime(2.2, now);
      slideFilter.frequency.setValueAtTime(1650, now);
      slideFilter.frequency.exponentialRampToValueAtTime(3400, now + 0.075);

      const slideGain = ctx.createGain();
      slideGain.gain.setValueAtTime(0.0001, now);
      slideGain.gain.linearRampToValueAtTime(0.18 * intensity, now + 0.014);
      slideGain.gain.exponentialRampToValueAtTime(0.0001, now + 0.085);

      slideSrc.connect(slideFilter);
      slideFilter.connect(slideGain);
      slideGain.connect(ctx.destination);
      slideSrc.start(now);
      slideSrc.stop(now + 0.09);

      const slapTime = now + 0.068;
      const thumpOsc = ctx.createOscillator();
      thumpOsc.type = "triangle";
      thumpOsc.frequency.setValueAtTime(145, slapTime);
      thumpOsc.frequency.exponentialRampToValueAtTime(48, slapTime + 0.11);

      const thumpGain = ctx.createGain();
      thumpGain.gain.setValueAtTime(0.0001, slapTime);
      thumpGain.gain.linearRampToValueAtTime(0.28 * intensity, slapTime + 0.008);
      thumpGain.gain.exponentialRampToValueAtTime(0.0001, slapTime + 0.125);

      thumpOsc.connect(thumpGain);
      thumpGain.connect(ctx.destination);
      thumpOsc.start(slapTime);
      thumpOsc.stop(slapTime + 0.135);

      const feltSrc = ctx.createBufferSource();
      feltSrc.buffer = this.noiseBuffer;
      const feltFilter = ctx.createBiquadFilter();
      feltFilter.type = "lowpass";
      feltFilter.frequency.setValueAtTime(920, slapTime);

      const feltGain = ctx.createGain();
      feltGain.gain.setValueAtTime(0.0001, slapTime);
      feltGain.gain.linearRampToValueAtTime(0.24 * intensity, slapTime + 0.006);
      feltGain.gain.exponentialRampToValueAtTime(0.0001, slapTime + 0.095);

      feltSrc.connect(feltFilter);
      feltFilter.connect(feltGain);
      feltGain.connect(ctx.destination);
      feltSrc.start(slapTime);
      feltSrc.stop(slapTime + 0.105);
    }

    flip() {
      this.card(1.22);
    }

    win() {
      this._tone(523.25, 0.15, "triangle", 0.07, 0);
      this._tone(659.25, 0.15, "triangle", 0.07, 0.09);
      this._tone(783.99, 0.24, "triangle", 0.08, 0.18);
    }

    blackjack() {
      this._tone(523.25, 0.13, "triangle", 0.08, 0);
      this._tone(659.25, 0.13, "triangle", 0.08, 0.08);
      this._tone(783.99, 0.15, "triangle", 0.08, 0.16);
      this._tone(1046.5, 0.34, "sine", 0.09, 0.24);
    }

    lose() {
      this._tone(240, 0.14, "sawtooth", 0.03, 0);
      this._tone(175, 0.22, "sawtooth", 0.03, 0.11);
    }
  }

  const sfx = new SoundEffects();

  const state = {
    mode: "solo", // "solo" | "multi"
    mpTableId: "PUBLIC",
    mpState: null,
    mpPollTimer: null,
    mpLastPhase: null,
    mpLastSettledRoundId: null,
    lang: localStorage.getItem(LANG_KEY) === "en" ? "en" : "fr",
    sessionStart: getSessionStart(),
    evCoachEnabled: localStorage.getItem(EV_COACH_KEY) !== "off",
    doubleFaceDown: localStorage.getItem(DOUBLE_FACEDOWN_KEY) === "on",
    data: null,
    analyticsData: null,
    lastBet: 0,
    stagedBet: 0,
    lastRoundIdSettled: null,
    dealerVisibleCount: null,
    holeCardJustFlipped: false,
    hidePlayerDoubleCardDuringReveal: false,
    playerDoubleCardJustFlipped: false,
    isRevealing: false,
    revealStepText: "",
    revealTimers: [],
    renderedCardIds: new Set(),
    activeRoundKey: null,
    bonusSecondsLeft: 0,
    busy: false,
  };

  const el = {
    soloModeBtn: document.getElementById("soloModeBtn"),
    multiModeBtn: document.getElementById("multiModeBtn"),
    mpRoomBar: document.getElementById("mpRoomBar"),
    mpRoomBadge: document.getElementById("mpRoomBadge"),
    mpSeatsCount: document.getElementById("mpSeatsCount"),
    mpCopyCodeBtn: document.getElementById("mpCopyCodeBtn"),
    mpPublicBtn: document.getElementById("mpPublicBtn"),
    mpCreatePrivateBtn: document.getElementById("mpCreatePrivateBtn"),
    mpJoinCodeInput: document.getElementById("mpJoinCodeInput"),
    mpJoinPrivateBtn: document.getElementById("mpJoinPrivateBtn"),
    mpTimerWrap: document.getElementById("mpTimerWrap"),
    mpTimerLabel: document.getElementById("mpTimerLabel"),
    mpTimerValue: document.getElementById("mpTimerValue"),
    mpTimerFill: document.getElementById("mpTimerFill"),
    coinBalance: document.getElementById("coinBalance"),
    coinDelta: document.getElementById("coinDelta"),
    claimCoinsBtn: document.getElementById("claimCoinsBtn"),
    claimCoinsLabel: document.getElementById("claimCoinsLabel"),
    evCoachHudBtn: document.getElementById("evCoachHudBtn"),
    evCoachStateBadge: document.getElementById("evCoachStateBadge"),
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
    evFeedbackBanner: document.getElementById("evFeedbackBanner"),
    playerHandsContainer: document.getElementById("playerHandsContainer"),
    bettingControls: document.getElementById("bettingControls"),
    insuranceControls: document.getElementById("insuranceControls"),
    insuranceSubtitle: document.getElementById("insuranceSubtitle"),
    acceptInsuranceBtn: document.getElementById("acceptInsuranceBtn"),
    acceptInsuranceLabel: document.getElementById("acceptInsuranceLabel"),
    declineInsuranceBtn: document.getElementById("declineInsuranceBtn"),
    playingControls: document.getElementById("playingControls"),
    stagedBetValue: document.getElementById("stagedBetValue"),
    clearBetBtn: document.getElementById("clearBetBtn"),
    doubleBetBtn: document.getElementById("doubleBetBtn"),
    maxBetBtn: document.getElementById("maxBetBtn"),
    dealBtn: document.getElementById("dealBtn"),
    hitBtn: document.getElementById("hitBtn"),
    standBtn: document.getElementById("standBtn"),
    doubleBtn: document.getElementById("doubleBtn"),
    splitBtn: document.getElementById("splitBtn"),
    hitKbd: document.getElementById("hitKbd"),
    standKbd: document.getElementById("standKbd"),
    doubleKbd: document.getElementById("doubleKbd"),
    splitKbd: document.getElementById("splitKbd"),
    toast: document.getElementById("toast"),
    settingsModal: document.getElementById("settingsModal"),
    leaderboardModal: document.getElementById("leaderboardModal"),
    nicknameInput: document.getElementById("nicknameInput"),
    saveNicknameBtn: document.getElementById("saveNicknameBtn"),
    doubleFaceDownToggle: document.getElementById("doubleFaceDownToggle"),
    rulesList: document.getElementById("rulesList"),
    personalStatsGrid: document.getElementById("personalStatsGrid"),
    winRateBenchmarkBox: document.getElementById("winRateBenchmarkBox"),
    worstDealerList: document.getElementById("worstDealerList"),
    worstHandsList: document.getElementById("worstHandsList"),
    worstMatchupsList: document.getElementById("worstMatchupsList"),
    actionsBreakdownList: document.getElementById("actionsBreakdownList"),
    leaderboardList: document.getElementById("leaderboardList"),
    historyList: document.getElementById("historyList"),
    wrongChoicesTabBadge: document.getElementById("wrongChoicesTabBadge"),
    wrongChoicesStatsGrid: document.getElementById("wrongChoicesStatsGrid"),
    topWrongChoicesList: document.getElementById("topWrongChoicesList"),
    wrongChoicesHistoryList: document.getElementById("wrongChoicesHistoryList"),
  };

  function t() {
    return I18N[state.lang];
  }

  function getActiveCoins(data) {
    if (state.mode === "multi" && state.mpState && state.mpState.player) {
      return state.mpState.player.coins;
    }
    if (!data) return 0;
    const coins = data.player ? data.player.coins : data.economy.starting_coins;
    if (
      state.isRevealing &&
      data.round &&
      data.round.phase === "finished" &&
      data.round.round_id !== state.lastRoundIdSettled
    ) {
      return Math.max(0, coins - Number(data.round.total_payout || 0));
    }
    return coins;
  }

  function getActiveNickname(data) {
    if (state.mpState && state.mpState.player && state.mpState.player.nickname) {
      return state.mpState.player.nickname;
    }
    if (data && data.player && data.player.nickname) {
      return data.player.nickname;
    }
    return t().playerDefault;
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

  function formatUpcardGroup(code) {
    const raw = String(code || "").trim();
    if (raw === "10" || raw === "10 / Figure") {
      return state.lang === "fr" ? "10 / Figure" : "10 / Face";
    }
    if (raw === "A" || raw === "As") {
      return state.lang === "fr" ? "As" : "Ace";
    }
    return displayRank(raw);
  }

  function formatHandCode(code) {
    const raw = String(code || "").trim();
    if (!raw || raw === "?") return "?";
    if (raw.startsWith("pair:")) {
      const rankCode = raw.slice(5);
      const label = formatUpcardGroup(rankCode);
      return state.lang === "fr" ? `Paire de ${label}` : `Pair of ${label}`;
    }
    if (raw.startsWith("soft:")) {
      const score = raw.slice(5);
      return state.lang === "fr" ? `${score} souple` : `Soft ${score}`;
    }
    if (raw.startsWith("hard:")) {
      const score = raw.slice(5);
      return state.lang === "fr" ? `${score} dur` : `Hard ${score}`;
    }
    return raw;
  }

  function formatSignedPct(val) {
    const num = Number(val || 0);
    const formatted =
      state.lang === "fr"
        ? num.toFixed(2).replace(".", ",")
        : num.toFixed(2);
    return num > 0 ? `+${formatted}` : formatted;
  }

  function formatWrongChoiceSentence(item) {
    const cards = Array.isArray(item.hand_cards) ? item.hand_cards : [];
    const isPair = cards.length === 2 && cards[0] === cards[1];
    const dealerDisp = displayRank(item.dealer_upcard || "?");
    const chosen = item.chosen_action;
    const best = item.best_action;

    if (chosen === "accept_insurance") {
      return state.lang === "fr"
        ? "Tu as pris l'assurance face à un As (statistiquement il fallait refuser : -7,69% d'EV car le croupier n'a un 10 que 4 fois sur 13 pour un paiement 2:1)"
        : "You took Insurance against an Ace (statistically supposed to decline: -7.69% EV because the dealer only has a 10-value card 4/13 of the time for a 2:1 payout)";
    }

    if (state.lang === "fr") {
      const bestFr =
        {
          hit: "tirer",
          stand: "rester",
          double: "doubler",
          split: "séparer",
        }[best] || best;

      if (isPair) {
        const pairDisp = displayRank(cards[0]);
        if (best === "split") {
          return `Tu n'as pas séparé une paire de ${pairDisp} vs ${dealerDisp} (statistiquement il fallait séparer)`;
        }
        if (chosen === "split") {
          return `Tu as séparé une paire de ${pairDisp} vs ${dealerDisp} (statistiquement il fallait ${bestFr})`;
        }
        const verbFrPair =
          {
            stand: "Tu es resté",
            hit: "Tu as tiré",
            double: "Tu as doublé",
          }[chosen] || `Tu as choisi ${chosen}`;
        return `${verbFrPair} avec une paire de ${pairDisp} vs ${dealerDisp} (statistiquement il fallait ${bestFr})`;
      }

      const spotFr = item.is_soft
        ? `${item.hand_score} souple vs ${dealerDisp}`
        : `${item.hand_score} vs ${dealerDisp}`;
      const verbFr =
        {
          stand: "Tu es resté",
          hit: "Tu as tiré",
          double: "Tu as doublé",
          split: "Tu as séparé",
        }[chosen] || `Tu as choisi ${chosen}`;
      return `${verbFr} avec ${spotFr} (statistiquement il fallait ${bestFr})`;
    }

    if (isPair) {
      const pairDisp = displayRank(cards[0]);
      if (best === "split") {
        return `You did not split a pair of ${pairDisp} vs ${dealerDisp} (you're supposed to split statistically)`;
      }
      if (chosen === "split") {
        return `You split a pair of ${pairDisp} vs ${dealerDisp} (you're supposed to ${best} statistically)`;
      }
      const verbEnPair =
        {
          stand: "You stayed",
          hit: "You hit",
          double: "You doubled",
        }[chosen] || `You chose ${chosen}`;
      return `${verbEnPair} with a pair of ${pairDisp} vs ${dealerDisp} (you're supposed to ${best} statistically)`;
    }

    const spotEn = item.is_soft
      ? `soft ${item.hand_score} vs ${dealerDisp}`
      : `${item.hand_score} vs ${dealerDisp}`;
    const verbEn =
      {
        stand: "You stayed",
        hit: "You hit",
        double: "You doubled",
        split: "You split",
      }[chosen] || `You chose ${chosen}`;
    return `${verbEn} with ${spotEn} (you're supposed to ${best} statistically)`;
  }

  function activateModalTab(tabId) {
    document.querySelectorAll(".tab-btn").forEach((b) => {
      b.classList.toggle("active", b.getAttribute("data-tab") === tabId);
    });
    document.querySelectorAll(".tab-panel").forEach((p) => {
      p.classList.toggle("hidden", p.id !== tabId);
    });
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
    el.coinDelta.textContent =
      delta > 0 ? `+${delta.toLocaleString()}` : `${delta.toLocaleString()}`;
    el.coinDelta.className = "coin-delta";
    void el.coinDelta.offsetWidth;
    el.coinDelta.classList.add(delta > 0 ? "show-up" : "show-down");
    clearTimeout(showCoinDelta._timer);
    showCoinDelta._timer = setTimeout(() => {
      el.coinDelta.className = "coin-delta";
    }, 1250);
  }

  function getLocalizedErrorMessage(err) {
    const langDict = ERROR_MESSAGES[state.lang] || ERROR_MESSAGES.en;
    if (err && err.code && langDict[err.code]) {
      return langDict[err.code];
    }
    return (err && err.message) || langDict.server_error;
  }

  async function api(path, method = "GET", body = null, keepalive = false) {
    const headers = {
      "X-Session-Start": String(state.sessionStart),
    };
    if (body !== null) {
      headers["Content-Type"] = "application/json";
    }
    const res = await fetch(path, {
      method,
      headers,
      credentials: "same-origin",
      keepalive,
      body: body !== null ? JSON.stringify(body) : undefined,
    });
    let payload = {};
    try {
      payload = await res.json();
    } catch (_) {
      payload = {};
    }
    if (!res.ok) {
      const err = new Error(payload.message || "Server error");
      err.code = payload.error || "server_error";
      throw err;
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
    state.holeCardJustFlipped = false;
    state.hidePlayerDoubleCardDuringReveal = false;
    state.playerDoubleCardJustFlipped = false;
    state.revealStepText = "";
  }

  function syncRenderedCardTracking(roundId) {
    if (!roundId) {
      state.activeRoundKey = null;
      state.renderedCardIds.clear();
      return;
    }
    if (state.activeRoundKey !== roundId) {
      state.activeRoundKey = roundId;
      state.renderedCardIds.clear();
    }
  }

  function createCardElement(card, cardKey, animMode = "deal") {
    const cardEl = document.createElement("div");
    const isNewCard = cardKey && !state.renderedCardIds.has(cardKey);
    if (cardKey) {
      state.renderedCardIds.add(cardKey);
    }

    if (card.rank === "?") {
      cardEl.className = `playing-card card-back${isNewCard ? " anim-deal" : ""}`;
      cardEl.setAttribute("aria-label", "Hidden card");
      return cardEl;
    }

    const suitInfo = SUIT_META[card.suit] || { symbol: "♠", red: false };
    const rankLabel = displayRank(card.rank);
    let animClass = "";
    if (animMode === "flip") {
      animClass = " anim-flip";
    } else if (isNewCard) {
      animClass = " anim-deal";
    }

    cardEl.className = `playing-card ${suitInfo.red ? "suit-red" : ""}${animClass}`;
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

    if (el.hitKbd) el.hitKbd.textContent = dict.hitKbd;
    if (el.standKbd) el.standKbd.textContent = dict.standKbd;
    if (el.doubleKbd) el.doubleKbd.textContent = dict.doubleKbd;
    if (el.splitKbd) el.splitKbd.textContent = dict.splitKbd;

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

  function syncEvCoachHud() {
    if (!el.evCoachHudBtn) return;
    el.evCoachHudBtn.classList.toggle("is-on", state.evCoachEnabled);
    el.evCoachHudBtn.setAttribute("aria-pressed", state.evCoachEnabled ? "true" : "false");
    if (el.evCoachStateBadge) {
      el.evCoachStateBadge.textContent = state.evCoachEnabled ? "ON" : "OFF";
    }
  }

  function syncSettingsToggles() {
    syncEvCoachHud();
    if (el.doubleFaceDownToggle) {
      el.doubleFaceDownToggle.checked = state.doubleFaceDown;
    }
  }

  function formatCountdown(seconds) {
    const mins = Math.floor(seconds / 60);
    const secs = seconds % 60;
    return `${mins}:${String(secs).padStart(2, "0")}`;
  }

  function renderEconomy(data) {
    if (!data) return;
    const { economy, round } = data;
    el.coinBalance.textContent = getActiveCoins(data).toLocaleString();

    const btn = el.claimCoinsBtn;
    btn.classList.remove("rescue-pulse");
    const lockedBySoloRound =
      state.mode === "solo" &&
      (state.isRevealing ||
        (round && (round.phase === "playing" || round.phase === "insurance")));
    const lockedByMpRound =
      state.mode === "multi" &&
      state.mpState &&
      state.mpState.table &&
      ["insurance", "playing"].includes(state.mpState.table.phase);
    const lockedByRound = lockedBySoloRound || lockedByMpRound;

    if (!state.isRevealing && economy.can_rescue) {
      btn.disabled = Boolean(lockedByMpRound);
      btn.classList.add("rescue-pulse");
      el.claimCoinsLabel.textContent = t().rescueBtn;
    } else if (economy.can_claim_bonus) {
      btn.disabled = Boolean(lockedByRound);
      el.claimCoinsLabel.textContent = t().bonusReadyBtn;
    } else {
      btn.disabled = true;
      el.claimCoinsLabel.textContent = `${t().bonusWaitBtn} ${formatCountdown(state.bonusSecondsLeft)}`;
    }
  }

  function computePartialScore(cards) {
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

  function renderDealerFromObj(roundId, dealerObj, holeJustFlipped = false) {
    el.dealerCards.innerHTML = "";
    if (!dealerObj || !dealerObj.cards || !dealerObj.cards.length) {
      el.dealerCards.classList.add("empty-slot");
      const ph = document.createElement("div");
      ph.className = "card-placeholder";
      ph.textContent = t().waitingDeal;
      el.dealerCards.appendChild(ph);
      el.dealerScorePill.classList.add("hidden");
      return;
    }

    el.dealerCards.classList.remove("empty-slot");
    let displayCards = dealerObj.cards;
    let hideHole = dealerObj.hole_hidden;

    if (state.mode === "solo" && state.isRevealing && state.dealerVisibleCount !== null) {
      if (state.dealerVisibleCount === 1) {
        displayCards = [dealerObj.cards[0], { rank: "?", suit: "?" }];
        hideHole = true;
      } else {
        displayCards = dealerObj.cards.slice(0, state.dealerVisibleCount);
        hideHole = false;
      }
    }

    displayCards.forEach((card, idx) => {
      const key = `${roundId}-dealer-${idx}-${card.rank}-${card.suit}`;
      const isFlip =
        idx === 1 &&
        ((state.mode === "solo" && state.holeCardJustFlipped) ||
          (state.mode === "multi" && holeJustFlipped));
      el.dealerCards.appendChild(createCardElement(card, key, isFlip ? "flip" : "deal"));
    });

    const showingScore = hideHole
      ? computePartialScore([displayCards[0]])
      : computePartialScore(displayCards);

    el.dealerScorePill.classList.remove("hidden", "score-bust", "score-bj");
    if (hideHole) {
      el.dealerScorePill.textContent = `${showingScore}+`;
    } else {
      el.dealerScorePill.textContent =
        showingScore > 21 ? `${t().bustBadge} ${showingScore}` : `${showingScore}`;
      if (showingScore > 21) el.dealerScorePill.classList.add("score-bust");
      else if (showingScore === 21 && displayCards.length === 2) {
        el.dealerScorePill.classList.add("score-bj");
      }
    }
  }

  function renderDealer(round) {
    renderDealerFromObj(round ? round.round_id : null, round ? round.dealer : null);
  }

  function renderPlayerHands(data) {
    const { round } = data;
    const nickname = getActiveNickname(data);
    el.playerHandsContainer.innerHTML = "";
    el.playerHandsContainer.classList.remove("mp-seats-grid");

    if (!round) {
      el.playerHandsContainer.classList.remove("multi-split-grid");
      const box = document.createElement("div");
      box.className = "player-hand-box";
      const header = document.createElement("div");
      header.className = "zone-header";
      const lbl = document.createElement("span");
      lbl.className = "zone-label";
      lbl.textContent = nickname;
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
    el.playerHandsContainer.classList.toggle("multi-split-grid", round.hands.length >= 3);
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
      label.textContent = isSplit ? `${t().handLabel} ${idx + 1}` : nickname;

      const hideDoubleCardNow =
        state.isRevealing && state.hidePlayerDoubleCardDuringReveal;
      const hasHidden = hand.has_hidden_card || hideDoubleCardNow;

      const visibleCards = hand.cards.map((c) => {
        if (hideDoubleCardNow && c.is_double_card) {
          return { rank: "?", suit: "?", is_double_card: true, face_down: true };
        }
        return c;
      });

      const shownScore = hasHidden
        ? computePartialScore(visibleCards.filter((c) => c.rank !== "?"))
        : hand.score;

      const scorePill = document.createElement("span");
      scorePill.className = "score-pill";
      if (hasHidden) {
        scorePill.textContent = `${shownScore}+`;
      } else if (shownScore > 21) {
        scorePill.classList.add("score-bust");
        scorePill.textContent = `${t().bustBadge} ${shownScore}`;
      } else if (hand.outcome === "blackjack") {
        scorePill.classList.add("score-bj");
        scorePill.textContent = `${t().bjBadge} 21`;
      } else if (hand.soft && shownScore < 21) {
        scorePill.textContent = `${t().softPrefix} ${shownScore}`;
      } else {
        scorePill.textContent = `${shownScore}`;
      }
      header.append(label, scorePill);

      const cardsRow = document.createElement("div");
      cardsRow.className = "cards-row";
      visibleCards.forEach((c, cIdx) => {
        const key = `${round.round_id}-p-${idx}-${cIdx}-${c.rank}-${c.suit}`;
        const animMode =
          c.is_double_card && state.playerDoubleCardJustFlipped ? "flip" : "deal";
        cardsRow.appendChild(createCardElement(c, key, animMode));
      });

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

  function renderEvFeedbackObj(fb) {
    const box = el.evFeedbackBanner;
    if (!box) return;

    box.innerHTML = "";
    if (!state.evCoachEnabled || !fb) {
      box.className = "ev-feedback-banner hidden";
      return;
    }

    const dict = t();
    const chosenLabel = dict.actionNames[fb.chosen_action] || fb.chosen_action;
    const bestLabel = dict.actionNames[fb.best_action] || fb.best_action;
    const chosenEvStr = formatSignedPct(fb.chosen_ev_pct);
    const bestEvStr = formatSignedPct(fb.best_ev_pct);

    box.className = `ev-feedback-banner ${fb.is_optimal ? "ev-good" : "ev-bad"}`;
    const mainMsg = fb.is_optimal
      ? dict.evGoodTitle(chosenLabel, chosenEvStr)
      : dict.evBadTitle(chosenLabel, chosenEvStr, bestLabel, bestEvStr);

    const strongEl = document.createElement("strong");
    strongEl.textContent = `${fb.is_optimal ? "✓" : "✕"} ${mainMsg}`;
    box.appendChild(strongEl);

    if (fb.chosen_action === "accept_insurance") {
      const expEl = document.createElement("span");
      expEl.className = "ev-explanation";
      expEl.textContent = dict.insuranceExplanation;
      box.appendChild(expEl);
    }

    const allParts = Object.entries(fb.all_evs_pct || {}).map(([act, evVal]) => {
      const name = dict.actionNames[act] || act;
      return `${name}: ${formatSignedPct(evVal)}%`;
    });
    const listEl = document.createElement("span");
    listEl.className = "ev-all-list";
    listEl.textContent = allParts.join("  •  ");
    box.appendChild(listEl);
  }

  function renderEvFeedback(round) {
    renderEvFeedbackObj(round ? round.last_ev_feedback : null);
  }

  function renderHeroBanner(bannerEl, title, net, payout, variantClass) {
    bannerEl.className = `table-banner result-hero ${variantClass}`;
    bannerEl.innerHTML = "";

    const titleEl = document.createElement("div");
    titleEl.className = "result-hero-title";
    titleEl.textContent = title;

    const amountEl = document.createElement("div");
    amountEl.className = "result-hero-amount";
    const unit = t().coinsUnit.toUpperCase();
    if (net > 0) {
      amountEl.textContent = `+${net.toLocaleString()} ${unit}`;
    } else if (net < 0) {
      amountEl.textContent = `${net.toLocaleString()} ${unit}`;
    } else {
      amountEl.textContent = `0 ${unit}`;
    }

    const subEl = document.createElement("div");
    subEl.className = "result-hero-sub";
    if (net > 0) {
      subEl.textContent = t().heroSubReturned(payout.toLocaleString());
    } else if (net === 0) {
      subEl.textContent = t().heroSubPush;
    } else {
      subEl.textContent = t().heroSubLose;
    }

    bannerEl.append(titleEl, amountEl, subEl);
  }

  function renderBanner(data) {
    const { economy, round } = data;
    const banner = el.tableBanner;
    banner.className = "table-banner";

    renderEvFeedback(round);

    if (!round) {
      banner.classList.add("banner-neutral");
      banner.textContent = economy.can_rescue ? t().lowCoinsPrompt : t().placeBetPrompt;
      return;
    }

    if (round.phase === "insurance") {
      banner.classList.add("banner-neutral");
      banner.textContent = t().insurancePrompt;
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
      banner.textContent = state.revealStepText || t().dealerDrawing;
      return;
    }

    const net = round.net;
    const payout = round.total_payout;

    if (round.hands.length > 1) {
      if (net > 0) {
        renderHeroBanner(banner, t().heroTitleSplitWin, net, payout, "banner-win");
      } else if (net < 0) {
        renderHeroBanner(banner, t().heroTitleSplitLose, net, payout, "banner-lose");
      } else {
        renderHeroBanner(banner, t().heroTitleSplitEven, 0, payout, "banner-push");
      }
      return;
    }

    const hand = round.hands[0];
    if (hand.outcome === "blackjack") {
      renderHeroBanner(banner, t().heroTitleBj, net, payout, "banner-bj");
    } else if (net > 0) {
      renderHeroBanner(banner, t().heroTitleWin, net, payout, "banner-win");
    } else if (net === 0) {
      renderHeroBanner(banner, t().heroTitlePush, 0, payout, "banner-push");
    } else if (hand.outcome === "bust") {
      renderHeroBanner(banner, t().heroTitleBust, net, payout, "banner-lose");
    } else {
      renderHeroBanner(banner, t().heroTitleLose, net, payout, "banner-lose");
    }
  }

  function clampStagedBet(coins, minBet) {
    if (coins < minBet) {
      state.stagedBet = 0;
      return;
    }
    if (state.stagedBet > coins) {
      state.stagedBet = coins;
    }
  }

  function renderControls(data) {
    const { economy, round } = data;
    const coins = getActiveCoins(data);
    const phase = round ? round.phase : null;

    el.feltRuleText.textContent = t().feltOfficial;
    el.dealBtn.textContent = t().dealBtn;

    if (phase === "insurance") {
      el.bettingControls.classList.add("hidden");
      el.playingControls.classList.add("hidden");
      el.insuranceControls.classList.remove("hidden");

      const cost = round.insurance ? round.insurance.offer_cost : 0;
      el.insuranceSubtitle.textContent = t().insuranceSub(cost);
      el.acceptInsuranceLabel.textContent = t().acceptInsuranceLabel(cost);
      el.acceptInsuranceBtn.disabled = state.busy || coins < cost;
      el.declineInsuranceBtn.disabled = state.busy;
      return;
    }

    if (phase === "playing") {
      el.bettingControls.classList.add("hidden");
      el.insuranceControls.classList.add("hidden");
      el.playingControls.classList.remove("hidden");

      const activeHand = round.hands[round.active_hand_index];
      el.hitBtn.disabled = state.busy || !activeHand || !activeHand.can_hit;
      el.standBtn.disabled = state.busy || !activeHand || !activeHand.can_stand;
      el.doubleBtn.disabled = state.busy || !activeHand || !activeHand.can_double;
      el.splitBtn.disabled = state.busy || !activeHand || !activeHand.can_split;
      return;
    }

    el.playingControls.classList.add("hidden");
    el.insuranceControls.classList.add("hidden");
    el.bettingControls.classList.remove("hidden");

    clampStagedBet(coins, economy.min_bet);
    el.stagedBetValue.textContent = state.stagedBet.toLocaleString();

    const controlsLocked = state.busy || state.isRevealing;
    document.querySelectorAll(".chip").forEach((chipBtn) => {
      const val = Number(chipBtn.getAttribute("data-chip"));
      chipBtn.disabled =
        controlsLocked ||
        coins < economy.min_bet ||
        state.stagedBet >= coins ||
        (val > coins && state.stagedBet === 0);
    });

    el.clearBetBtn.disabled = controlsLocked || state.stagedBet === 0;
    el.doubleBetBtn.disabled = controlsLocked || coins < economy.min_bet;
    el.maxBetBtn.disabled = controlsLocked || coins < economy.min_bet;
    el.dealBtn.disabled =
      controlsLocked || state.stagedBet < economy.min_bet || state.stagedBet > coins;
  }

  // ------------------------------------------------------------------
  // Multiplayer Rendering
  // ------------------------------------------------------------------

  function renderMultiplayerAll() {
    const mp = state.mpState;
    if (!mp || !mp.table) return;
    const tbl = mp.table;
    const dict = t();

    // Update room bar
    el.mpRoomBar.classList.remove("hidden");
    el.mpRoomBadge.textContent = tbl.is_private
      ? dict.mpPrivateRoomLabel(tbl.table_id)
      : dict.mpPublicRoomLabel;
    el.mpSeatsCount.textContent = dict.mpSeatsLabel(tbl.occupied_count, tbl.max_seats);
    el.mpCopyCodeBtn.classList.toggle("hidden", !tbl.is_private);
    el.mpPublicBtn.disabled = !tbl.is_private || state.busy;

    // Economy HUD
    if (state.data) {
      renderEconomy(state.data);
    }

    // Track card animations per round
    syncRenderedCardTracking(tbl.round_id);

    // Check phase transitions for sounds & celebrations
    const phaseJustChanged = state.mpLastPhase !== tbl.phase;
    const holeJustFlipped =
      phaseJustChanged &&
      tbl.phase === "finished" &&
      (state.mpLastPhase === "playing" || state.mpLastPhase === "insurance");
    state.mpLastPhase = tbl.phase;

    if (holeJustFlipped) {
      sfx.flip();
    }

    // Dealer area
    renderDealerFromObj(tbl.round_id, tbl.dealer, holeJustFlipped);

    // Timer bar
    if (
      ["betting", "insurance", "finished"].includes(tbl.phase) &&
      tbl.phase_total > 0
    ) {
      el.mpTimerWrap.classList.remove("hidden");
      const labelMap = {
        betting: dict.mpTimerBetting,
        insurance: dict.mpTimerInsurance,
        finished: dict.mpTimerResults,
      };
      el.mpTimerLabel.textContent = labelMap[tbl.phase] || "";
      el.mpTimerValue.textContent = `${Number(tbl.phase_remaining || 0).toFixed(1)}s`;
      const pct = Math.min(
        100,
        Math.max(0, (Number(tbl.phase_remaining || 0) / tbl.phase_total) * 100)
      );
      el.mpTimerFill.style.width = `${pct}%`;
      el.mpTimerFill.classList.toggle("is-urgent", Number(tbl.phase_remaining) <= 2.5);
    } else {
      el.mpTimerWrap.classList.add("hidden");
    }

    // My seat lookup
    const mySeat =
      tbl.my_seat_index !== null && tbl.my_seat_index !== undefined
        ? tbl.seats[tbl.my_seat_index]
        : null;

    // Celebrate personal round outcome when transitioning to finished
    if (
      tbl.phase === "finished" &&
      tbl.round_id &&
      tbl.round_id !== state.mpLastSettledRoundId &&
      mySeat &&
      mySeat.occupied &&
      mySeat.in_round
    ) {
      state.mpLastSettledRoundId = tbl.round_id;
      const hasBj = (mySeat.hands || []).some((h) => h.outcome === "blackjack");
      if (hasBj) sfx.blackjack();
      else if (mySeat.net > 0) sfx.win();
      else if (mySeat.net < 0) sfx.lose();
      if (mySeat.total_payout > 0) {
        showCoinDelta(mySeat.total_payout);
      }
    }

    // Center banner + EV Coach feedback
    renderEvFeedbackObj(tbl.my_last_ev_feedback);
    const banner = el.tableBanner;
    banner.className = "table-banner";

    if (tbl.phase === "betting") {
      banner.classList.add("banner-neutral");
      banner.textContent = dict.mpBettingBanner;
    } else if (tbl.phase === "insurance") {
      banner.classList.add("banner-neutral");
      banner.textContent =
        mySeat && mySeat.in_round && !mySeat.insurance_decided
          ? dict.insurancePrompt
          : dict.mpInsuranceDoneBanner;
    } else if (tbl.phase === "playing") {
      const turnSeat = tbl.seats.find((s) => s.occupied && s.is_turn);
      if (turnSeat && turnSeat.is_me) {
        banner.classList.add("banner-neutral");
        banner.textContent = dict.mpYourTurnBanner;
      } else {
        banner.classList.add("banner-neutral");
        banner.textContent = turnSeat
          ? dict.mpWaitingOtherTurn(turnSeat.nickname)
          : dict.turnPrompt;
      }
    } else if (tbl.phase === "finished" && mySeat && mySeat.occupied && mySeat.in_round) {
      const net = mySeat.net;
      const payout = mySeat.total_payout;
      const hands = mySeat.hands || [];
      if (hands.length > 1) {
        if (net > 0) renderHeroBanner(banner, dict.heroTitleSplitWin, net, payout, "banner-win");
        else if (net < 0) renderHeroBanner(banner, dict.heroTitleSplitLose, net, payout, "banner-lose");
        else renderHeroBanner(banner, dict.heroTitleSplitEven, 0, payout, "banner-push");
      } else if (hands.length === 1) {
        const h0 = hands[0];
        if (h0.outcome === "blackjack") renderHeroBanner(banner, dict.heroTitleBj, net, payout, "banner-bj");
        else if (net > 0) renderHeroBanner(banner, dict.heroTitleWin, net, payout, "banner-win");
        else if (net === 0) renderHeroBanner(banner, dict.heroTitlePush, 0, payout, "banner-push");
        else if (h0.outcome === "bust") renderHeroBanner(banner, dict.heroTitleBust, net, payout, "banner-lose");
        else renderHeroBanner(banner, dict.heroTitleLose, net, payout, "banner-lose");
      }
    } else {
      banner.classList.add("banner-neutral");
      banner.textContent = dict.mpBettingBanner;
    }

    // Render all 5 table seats
    el.playerHandsContainer.innerHTML = "";
    el.playerHandsContainer.classList.remove("multi-split-grid");
    el.playerHandsContainer.classList.add("mp-seats-grid");

    tbl.seats.forEach((seat) => {
      const box = document.createElement("div");
      box.className = "player-hand-box mp-seat-box";
      if (!seat.occupied) {
        box.classList.add("is-empty-seat");
        const header = document.createElement("div");
        header.className = "zone-header";
        const lbl = document.createElement("span");
        lbl.className = "zone-label";
        lbl.textContent = `#${seat.seat_index + 1} • ${dict.mpEmptySeatLabel}`;
        header.appendChild(lbl);
        box.appendChild(header);
        el.playerHandsContainer.appendChild(box);
        return;
      }

      if (seat.is_me) box.classList.add("is-my-seat");
      if (seat.is_turn) box.classList.add("active-hand");

      const header = document.createElement("div");
      header.className = "zone-header";
      const lbl = document.createElement("span");
      lbl.className = "zone-label";
      lbl.textContent = `${seat.nickname}${seat.is_me ? ` (${dict.youTag})` : ""}`;
      header.appendChild(lbl);

      if (seat.is_turn && tbl.turn_total > 0) {
        const turnPill = document.createElement("span");
        turnPill.className = "score-pill mp-turn-pill";
        turnPill.textContent = dict.mpTurnTimerTag(Number(tbl.turn_remaining || 0));
        header.appendChild(turnPill);
      }
      box.appendChild(header);

      if (!seat.in_round || !seat.hands || !seat.hands.length) {
        const statusDiv = document.createElement("div");
        statusDiv.className = "mp-seat-status";
        if (seat.staged_bet >= 5) {
          statusDiv.classList.add("has-bet");
          statusDiv.textContent = dict.mpBetLockedBadge(seat.staged_bet);
        } else {
          statusDiv.textContent = dict.mpSittingOutBadge;
        }
        box.appendChild(statusDiv);
      } else {
        seat.hands.forEach((hand, hIdx) => {
          const handWrap = document.createElement("div");
          handWrap.className = `mp-subhand${hand.is_active ? " is-active-subhand" : ""}`;

          const subHeader = document.createElement("div");
          subHeader.className = "mp-subhand-header";
          if (seat.hands.length > 1) {
            const hLbl = document.createElement("span");
            hLbl.className = "bet-tag";
            hLbl.textContent = `${dict.handLabel} ${hIdx + 1}`;
            subHeader.appendChild(hLbl);
          }

          const scorePill = document.createElement("span");
          scorePill.className = "score-pill";
          if (hand.has_hidden_card) {
            scorePill.textContent = `${hand.score}+`;
          } else if (hand.score > 21) {
            scorePill.classList.add("score-bust");
            scorePill.textContent = `${dict.bustBadge} ${hand.score}`;
          } else if (hand.outcome === "blackjack") {
            scorePill.classList.add("score-bj");
            scorePill.textContent = `${dict.bjBadge} 21`;
          } else if (hand.soft && hand.score < 21) {
            scorePill.textContent = `${dict.softPrefix} ${hand.score}`;
          } else {
            scorePill.textContent = `${hand.score}`;
          }
          subHeader.appendChild(scorePill);

          const cardsRow = document.createElement("div");
          cardsRow.className = "cards-row mp-cards-row";
          hand.cards.forEach((c, cIdx) => {
            const key = `${tbl.round_id}-s${seat.seat_index}-h${hIdx}-c${cIdx}-${c.rank}-${c.suit}`;
            cardsRow.appendChild(createCardElement(c, key, "deal"));
          });

          const metaRow = document.createElement("div");
          metaRow.className = "hand-meta-row";
          const betTag = document.createElement("span");
          betTag.className = "bet-tag";
          betTag.textContent = `${dict.betTag}: ${hand.bet}${hand.doubled ? ` (${dict.doubledTag})` : ""}`;
          metaRow.appendChild(betTag);

          if (tbl.phase === "finished" && hand.outcome) {
            const out = document.createElement("span");
            out.className = `outcome-tag outcome-${hand.outcome}`;
            const labelText = dict.outcomeLabels[hand.outcome] || hand.outcome.toUpperCase();
            const netStr = hand.net > 0 ? ` +${hand.net}` : hand.net < 0 ? ` ${hand.net}` : " 0";
            out.textContent = `${labelText}${netStr}`;
            metaRow.appendChild(out);
          }

          handWrap.append(subHeader, cardsRow, metaRow);
          box.appendChild(handWrap);
        });
      }

      el.playerHandsContainer.appendChild(box);
    });

    // Bottom Controls in Multiplayer Mode
    const coins = getActiveCoins(state.data);
    el.dealBtn.textContent = dict.mpConfirmBetBtn;

    if (
      tbl.phase === "insurance" &&
      mySeat &&
      mySeat.in_round &&
      !mySeat.insurance_decided
    ) {
      el.bettingControls.classList.add("hidden");
      el.playingControls.classList.add("hidden");
      el.insuranceControls.classList.remove("hidden");

      const cost = mySeat.insurance_offer || 0;
      el.insuranceSubtitle.textContent = dict.insuranceSub(cost);
      el.acceptInsuranceLabel.textContent = dict.acceptInsuranceLabel(cost);
      el.acceptInsuranceBtn.disabled = state.busy || coins < cost;
      el.declineInsuranceBtn.disabled = state.busy;
      return;
    }

    if (tbl.phase === "playing" && mySeat && mySeat.is_turn) {
      el.bettingControls.classList.add("hidden");
      el.insuranceControls.classList.add("hidden");
      el.playingControls.classList.remove("hidden");

      const activeHand = (mySeat.hands || []).find((h) => h.is_active);
      el.hitBtn.disabled = state.busy || !activeHand || !activeHand.can_hit;
      el.standBtn.disabled = state.busy || !activeHand || !activeHand.can_stand;
      el.doubleBtn.disabled = state.busy || !activeHand || !activeHand.can_double;
      el.splitBtn.disabled = state.busy || !activeHand || !activeHand.can_split;
      return;
    }

    el.playingControls.classList.add("hidden");
    el.insuranceControls.classList.add("hidden");
    el.bettingControls.classList.remove("hidden");

    const minBet = state.data ? state.data.economy.min_bet : 5;
    clampStagedBet(coins, minBet);
    el.stagedBetValue.textContent = state.stagedBet.toLocaleString();

    const canPlaceBetNow = tbl.phase === "betting" && Boolean(mySeat) && !state.busy;
    document.querySelectorAll(".chip").forEach((chipBtn) => {
      const val = Number(chipBtn.getAttribute("data-chip"));
      chipBtn.disabled =
        !canPlaceBetNow ||
        coins < minBet ||
        state.stagedBet >= coins ||
        (val > coins && state.stagedBet === 0);
    });

    el.clearBetBtn.disabled = !canPlaceBetNow || state.stagedBet === 0;
    el.doubleBetBtn.disabled = !canPlaceBetNow || coins < minBet;
    el.maxBetBtn.disabled = !canPlaceBetNow || coins < minBet;
    el.dealBtn.disabled =
      !canPlaceBetNow || state.stagedBet < minBet || state.stagedBet > coins;
  }

  // ------------------------------------------------------------------
  // Analytics & Modals
  // ------------------------------------------------------------------

  function createEmptyNotice(text) {
    const p = document.createElement("p");
    p.className = "list-row-sub";
    p.textContent = text;
    return p;
  }

  function createLossBar(percent) {
    const wrap = document.createElement("div");
    wrap.className = "loss-bar-wrap";
    const fill = document.createElement("div");
    fill.className = "loss-bar-fill";
    fill.style.width = `${Math.min(100, Math.max(0, Number(percent) || 0))}%`;
    wrap.appendChild(fill);
    return wrap;
  }

  function appendSignedNetSpan(parent, netValue) {
    const num = Number(netValue || 0);
    const span = document.createElement("span");
    span.className = `mono ${num > 0 ? "text-pos" : num < 0 ? "text-neg" : ""}`;
    span.textContent = num > 0 ? `+${num}` : `${num}`;
    parent.appendChild(span);
  }

  function renderAnalyticsAndModals(data) {
    if (!data) return;
    const { player, history, leaderboard } = data;
    const analytics = state.analyticsData ? state.analyticsData.analytics : null;

    if (document.activeElement !== el.nicknameInput) {
      el.nicknameInput.value = player && player.nickname ? player.nickname : "";
    }

    const summary = analytics ? analytics.summary : null;
    const netBal = summary ? summary.net_balance : 0;
    const streak = summary ? summary.current_streak : 0;
    const streakLabel =
      streak > 0
        ? `+${streak} W (Max ${summary.best_win_streak})`
        : `${streak} L (Max ${summary ? summary.best_win_streak : 0})`;

    const handsPlayed = summary
      ? summary.total_hands
      : player
      ? player.stats.hands_played
      : 0;
    const winRate = player ? player.stats.win_rate : 0;
    const blackjacksCount = player ? player.stats.blackjacks : 0;

    const statsItems = [
      [t().kpiHands, handsPlayed.toLocaleString()],
      [t().kpiWinRate, `${winRate}%`],
      [
        t().kpiNetBalance,
        `${netBal >= 0 ? "+" : ""}${netBal.toLocaleString()}`,
        netBal > 0 ? "text-pos" : netBal < 0 ? "text-neg" : "",
      ],
      [t().kpiBustRate, `${summary ? summary.bust_rate : 0}%`],
      [t().kpiBlackjacks, blackjacksCount.toLocaleString()],
      [t().kpiStreaks, streakLabel],
    ];

    el.personalStatsGrid.innerHTML = "";
    statsItems.forEach(([label, val, cls]) => {
      const card = document.createElement("div");
      card.className = "stat-card";
      const sp = document.createElement("span");
      sp.textContent = label;
      const st = document.createElement("strong");
      if (cls) st.className = cls;
      st.textContent = val;
      card.append(sp, st);
      el.personalStatsGrid.appendChild(card);
    });

    if (el.winRateBenchmarkBox) {
      el.winRateBenchmarkBox.innerHTML = "";
      if (analytics && analytics.win_rate_benchmark) {
        const bm = analytics.win_rate_benchmark;
        const optNet = Number(bm.session_optimal_net || 0);
        const actNet = Number(bm.session_actual_net || 0);
        const sesHands = Number(bm.session_hands || 0);
        const optNetCls = optNet > 0 ? "text-pos" : optNet < 0 ? "text-neg" : "text-gold";
        const optNetSign = optNet > 0 ? "+" : "";
        const diffCls = bm.win_rate_diff > 0 ? "text-pos" : bm.win_rate_diff < 0 ? "text-neg" : "";
        const diffSign = bm.win_rate_diff > 0 ? "+" : "";

        const h3 = document.createElement("h3");
        h3.textContent = t().benchmarkTitle;
        const desc = document.createElement("p");
        desc.className = "panel-desc";
        desc.textContent = t().benchmarkDesc;

        const grid = document.createElement("div");
        grid.className = "benchmark-grid";

        const metrics = [
          {
            label: t().benchOptimalSessionNet,
            val: `${optNetSign}${optNet.toLocaleString()}`,
            cls: optNetCls,
            sub: t().benchActualSessionSub(actNet, sesHands),
          },
          {
            label: t().benchOptimalWr,
            val: `${bm.optimal_win_rate}%`,
            cls: "text-gold",
            sub: t().benchTheoryRef(bm.theoretical_table_win_rate),
          },
          {
            label: t().benchDiffWr,
            val: `${diffSign}${bm.win_rate_diff}%`,
            cls: diffCls,
            sub: t().benchAvgEvLoss(bm.avg_ev_diff_per_decision),
          },
          {
            label: t().benchAccuracy,
            val: `${bm.decision_accuracy}%`,
            cls: "",
            sub: `${bm.optimal_decisions} / ${bm.total_decisions}`,
          },
        ];

        metrics.forEach((m) => {
          const box = document.createElement("div");
          box.className = "benchmark-metric";
          const sp = document.createElement("span");
          sp.textContent = m.label;
          const st = document.createElement("strong");
          if (m.cls) st.className = m.cls;
          st.textContent = m.val;
          const sm = document.createElement("small");
          sm.textContent = m.sub;
          box.append(sp, st, sm);
          grid.appendChild(box);
        });

        el.winRateBenchmarkBox.append(h3, desc, grid);
      }
    }

    el.worstDealerList.innerHTML = "";
    const worstDealer = (analytics && analytics.worst_dealer_upcards) || [];
    if (!worstDealer.length) {
      el.worstDealerList.appendChild(createEmptyNotice(t().noAnalyticsYet));
    } else {
      worstDealer.forEach((item) => {
        const row = document.createElement("div");
        row.className = "list-row";
        const left = document.createElement("div");
        left.className = "list-row-left";
        const title = document.createElement("strong");
        title.textContent = `${t().dealerCardTitle(formatUpcardGroup(item.upcard))} — `;
        const rateSpan = document.createElement("span");
        rateSpan.className = "text-neg";
        rateSpan.textContent = `${item.loss_rate}%`;
        title.appendChild(rateSpan);
        const sub = document.createElement("span");
        sub.className = "list-row-sub";
        sub.textContent = t().dealerLossesSub(item.losses, item.played);
        left.append(title, sub, createLossBar(item.loss_rate));
        const right = document.createElement("div");
        right.className = "list-row-right";
        appendSignedNetSpan(right, item.net);
        const wl = document.createElement("span");
        wl.className = "list-row-sub";
        wl.textContent = t().winLossShort(item.wins, item.losses);
        right.appendChild(wl);
        row.append(left, right);
        el.worstDealerList.appendChild(row);
      });
    }

    el.worstHandsList.innerHTML = "";
    const worstHands = (analytics && analytics.worst_player_hands) || [];
    if (!worstHands.length) {
      el.worstHandsList.appendChild(createEmptyNotice(t().noAnalyticsYet));
    } else {
      worstHands.forEach((item) => {
        const row = document.createElement("div");
        row.className = "list-row";
        const left = document.createElement("div");
        left.className = "list-row-left";
        const title = document.createElement("strong");
        title.textContent = `${formatHandCode(item.hand)} — `;
        const rateSpan = document.createElement("span");
        rateSpan.className = "text-neg";
        rateSpan.textContent = `${item.loss_rate}%`;
        title.appendChild(rateSpan);
        const sub = document.createElement("span");
        sub.className = "list-row-sub";
        sub.textContent = t().handLossesSub(item.losses, item.busts, item.played);
        left.append(title, sub, createLossBar(item.loss_rate));
        const right = document.createElement("div");
        right.className = "list-row-right";
        appendSignedNetSpan(right, item.net);
        const wl = document.createElement("span");
        wl.className = "list-row-sub";
        wl.textContent = t().winLossShort(item.wins, item.losses);
        right.appendChild(wl);
        row.append(left, right);
        el.worstHandsList.appendChild(row);
      });
    }

    el.worstMatchupsList.innerHTML = "";
    const matchups = (analytics && analytics.worst_matchups) || [];
    if (!matchups.length) {
      el.worstMatchupsList.appendChild(createEmptyNotice(t().noAnalyticsYet));
    } else {
      matchups.forEach((m) => {
        const row = document.createElement("div");
        row.className = "list-row";
        const left = document.createElement("div");
        left.className = "list-row-left";
        const title = document.createElement("strong");
        title.textContent = `${formatHandCode(m.player_hand)} vs ${formatUpcardGroup(m.dealer_upcard)} — `;
        const rateSpan = document.createElement("span");
        rateSpan.className = "text-neg";
        rateSpan.textContent = `${m.loss_rate}%`;
        title.appendChild(rateSpan);
        const sub = document.createElement("span");
        sub.className = "list-row-sub";
        sub.textContent = t().matchupLossesSub(m.losses, m.played);
        left.append(title, sub);
        const right = document.createElement("div");
        right.className = "list-row-right";
        appendSignedNetSpan(right, m.net);
        row.append(left, right);
        el.worstMatchupsList.appendChild(row);
      });
    }

    el.actionsBreakdownList.innerHTML = "";
    if (analytics && analytics.actions) {
      const entries = [
        [t().actionDoubleName, analytics.actions.double],
        [t().actionSplitName, analytics.actions.split],
        [t().actionInsuranceName, analytics.actions.insurance],
      ];
      entries.forEach(([label, st]) => {
        const row = document.createElement("div");
        row.className = "list-row";
        const left = document.createElement("div");
        left.className = "list-row-left";
        const title = document.createElement("strong");
        title.textContent = label;
        const sub = document.createElement("span");
        sub.className = "list-row-sub";
        sub.textContent = t().actionBreakdownSub(st.played, st.wins, st.losses);
        left.append(title, sub);
        const right = document.createElement("div");
        right.className = "list-row-right";
        appendSignedNetSpan(right, st.net);
        row.append(left, right);
        el.actionsBreakdownList.appendChild(row);
      });
    }

    el.leaderboardList.innerHTML = "";
    const activeBoard =
      state.mode === "multi" && state.mpState && state.mpState.leaderboard
        ? state.mpState.leaderboard
        : leaderboard;
    if (!activeBoard || !activeBoard.length) {
      el.leaderboardList.appendChild(createEmptyNotice(t().noLeaderboard));
    } else {
      const currentPlayerId = player ? player.id : null;
      activeBoard.forEach((entry, idx) => {
        const row = document.createElement("div");
        const isMe = currentPlayerId !== null && entry.player_id === currentPlayerId;
        row.className = `list-row ${isMe ? "is-me" : ""}`;
        const left = document.createElement("div");
        left.className = "list-row-left";
        const name = document.createElement("strong");
        name.textContent = `#${idx + 1} ${entry.nickname}${isMe ? ` (${t().youTag})` : ""}`;
        const sub = document.createElement("span");
        sub.className = "list-row-sub";
        sub.textContent = `${entry.hands_won}/${entry.hands_played} ${state.lang === "fr" ? "V" : "W"} • ${entry.blackjacks} BJ`;
        left.append(name, sub);
        const right = document.createElement("span");
        right.className = "mono text-gold";
        right.textContent = entry.coins.toLocaleString();
        row.append(left, right);
        el.leaderboardList.appendChild(row);
      });
    }

    el.historyList.innerHTML = "";
    if (!history.length) {
      el.historyList.appendChild(createEmptyNotice(t().noHistory));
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
        const upcardStr =
          item.summary[0] && item.summary[0].dealer_upcard
            ? ` (${t().historyDealerTag(formatUpcardGroup(item.summary[0].dealer_upcard))})`
            : "";
        sub.textContent = `${t().betTag}: ${item.total_bet} • ${scoresStr} vs ${dealerScore}${upcardStr}`;
        left.append(mainText, sub);
        appendSignedNetSpan(row, item.net);
        row.insertBefore(left, row.firstChild);
        el.historyList.appendChild(row);
      });
    }

    const wrongData =
      (state.analyticsData && state.analyticsData.wrong_choice_history) ||
      (analytics && analytics.wrong_choice_history) || {
        total_wrong_choices: 0,
        top_wrong_choices: [],
        entries: [],
      };
    const totalWrong = Number(wrongData.total_wrong_choices || 0);
    const topWrongList = Array.isArray(wrongData.top_wrong_choices)
      ? wrongData.top_wrong_choices
      : [];
    const wrongEntries = Array.isArray(wrongData.entries) ? wrongData.entries : [];

    if (el.wrongChoicesTabBadge) {
      el.wrongChoicesTabBadge.textContent = totalWrong.toLocaleString();
      el.wrongChoicesTabBadge.classList.toggle("hidden", totalWrong === 0);
    }

    if (el.wrongChoicesStatsGrid) {
      const topCount = topWrongList.length ? Number(topWrongList[0].count || 0) : 0;
      const wrongKpis = [
        [
          t().kpiTotalMistakes,
          totalWrong.toLocaleString(),
          totalWrong > 0 ? "text-neg" : "text-pos",
        ],
        [t().kpiUniqueMistakes, topWrongList.length.toLocaleString(), ""],
        [
          t().kpiTopMistakeCount,
          topCount > 0 ? t().mistakeTimesLabel(topCount) : "0",
          topCount > 0 ? "text-gold" : "",
        ],
      ];

      el.wrongChoicesStatsGrid.innerHTML = "";
      wrongKpis.forEach(([label, val, cls]) => {
        const card = document.createElement("div");
        card.className = "stat-card";
        const sp = document.createElement("span");
        sp.textContent = label;
        const st = document.createElement("strong");
        if (cls) st.className = cls;
        st.textContent = val;
        card.append(sp, st);
        el.wrongChoicesStatsGrid.appendChild(card);
      });
    }

    if (el.topWrongChoicesList) {
      el.topWrongChoicesList.innerHTML = "";
      if (!topWrongList.length) {
        el.topWrongChoicesList.appendChild(createEmptyNotice(t().noWrongChoicesYet));
      } else {
        const maxCount = Math.max(1, Number(topWrongList[0].count || 1));
        topWrongList.forEach((item, idx) => {
          const row = document.createElement("div");
          row.className = "list-row";
          const left = document.createElement("div");
          left.className = "list-row-left";
          const title = document.createElement("strong");
          title.textContent = `#${idx + 1} ${formatWrongChoiceSentence(item)}`;
          const sub = document.createElement("span");
          sub.className = "list-row-sub";
          const avgLoss = Number(item.avg_ev_loss_pct || 0).toFixed(2);
          sub.textContent = t().mistakeShareSub(item.share_pct || 0, avgLoss);
          const pct = Math.round((item.count / maxCount) * 100);
          left.append(title, sub, createLossBar(pct));
          const right = document.createElement("div");
          right.className = "list-row-right";
          const countPill = document.createElement("span");
          countPill.className = "mistake-count-pill";
          countPill.textContent = t().mistakeTimesLabel(item.count);
          right.appendChild(countPill);
          row.append(left, right);
          el.topWrongChoicesList.appendChild(row);
        });
      }
    }

    if (el.wrongChoicesHistoryList) {
      el.wrongChoicesHistoryList.innerHTML = "";
      if (!wrongEntries.length) {
        el.wrongChoicesHistoryList.appendChild(createEmptyNotice(t().noWrongChoicesYet));
      } else {
        wrongEntries.forEach((entry) => {
          const row = document.createElement("div");
          row.className = "list-row";
          const left = document.createElement("div");
          left.className = "list-row-left";
          const title = document.createElement("strong");
          title.textContent = formatWrongChoiceSentence(entry);
          const cardsStr = (entry.hand_cards || []).map(displayRank).join(", ");
          const dealerStr = displayRank(entry.dealer_upcard || "?");
          const chosenLabel = t().actionNames[entry.chosen_action] || entry.chosen_action;
          const bestLabel = t().actionNames[entry.best_action] || entry.best_action;
          const chosenEvStr = formatSignedPct(entry.chosen_ev_pct);
          const bestEvStr = formatSignedPct(entry.best_ev_pct);
          const sub = document.createElement("span");
          sub.className = "list-row-sub";
          sub.textContent = t().mistakeEntrySub(
            cardsStr,
            dealerStr,
            chosenLabel,
            chosenEvStr,
            bestLabel,
            bestEvStr
          );
          left.append(title, sub);
          const right = document.createElement("div");
          right.className = "list-row-right";
          const evLossSpan = document.createElement("span");
          evLossSpan.className = "mono text-neg";
          evLossSpan.textContent = `-${Number(entry.ev_loss_pct || 0).toFixed(2)}% EV`;
          const outSpan = document.createElement("span");
          outSpan.className = "list-row-sub";
          const outLabel = t().outcomeLabels[entry.outcome] || entry.outcome || "";
          const netVal = Number(entry.hand_net || 0);
          const netStr = netVal > 0 ? `+${netVal}` : `${netVal}`;
          outSpan.textContent = outLabel ? `${outLabel} (${netStr})` : netStr;
          right.append(evLossSpan, outSpan);
          row.append(left, right);
          el.wrongChoicesHistoryList.appendChild(row);
        });
      }
    }
  }

  function renderAll(data) {
    state.data = data;
    state.bonusSecondsLeft = data.economy.bonus_cooldown_seconds;
    if (state.mode === "multi") {
      renderMultiplayerAll();
      renderAnalyticsAndModals(data);
      return;
    }
    el.mpRoomBar.classList.add("hidden");
    el.mpTimerWrap.classList.add("hidden");
    syncRenderedCardTracking(data.round ? data.round.round_id : null);
    renderEconomy(data);
    renderDealer(data.round);
    renderPlayerHands(data);
    renderBanner(data);
    renderControls(data);
    renderAnalyticsAndModals(data);
  }

  function celebrateRoundOutcome(round) {
    if (!round || round.phase !== "finished") return;
    if (round.round_id === state.lastRoundIdSettled) return;
    state.lastRoundIdSettled = round.round_id;

    if (state.lastBet > 0 && state.data) {
      state.stagedBet = Math.min(state.lastBet, getActiveCoins(state.data));
    }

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

  function applyServerState(nextData, animateDealer = false, wasDoubleFaceDown = false) {
    const prevRound = state.data ? state.data.round : null;
    const nextRound = nextData.round;

    clearRevealTimers();

    if (
      state.mode === "solo" &&
      animateDealer &&
      nextRound &&
      nextRound.phase === "finished" &&
      nextRound.round_id !== state.lastRoundIdSettled
    ) {
      const dealerTotal = nextRound.dealer.cards.length;
      const hadHiddenCard =
        prevRound &&
        prevRound.round_id === nextRound.round_id &&
        prevRound.dealer &&
        prevRound.dealer.hole_hidden;

      if (hadHiddenCard && dealerTotal >= 2) {
        state.isRevealing = true;
        state.dealerVisibleCount = 1;
        state.holeCardJustFlipped = false;
        state.hidePlayerDoubleCardDuringReveal = wasDoubleFaceDown;
        state.playerDoubleCardJustFlipped = false;
        state.revealStepText = t().dealerHoleFlipping;
        renderAll(nextData);

        const flipTimer = setTimeout(() => {
          state.dealerVisibleCount = 2;
          state.holeCardJustFlipped = true;
          if (wasDoubleFaceDown) {
            state.hidePlayerDoubleCardDuringReveal = false;
            state.playerDoubleCardJustFlipped = true;
          }
          state.revealStepText =
            dealerTotal > 2 ? t().dealerDrawing : t().dealerHoleFlipping;
          sfx.flip();
          renderAll(state.data);
          state.holeCardJustFlipped = false;
          state.playerDoubleCardJustFlipped = false;
        }, 650);
        state.revealTimers.push(flipTimer);

        for (let count = 3; count <= dealerTotal; count += 1) {
          const delay = 650 + (count - 2) * 1150;
          const drawTimer = setTimeout(() => {
            state.dealerVisibleCount = count;
            state.revealStepText = t().dealerDrawing;
            sfx.card(1.08);
            renderAll(state.data);
          }, delay);
          state.revealTimers.push(drawTimer);
        }

        const finalDelay = 650 + Math.max(0, dealerTotal - 2) * 1150 + 850;
        const finishTimer = setTimeout(() => {
          state.isRevealing = false;
          state.dealerVisibleCount = null;
          state.hidePlayerDoubleCardDuringReveal = false;
          state.revealStepText = "";
          celebrateRoundOutcome(nextRound);
          renderAll(state.data);
        }, finalDelay);
        state.revealTimers.push(finishTimer);
        return;
      }
    }

    renderAll(nextData);
    if (state.mode === "solo" && nextRound && nextRound.phase === "finished") {
      celebrateRoundOutcome(nextRound);
      renderControls(nextData);
    }
  }

  // ------------------------------------------------------------------
  // Multiplayer Mode Switching & Polling
  // ------------------------------------------------------------------

  function stopMultiplayerPolling() {
    if (state.mpPollTimer) {
      clearInterval(state.mpPollTimer);
      state.mpPollTimer = null;
    }
  }

  function startMultiplayerPolling() {
    stopMultiplayerPolling();
    state.mpPollTimer = setInterval(async () => {
      if (state.mode !== "multi" || state.busy) return;
      try {
        const res = await api(
          `/api/table/state?table=${encodeURIComponent(state.mpTableId)}`
        );
        state.mpState = res;
        if (state.data && res.player) {
          state.data.player = { ...(state.data.player || {}), ...res.player };
        }
        renderMultiplayerAll();
      } catch (_) {}
    }, 450);
  }

  async function joinMultiplayerTable(opts = { table_id: "PUBLIC" }) {
    await runAction(async () => {
      const res = await api("/api/table/join", "POST", opts);
      state.mode = "multi";
      state.mpState = res;
      state.mpTableId = res.table.table_id;
      state.mpLastPhase = null;
      el.soloModeBtn.classList.remove("is-active");
      el.multiModeBtn.classList.add("is-active");

      const mySeat =
        res.table.my_seat_index !== null
          ? res.table.seats[res.table.my_seat_index]
          : null;
      if (mySeat && mySeat.staged_bet > 0) {
        state.stagedBet = mySeat.staged_bet;
      }

      if (state.data && res.player) {
        state.data.player = { ...(state.data.player || {}), ...res.player };
      }
      renderMultiplayerAll();
      startMultiplayerPolling();
    });
  }

  async function switchToSoloMode() {
    if (state.mode === "solo") return;
    stopMultiplayerPolling();
    const prevTable = state.mpTableId;
    state.mode = "solo";
    state.mpState = null;
    state.mpLastPhase = null;
    el.multiModeBtn.classList.remove("is-active");
    el.soloModeBtn.classList.add("is-active");

    try {
      await api("/api/table/leave", "POST", { table_id: prevTable });
    } catch (_) {}

    await runAction(async () => {
      const solo = await api("/api/state");
      applyServerState(solo, false, false);
    });
  }

  async function refreshAnalytics() {
    try {
      const payload = await api("/api/analytics");
      state.analyticsData = payload;
      if (state.data) {
        renderAnalyticsAndModals(state.data);
      }
    } catch (_) {}
  }

  async function runAction(fn) {
    if (state.busy) return;
    state.busy = true;
    if (state.mode === "multi") {
      renderMultiplayerAll();
    } else if (state.data) {
      renderControls(state.data);
    }
    try {
      await fn();
    } catch (err) {
      showToast(getLocalizedErrorMessage(err));
    } finally {
      state.busy = false;
      if (state.mode === "multi") {
        renderMultiplayerAll();
      } else if (state.data) {
        renderControls(state.data);
      }
    }
  }

  async function handleDealOrConfirmBet() {
    if (!state.data) return;
    const { economy } = state.data;
    const coins = getActiveCoins(state.data);
    if (state.stagedBet < economy.min_bet || state.stagedBet > coins) {
      showToast(t().toastInvalidBet);
      return;
    }
    const betToPlace = state.stagedBet;
    state.lastBet = betToPlace;

    if (state.mode === "multi") {
      await runAction(async () => {
        sfx.chip();
        const next = await api("/api/table/bet", "POST", {
          table_id: state.mpTableId,
          bet: betToPlace,
        });
        state.mpState = next;
        renderMultiplayerAll();
      });
      return;
    }

    await runAction(async () => {
      sfx.card(1.05);
      showCoinDelta(-betToPlace);
      const next = await api("/api/game/deal", "POST", { bet: betToPlace });
      applyServerState(next, true, false);
    });
  }

  async function handleInsurance(accept) {
    if (state.mode === "multi") {
      await runAction(async () => {
        if (accept && state.mpState && state.mpState.table) {
          const tbl = state.mpState.table;
          const mySeat =
            tbl.my_seat_index !== null ? tbl.seats[tbl.my_seat_index] : null;
          if (mySeat && mySeat.insurance_offer > 0) {
            showCoinDelta(-mySeat.insurance_offer);
          }
        }
        sfx.chip();
        const next = await api("/api/table/insurance", "POST", {
          table_id: state.mpTableId,
          accept,
        });
        state.mpState = next;
        if (state.data && next.player) {
          state.data.player = { ...(state.data.player || {}), ...next.player };
        }
        renderMultiplayerAll();
      });
      return;
    }

    await runAction(async () => {
      if (accept && state.data && state.data.round && state.data.round.insurance) {
        const cost = state.data.round.insurance.offer_cost;
        if (cost > 0) showCoinDelta(-cost);
      }
      sfx.chip();
      const next = await api("/api/game/insurance", "POST", { accept });
      applyServerState(next, true, false);
    });
  }

  async function handleMove(actionName, payload = null) {
    const isDoubleDown = actionName === "double";
    const isSplit = actionName === "split";
    const wasFaceDown = isDoubleDown && state.doubleFaceDown;

    if (state.mode === "multi") {
      let extraWager = 0;
      if ((isDoubleDown || isSplit) && state.mpState && state.mpState.table) {
        const tbl = state.mpState.table;
        const mySeat =
          tbl.my_seat_index !== null ? tbl.seats[tbl.my_seat_index] : null;
        const active = mySeat && (mySeat.hands || []).find((h) => h.is_active);
        if (active) extraWager = Number(active.bet || 0);
      }
      await runAction(async () => {
        if (extraWager > 0) showCoinDelta(-extraWager);
        sfx.card(1.05);
        const next = await api("/api/table/action", "POST", {
          table_id: state.mpTableId,
          action: actionName,
          double_face_down: wasFaceDown,
        });
        state.mpState = next;
        if (state.data && next.player) {
          state.data.player = { ...(state.data.player || {}), ...next.player };
        }
        renderMultiplayerAll();
      });
      return;
    }

    let extraWager = 0;
    if ((isDoubleDown || isSplit) && state.data && state.data.round) {
      const active = state.data.round.hands[state.data.round.active_hand_index];
      if (active) extraWager = Number(active.bet || 0);
    }
    const endpoint = `/api/game/${actionName}`;
    await runAction(async () => {
      if (extraWager > 0) {
        showCoinDelta(-extraWager);
      }
      sfx.card(1.05);
      const next = await api(endpoint, "POST", payload || {});
      applyServerState(next, true, wasFaceDown);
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
      if (state.mode === "multi") {
        state.data = next;
        if (state.mpState && next.player) {
          state.mpState.player = {
            id: next.player.id,
            nickname: next.player.nickname,
            coins: next.player.coins,
          };
        }
        renderMultiplayerAll();
      } else {
        applyServerState(next, false, false);
      }
    });
  }

  function openModal(modalEl) {
    modalEl.classList.remove("hidden");
  }

  function closeModal(modalEl) {
    modalEl.classList.add("hidden");
  }

  function bindEvents() {
    document.querySelectorAll("button").forEach((btn) => {
      btn.addEventListener("click", () => btn.blur());
    });

    el.soloModeBtn.addEventListener("click", () => switchToSoloMode());
    el.multiModeBtn.addEventListener("click", () => {
      if (state.mode === "multi") return;
      joinMultiplayerTable({ table_id: "PUBLIC" });
    });

    el.mpPublicBtn.addEventListener("click", () =>
      joinMultiplayerTable({ table_id: "PUBLIC" })
    );
    el.mpCreatePrivateBtn.addEventListener("click", () =>
      joinMultiplayerTable({ create_private: true })
    );
    el.mpJoinPrivateBtn.addEventListener("click", () => {
      const code = (el.mpJoinCodeInput.value || "").trim().toUpperCase();
      if (!code) return;
      joinMultiplayerTable({ table_id: code });
    });
    el.mpJoinCodeInput.addEventListener("keydown", (evt) => {
      if (evt.key === "Enter") {
        evt.preventDefault();
        el.mpJoinPrivateBtn.click();
      }
    });
    el.mpCopyCodeBtn.addEventListener("click", async () => {
      if (!state.mpTableId || state.mpTableId === "PUBLIC") return;
      try {
        await navigator.clipboard.writeText(state.mpTableId);
        showToast(t().mpCodeCopied(state.mpTableId));
      } catch (_) {
        showToast(state.mpTableId);
      }
    });

    window.addEventListener("pagehide", () => {
      if (state.mode === "multi" && state.mpTableId) {
        api("/api/table/leave", "POST", { table_id: state.mpTableId }, true).catch(
          () => {}
        );
      }
    });

    document.querySelectorAll(".chip").forEach((chipBtn) => {
      chipBtn.addEventListener("click", () => {
        if (!state.data || state.busy || state.isRevealing) return;
        const val = Number(chipBtn.getAttribute("data-chip"));
        const maxCoins = getActiveCoins(state.data);
        if (state.stagedBet >= maxCoins) return;
        state.stagedBet = Math.min(maxCoins, state.stagedBet + val);
        sfx.chip();
        if (state.mode === "multi") renderMultiplayerAll();
        else renderControls(state.data);
      });
    });

    el.clearBetBtn.addEventListener("click", () => {
      if (!state.data) return;
      state.stagedBet = 0;
      if (state.mode === "multi") {
        api("/api/table/bet", "POST", { table_id: state.mpTableId, bet: 0 })
          .then((next) => {
            state.mpState = next;
            renderMultiplayerAll();
          })
          .catch(() => {});
      } else {
        renderControls(state.data);
      }
    });

    el.doubleBetBtn.addEventListener("click", () => {
      if (!state.data) return;
      const coins = getActiveCoins(state.data);
      const base =
        state.stagedBet > 0 ? state.stagedBet * 2 : state.data.economy.min_bet;
      state.stagedBet = Math.min(coins, base);
      sfx.chip();
      if (state.mode === "multi") renderMultiplayerAll();
      else renderControls(state.data);
    });

    el.maxBetBtn.addEventListener("click", () => {
      if (!state.data) return;
      state.stagedBet = getActiveCoins(state.data);
      sfx.chip();
      if (state.mode === "multi") renderMultiplayerAll();
      else renderControls(state.data);
    });

    el.dealBtn.addEventListener("click", handleDealOrConfirmBet);
    el.acceptInsuranceBtn.addEventListener("click", () => handleInsurance(true));
    el.declineInsuranceBtn.addEventListener("click", () => handleInsurance(false));
    el.hitBtn.addEventListener("click", () => handleMove("hit"));
    el.standBtn.addEventListener("click", () => handleMove("stand"));
    el.doubleBtn.addEventListener("click", () =>
      handleMove("double", { double_face_down: state.doubleFaceDown })
    );
    el.splitBtn.addEventListener("click", () => handleMove("split"));
    el.claimCoinsBtn.addEventListener("click", handleClaimCoins);

    if (el.evCoachHudBtn) {
      el.evCoachHudBtn.addEventListener("click", () => {
        state.evCoachEnabled = !state.evCoachEnabled;
        localStorage.setItem(EV_COACH_KEY, state.evCoachEnabled ? "on" : "off");
        syncEvCoachHud();
        if (state.mode === "multi") {
          renderMultiplayerAll();
        } else if (state.data) {
          renderEvFeedback(state.data.round);
        }
      });
    }

    if (el.doubleFaceDownToggle) {
      el.doubleFaceDownToggle.addEventListener("change", () => {
        state.doubleFaceDown = el.doubleFaceDownToggle.checked;
        localStorage.setItem(
          DOUBLE_FACEDOWN_KEY,
          state.doubleFaceDown ? "on" : "off"
        );
      });
    }

    el.langToggleBtn.addEventListener("click", () => {
      state.lang = state.lang === "fr" ? "en" : "fr";
      localStorage.setItem(LANG_KEY, state.lang);
      applyTranslations();
      if (state.mode === "multi") renderMultiplayerAll();
      else if (state.data) renderAll(state.data);
    });

    el.soundToggleBtn.addEventListener("click", () => {
      sfx.toggle();
      syncSoundIcon();
    });

    el.settingsBtn.addEventListener("click", () => openModal(el.settingsModal));
    el.leaderboardBtn.addEventListener("click", async () => {
      openModal(el.leaderboardModal);
      await refreshAnalytics();
    });

    document.querySelectorAll(".tab-btn").forEach((btn) => {
      btn.addEventListener("click", () => {
        activateModalTab(btn.getAttribute("data-tab"));
      });
    });

    if (el.evFeedbackBanner) {
      el.evFeedbackBanner.addEventListener("click", async () => {
        if (!el.evFeedbackBanner.classList.contains("ev-bad")) return;
        activateModalTab("wrongChoicesTab");
        openModal(el.leaderboardModal);
        await refreshAnalytics();
      });
    }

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

    el.saveNicknameBtn.addEventListener("click", async () => {
      const nickname = el.nicknameInput.value.trim();
      await runAction(async () => {
        const next = await api("/api/player/profile", "POST", { nickname });
        if (state.mode === "multi") {
          state.data = next;
          renderMultiplayerAll();
        } else {
          applyServerState(next, false, false);
        }
        showToast(t().toastSavedNick);
      });
    });

    document.addEventListener("keydown", (evt) => {
      if (evt.key === "Escape") {
        closeModal(el.settingsModal);
        closeModal(el.leaderboardModal);
        return;
      }
      if (evt.ctrlKey || evt.metaKey || evt.altKey) return;

      const tag = (evt.target && evt.target.tagName) || "";
      if (tag === "INPUT" || tag === "TEXTAREA") return;
      if (!el.settingsModal.classList.contains("hidden")) return;
      if (!el.leaderboardModal.classList.contains("hidden")) return;
      if (!state.data || state.busy || state.isRevealing) return;
      if (evt.repeat) return;

      const k = evt.key.toLowerCase();

      // Multiplayer keyboard shortcuts
      if (state.mode === "multi" && state.mpState && state.mpState.table) {
        const tbl = state.mpState.table;
        if (tbl.phase === "insurance") {
          if ((k === "o" || k === "y") && !el.acceptInsuranceBtn.disabled) {
            evt.preventDefault();
            handleInsurance(true);
          } else if (k === "n" && !el.declineInsuranceBtn.disabled) {
            evt.preventDefault();
            handleInsurance(false);
          }
          return;
        }
        if (tbl.phase === "playing") {
          if ((evt.code === "Space" || evt.key === " ") && !el.hitBtn.disabled) {
            evt.preventDefault();
            handleMove("hit");
          } else if (evt.key === "Enter" && !el.standBtn.disabled) {
            evt.preventDefault();
            handleMove("stand");
          } else if (k === "d" && !el.doubleBtn.disabled) {
            evt.preventDefault();
            handleMove("double", { double_face_down: state.doubleFaceDown });
          } else if (evt.key === "ArrowDown" && !el.splitBtn.disabled) {
            evt.preventDefault();
            handleMove("split");
          }
          return;
        }
        if (
          tbl.phase === "betting" &&
          (evt.key === "Enter" || evt.code === "Space" || evt.key === " ") &&
          !el.dealBtn.disabled
        ) {
          evt.preventDefault();
          handleDealOrConfirmBet();
        }
        return;
      }

      // Solo keyboard shortcuts
      const round = state.data.round;
      const phase = round ? round.phase : null;

      if (phase === "insurance") {
        if ((k === "o" || k === "y") && !el.acceptInsuranceBtn.disabled) {
          evt.preventDefault();
          handleInsurance(true);
        } else if (k === "n" && !el.declineInsuranceBtn.disabled) {
          evt.preventDefault();
          handleInsurance(false);
        }
        return;
      }

      if (phase === "playing") {
        const active = round.hands[round.active_hand_index];
        if (evt.code === "Space" || evt.key === " ") {
          evt.preventDefault();
          if (active && active.can_hit) {
            handleMove("hit");
          }
        } else if (evt.key === "Enter") {
          evt.preventDefault();
          if (active && active.can_stand) {
            handleMove("stand");
          }
        } else if (k === "d") {
          evt.preventDefault();
          if (active && active.can_double) {
            handleMove("double", { double_face_down: state.doubleFaceDown });
          }
        } else if (evt.key === "ArrowDown") {
          evt.preventDefault();
          if (active && active.can_split) {
            handleMove("split");
          }
        }
      } else if (evt.key === "Enter" || evt.code === "Space" || evt.key === " ") {
        evt.preventDefault();
        if (!el.dealBtn.disabled) {
          handleDealOrConfirmBet();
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
    syncSettingsToggles();
    bindEvents();
    startBonusTicker();

    try {
      const initial = await api("/api/state");
      if (initial.round && initial.round.phase === "finished") {
        state.lastRoundIdSettled = initial.round.round_id;
      }
      applyServerState(initial, false, false);
    } catch (err) {
      showToast(getLocalizedErrorMessage(err));
    }
  }

  init();
})();