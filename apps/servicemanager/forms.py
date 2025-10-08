# apps/servicemanager/forms.py

from flask_wtf import FlaskForm
from wtforms import StringField, TextAreaField, SubmitField, SelectField, FloatField, BooleanField, IntegerField
from wtforms.validators import DataRequired, Optional, NumberRange
from apps.dbmodels import ServiceStatus, APIKeyStatus, SubscriptionStatus, ModelVersion, Service, DriftStatus, AlertLevel, PredictionResult

def nullable_int_coerce(x):
    """빈 문자열 ('')이거나 None이면 None을 반환하고, 아니면 정수로 변환 시도."""
    if x is None or x == '':
        return None
    try:
        return int(x)
    except ValueError:
        # 이 경우는 일반적으로 발생하지 않아야 하지만, 안전을 위해 원래 값 반환
        return x   # 유효성 검사에서 처리될 수 있도록 그대로 반환
    
# 헬퍼 함수: 드롭다운 목록 생성
def get_model_version_choices():
    return [(str(v.id), f"V{v.version_number} - Run:{v.training_run_id} - {v.training_run.model_info.name}") 
            for v in ModelVersion.query.order_by(ModelVersion.id.desc()).all()]
            
def get_service_choices():
    return [(str(s.id), f"{s.id}: {s.name} ({s.service_endpoint})") 
            for s in Service.query.filter(Service.status != ServiceStatus.DELETED).order_by(Service.id.desc()).all()]

#def get_prediction_result_choices(service_id):
#    """특정 서비스의 PredictionResult 목록 반환"""
#    # PredictionResult가 MonitoringLog보다 먼저 기록되어야 하므로 최신순으로 표시
#    return [(str(p.id), f"Pred ID {p.id} (User: {p.user_id}, {p.predicted_at.strftime('%Y-%m-%d %H:%M')})")
#            for p in PredictionResult.query.filter_by(service_id=service_id).order_by(PredictionResult.predicted_at.desc()).all()]

def get_prediction_result_choices(service_id):
    """지정된 서비스의 예측 결과 목록을 폼 선택지로 반환"""
    
    # PredictionResult 쿼리는 이전 단계에서 created_at으로 수정했다고 가정
    results = PredictionResult.query.filter_by(service_id=service_id).order_by(PredictionResult.created_at.desc()).all()
    
    # (ID, 레이블) 튜플 리스트를 생성. ID는 문자열로 유지
    choices = [ (str(p.id), f"ID: {p.id} ({p.created_at.strftime('%Y-%m-%d %H:%M')})") for p in results ]
    
    # 💡 [핵심 수정]: 빈 옵션의 값을 빈 문자열('') 대신 '0' (정수 변환 가능한 문자열)로 설정합니다.
    # 이렇게 하면 SelectField의 coerce=int 설정이 오류 없이 '0'을 0으로 변환합니다.
    choices.insert(0, ('0', '--- 예측 결과를 선택하세요 ---')) 
    
    return choices

class ServiceForm(FlaskForm):
    name = StringField('서비스 이름', validators=[DataRequired()])
    description = TextAreaField('서비스 상세 설명', validators=[Optional()])
    service_endpoint = StringField('서비스 API 엔드포인트 (서빙 URL)', validators=[DataRequired()])
    price_plan = StringField('가격 정책 (Price Plan)', default='Free Tier')
    current_model_version_id = SelectField('현재 연결된 모델 버전', coerce=nullable_int_coerce, validators=[Optional()])  #
    status = SelectField('서비스 상태', choices=[(tag.value, tag.value) for tag in ServiceStatus], default=ServiceStatus.RUNNING.value, validators=[DataRequired()])
    submit = SubmitField('서비스 등록/업데이트')

    def __init__(self, *args, **kwargs):
        super(ServiceForm, self).__init__(*args, **kwargs)
        # ModelVersion은 선택 사항이므로 '선택 안 함' 옵션을 추가
        self.current_model_version_id.choices = [('', '--- 모델 연결 안 함 ---')] + get_model_version_choices()


class APIKeyForm(FlaskForm):
    user_id = StringField('사용자 ID (가상)', validators=[DataRequired()])
    daily_limit = IntegerField('일일 요청 제한', default=1000, validators=[DataRequired(), NumberRange(min=0)])
    monthly_limit = IntegerField('월간 요청 제한', default=30000, validators=[DataRequired(), NumberRange(min=0)])
    status = SelectField('API Key 상태', choices=[(tag.value, tag.value) for tag in APIKeyStatus], default=APIKeyStatus.ACTIVE.value, validators=[DataRequired()])
    submit = SubmitField('API Key 발급/업데이트')


class SubscriptionForm(FlaskForm):
    service_id = SelectField('구독 서비스', coerce=int, validators=[DataRequired()])
    user_id = StringField('사용자 ID (가상)', validators=[DataRequired()])
    status = SelectField('구독 상태', choices=[(tag.value, tag.value) for tag in SubscriptionStatus], default=SubscriptionStatus.PENDING.value, validators=[DataRequired()])
    submit = SubmitField('구독 상태 업데이트')
    
    def __init__(self, *args, **kwargs):
        super(SubscriptionForm, self).__init__(*args, **kwargs)
        self.service_id.choices = get_service_choices()


class PredictionResultForm(FlaskForm):
    api_key_id = StringField('API Key ID', validators=[DataRequired()])
    model_version_id = SelectField('사용 모델 버전', coerce=int, validators=[DataRequired()])
    user_id = StringField('사용자 ID', validators=[DataRequired()])
    
    input_data = TextAreaField('입력 데이터 (JSON)', validators=[DataRequired()])
    output_result = TextAreaField('모델 예측 결과 (JSON)', validators=[DataRequired()])
    
    is_success = BooleanField('성공 여부', default=True)
    error_detail = StringField('에러 상세', validators=[Optional()])
    
    feedback = TextAreaField('사용자 피드백', validators=[Optional()])
    satisfaction_score = IntegerField('만족도 점수 (1-5)', validators=[Optional(), NumberRange(min=1, max=5)])
    
    submit = SubmitField('예측 결과 기록')

    def __init__(self, *args, **kwargs):
        super(PredictionResultForm, self).__init__(*args, **kwargs)
        self.model_version_id.choices = get_model_version_choices()
        
class UsageLogForm(FlaskForm):
    api_key_id = StringField('API Key ID', validators=[Optional()])
    endpoint = StringField('요청 엔드포인트', validators=[DataRequired()])
    request_volume = FloatField('요청 사용량 (Volume)', default=1.0)
    latency_ms = FloatField('소요 시간 (ms)', validators=[Optional()])
    is_error = BooleanField('에러 발생', default=False)
    error_message = StringField('에러 메시지', validators=[Optional()])
    submit = SubmitField('사용 로그 기록')

# NEW: MonitoringLog 폼 추가
class MonitoringLogForm(FlaskForm):
    prediction_result_id = SelectField('연결 예측 결과 ID', coerce=int, validators=[DataRequired()])
    
    drift_score = FloatField('데이터 드리프트 점수', validators=[Optional()])
    drift_threshold = FloatField('드리프트 임계치', default=0.1, validators=[DataRequired()])
    drift_status = SelectField('드리프트 상태', choices=[(tag.value, tag.value) for tag in DriftStatus], default=DriftStatus.NORMAL.value, validators=[DataRequired()])
    
    latency_ms = FloatField('응답 지연 (ms)', validators=[Optional()])
    fail_count = IntegerField('실패 횟수', default=0, validators=[DataRequired(), NumberRange(min=0)])
    
    alert_level = SelectField('경고 수준', choices=[(tag.value, tag.value) for tag in AlertLevel], default=AlertLevel.NONE.value, validators=[DataRequired()])
    alert_message = StringField('경고 메시지', validators=[Optional()])

    submit = SubmitField('모니터링 로그 기록')
    
    def __init__(self, service_id, *args, **kwargs):
        super(MonitoringLogForm, self).__init__(*args, **kwargs)
        # get_prediction_result_choices가 '0'을 반환하므로 이제 오류 없이 작동합니다.
        self.prediction_result_id.choices = get_prediction_result_choices(service_id)