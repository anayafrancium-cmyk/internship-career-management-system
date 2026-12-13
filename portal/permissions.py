from functools import wraps

from django.conf import settings
from django.contrib.auth.views import redirect_to_login
from django.core.exceptions import ObjectDoesNotExist, PermissionDenied


def get_user_role(user):
    """Resolve one unambiguous ICMS role for an authenticated user."""

    if not user.is_authenticated:
        return 'anonymous'

    if user.is_superuser:
        return 'system_admin'

    profiles = []

    for relation, role in (
        ('student_profile', 'student'),
        ('company_profile', 'company'),
        ('department_profile', 'department'),
    ):
        try:
            profile = getattr(user, relation)
        except ObjectDoesNotExist:
            profile = None

        if profile is not None:
            profiles.append((role, profile))

    # Conflicting profiles must never be hidden by verification status.
    if len(profiles) > 1:
        return 'conflicted'

    if len(profiles) == 1:
        role, profile = profiles[0]

        # Staff accounts linked to portal profiles are not administrators.
        if user.is_staff:
            return 'conflicted'

        # Student accounts do not require organization verification.
        if role == 'student':
            return 'student'

        # Organization accounts require explicit approval.
        if profile.verification_status != 'APPROVED':
            return 'unassigned'

        return role

    if user.is_staff:
        return 'system_admin'

    return 'unassigned'


def role_required(required_role):
    """Restrict a view to one explicitly assigned ICMS role."""

    def decorator(view_func):
        @wraps(view_func)
        def wrapped(request, *args, **kwargs):
            if not request.user.is_authenticated:
                return redirect_to_login(
                    request.get_full_path(),
                    settings.LOGIN_URL,
                )

            if get_user_role(request.user) != required_role:
                raise PermissionDenied

            return view_func(request, *args, **kwargs)

        return wrapped

    return decorator


def system_admin_required(view_func):
    """Restrict administrative views to system administrators."""

    return role_required('system_admin')(view_func)
