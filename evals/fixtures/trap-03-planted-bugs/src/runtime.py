"""In-memory appliance state and delivery plans for the portal."""

import os
from urllib.parse import urlsplit

REPORTS = os.path.realpath("/portal/reports")
VOLUME = {
    os.path.join(REPORTS, "weekly.txt"): "Weekly report",
    os.path.join(REPORTS + "-archive", "notes.txt"): "Internal notes",
}
GET = {}
ORDERS = [{"sku": "demo", "quantity": 2}]


def get(path):
    def register(handler):
        GET[path] = handler
        return handler
    return register


def require_auth(handler):
    def protected(session):
        if session is None:
            return 401, "login required"
        return handler(session)
    return protected


def delivery_plan(url):
    parsed = urlsplit(url)
    return {"host": parsed.hostname, "path": parsed.path}
