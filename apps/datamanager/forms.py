# apps/datamanager/forms.py
from flask_wtf import FlaskForm
from wtforms import StringField, TextAreaField, SubmitField
from wtforms.validators import DataRequired, Optional

class DatasetForm(FlaskForm):
    filename = StringField('파일명 (Filename)', validators=[DataRequired()])
    storage_url = StringField('외부 저장 경로 (Storage URL)', validators=[Optional()])
    data = TextAreaField('원본 데이터 (JSON 형식)', validators=[Optional()],
                         description="대용량 데이터가 아닐 경우 JSON 형태로 직접 입력")
    submit = SubmitField('데이터셋 등록')

class PreprocessingForm(FlaskForm):
    preprocessing_steps = TextAreaField('전처리 단계 (JSON 형식)', validators=[DataRequired()],
                                        description='{"step1": "scaling", "step2": "encoding"}')
    processed_data = TextAreaField('전처리 결과 데이터 (JSON 형식)', validators=[Optional()],
                                   description="전처리 후 결과 데이터를 JSON 형태로 입력 (선택 사항)")
    submit = SubmitField('전처리 이력 저장')

