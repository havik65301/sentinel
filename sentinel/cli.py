import click
from flask.cli import with_appcontext

from .extensions import db
from .models import User


@click.command("promote-admin")
@click.argument("email")
@with_appcontext
def promote_admin(email):
    """Promote an existing user to admin by EMAIL."""
    email = email.strip().lower()
    user = db.session.execute(
        db.select(User).filter_by(email=email)
    ).scalar_one_or_none()
    if user is None:
        raise click.ClickException("User not found; register the account first.")

    user.role = "admin"
    db.session.commit()
    click.echo(f"Promoted {user.email} to admin.")
