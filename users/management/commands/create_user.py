import getpass

from django.contrib.auth import get_user_model
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError
from django.core.management.base import BaseCommand, CommandError

from users.models import Profile


class Command(BaseCommand):
    help = "Create a user: python manage.py create_user <username> --role admin|staff (asks for the password)"

    def add_arguments(self, parser):
        parser.add_argument("username")
        parser.add_argument("--role", choices=["admin", "staff"], default="staff")

    def handle(self, *a, username, role, **kw):
        User = get_user_model()
        if User.objects.filter(username__iexact=username).exists():
            raise CommandError("That username already exists.")
        pw = getpass.getpass("Password: ")
        if pw != getpass.getpass("Password again: "):
            raise CommandError("Passwords do not match.")
        try:
            validate_password(pw)
        except ValidationError as e:
            raise CommandError(" ".join(e.messages))
        u = User.objects.create_user(username=username, password=pw)
        Profile.objects.create(user=u, role=role)
        self.stdout.write(f"Created {role} user {username}")