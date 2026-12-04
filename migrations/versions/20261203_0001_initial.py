"""Create tenant-scoped application persistence tables.

Revision ID: 20261203_0001
Revises:
Create Date: 2026-12-03
"""

import sqlalchemy as sa
from alembic import op

revision = "20261203_0001"
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "tenants",
        sa.Column("id", sa.String(64), primary_key=True),
        sa.Column("created_at", sa.String(40), nullable=False, server_default=sa.text("CURRENT_TIMESTAMP")),
    )
    op.create_table(
        "credentials",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("digest", sa.String(64), nullable=False, unique=True),
        sa.Column("tenant", sa.String(64), sa.ForeignKey("tenants.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("subject", sa.String(64), nullable=False),
        sa.Column("role", sa.String(40), nullable=False),
        sa.Column("scopes", sa.Text(), nullable=False),
        sa.Column("expires", sa.BigInteger(), nullable=False),
        sa.Column("revoked", sa.SmallInteger(), nullable=False, server_default="0"),
        sa.CheckConstraint("revoked IN (0, 1)", name="ck_credentials_revoked"),
        sa.CheckConstraint("expires > 0", name="ck_credentials_expires_positive"),
        sa.UniqueConstraint("tenant", "id", name="uq_credentials_tenant_id"),
    )
    op.create_index("ix_credentials_tenant_subject", "credentials", ["tenant", "subject"])
    op.create_table(
        "counters",
        sa.Column("tenant", sa.String(64), sa.ForeignKey("tenants.id", ondelete="CASCADE"), primary_key=True),
        sa.Column("subject", sa.String(64), primary_key=True),
        sa.Column("window_start", sa.BigInteger(), primary_key=True),
        sa.Column("bucket", sa.String(64), primary_key=True),
        sa.Column("count", sa.BigInteger(), nullable=False),
        sa.CheckConstraint("count >= 0", name="ck_counters_non_negative"),
    )
    op.create_table(
        "approvals",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("tenant", sa.String(64), sa.ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False),
        sa.Column("requester", sa.String(64), nullable=False),
        sa.Column("payload_digest", sa.String(64), nullable=False),
        sa.Column("expires", sa.BigInteger(), nullable=False),
        sa.Column("state", sa.String(20), nullable=False),
        sa.CheckConstraint("state IN ('pending', 'approved', 'rejected', 'consumed')", name="ck_approvals_state"),
        sa.UniqueConstraint("tenant", "requester", "payload_digest", name="uq_approval_idempotency"),
        sa.UniqueConstraint("tenant", "id", name="uq_approvals_tenant_id"),
    )
    op.create_index("ix_approvals_tenant_state_expiry", "approvals", ["tenant", "state", "expires"])
    op.create_table(
        "workspace_claims",
        sa.Column("tenant", sa.String(64), sa.ForeignKey("tenants.id", ondelete="CASCADE"), primary_key=True),
        sa.Column("subject", sa.String(64), primary_key=True),
        sa.Column("session", sa.String(128), primary_key=True),
        sa.Column("updated_at", sa.String(40), nullable=False),
        sa.Column("snapshot", sa.Text(), nullable=False),
    )
    op.create_index("ix_workspace_claims_tenant_subject_updated", "workspace_claims", ["tenant", "subject", "updated_at"])
    op.create_table(
        "session_registry",
        sa.Column("tenant", sa.String(64), sa.ForeignKey("tenants.id", ondelete="CASCADE"), primary_key=True),
        sa.Column("subject", sa.String(64), primary_key=True),
        sa.Column("session_id", sa.String(128), primary_key=True),
        sa.Column("thread_id", sa.Text(), nullable=False, unique=True),
        sa.Column("updated_at", sa.String(40), nullable=False),
    )
    op.create_index("ix_session_registry_tenant_updated", "session_registry", ["tenant", "updated_at"])
    op.create_table(
        "audit",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("tenant", sa.String(64), sa.ForeignKey("tenants.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("operation", sa.String(36), nullable=False),
        sa.Column("fingerprint", sa.Text(), nullable=False),
        sa.Column("event", sa.Text(), nullable=False),
        sa.Column("opening", sa.String(64), nullable=False),
        sa.Column("commitment", sa.String(64), nullable=False),
        sa.Column("state", sa.String(24), nullable=False),
        sa.Column("transaction_hash", sa.String(64)),
        sa.Column("created_at", sa.String(40), nullable=False),
        sa.CheckConstraint("state IN ('awaiting_signature', 'submitted', 'confirmed', 'rejected')", name="ck_audit_state"),
        sa.UniqueConstraint("tenant", "operation", name="uq_audit_tenant_operation"),
        sa.UniqueConstraint("tenant", "commitment", name="uq_audit_tenant_commitment"),
        sa.UniqueConstraint("tenant", "transaction_hash", name="uq_audit_tenant_transaction"),
    )
    op.create_index("ix_audit_tenant_state_id", "audit", ["tenant", "state", "id"])
    op.create_index("ix_audit_tenant_created", "audit", ["tenant", "created_at"])
    op.create_table(
        "commerce_quotes",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("tenant", sa.String(64), sa.ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False),
        sa.Column("subject", sa.String(64), nullable=False),
        sa.Column("request_id", sa.String(36), nullable=False),
        sa.Column("fixture", sa.String(32), nullable=False),
        sa.Column("expires", sa.BigInteger(), nullable=False),
        sa.Column("state", sa.String(20), nullable=False),
        sa.CheckConstraint("state IN ('pending', 'approved', 'settled')", name="ck_commerce_quotes_state"),
        sa.UniqueConstraint("tenant", "subject", "request_id", name="uq_commerce_idempotency"),
        sa.UniqueConstraint("tenant", "id", name="uq_commerce_quotes_tenant_id"),
    )
    op.create_index("ix_commerce_quotes_tenant_state_expiry", "commerce_quotes", ["tenant", "state", "expires"])


def downgrade() -> None:
    op.drop_index("ix_commerce_quotes_tenant_state_expiry", table_name="commerce_quotes")
    op.drop_table("commerce_quotes")
    op.drop_index("ix_audit_tenant_created", table_name="audit")
    op.drop_index("ix_audit_tenant_state_id", table_name="audit")
    op.drop_table("audit")
    op.drop_index("ix_session_registry_tenant_updated", table_name="session_registry")
    op.drop_table("session_registry")
    op.drop_index("ix_workspace_claims_tenant_subject_updated", table_name="workspace_claims")
    op.drop_table("workspace_claims")
    op.drop_index("ix_approvals_tenant_state_expiry", table_name="approvals")
    op.drop_table("approvals")
    op.drop_table("counters")
    op.drop_index("ix_credentials_tenant_subject", table_name="credentials")
    op.drop_table("credentials")
    op.drop_table("tenants")
