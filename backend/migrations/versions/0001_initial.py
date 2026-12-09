# Create curves and ratings for a single dataset

import sqlalchemy as sa
from alembic import op

revision = "0001"
down_revision = None
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "curves",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("external_id", sa.String(100), nullable=False, unique=True),
        sa.Column("sample_key", sa.String(100), nullable=False),
        sa.Column("method", sa.String(100), nullable=False),
        sa.Column("points", sa.JSON(), nullable=False),
        sa.Column("metrics", sa.JSON(), nullable=False),
        sa.UniqueConstraint("sample_key", "method", name="uq_curve_sample_method"),
    )
    op.create_index("ix_curves_sample_key", "curves", ["sample_key"])
    op.create_index("ix_curves_method", "curves", ["method"])
    op.create_table(
        "ratings",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("curve_id", sa.Integer(), sa.ForeignKey("curves.id"), nullable=False),
        sa.Column("evaluator_id", sa.String(100), nullable=False),
        sa.Column("score", sa.Integer(), nullable=False),
        sa.Column("comment", sa.String(2000)),
        sa.Column(
            "updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.UniqueConstraint("curve_id", "evaluator_id", name="uq_rating_curve_evaluator"),
        sa.CheckConstraint("score >= 1 AND score <= 5", name="ck_rating_score"),
    )
    op.create_index("ix_ratings_curve_id", "ratings", ["curve_id"])
    op.create_index("ix_ratings_evaluator_id", "ratings", ["evaluator_id"])


def downgrade():
    op.drop_table("ratings")
    op.drop_table("curves")
