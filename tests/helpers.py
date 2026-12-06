from django.contrib.auth import SESSION_KEY
from django_otp import DEVICE_ID_SESSION_KEY
from django_otp.plugins.otp_totp.models import TOTPDevice

from accounts.models import User


def force_verified_login(client, user):
    """Authenticate a test CEO/admin with a persisted OTP device in the session."""
    client.force_login(user)
    if user.role in {User.Role.CEO, User.Role.ADMIN}:
        device, _ = TOTPDevice.objects.get_or_create(
            user=user,
            name="default",
            defaults={"key": "0" * 40, "confirmed": True},
        )
        session = client.session
        session[SESSION_KEY] = str(user.pk)
        session[DEVICE_ID_SESSION_KEY] = device.persistent_id
        session.save()
    return client


def post_login(client, username, password, *, url_name="accounts:login"):
    from django.urls import reverse

    page = client.get(reverse(url_name))
    return submit_wizard_form(
        client,
        page,
        {"username": username, "password": password},
    )


def submit_wizard_form(client, page, values):
    wizard = page.context["wizard"]
    form = wizard["form"]
    management_form = wizard["management_form"]
    data = {management_form["current_step"].html_name: wizard["steps"].current}
    data.update({form[name].html_name: value for name, value in values.items()})
    return client.post(page.wsgi_request.get_full_path(), data)
