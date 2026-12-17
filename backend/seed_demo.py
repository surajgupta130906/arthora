from app.database.session import SessionLocal

from app.modules.auth.models import User
from app.modules.organizations.models import (
    Organization,
    Membership,
)
from app.modules.demo.service import seed_demo


def main():

    with SessionLocal.begin() as db:

        organization_id = seed_demo(db)

    print(
        f"Demo workspace ready. "
        f"Organization ID: {organization_id}"
    )


if __name__ == "__main__":
    main()