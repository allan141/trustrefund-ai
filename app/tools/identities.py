"""Provision Entra object-to-internal identity mappings from a trusted operator shell."""

from __future__ import annotations

import argparse
import json
import os
import re
from uuid import UUID

import psycopg

from app.security import IDENTIFIER, ROLES


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    assign = commands.add_parser("assign")
    assign.add_argument("--entra-tenant", required=True)
    assign.add_argument("--object-id", required=True)
    assign.add_argument("--organization", required=True)
    assign.add_argument("--subject", required=True)
    assign.add_argument("--role", choices=sorted(ROLES), required=True)
    assign.add_argument("--scope", action="append", required=True)
    disable = commands.add_parser("disable")
    disable.add_argument("--entra-tenant", required=True)
    disable.add_argument("--object-id", required=True)
    args = parser.parse_args()
    url = os.getenv("TRUSTREFUND_MIGRATION_DATABASE_URL", "").strip()
    if not url:
        parser.error("Use the restricted migration/operator database URL in a private environment.")
    try:
        tenant_id = str(UUID(args.entra_tenant)).lower()
        object_id = str(UUID(args.object_id)).lower()
    except ValueError:
        parser.error("Entra tenant and object IDs must be UUIDs.")
    with psycopg.connect(url) as connection:
        if args.command == "disable":
            result = connection.execute(
                "UPDATE external_identities SET active=false WHERE issuer_tenant_id=%s AND object_id=%s",
                (tenant_id, object_id),
            )
            if result.rowcount != 1:
                parser.error("Identity mapping was not found.")
        else:
            if (not re.fullmatch(IDENTIFIER, args.organization)
                    or not re.fullmatch(IDENTIFIER, args.subject)
                    or not args.scope or not set(args.scope) <= ROLES[args.role]):
                parser.error("Organization, subject, role or scope is invalid.")
            connection.execute("INSERT INTO tenants(id) VALUES (%s) ON CONFLICT DO NOTHING", (args.organization,))
            connection.execute(
                """INSERT INTO external_identities
                   (issuer_tenant_id,object_id,tenant,subject,role,scopes,active)
                   VALUES (%s,%s,%s,%s,%s,%s,true)
                   ON CONFLICT(issuer_tenant_id,object_id) DO UPDATE SET tenant=excluded.tenant,
                   subject=excluded.subject,role=excluded.role,scopes=excluded.scopes,active=true""",
                (tenant_id, object_id, args.organization, args.subject, args.role,
                 json.dumps(sorted(set(args.scope)))),
            )
    print("Identity mapping updated.")


if __name__ == "__main__":
    main()
