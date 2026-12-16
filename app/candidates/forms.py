from flask_wtf import FlaskForm
from wtforms import FloatField, SelectField, StringField, TextAreaField
from wtforms.validators import Email, Length, NumberRange, Optional

from ..matching.engine import LEVEL_LABEL

EDU_CHOICES = [("", "Unknown")] + [(k, v) for k, v in LEVEL_LABEL.items()]
REVIEW_CHOICES = [("awaiting_review", "Awaiting review"), ("reviewed", "Reviewed"),
                  ("shortlisted", "Shortlisted"), ("on_hold", "On hold")]


class CandidateForm(FlaskForm):
    full_name = StringField("Full name", validators=[Optional(), Length(max=160)])
    email = StringField("Email", validators=[Optional(), Email(check_deliverability=False), Length(max=190)])
    phone = StringField("Phone", validators=[Optional(), Length(max=40)])
    location = StringField("Location", validators=[Optional(), Length(max=160)])
    total_experience_years = FloatField("Total experience (years)", validators=[Optional(), NumberRange(0, 60)])
    highest_education = SelectField("Highest education level", choices=EDU_CHOICES, validators=[Optional()])
    skills = TextAreaField("Skills (comma separated)", validators=[Optional(), Length(max=3000)])
    summary = TextAreaField("Summary", validators=[Optional(), Length(max=2000)])
    education_text = TextAreaField("Education (one per line: Degree | Field | Institution | Year)", validators=[Optional(), Length(max=3000)])
    experience_text = TextAreaField("Experience (one per line: Title | Employer | Start | End)", validators=[Optional(), Length(max=5000)])
    certifications = TextAreaField("Certifications (one per line)", validators=[Optional(), Length(max=2000)])
    languages = StringField("Languages (comma separated)", validators=[Optional(), Length(max=300)])
    review_status = SelectField("Review status", choices=REVIEW_CHOICES)
