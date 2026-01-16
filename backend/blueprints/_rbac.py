from functools import wraps
from flask_login import current_user
from flask import abort

def role_required(*roles):
    """Hard RBAC: if not logged in -> 401, if role mismatch -> 403."""
    def deco(fn):
        @wraps(fn)
        def wrapper(*args, **kwargs):
            if not current_user.is_authenticated:
                abort(401)
            if roles and current_user.role not in roles:
                abort(403)
            return fn(*args, **kwargs)
        return wrapper
    return deco
