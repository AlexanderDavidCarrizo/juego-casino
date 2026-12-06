ROULETTE_RED = {
    1, 3, 5, 7, 9, 12, 14, 16, 18,
    19, 21, 23, 25, 27, 30, 32, 34, 36,
}

INITIAL_GAMES = {
    "roulette": {
        "name": "Ruleta europea",
        "rules": {
            "numbers": 37,
            "bet_types": {
                "number": {"gross_payout": 36},
                "color": {"choices": ["red", "black"], "gross_payout": 2},
                "parity": {"choices": ["even", "odd"], "gross_payout": 2},
                "half": {"choices": ["low", "high"], "gross_payout": 2},
                "dozen": {"choices": ["first", "second", "third"], "gross_payout": 3},
            },
        },
    },
    "slots": {
        "name": "Tragamonedas",
        "rules": {
            "symbols": ["seven", "diamond", "star", "bell", "cherry", "lemon"],
            "triple_payouts": {
                "seven": 12,
                "diamond": 10,
                "star": 5,
                "bell": 4,
                "cherry": 3,
                "lemon": 2,
            },
        },
    },
    "dice": {
        "name": "Dados",
        "rules": {
            "sides": 6,
            "bet_types": {
                "under_7": {"gross_payout": 2},
                "exact_7": {"gross_payout": 5},
                "over_7": {"gross_payout": 2},
            },
        },
    },
}
