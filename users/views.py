from datetime import timedelta

from django.contrib.auth import authenticate, get_user_model
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError
from django.db import transaction
from django.utils import timezone
from rest_framework.decorators import api_view, authentication_classes, permission_classes
from rest_framework.permissions import AllowAny
from rest_framework.response import Response

from .authentication import JWTAuthentication
from .models import AuditLog, Profile, role_of
from .permissions import IsAdminRole
from .tokens import TokenError, make_token, read_token

User = get_user_model()
MAX_FAILS, LOCK_MINUTES = 5, 15


def _user(u):
    return {"id": u.id, "username": u.get_username(), "role": role_of(u), "is_active": u.is_active}


def _ip(request):
    return request.META.get("REMOTE_ADDR") or None


def _bad_password(password, user=None):
    try:
        validate_password(password, user)
    except ValidationError as e:
        return " ".join(e.messages)
    return None


@api_view(["POST"])
@authentication_classes([])
@permission_classes([AllowAny])
def login(request):
    username = str(request.data.get("username") or "").strip()
    password = str(request.data.get("password") or "")
    since = timezone.now() - timedelta(minutes=LOCK_MINUTES)
    fails = AuditLog.objects.filter(event="login_failed", username__iexact=username, at__gte=since).count()
    if fails >= MAX_FAILS:
        return Response({"detail": f"Too many failed sign-ins. Try again in {LOCK_MINUTES} minutes."}, status=429)
    user = authenticate(request, username=username, password=password) if username and password else None
    if user is None:
        AuditLog.objects.create(username=username[:150], event="login_failed", method="POST", path=request.path, status=401, ip=_ip(request))
        return Response({"detail": "Invalid username or password."}, status=401)   # same message for every cause
    AuditLog.objects.create(user=user, username=user.get_username(), event="login_ok", method="POST", path=request.path, status=200, ip=_ip(request))
    return Response({"access": make_token(user, "access"), "refresh": make_token(user, "refresh"), "user": _user(user)})


@api_view(["POST"])
@authentication_classes([])
@permission_classes([AllowAny])
def refresh(request):
    try:
        p = read_token(str(request.data.get("refresh") or ""), "refresh")
    except TokenError as e:
        return Response({"detail": str(e)}, status=401)
    user = User.objects.filter(pk=p["sub"], is_active=True).first()
    if user is None:
        return Response({"detail": "User not found or disabled."}, status=401)
    return Response({"access": make_token(user, "access"), "user": _user(user)})


@api_view(["GET"])
def me(request):
    return Response(_user(request.user))


@api_view(["POST"])
def change_password(request):
    old, new = str(request.data.get("old_password") or ""), str(request.data.get("new_password") or "")
    if not request.user.check_password(old):
        return Response({"detail": "The current password is wrong."}, status=400)
    problem = _bad_password(new, request.user)
    if problem:
        return Response({"detail": problem}, status=400)
    request.user.set_password(new)
    request.user.save(update_fields=["password"])
    return Response({"changed": True})


@api_view(["GET", "POST"])
@permission_classes([IsAdminRole])
def users(request):
    if request.method == "GET":
        return Response([_user(u) for u in User.objects.order_by("username")])
    username = str(request.data.get("username") or "").strip()
    password = str(request.data.get("password") or "")
    role = request.data.get("role", "staff")
    if not username or len(username) > 150:
        return Response({"detail": "A username is required."}, status=400)
    if role not in ("admin", "staff"):
        return Response({"detail": "role must be admin or staff."}, status=400)
    if User.objects.filter(username__iexact=username).exists():
        return Response({"detail": "That username is already taken."}, status=400)
    problem = _bad_password(password)
    if problem:
        return Response({"detail": problem}, status=400)
    with transaction.atomic():
        u = User.objects.create_user(username=username, password=password)
        Profile.objects.create(user=u, role=role)
    return Response(_user(u), status=201)


@api_view(["PATCH"])
@permission_classes([IsAdminRole])
def user_detail(request, user_id):
    try:
        u = User.objects.get(pk=user_id)
    except User.DoesNotExist:
        return Response({"detail": "No such user."}, status=404)
    d = request.data
    role = d.get("role", role_of(u))
    active = d.get("is_active", u.is_active)
    if role not in ("admin", "staff") or not isinstance(active, bool):
        return Response({"detail": "role must be admin or staff, and is_active true or false."}, status=400)
    if u.pk == request.user.pk and (role != "admin" or not active):
        return Response({"detail": "You cannot remove your own Admin access or disable yourself."}, status=400)
    if d.get("password"):
        problem = _bad_password(str(d["password"]), u)
        if problem:
            return Response({"detail": problem}, status=400)
        u.set_password(str(d["password"]))
    u.is_active = active
    u.save()
    Profile.objects.update_or_create(user=u, defaults={"role": role})
    return Response(_user(User.objects.get(pk=u.pk)))   # re-read so the new role is shown


@api_view(["GET"])
@permission_classes([IsAdminRole])
def audit(request):
    try:
        limit = min(max(int(request.query_params.get("limit", 100)), 1), 500)
    except ValueError:
        return Response({"detail": "limit must be a number."}, status=400)
    return Response([{"at": a.at.isoformat(), "username": a.username, "event": a.event, "method": a.method,
                      "path": a.path, "status": a.status, "ip": a.ip} for a in AuditLog.objects.all()[:limit]])