import random

cartes = [
    "2",
    "3",
    "4",
    "5",
    "6",
    "7",
    "8",
    "9",
    "10",
    "V",
    "D",
    "R",
    "A",
] * 4


def calculer_score(main):
    score = 0
    as_count = 0
    for carte in main:
        if carte in ["V", "D", "R"]:
            score += 10
        elif carte == "A":
            score += 11
            as_count += 1
        else:
            score += int(carte)

    while score > 21 and as_count > 0:
        score -= 10
        as_count -= 1
    return score


def jouer_main(main, paquet, mise_base, index_main=None):
    label = f"Main {index_main}" if index_main else "Votre main"
    mise = mise_base

    while True:
        score = calculer_score(main)
        print(f"\n{label} : {main} (Score : {score} | Mise : {mise})")

        if score >= 21:
            break

        options = (
            "Tirer (t), rester (r) ou doubler (d) ? "
            if len(main) == 2
            else "Tirer (t) ou rester (r) ? "
        )
        choix = input(options).strip().lower()

        if choix == "d" and len(main) == 2:
            mise *= 2
            main.append(paquet.pop())
            print(
                f"Carte reçue : {main[-1]} | Main finale : {main} (Score : {calculer_score(main)} | Mise finale : {mise})"
            )
            break
        elif choix == "t":
            main.append(paquet.pop())
        elif choix == "r":
            break

    return main, mise


def session_blackjack():
    solde_session = 0
    mise_par_coup = 10
    manche = 1

    print(
        f"--- Début de la session (Mise standard : {mise_par_coup} par main) ---"
    )

    while True:
        print(f"\n{'='*15} Manche {manche} {'='*15}")
        paquet = cartes.copy()
        random.shuffle(paquet)

        main_initiale = [paquet.pop(), paquet.pop()]
        croupier = [paquet.pop(), paquet.pop()]

        print(f"Vos cartes : {main_initiale}")
        print(f"Carte visible du croupier : {croupier[0]}")

        mains_a_jouer = []
        if main_initiale[0] == main_initiale[1]:
            choix_split = (
                input(
                    "Vous avez une paire. Voulez-vous séparer (split) ? (o/n) : "
                )
                .strip()
                .lower()
            )
            if choix_split == "o":
                mains_a_jouer.append([main_initiale[0], paquet.pop()])
                mains_a_jouer.append([main_initiale[1], paquet.pop()])

        if not mains_a_jouer:
            mains_a_jouer = [main_initiale]

        # Tour du joueur
        mains_terminees = []
        for i, main in enumerate(mains_a_jouer, 1):
            idx = i if len(mains_a_jouer) > 1 else None
            main_finie, mise_finale = jouer_main(
                main, paquet, mise_par_coup, idx
            )
            mains_terminees.append((main_finie, mise_finale))

        # Tour du croupier
        au_moins_une_valide = any(
            calculer_score(m[0]) <= 21 for m in mains_terminees
        )
        if au_moins_une_valide:
            while calculer_score(croupier) < 17:
                croupier.append(paquet.pop())

        score_c = calculer_score(croupier)
        print(f"\n--- Résultat de la Manche {manche} ---")
        print(f"Cartes du croupier : {croupier} (Score : {score_c})")

        gain_manche = 0
        for i, (main, mise) in enumerate(mains_terminees, 1):
            score_j = calculer_score(main)
            prefix = (
                f"Main {i} {main}"
                if len(mains_terminees) > 1
                else f"Main {main}"
            )

            if score_j > 21:
                print(f"{prefix} ({score_j}) : Dépassé. Perdu -{mise} !")
                gain_manche -= mise
            elif score_c > 21:
                print(
                    f"{prefix} ({score_j}) : Croupier dépassé. Gagné +{mise} !"
                )
                gain_manche += mise
            elif score_j > score_c:
                print(f"{prefix} ({score_j}) : Gagné +{mise} !")
                gain_manche += mise
            elif score_j < score_c:
                print(f"{prefix} ({score_j}) : Perdu -{mise} !")
                gain_manche -= mise
            else:
                print(f"{prefix} ({score_j}) : Égalité (0) !")

        solde_session += gain_manche
        signe = "+" if solde_session > 0 else ""
        print(f"\nBilan de la manche : {gain_manche:+}")
        print(f"Bilan total de la session : {signe}{solde_session}")

        continuer = (
            input(
                "\nAppuyez sur Entrée pour la manche suivante (ou tapez 'q' pour quitter) : "
            )
            .strip()
            .lower()
        )
        if continuer in ["q", "n", "quit"]:
            print(f"\nFin de partie. Résultat final : {signe}{solde_session}")
            break

        manche += 1


if __name__ == "__main__":
    session_blackjack()
    