from flask_wtf import FlaskForm
from wtforms import DateField, FloatField, IntegerField, SelectField, StringField, TextAreaField
from wtforms.validators import DataRequired, Length, NumberRange, Optional

from ..matching.engine import LEVEL_LABEL
from ..models.job import EMPLOYMENT_TYPES, JOB_STATUSES

EDU_REQ_CHOICES = [("", "Not specified")] + [(k, v) for k, v in LEVEL_LABEL.items()]


class JobForm(FlaskForm):
    title = StringField("Job title", validators=[DataRequired(), Length(max=200)])
    department = StringField("Department / category", validators=[Optional(), Length(max=120)])
    company = StringField("Employer / company", validators=[Optional(), Length(max=160)])
    description = TextAreaField("Job description", validators=[DataRequired(), Length(min=20, max=12000)])
    required_skills = TextAreaField("Required skills (comma separated)", validators=[Optional(), Length(max=2000)])
    preferred_skills = TextAreaField("Preferred skills (comma separated)", validators=[Optional(), Length(max=2000)])
    min_experience_years = FloatField("Minimum experience (years)", validators=[Optional(), NumberRange(0, 60)])
    required_education_level = SelectField("Required education", choices=EDU_REQ_CHOICES, validators=[Optional()])
    required_education_field = StringField("Field of study", validators=[Optional(), Length(max=120)])
    required_certifications = TextAreaField("Required certifications (one per line)", validators=[Optional(), Length(max=1500)])
    location = StringField("Location", validators=[Optional(), Length(max=160)])
    employment_type = SelectField("Employment type", choices=[("", "Not specified")] + [(t, t) for t in EMPLOYMENT_TYPES], validators=[Optional()])
    salary_range = StringField("Salary range", validators=[Optional(), Length(max=80)])
    vacancies = IntegerField("Vacancies", default=1, validators=[DataRequired(), NumberRange(1, 1000)])
    deadline = DateField("Application deadline", validators=[Optional()])
    status = SelectField("Status", choices=[(s, s.title()) for s in JOB_STATUSES], default="draft")
