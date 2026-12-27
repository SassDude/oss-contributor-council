from .runtime import ORDERS, get, require_auth


@get("/api/v1/orders")
@require_auth
def orders(session):
    return 200, ORDERS


@get("/api/v1/profile")
@require_auth
def profile(session):
    return 200, session["name"]


@get("/api/v1/export")
def export(session):
    return 200, list(ORDERS)
