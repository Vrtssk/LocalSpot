from urllib.parse import urlencode

from django.contrib import messages
from django.contrib.auth import get_user_model, login, logout, update_session_auth_hash
from django.contrib.auth.decorators import login_required
from django.shortcuts import redirect, render
from django.urls import NoReverseMatch, reverse
from django.utils.http import url_has_allowed_host_and_scheme
from django.views.decorators.http import require_POST

from apps.accounts.forms import (
    ForgotPasswordForm,
    LoginForm,
    ProfilePasswordForm,
    RegisterForm,
    ResetPasswordForm,
)
from apps.accounts.services import (
    consume_reset_token,
    create_password_reset_token,
    send_password_reset_email,
    verify_reset_token,
)

User = get_user_model()


def _redirect_catalog():
    try:
        return redirect("listings:catalog")
    except NoReverseMatch:
        return redirect("/")


def register_view(request):
    if request.user.is_authenticated:
        return _redirect_catalog()

    if request.method == "POST":
        form = RegisterForm(request.POST)
        if form.is_valid():
            user = form.save()
            login(request, user)
            messages.success(request, "Регистрация прошла успешно.")
            return _redirect_catalog()
    else:
        form = RegisterForm()

    return render(request, "accounts/register.html", {"form": form})


def login_view(request):
    if request.user.is_authenticated:
        return _redirect_catalog()

    next_url = request.POST.get("next") or request.GET.get("next") or ""

    if request.method == "POST":
        form = LoginForm(request, data=request.POST)
        if form.is_valid():
            login(request, form.get_user())
            if next_url and url_has_allowed_host_and_scheme(
                next_url,
                allowed_hosts={request.get_host()},
                require_https=request.is_secure(),
            ):
                return redirect(next_url)
            return _redirect_catalog()
    else:
        form = LoginForm(request)

    return render(request, "accounts/login.html", {"form": form, "next": next_url})


@require_POST
def logout_view(request):
    logout(request)
    messages.info(request, "Вы вышли из аккаунта.")
    return _redirect_catalog()


@login_required
def profile_view(request):
    context = {
        "password_form": ProfilePasswordForm(user=request.user),
        "my_listings": request.user.listings.select_related("category").order_by("-created_at"),
        "my_responses": request.user.responses.select_related("listing").order_by("-created_at"),
    }
    return render(request, "accounts/profile.html", context)


@login_required
@require_POST
def change_password_view(request):
    form = ProfilePasswordForm(user=request.user, data=request.POST)
    if form.is_valid():
        user = form.save()
        update_session_auth_hash(request, user)
        messages.success(request, "Пароль успешно изменён.")
        return redirect("accounts:profile")

    context = {
        "password_form": form,
        "my_listings": request.user.listings.select_related("category").order_by("-created_at"),
        "my_responses": request.user.responses.select_related("listing").order_by("-created_at"),
    }
    return render(request, "accounts/profile.html", context)


def forgot_password_view(request):
    if request.method == "POST":
        form = ForgotPasswordForm(request.POST)
        if form.is_valid():
            email = form.cleaned_data["email"]
            user = User.objects.filter(email__iexact=email, is_active=True).first()
            if user is not None:
                raw_token = create_password_reset_token(user)
                reset_path = (
                    f"{reverse('accounts:reset_password')}?{urlencode({'token': raw_token})}"
                )
                reset_url = request.build_absolute_uri(reset_path)
                send_password_reset_email(user, reset_url)
            messages.success(
                request,
                "Если аккаунт с таким email существует, мы отправили письмо.",
            )
            return redirect("accounts:forgot_password")
    else:
        form = ForgotPasswordForm()

    return render(request, "accounts/forgot_password.html", {"form": form})


def reset_password_view(request):
    token = (request.POST.get("token") or request.GET.get("token") or "").strip()
    token_obj = verify_reset_token(token)

    if token_obj is None:
        return render(
            request,
            "accounts/reset_password.html",
            {"form": None, "token": "", "token_invalid": True},
        )

    if request.method == "POST":
        form = ResetPasswordForm(user=token_obj.user, data=request.POST)
        if form.is_valid():
            consume_reset_token(token_obj, form.cleaned_data["new_password1"])
            messages.success(request, "Пароль успешно обновлён. Войдите с новым паролем.")
            return redirect("accounts:login")
    else:
        form = ResetPasswordForm(user=token_obj.user)

    return render(
        request,
        "accounts/reset_password.html",
        {"form": form, "token": token, "token_invalid": False},
    )
