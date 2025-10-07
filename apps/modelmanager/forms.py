# apps/modelmanager/forms.py

from flask_wtf import FlaskForm
from wtforms import StringField, TextAreaField, SubmitField, SelectField, FloatField
from wtforms.validators import DataRequired, Optional, NumberRange
from apps.dbmodels import ModelType, TrainingStatus, Dataset, PreprocessingInfo, ModelInfo, TrainingRun 

def get_training_run_choices():
    """ModelVersionForm을 위한 TrainingRun 선택지 목록을 생성합니다."""
    runs = TrainingRun.query.filter_by(is_deleted=False).order_by(TrainingRun.created_at.desc()).all()
    
    # 선택지가 없을 경우 기본 옵션을 반환하여 TypeError 방지
    if not runs:
        return [('', '--- 학습 실행을 찾을 수 없음 ---')]
        
    return [(str(r.id), f"Run ID {r.id}: {r.run_name}") 
            for r in runs]

def nullable_int_coerce(x):
    """빈 문자열 ('')이거나 None이면 None을 반환하고, 아니면 정수로 변환 시도."""
    if x is None or x == '':
        return None
    try:
        return int(x)
    except ValueError:
        return x # 유효성 검사에서 처리될 수 있도록 그대로 반환
    
# 헬퍼 함수: 드롭다운 목록 생성
def get_model_info_choices():
    return [(str(m.id), f"{m.id}: {m.name} ({m.model_type.value})") 
            for m in ModelInfo.query.filter_by(is_deleted=False).order_by(ModelInfo.created_at.desc()).all()]

def get_dataset_choices():
    return [(str(d.id), f"{d.id}: {d.filename}") 
            for d in Dataset.query.filter_by(is_deleted=False).order_by(Dataset.created_at.desc()).all()]

def get_preproc_choices(dataset_id=None):
    query = PreprocessingInfo.query.filter_by(is_deleted=False).order_by(PreprocessingInfo.created_at.desc())
    if dataset_id:
         query = query.filter_by(dataset_id=dataset_id)
         
    return [(str(p.id), f"{p.id}: Dataset {p.dataset_id}") 
            for p in query.all()]


class ModelInfoForm(FlaskForm):
    name = StringField('모델 이름', validators=[DataRequired()])
    model_type = SelectField('모델 유형', choices=[(tag.value, tag.value) for tag in ModelType], validators=[DataRequired()])
    project_name = StringField('프로젝트 이름', validators=[Optional()])
    owner = StringField('담당자', default='System')
    submit = SubmitField('모델 정보 등록')

class TrainingRunForm(FlaskForm):
    run_name = StringField('실행 이름', validators=[DataRequired()])
    model_info_id = SelectField('대상 모델 정보', coerce=int, validators=[DataRequired()])
    dataset_id = SelectField('사용 데이터셋', coerce=int, validators=[DataRequired()])
    preprocessing_info_id = SelectField('적용 전처리 정보', coerce=nullable_int_coerce, validators=[Optional()])   # 수정
    hyperparameters = TextAreaField('하이퍼파라미터 (JSON)', validators=[Optional()])
    code_version = StringField('학습 코드 버전', validators=[Optional()])
    status = SelectField('상태', choices=[(tag.value, tag.value) for tag in TrainingStatus], default=TrainingStatus.STARTED.value)
    
    submit = SubmitField('학습 실행 등록')

    def __init__(self, *args, **kwargs):
        super(TrainingRunForm, self).__init__(*args, **kwargs)
        self.model_info_id.choices = get_model_info_choices()
        self.dataset_id.choices = get_dataset_choices()
        self.preprocessing_info_id.choices = [('', '--- 전처리 미적용 ---')] + get_preproc_choices()


class MLResultForm(FlaskForm):
    training_run_id = SelectField('대상 학습 실행 ID', coerce=int, validators=[DataRequired()])
    result_type = StringField('결과 유형 (e.g., Test_Set)', default='Test_Set')
    features_record = TextAreaField('특징 데이터 요약 (JSON)', validators=[Optional()])
    target_record = TextAreaField('타겟 데이터 요약 (JSON)', validators=[Optional()])
    metrics_summary = TextAreaField('평가 지표 (JSON)', validators=[DataRequired()])
    submit = SubmitField('ML 결과 기록')


class ModelVersionForm(FlaskForm):
    training_run_id = SelectField('대상 학습 실행 ID', coerce=int, validators=[DataRequired()])
    version_number = StringField('버전 번호 (e.g., V1.0)', validators=[DataRequired()])
    artifact_url = StringField('모델 아티팩트 저장소 URL', validators=[DataRequired()])
    primary_metric = FloatField('주요 평가 지표 값', validators=[DataRequired()])
    metrics = TextAreaField('전체 지표 (JSON)', validators=[Optional()])
    submit = SubmitField('모델 버전 등록')
    def __init__(self, *args, **kwargs):
        super(ModelVersionForm, self).__init__(*args, **kwargs)
        # 'Choices cannot be None.' 오류를 해결하기 위해 choices를 설정합니다.
        self.training_run_id.choices = get_training_run_choices()