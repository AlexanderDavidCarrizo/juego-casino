from django.db import migrations


GAMES = [
    (
        "roulette",
        "Ruleta europea",
        {
            "numbers": 37,
            "bet_types": {
                "number": {"gross_payout": 36},
                "color": {"choices": ["red", "black"], "gross_payout": 2},
                "parity": {"choices": ["even", "odd"], "gross_payout": 2},
                "half": {"choices": ["low", "high"], "gross_payout": 2},
                "dozen": {"choices": ["first", "second", "third"], "gross_payout": 3},
            },
        },
    ),
    (
        "slots",
        "Tragamonedas",
        {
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
    ),
    (
        "dice",
        "Dados",
        {
            "sides": 6,
            "bet_types": {
                "under_7": {"gross_payout": 2},
                "exact_7": {"gross_payout": 5},
                "over_7": {"gross_payout": 2},
            },
        },
    ),
]


def create_initial_games(apps, schema_editor):
    Game = apps.get_model("games", "Game")
    database = schema_editor.connection.alias
    for code, name, rules in GAMES:
        Game.objects.using(database).get_or_create(
            code=code,
            defaults={"name": name, "rules": rules, "is_enabled": True},
        )


class Migration(migrations.Migration):
    dependencies = [("games", "0001_initial")]

    operations = [migrations.RunPython(create_initial_games, migrations.RunPython.noop)]
