from rest_framework.decorators import api_view, permission_classes
from rest_framework.response import Response
from django.shortcuts import get_object_or_404

from users.permissions import IsAdminRole
from .models import Accountant


def _out(a):
    return {"id": a.id, "name": a.name, "address": a.address}


def _clean(data, exclude_id=None):
    name = str(data.get("name", "")).strip()
    address = str(data.get("address", "")).strip()
    if not name:
        return None, "Enter the accountant's name."
    if len(name) > 200:
        return None, "The name can be at most 200 characters."
    if len(address) > 500:
        return None, "The address can be at most 500 characters."
    clash = Accountant.objects.filter(name__iexact=name)
    if exclude_id:
        clash = clash.exclude(pk=exclude_id)
    if clash.exists():
        return None, "An accountant with this name is already in the list."
    return {"name": name, "address": address}, None


@api_view(["GET", "POST"])
def accountants(request):
    """Anyone signed in can read the list. Only an Admin can add to it."""
    if request.method == "GET":
        return Response([_out(a) for a in Accountant.objects.all()])
    if not IsAdminRole().has_permission(request, None):
        return Response({"detail": IsAdminRole.message}, status=403)
    vals, err = _clean(request.data)
    if err:
        return Response({"detail": err}, status=400)
    return Response(_out(Accountant.objects.create(**vals)), status=201)


@api_view(["PUT", "DELETE"])
@permission_classes([IsAdminRole])
def accountant_detail(request, accountant_id):
    a = get_object_or_404(Accountant, pk=accountant_id)
    if request.method == "DELETE":
        # Accounts already saved keep the name and address they were given; only the list entry goes.
        a.delete()
        return Response({"deleted": True})
    vals, err = _clean(request.data, exclude_id=a.id)
    if err:
        return Response({"detail": err}, status=400)
    a.name, a.address = vals["name"], vals["address"]
    a.save()
    return Response(_out(a))
