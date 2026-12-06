from django.db import migrations


def install_user_delete_guard(apps, schema_editor):
    if schema_editor.connection.vendor != "postgresql":
        return
    table = schema_editor.quote_name(apps.get_model("accounts", "User")._meta.db_table)
    with schema_editor.connection.cursor() as cursor:
        cursor.execute(
            """
            CREATE OR REPLACE FUNCTION casino_reject_user_delete()
            RETURNS trigger AS $$
            BEGIN
                RAISE EXCEPTION 'Casino user accounts must be soft-deleted';
            END;
            $$ LANGUAGE plpgsql;
            """
        )
        cursor.execute(
            f"CREATE TRIGGER casino_user_no_delete BEFORE DELETE ON {table} "
            "FOR EACH ROW EXECUTE FUNCTION casino_reject_user_delete()"
        )


def remove_user_delete_guard(apps, schema_editor):
    if schema_editor.connection.vendor != "postgresql":
        return
    table = schema_editor.quote_name(apps.get_model("accounts", "User")._meta.db_table)
    with schema_editor.connection.cursor() as cursor:
        cursor.execute(f"DROP TRIGGER IF EXISTS casino_user_no_delete ON {table}")
        cursor.execute("DROP FUNCTION IF EXISTS casino_reject_user_delete()")


class Migration(migrations.Migration):
    dependencies = [("accounts", "0003_loginattempt")]

    operations = [migrations.RunPython(install_user_delete_guard, remove_user_delete_guard)]
