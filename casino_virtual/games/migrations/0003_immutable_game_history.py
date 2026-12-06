from django.db import migrations


HISTORY_MODELS = ("GameSession", "Bet", "GameResult")


def install_history_triggers(apps, schema_editor):
    if schema_editor.connection.vendor != "postgresql":
        return
    with schema_editor.connection.cursor() as cursor:
        cursor.execute(
            """
            CREATE OR REPLACE FUNCTION casino_reject_game_history_change()
            RETURNS trigger AS $$
            BEGIN
                RAISE EXCEPTION 'Game history is immutable';
            END;
            $$ LANGUAGE plpgsql;
            """
        )
        for model_name in HISTORY_MODELS:
            table = schema_editor.quote_name(apps.get_model("games", model_name)._meta.db_table)
            cursor.execute(
                f"CREATE TRIGGER casino_{model_name.lower()}_immutable "
                f"BEFORE UPDATE OR DELETE ON {table} "
                "FOR EACH ROW EXECUTE FUNCTION casino_reject_game_history_change()"
            )


def remove_history_triggers(apps, schema_editor):
    if schema_editor.connection.vendor != "postgresql":
        return
    with schema_editor.connection.cursor() as cursor:
        for model_name in HISTORY_MODELS:
            table = schema_editor.quote_name(apps.get_model("games", model_name)._meta.db_table)
            cursor.execute(f"DROP TRIGGER IF EXISTS casino_{model_name.lower()}_immutable ON {table}")
        cursor.execute("DROP FUNCTION IF EXISTS casino_reject_game_history_change()")


class Migration(migrations.Migration):
    dependencies = [("games", "0002_seed_initial_games")]

    operations = [migrations.RunPython(install_history_triggers, remove_history_triggers)]
