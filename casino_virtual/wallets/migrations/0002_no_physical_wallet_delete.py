from django.db import migrations


def install_wallet_delete_guard(apps, schema_editor):
    if schema_editor.connection.vendor != "postgresql":
        return
    table = schema_editor.quote_name(apps.get_model("wallets", "Wallet")._meta.db_table)
    with schema_editor.connection.cursor() as cursor:
        cursor.execute(
            """
            CREATE OR REPLACE FUNCTION casino_reject_wallet_delete()
            RETURNS trigger AS $$
            BEGIN
                RAISE EXCEPTION 'Wallet balances must be retained';
            END;
            $$ LANGUAGE plpgsql;
            """
        )
        cursor.execute(
            f"CREATE TRIGGER casino_wallet_no_delete BEFORE DELETE ON {table} "
            "FOR EACH ROW EXECUTE FUNCTION casino_reject_wallet_delete()"
        )


def remove_wallet_delete_guard(apps, schema_editor):
    if schema_editor.connection.vendor != "postgresql":
        return
    table = schema_editor.quote_name(apps.get_model("wallets", "Wallet")._meta.db_table)
    with schema_editor.connection.cursor() as cursor:
        cursor.execute(f"DROP TRIGGER IF EXISTS casino_wallet_no_delete ON {table}")
        cursor.execute("DROP FUNCTION IF EXISTS casino_reject_wallet_delete()")


class Migration(migrations.Migration):
    dependencies = [("wallets", "0001_initial")]

    operations = [migrations.RunPython(install_wallet_delete_guard, remove_wallet_delete_guard)]
