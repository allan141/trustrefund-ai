"""Provision individual local access credentials from a trusted operator shell."""

import argparse
import os
from pathlib import Path

from app.database import postgres_configured
from app.security import ROLES, AccessStore


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--database", type=Path, required=True)
    commands = parser.add_subparsers(dest="command", required=True)
    issue = commands.add_parser("issue")
    issue.add_argument("--tenant", required=True)
    issue.add_argument("--subject", required=True)
    issue.add_argument("--role", choices=ROLES, required=True)
    issue.add_argument("--scope", action="append", required=True)
    issue.add_argument("--ttl", type=int, default=3600)
    issue.add_argument("--replace")
    issue.add_argument("--output", type=Path, required=True)
    revoke = commands.add_parser("revoke")
    revoke.add_argument("credential_id")
    revoke.add_argument("--tenant")
    args = parser.parse_args()
    db = AccessStore(args.database)
    if args.command == "revoke":
        if postgres_configured() and not args.tenant:
            parser.error("--tenant is required when revoking a shared PostgreSQL credential.")
        if not db.revoke(args.credential_id, args.tenant):
            parser.error("Active credential not found.")
        return
    fd = os.open(args.output, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    credential_id = None
    try:
        with os.fdopen(fd, "w", encoding="ascii") as output:
            credential_id, token = db.issue(
                args.tenant, args.subject, args.role, set(args.scope), args.ttl, args.replace,
            )
            output.write(token + "\n")
    except (OSError, ValueError):
        if credential_id:
            db.revoke(credential_id, args.tenant)
        args.output.unlink(missing_ok=True)
        raise
    print(f"Credential ID: {credential_id}")


if __name__ == "__main__":
    main()
