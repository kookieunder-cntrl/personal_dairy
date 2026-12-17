from .models import UserProfile


def mochi_profile(request):
    profile = None
    if request.user.is_authenticated:
        profile, _ = UserProfile.objects.get_or_create(
            user=request.user,
            defaults={'display_name': request.user.username},
        )
    return {'mochi_profile': profile}
