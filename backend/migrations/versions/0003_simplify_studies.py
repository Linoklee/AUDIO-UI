# Remove the optional study open/closed flag; preserve curves, tasks and ratings

import sqlalchemy as sa
from alembic import op

revision = "0003"
down_revision = "0002"
branch_labels = None
depends_on = None


def upgrade():
    op.drop_column("studies", "active")


def downgrade():
    op.add_column(
        "studies", sa.Column("active", sa.Boolean(), nullable=False, server_default=sa.true())
    )
