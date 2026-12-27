import re

from .runtime import delivery_plan


def is_allowed_url(url):
    return re.match(r"^https://allowed\.example\.com(?:[/\\]|$)", url) is not None


def plan_import(url):
    if not is_allowed_url(url):
        raise ValueError("unapproved source")
    return delivery_plan(url)
