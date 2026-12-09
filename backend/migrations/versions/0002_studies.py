# Add password-protected studies, anonymous participants, and immutable submissions.
# The original curves and legacy ratings remain untouched.


import sqlalchemy as sa
from alembic import op

revision = "0002"
down_revision = "0001"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "imputation_methods",
        sa.Column("key", sa.String(100), primary_key=True),
        sa.Column("display_name", sa.String(200), nullable=False),
        sa.Column("description", sa.String(2000), nullable=False),
    )
    # Backfill the registry from existing curves, preserving their identifiers.
    op.execute(
        "INSERT INTO imputation_methods (key, display_name, description) "
        "SELECT DISTINCT method, method, '' FROM curves"
    )
    op.create_table(
        "studies",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("title", sa.String(200), nullable=False),
        sa.Column("password_hash", sa.String(200), nullable=False),
        sa.Column("curve_count", sa.Integer(), nullable=False),
        sa.Column("methods", sa.JSON(), nullable=False),
        sa.Column("curve_ids", sa.JSON(), nullable=False),
        sa.Column("rating_scale", sa.JSON(), nullable=False),
        sa.Column("active", sa.Boolean(), nullable=False),
        sa.Column("started_at", sa.DateTime(timezone=True)),
        sa.CheckConstraint("curve_count > 0", name="ck_study_curve_count"),
    )
    op.create_table(
        "participants",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("study_id", sa.Integer(), sa.ForeignKey("studies.id"), nullable=False),
        sa.Column("uid", sa.String(100), nullable=False),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.UniqueConstraint("study_id", "uid", name="uq_participant_study_uid"),
    )
    op.create_index("ix_participants_study_id", "participants", ["study_id"])
    op.create_table(
        "access_sessions",
        sa.Column("token_hash", sa.String(64), primary_key=True),
        sa.Column("role", sa.String(20), nullable=False),
        sa.Column("participant_id", sa.Integer(), sa.ForeignKey("participants.id")),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint(
            "(role = 'manager' AND participant_id IS NULL) OR "
            "(role = 'participant' AND participant_id IS NOT NULL)",
            name="ck_access_session_role",
        ),
    )
    op.create_index("ix_access_sessions_participant_id", "access_sessions", ["participant_id"])
    op.create_table(
        "evaluation_tasks",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("participant_id", sa.Integer(), sa.ForeignKey("participants.id"), nullable=False),
        sa.Column("curve_id", sa.Integer(), sa.ForeignKey("curves.id"), nullable=False),
        sa.Column("position", sa.Integer(), nullable=False),
        sa.UniqueConstraint("participant_id", "position", name="uq_task_participant_position"),
        sa.UniqueConstraint("participant_id", "curve_id", name="uq_task_participant_curve"),
        sa.CheckConstraint("position > 0", name="ck_task_position"),
    )
    op.create_index("ix_evaluation_tasks_participant_id", "evaluation_tasks", ["participant_id"])
    op.create_index("ix_evaluation_tasks_curve_id", "evaluation_tasks", ["curve_id"])
    op.create_table(
        "submissions",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column(
            "task_id",
            sa.Integer(),
            sa.ForeignKey("evaluation_tasks.id"),
            nullable=False,
            unique=True,
        ),
        sa.Column("score", sa.Integer(), nullable=False),
        sa.Column("comment", sa.String(2000)),
        sa.Column(
            "submitted_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
    )


def downgrade():
    op.drop_table("submissions")
    op.drop_table("evaluation_tasks")
    op.drop_table("access_sessions")
    op.drop_table("participants")
    op.drop_table("studies")
    op.drop_table("imputation_methods")
