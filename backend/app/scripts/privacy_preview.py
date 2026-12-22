"""Show what would be sent to an online model for a search, after personal data is removed.

Nothing is sent anywhere: this only reads your own documents and prints the cleaned text.

Run:  docker compose exec -T backend python -m app.scripts.privacy_preview you@example.com "LDH"
"""

import re
import sys

from sqlalchemy import select

from app.config import settings
from app.db import SessionLocal
from app.models import User
from app.services.privacy import Redactor, fold, names_from_email
from app.services.search import search_chunks


def main() -> None:
    if len(sys.argv) != 3:
        sys.exit('Usage: python -m app.scripts.privacy_preview EMAIL "search words"')
    email, query = sys.argv[1], sys.argv[2]
    with SessionLocal() as db:
        user = db.scalar(select(User).where(User.email == email.lower()))
        if user is None:
            sys.exit("No such user")
        redactor = Redactor(
            names=[*settings.anon_name_list, *names_from_email(user.email)],
            terms=settings.anon_term_list,
            drop_doctors=settings.anon_doctors,
        )
        if not redactor.has_identity:
            print("WARNING: no name known; set ANON_NAMES in .env (the assistant refuses to send).\n")
        hits = search_chunks(db, user, query, 5, "relevance")
        print(f"{len(hits)} chunk(s) for {query!r}. This is what the online model would receive:\n")
        for hit in hits:
            print(f"--- [{hit.source_type}: {redactor.clean(hit.title)}, {hit.source_date}]")
            print(redactor.clean(hit.content))
        # A last check on the cleaned text: the known names must be gone.
        sent = fold(" ".join(redactor.clean(h.content) + redactor.clean(h.title) for h in hits))
        left = [n for n in redactor.names if fold(n) in sent]
        digits = re.findall(r"\d{8,}", sent)
        print("\nCheck:", "OK, no name or long number left" if not (left or digits) else f"LEFT: {left} {len(digits)} long numbers")


if __name__ == "__main__":
    main()
