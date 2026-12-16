from functools import wraps
from flask import abort, flash, redirect, url_for
from flask_login import current_user


def admin_required(view_func):
    """Restrict access strictly to authenticated administrator accounts."""

    @wraps(view_func)
    def wrapped(*args, **kwargs):
        if not current_user.is_authenticated:
            flash("Please log in as an administrator.", "warning")
            return redirect(url_for("auth.login"))
        if current_user.role != "admin":
            abort(403)
        return view_func(*args, **kwargs)

    return wrapped
