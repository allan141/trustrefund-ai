"""Add external identities and forced tenant row security.

Revision ID: 20261204_0002
Revises: 20261203_0001
"""

import sqlalchemy as sa
from alembic import op

revision = "20261204_0002"
down_revision = "20261203_0001"
branch_labels = None
depends_on = None

TENANT_TABLES = (
    "credentials", "counters", "approvals", "workspace_claims", "session_registry",
    "audit", "commerce_quotes",
)


def upgrade() -> None:
    op.create_table(
        "external_identities",
        sa.Column("issuer_tenant_id", sa.String(36), primary_key=True),
        sa.Column("object_id", sa.String(36), primary_key=True),
        sa.Column("tenant", sa.String(64), sa.ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False),
        sa.Column("subject", sa.String(64), nullable=False),
        sa.Column("role", sa.String(40), nullable=False),
        sa.Column("scopes", sa.Text(), nullable=False),
        sa.Column("active", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.CheckConstraint(
            "role IN ('administrator','operator','analyst','auditor','reconciler','consumer','commerce_approver')",
            name="ck_external_identity_role",
        ),
    )
    op.create_index("ix_external_identity_tenant", "external_identities", ["tenant", "subject"])

    enable_tenant_policy("tenants", "id", "tenants_scope")
    for table in TENANT_TABLES:
        if table != "credentials":
            enable_tenant_policy(table, "tenant", f"{table}_scope")
    op.execute("ALTER TABLE credentials ENABLE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE credentials FORCE ROW LEVEL SECURITY")
    op.execute("DROP POLICY IF EXISTS credentials_scope ON credentials")
    op.execute(
        "CREATE POLICY credentials_scope ON credentials USING "
        "(tenant = NULLIF(current_setting('app.tenant_id', true), '') OR "
        "digest = NULLIF(current_setting('app.credential_digest', true), '')) "
        "WITH CHECK (tenant = NULLIF(current_setting('app.tenant_id', true), ''))"
    )

    enable_tenant_policy("external_identities", "tenant", "external_identity_tenant")
    op.execute(
        "CREATE POLICY external_identity_lookup ON external_identities FOR SELECT USING "
        "(issuer_tenant_id = NULLIF(current_setting('app.external_tid', true), '') AND "
        "object_id = NULLIF(current_setting('app.external_oid', true), ''))"
    )

    op.execute("GRANT USAGE ON SCHEMA public TO trustrefund_app")
    op.execute("GRANT SELECT, INSERT, UPDATE, DELETE ON tenants, credentials, counters, approvals, "
               "workspace_claims, session_registry, audit, commerce_quotes TO trustrefund_app")
    op.execute("GRANT SELECT ON external_identities TO trustrefund_app")
    op.execute("GRANT SELECT ON alembic_version TO trustrefund_app")


def enable_tenant_policy(table: str, column: str, policy: str) -> None:
    op.execute(f"ALTER TABLE {table} ENABLE ROW LEVEL SECURITY")
    op.execute(f"ALTER TABLE {table} FORCE ROW LEVEL SECURITY")
    op.execute(f"DROP POLICY IF EXISTS {policy} ON {table}")
    op.execute(
        f"CREATE POLICY {policy} ON {table} USING "
        f"({column} = NULLIF(current_setting('app.tenant_id', true), '')) "
        f"WITH CHECK ({column} = NULLIF(current_setting('app.tenant_id', true), ''))"
    )


def downgrade() -> None:
    op.execute("REVOKE ALL ON external_identities FROM trustrefund_app")
    op.drop_index("ix_external_identity_tenant", table_name="external_identities")
    op.drop_table("external_identities")
    for table in reversed(TENANT_TABLES):
        op.execute(f"DROP POLICY IF EXISTS {table}_scope ON {table}")
        op.execute(f"ALTER TABLE {table} NO FORCE ROW LEVEL SECURITY")
        op.execute(f"ALTER TABLE {table} DISABLE ROW LEVEL SECURITY")
    op.execute("DROP POLICY IF EXISTS tenants_scope ON tenants")
    op.execute("ALTER TABLE tenants NO FORCE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE tenants DISABLE ROW LEVEL SECURITY")
