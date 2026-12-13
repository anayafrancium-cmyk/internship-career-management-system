from .permissions import get_user_role


def icms_user_role(request):
    return {
        "icms_role": get_user_role(request.user),
    }
