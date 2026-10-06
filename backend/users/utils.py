def unique_username_from_email(User, email):
    """Derives a username candidate from the part of an email before the
    @, appending a number if that's already taken. Takes the User model as
    an argument rather than importing it, to dodge any import-order issues
    with models.py importing this module in the future."""
    base = email.split("@", 1)[0][:25] or "user"
    candidate = base
    suffix = 1
    while User.objects.filter(username=candidate).exists():
        suffix += 1
        candidate = f"{base}{suffix}"
    return candidate
