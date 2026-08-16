from flask_wtf import FlaskForm
from wtforms import SubmitField


class SplentFeatureEditionsForm(FlaskForm):
    submit = SubmitField("Save splent_feature_editions")
