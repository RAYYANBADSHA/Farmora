"""Test helpers shared across apps."""

import re

from django.core import mail

from .models import User


def api_login(client, username, password="p12345678"):
    """Logs `client` in through the real JWT login endpoint, the way the
    frontend does, and returns the access token.

    The account is first marked as having confirmed its signup code — tests
    create users directly, skipping RegisterView, and an unverified account
    is (correctly) refused at login. Staff accounts get the emailed second
    factor, which is read back from the test mail outbox.
    """
    User.objects.filter(username=username).update(email_verified=True)
    response = client.post("/api/auth/login/", {"username": username, "password": password}, format="json")
    data = response.json()

    if data.get("two_factor_required"):
        code = re.search(r"\b(\d{6})\b", mail.outbox[-1].body).group(1)
        response = client.post(
            "/api/auth/login/verify/", {"challenge": data["challenge"], "code": code}, format="json"
        )
        data = response.json()

    client.credentials(HTTP_AUTHORIZATION=f"Bearer {data['access']}")
    return data["access"]
