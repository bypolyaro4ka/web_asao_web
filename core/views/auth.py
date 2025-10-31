from django.contrib import messages
from django.contrib.auth import authenticate, get_user_model, login, logout
from django.contrib.auth.decorators import login_required
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError
from django.core.validators import validate_email
from django.db import IntegrityError
from django.http import HttpRequest, HttpResponse
from django.shortcuts import redirect
from django.urls import reverse
from django.utils.http import url_has_allowed_host_and_scheme
from django.views.decorators.http import require_POST

User = get_user_model()

AUTH_MODAL_TAG = 'auth-modal'
AUTH_REGISTER_TAG = 'auth-register'
AUTH_LOGIN_TAG = 'auth-login'


def _auth_error(request: HttpRequest, message: str, target: str) -> None:
    tags = [AUTH_MODAL_TAG]
    if target == 'login':
        tags.append(AUTH_LOGIN_TAG)
    else:
        tags.append(AUTH_REGISTER_TAG)

    messages.error(request, message, extra_tags=" ".join(tags))


def _get_safe_redirect(request: HttpRequest) -> str:
    next_url = request.POST.get('next')
    allowed_hosts = {request.get_host()}
    if next_url and url_has_allowed_host_and_scheme(next_url, allowed_hosts=allowed_hosts):
        return next_url

    referer = request.META.get('HTTP_REFERER')
    if referer and url_has_allowed_host_and_scheme(referer, allowed_hosts=allowed_hosts):
        return referer

    return reverse('index')


@require_POST
def register(request: HttpRequest) -> HttpResponse:
    if request.user.is_authenticated:
        return redirect("profile")

    first_name = (request.POST.get("first_name") or "").strip()
    last_name = (request.POST.get("last_name") or "").strip()
    email = (request.POST.get("email") or "").strip().lower()
    password = request.POST.get("password") or ""
    redirect_to = _get_safe_redirect(request)

    if not first_name or not last_name:
        _auth_error(request, "Пожалуйста, укажите имя и фамилию.", target="register")
        return redirect(redirect_to)

    try:
        validate_email(email)
    except ValidationError:
        _auth_error(request, "Укажите корректную корпоративную почту.", target="register")
        return redirect(redirect_to)

    if not password:
        _auth_error(request, "Введите пароль.", target="register")
        return redirect(redirect_to)

    try:
        validate_password(password, user=User(email=email))
    except ValidationError as exc:
        for message in exc.messages:
            _auth_error(request, message, target="register")
        return redirect(redirect_to)

    if User.objects.filter(email=email).exists():
        _auth_error(request, "Пользователь с такой почтой уже зарегистрирован.", target="register")
        return redirect(redirect_to)

    try:
        user = User.objects.create_user(
            username=email,
            email=email,
            first_name=first_name,
            last_name=last_name,
            password=password,
        )
    except IntegrityError:
        _auth_error(request, "Не удалось создать пользователя. Попробуйте снова.", target="register")
        return redirect(redirect_to)

    login(request, user)
    messages.success(request, "Регистрация выполнена успешно.")
    return redirect("profile")


@require_POST
def login_view(request: HttpRequest) -> HttpResponse:
    if request.user.is_authenticated:
        return redirect("profile")

    email = (request.POST.get("email") or "").strip().lower()
    password = request.POST.get("password") or ""
    redirect_to = _get_safe_redirect(request)

    if not email or not password:
        _auth_error(request, "Введите корпоративную почту и пароль.", target="login")
        return redirect(redirect_to)

    user = authenticate(request, username=email, password=password)
    if user is None:
        _auth_error(request, "Неверная почта или пароль.", target="login")
        return redirect(redirect_to)

    login(request, user)
    messages.success(request, "Вы успешно авторизованы.")
    return redirect("profile")


@login_required
def logout_view(request: HttpRequest) -> HttpResponse:
    logout(request)
    messages.success(request, "Вы вышли из аккаунта.")
    return redirect("index")
