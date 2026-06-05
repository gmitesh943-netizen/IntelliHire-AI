"""
Route protection decorators and authentication middleware helpers.
Redirect unauthorized users to the appropriate login page.
"""
from functools import wraps

from flask import flash, g, redirect, request, url_for

from auth.utils import get_current_user, is_logged_in
from models.user import ROLE_ADMIN


def login_required(view):
    """
    Require any authenticated user.
    Redirects to candidate login with ?next= for post-login redirect.
    """

    @wraps(view)
    def wrapped(*args, **kwargs):
        if not is_logged_in():
            flash("Please log in to access this page.", "warning")
            return redirect(url_for("auth.login", next=request.url))
        user = get_current_user()
        if user is None:
            flash("Your session has expired. Please log in again.", "warning")
            return redirect(url_for("auth.login", next=request.url))
        g.current_user = user
        return view(*args, **kwargs)

    return wrapped


def admin_required(view):
    """
    Require authenticated user with admin role.
    Redirects non-admins to dashboard; unauthenticated to admin login.
    """

    @wraps(view)
    def wrapped(*args, **kwargs):
        if not is_logged_in():
            flash("Admin access required. Please sign in.", "warning")
            return redirect(url_for("auth.admin_login", next=request.url))
        user = get_current_user()
        if user is None:
            flash("Your session has expired. Please sign in again.", "warning")
            return redirect(url_for("auth.admin_login", next=request.url))
        if not user.is_admin:
            flash("You do not have permission to access that area.", "danger")
            return redirect(url_for("auth.dashboard"))
        g.current_user = user
        return view(*args, **kwargs)

    return wrapped


def guest_only(view):
    """Redirect authenticated users away from login/register pages."""

    @wraps(view)
    def wrapped(*args, **kwargs):
        if is_logged_in():
            return redirect(url_for("auth.dashboard"))
        return view(*args, **kwargs)

    return wrapped
