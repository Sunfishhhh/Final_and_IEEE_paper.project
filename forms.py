"""Validated forms continued from Laboratory Activity 10."""
from flask_wtf import FlaskForm
from flask_wtf.file import FileField, FileAllowed
from wtforms import StringField, PasswordField, SubmitField
from wtforms.validators import InputRequired, Email, Length, EqualTo


class RegisterForm(FlaskForm):
    email = StringField(
        "Email address",
        validators=[InputRequired(), Email(check_deliverability=False), Length(max=150)],
    )
    password = PasswordField(
        "Password", validators=[InputRequired(), Length(min=8, max=128)]
    )
    confirm_password = PasswordField(
        "Confirm password",
        validators=[InputRequired(), EqualTo("password", message="Passwords must match.")],
    )
    submit = SubmitField("Create account")


class LoginForm(FlaskForm):
    email = StringField(
        "Email address",
        validators=[InputRequired(), Email(check_deliverability=False), Length(max=150)],
    )
    password = PasswordField("Password", validators=[InputRequired(), Length(max=128)])
    submit = SubmitField("Sign in")


class ActionForm(FlaskForm):
    submit = SubmitField("Confirm")


class StudentForm(FlaskForm):
    name = StringField("Full name", validators=[InputRequired(), Length(max=150)])
    email = StringField(
        "Email", validators=[InputRequired(), Email(check_deliverability=False), Length(max=150)]
    )
    submit = SubmitField("Add student")


class ProfileForm(FlaskForm):
    display_name = StringField("Display name", validators=[InputRequired(), Length(max=150)])
    picture = FileField("Profile picture", validators=[FileAllowed(["jpg", "jpeg", "png"])])
    submit = SubmitField("Update profile")
