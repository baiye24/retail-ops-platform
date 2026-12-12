"""Add nullable avatar to existing users without changing business table relations."""
from alembic import op
import sqlalchemy as sa

revision = "20261212_0002"
down_revision = "20261115_0001"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column("users", sa.Column("avatar_data_url", sa.Text(), nullable=True))
    op.create_check_constraint(
        "ck_users_avatar_data_url",
        "users",
        "avatar_data_url IS NULL OR (char_length(avatar_data_url) <= 180000 "
        "AND avatar_data_url LIKE 'data:image/jpeg;base64,%')",
    )


def downgrade():
    op.drop_constraint("ck_users_avatar_data_url", "users", type_="check")
    op.drop_column("users", "avatar_data_url")
