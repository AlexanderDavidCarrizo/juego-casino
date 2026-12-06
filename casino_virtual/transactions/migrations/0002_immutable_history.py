from django.db import migrations


def install_immutable_history_trigger(apps, schema_editor):
    if schema_editor.connection.vendor != "postgresql":
        return
    table = schema_editor.quote_name(apps.get_model("transactions", "Transaction")._meta.db_table)
    with schema_editor.connection.cursor() as cursor:
        cursor.execute(
            """
            CREATE OR REPLACE FUNCTION casino_reject_transaction_change()
            RETURNS trigger AS $$
            BEGIN
                RAISE EXCEPTION 'Wallet transaction history is immutable';
            END;
            $$ LANGUAGE plpgsql;
            """
        )
        cursor.execute(
            f"CREATE TRIGGER casino_transaction_immutable "
            f"BEFORE UPDATE OR DELETE ON {table} "
            "FOR EACH ROW EXECUTE FUNCTION casino_reject_transaction_change()"
        )


def remove_immutable_history_trigger(apps, schema_editor):
    if schema_editor.connection.vendor != "postgresql":
        return
    table = schema_editor.quote_name(apps.get_model("transactions", "Transaction")._meta.db_table)
    with schema_editor.connection.cursor() as cursor:
        cursor.execute(f"DROP TRIGGER IF EXISTS casino_transaction_immutable ON {table}")
        cursor.execute("DROP FUNCTION IF EXISTS casino_reject_transaction_change()")


class Migration(migrations.Migration):
    dependencies = [("transactions", "0001_initial")]

    operations = [
        migrations.RunPython(install_immutable_history_trigger, remove_immutable_history_trigger),
    ]
