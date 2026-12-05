"""Authenticate tenant context before PostgreSQL RLS evaluates a request.

Revision ID: 20261204_0003
Revises: 20261204_0002
"""

from __future__ import annotations

import os
import re

import sqlalchemy as sa
from alembic import context, op

revision = "20261204_0003"
down_revision = "20261204_0002"
branch_labels = None
depends_on = None

TENANT_TABLES = (
    "tenants", "counters", "approvals", "workspace_claims", "session_registry",
    "audit", "commerce_quotes", "external_identities",
)
CONTEXT_SECRET_PATTERN = re.compile(r"[A-Za-z0-9_-]{43,128}\Z")


def upgrade() -> None:
    if context.is_offline_mode():
        raise RuntimeError("The signed RLS context migration requires an online connection; do not emit key material into SQL files.")
    secret = os.getenv("TRUSTREFUND_RLS_CONTEXT_SECRET", "").strip()
    if not CONTEXT_SECRET_PATTERN.fullmatch(secret):
        raise RuntimeError("A URL-safe PostgreSQL tenant context key of at least 43 characters is required.")

    op.create_table(
        "trustrefund_rls_context_keys",
        sa.Column("singleton", sa.Boolean(), primary_key=True, server_default=sa.true()),
        sa.Column("secret", sa.LargeBinary(), nullable=False),
        sa.CheckConstraint("singleton", name="ck_rls_context_key_singleton"),
        sa.CheckConstraint("octet_length(secret) >= 32", name="ck_rls_context_key_length"),
    )
    op.get_bind().execute(
        sa.text("INSERT INTO trustrefund_rls_context_keys(singleton, secret) VALUES (true, :secret)"),
        {"secret": secret.encode("ascii")},
    )
    op.execute("REVOKE ALL ON TABLE trustrefund_rls_context_keys FROM PUBLIC, trustrefund_app")

    op.execute(
        """CREATE FUNCTION public.trustrefund_context_is_valid() RETURNS boolean
           LANGUAGE plpgsql STABLE SECURITY DEFINER SET search_path = pg_catalog, public AS $$
           DECLARE
             v_secret bytea;
             v_signature text;
             v_payload text;
           BEGIN
             v_signature := NULLIF(current_setting('app.context_signature', true), '');
             IF v_signature IS NULL OR v_signature !~ '^[0-9a-f]{64}$' THEN
               RETURN false;
             END IF;
             SELECT secret INTO v_secret FROM public.trustrefund_rls_context_keys WHERE singleton = true;
             IF v_secret IS NULL THEN
               RETURN false;
             END IF;
             v_payload := concat_ws(chr(31),
               COALESCE(NULLIF(current_setting('app.tenant_id', true), ''), ''),
               COALESCE(NULLIF(current_setting('app.credential_digest', true), ''), ''),
               COALESCE(NULLIF(current_setting('app.external_tid', true), ''), ''),
               COALESCE(NULLIF(current_setting('app.external_oid', true), ''), '')
             );
             RETURN decode(v_signature, 'hex') = public.hmac(convert_to(v_payload, 'UTF8'), v_secret, 'sha256');
           END;
           $$"""
    )
    for name, setting in (
        ("trustrefund_current_tenant", "app.tenant_id"),
        ("trustrefund_current_credential_digest", "app.credential_digest"),
        ("trustrefund_current_external_tid", "app.external_tid"),
        ("trustrefund_current_external_oid", "app.external_oid"),
    ):
        op.execute(
            f"""CREATE FUNCTION public.{name}() RETURNS text
                LANGUAGE sql STABLE SECURITY DEFINER SET search_path = pg_catalog, public AS $$
                SELECT CASE WHEN public.trustrefund_context_is_valid()
                            THEN NULLIF(current_setting('{setting}', true), '') END
                $$"""
        )

    for name in (
        "trustrefund_context_is_valid", "trustrefund_current_tenant",
        "trustrefund_current_credential_digest", "trustrefund_current_external_tid",
        "trustrefund_current_external_oid",
    ):
        signature = "()"
        op.execute(f"REVOKE ALL ON FUNCTION public.{name}{signature} FROM PUBLIC")
    for name in (
        "trustrefund_current_tenant", "trustrefund_current_credential_digest",
        "trustrefund_current_external_tid", "trustrefund_current_external_oid",
    ):
        op.execute(f"GRANT EXECUTE ON FUNCTION public.{name}() TO trustrefund_app")

    for table in TENANT_TABLES:
        column = "id" if table == "tenants" else "tenant"
        policy = "external_identity_tenant" if table == "external_identities" else f"{table}_scope"
        op.execute(f"DROP POLICY IF EXISTS {policy} ON {table}")
        op.execute(
            f"CREATE POLICY {policy} ON {table} USING "
            f"({column} = public.trustrefund_current_tenant()) "
            f"WITH CHECK ({column} = public.trustrefund_current_tenant())"
        )
    op.execute("DROP POLICY IF EXISTS credentials_scope ON credentials")
    op.execute(
        "CREATE POLICY credentials_scope ON credentials USING "
        "(tenant = public.trustrefund_current_tenant() OR "
        "digest = public.trustrefund_current_credential_digest()) "
        "WITH CHECK (tenant = public.trustrefund_current_tenant())"
    )
    op.execute("DROP POLICY IF EXISTS external_identity_lookup ON external_identities")
    op.execute(
        "CREATE POLICY external_identity_lookup ON external_identities FOR SELECT USING "
        "(issuer_tenant_id = public.trustrefund_current_external_tid() AND "
        "object_id = public.trustrefund_current_external_oid())"
    )


def downgrade() -> None:
    checkpoint_tables = ("checkpoints", "checkpoint_blobs", "checkpoint_writes")
    expression = (
        "CASE WHEN left(thread_id, 2) = '[\"' "
        "THEN split_part(substring(thread_id FROM 3), '\",\"', 1) ELSE NULL END"
    )
    for table in checkpoint_tables:
        op.execute(
            f"DO $$ BEGIN IF to_regclass('public.{table}') IS NOT NULL THEN "
            f"DROP POLICY IF EXISTS {table}_tenant_scope ON public.{table}; "
            f"CREATE POLICY {table}_tenant_scope ON public.{table} USING "
            f"(({expression}) = NULLIF(current_setting('app.tenant_id', true), '')) "
            f"WITH CHECK (({expression}) = NULLIF(current_setting('app.tenant_id', true), '')); "
            "END IF; END $$"
        )
    for table in reversed(TENANT_TABLES):
        column = "id" if table == "tenants" else "tenant"
        policy = "external_identity_tenant" if table == "external_identities" else f"{table}_scope"
        op.execute(f"DROP POLICY IF EXISTS {policy} ON {table}")
        op.execute(
            f"CREATE POLICY {policy} ON {table} USING "
            f"({column} = NULLIF(current_setting('app.tenant_id', true), '')) "
            f"WITH CHECK ({column} = NULLIF(current_setting('app.tenant_id', true), ''))"
        )
    op.execute("DROP POLICY IF EXISTS credentials_scope ON credentials")
    op.execute(
        "CREATE POLICY credentials_scope ON credentials USING "
        "(tenant = NULLIF(current_setting('app.tenant_id', true), '') OR "
        "digest = NULLIF(current_setting('app.credential_digest', true), '')) "
        "WITH CHECK (tenant = NULLIF(current_setting('app.tenant_id', true), ''))"
    )
    op.execute("DROP POLICY IF EXISTS external_identity_lookup ON external_identities")
    op.execute(
        "CREATE POLICY external_identity_lookup ON external_identities FOR SELECT USING "
        "(issuer_tenant_id = NULLIF(current_setting('app.external_tid', true), '') AND "
        "object_id = NULLIF(current_setting('app.external_oid', true), ''))"
    )
    for name in (
        "trustrefund_current_external_oid", "trustrefund_current_external_tid",
        "trustrefund_current_credential_digest", "trustrefund_current_tenant",
        "trustrefund_context_is_valid",
    ):
        op.execute(f"DROP FUNCTION public.{name}()")
    op.drop_table("trustrefund_rls_context_keys")
