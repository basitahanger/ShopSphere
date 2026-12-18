"""WTForms definitions for registration and login."""
import re

from flask_wtf import FlaskForm
from wtforms import PasswordField, StringField, SubmitField
from wtforms.validators import DataRequired, Email, EqualTo, Length, ValidationError

from app.extensions import db
from app.models import User


def _normalise_email(value):
    """Trim spaces and lower-case, so 'A@X.com ' and 'a@x.com' are the same account."""
    return value.strip().lower() if isinstance(value, str) else value


class RegisterForm(FlaskForm):
    name = StringField("Full name", validators=[DataRequired(), Length(min=2, max=80)])
    email = StringField("Email", filters=[_normalise_email],
                        validators=[DataRequired(), Email(), Length(max=255)])
    password = PasswordField("Password", validators=[DataRequired(), Length(min=8, max=128)])
    confirm_password = PasswordField(
        "Confirm password",
        validators=[DataRequired(), EqualTo("password", message="Passwords do not match.")],
    )
    submit = SubmitField("Create account")

    def validate_email(self, field):
        email = field.data
        if db.session.execute(db.select(User).filter_by(email=email)).scalar_one_or_none():
            raise ValidationError("An account with this email already exists.")

    def validate_password(self, field):
        # Simple, sensible rule: at least one letter and one digit.
        if not re.search(r"[A-Za-z]", field.data) or not re.search(r"\d", field.data):
            raise ValidationError("Use at least one letter and one number.")


class LoginForm(FlaskForm):
    email = StringField("Email", filters=[_normalise_email], validators=[DataRequired(), Email()])
    password = PasswordField("Password", validators=[DataRequired()])
    submit = SubmitField("Log in")
