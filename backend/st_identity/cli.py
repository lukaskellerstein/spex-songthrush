"""python -m st_identity.cli create-director EMAIL NAME"""
import getpass
import sys

from st_common.app import database_from_env
from st_common.errors import ApiError

from . import models, service


def main(argv):
    db = database_from_env(models.Base)
    if len(argv) >= 3 and argv[0] == "create-director":
        if sys.stdin.isatty():
            password = getpass.getpass("Password (at least 10 characters): ")
            if getpass.getpass("Again: ") != password:
                sys.exit("The passwords differ.")
        else:
            password = sys.stdin.readline().rstrip("\n")
        try:
            with db.session() as s:
                service.create_director(s, argv[1], " ".join(argv[2:]), password)
        except ApiError as e:
            sys.exit({"director_exists": "A director account already exists.",
                      "password_short": "The password needs at least 10 characters.",
                      "email_taken": "This email already has an account."}.get(e.code, e.code))
        print(f"Director account {argv[1]} created.")
    else:
        sys.exit(__doc__)


if __name__ == "__main__":
    main(sys.argv[1:])
