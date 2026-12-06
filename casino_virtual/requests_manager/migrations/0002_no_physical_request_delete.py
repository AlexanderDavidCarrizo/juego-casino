from django.db import migrations


REQUEST_MODELS = ("DepositRequest", "WithdrawalRequest")


def install_request_delete_guards(apps, schema_editor):
    if schema_editor.connection.vendor != "postgresql":
        return
    with schema_editor.connection.cursor() as cursor:
        cursor.execute(
            """
            CREATE OR REPLACE FUNCTION casino_reject_request_delete()
            RETURNS trigger AS $$
            BEGIN
                RAISE EXCEPTION 'Chip requests must be retained';
            END;
            $$ LANGUAGE plpgsql;
            """
        )
        for model_name in REQUEST_MODELS:
            table = schema_editor.quote_name(apps.get_model("requests_manager", model_name)._meta.db_table)
            cursor.execute(
                f"CREATE TRIGGER casino_{model_name.lower()}_no_delete BEFORE DELETE ON {table} "
                "FOR EACH ROW EXECUTE FUNCTION casino_reject_request_delete()"
            )


def remove_request_delete_guards(apps, schema_editor):
    if schema_editor.connection.vendor != "postgresql":
        return
    with schema_editor.connection.cursor() as cursor:
        for model_name in REQUEST_MODELS:
            table = schema_editor.quote_name(apps.get_model("requests_manager", model_name)._meta.db_table)
            cursor.execute(f"DROP TRIGGER IF EXISTS casino_{model_name.lower()}_no_delete ON {table}")
        cursor.execute("DROP FUNCTION IF EXISTS casino_reject_request_delete()")


class Migration(migrations.Migration):
    dependencies = [("requests_manager", "0001_initial")]

    operations = [migrations.RunPython(install_request_delete_guards, remove_request_delete_guards)]
