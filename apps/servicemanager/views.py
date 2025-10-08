import json
import hashlib
import os 
import secrets
from werkzeug.security import generate_password_hash
from datetime import datetime
from flask import Blueprint, render_template, redirect, url_for, flash, request
from apps.extensions import db
from apps.dbmodels import Service, ModelVersion, APIKey, Subscription, UsageLog, PredictionResult, MonitoringLog, ServiceStatus
from apps.dbmodels import SubscriptionStatus # Enum import
from .forms import ServiceForm, APIKeyForm, SubscriptionForm, PredictionResultForm, UsageLogForm, MonitoringLogForm
from sqlalchemy.exc import IntegrityError
from . import servicemanager # <--- 이 줄이 핵심입니다.

# ====================================================================
# 서비스 (Service) 관리
# ====================================================================

@servicemanager.route('/')
@servicemanager.route('/list')
def service_list():
    """서비스 목록 및 등록 폼 표시"""
    # DELETED 상태가 아닌 서비스만 표시
    services = Service.query.filter(Service.status != ServiceStatus.DELETED).order_by(Service.created_at.desc()).all()
    form = ServiceForm()
    
    # 폼 초기화 시 ModelVersion choices가 필요함
    from .forms import get_model_version_choices
    form.current_model_version_id.choices = [('', '--- 모델 연결 안 함 ---')] + get_model_version_choices()
    
    return render_template('servicemanager/service_list.html', services=services, form=form)

@servicemanager.route('/add', methods=['POST'])
def add_service():
    """새 서비스 등록 처리"""
    form = ServiceForm()
    
    # 폼 유효성 검사를 위해 choices 재설정 (기존 코드 유지)
    from .forms import get_model_version_choices
    form.current_model_version_id.choices = [('', '--- 모델 연결 안 함 ---')] + get_model_version_choices()
    
    if form.validate_on_submit():
        # 1. 서비스 이름 중복 검사 (DB 트랜잭션 시도 전)
        existing_service = Service.query.filter_by(name=form.name.data).first()
        if existing_service:
            flash('오류: 입력하신 **서비스 이름이 이미 존재**합니다. 다른 이름을 사용해주세요.', 'danger')
            return redirect(url_for('servicemanager.service_list'))

        # 2. 모델 ID 유효성 및 상태 검사 (선택 사항이 아닐 경우)
        model_id = form.current_model_version_id.data if form.current_model_version_id.data else None
        
        if model_id:
            valid_model = ModelVersion.query.filter_by(id=model_id, is_deployed=True).first()
            if not valid_model:
                flash('오류: 선택하신 **모델 ID가 유효하지 않거나 배포 준비가 완료되지 않은** 모델입니다. (먼저 모델 배포를 확인해주세요) 🧐', 'danger')
                return redirect(url_for('servicemanager.service_list'))
        
        # 3. 모든 검증 통과 후, 서비스 생성 및 등록
        try:
            # 💡 [수정] DB의 NOT NULL 제약 조건 충족을 위해 'keywords' 필드에 기본값 할당
            # ServiceForm에 keywords 필드가 없다고 가정하고, name을 기본값으로 사용
            keywords_data = getattr(form, 'keywords', None)
            
            new_service = Service(
                name=form.name.data,
                description=form.description.data,
                service_endpoint=form.service_endpoint.data,
                price_plan=form.price_plan.data,
                current_model_version_id=model_id,
                status=form.status.data,
                # keywords 필드 추가: 폼에 값이 있으면 사용하고, 없으면 서비스 이름을 기본값으로 사용
                keywords=keywords_data.data if keywords_data and keywords_data.data else form.name.data
            )
            
            db.session.add(new_service)
            db.session.commit()
            flash(f'서비스 "{new_service.name}" 등록 완료! 🎉', 'success')

        except IntegrityError as e:
            db.session.rollback()
            # 💡 [추가] IntegrityError 명시적 처리 (NOT NULL 또는 Unique 제약 조건 위반)
            
            # 외래 키 또는 NOT NULL 제약 조건 위반에 대한 상세 메시지 제공
            # (이름 중복은 이미 위에서 걸렀으므로, 주로 외래 키/NULL 문제입니다.)
            flash('오류: 데이터베이스 무결성 제약 조건(예: 필수 필드 누락)을 위반했습니다. 선택한 모델 ID가 유효한지 확인하거나, 폼에 모든 필수 항목을 채웠는지 확인해주세요. 💔', 'danger')
            
            # 상세 오류 로깅 (개발 환경용)
            print(f"IntegrityError 상세: {e}") 
            
        except Exception as e:
            # 그 외 모든 일반적인 시스템/DB 오류 처리
            db.session.rollback()
            flash(f'서비스 등록 중 예상치 못한 시스템 오류가 발생했습니다: {type(e).__name__}', 'danger')
            print(f"일반 오류 상세: {e}") 
            
    # 폼 검증(validate_on_submit)에 실패했거나, 서비스 등록 완료/오류 발생 후 리디렉션
    return redirect(url_for('servicemanager.service_list'))

@servicemanager.route('/<int:service_id>')
def service_detail(service_id):
    """특정 서비스 상세 및 연관 정보 표시"""
    service = Service.query.get_or_404(service_id)
    keys = APIKey.query.filter_by(service_id=service_id).all()
    subscriptions = Subscription.query.filter_by(service_id=service_id).all()
    
    key_form = APIKeyForm()
    sub_form = SubscriptionForm(service_id=service_id) 
    
    return render_template('servicemanager/service_detail.html', 
                           service=service, 
                           keys=keys, 
                           subscriptions=subscriptions,
                           key_form=key_form,
                           sub_form=sub_form)

# ====================================================================
# API Key 관리
# ====================================================================

@servicemanager.route('/<int:service_id>/keys', methods=['GET', 'POST'])
def manage_keys(service_id):
    """API 키 발급 및 목록 관리"""
    service = Service.query.get_or_404(service_id)
    form = APIKeyForm() 
    
    # 폼 유효성 검사를 위해 choices 재설정 (필요한 경우)
    # form.user_id.choices = ... 
    
    if form.validate_on_submit():
        
        # 1. 안전하게 키 생성 및 해시
        raw_key = secrets.token_urlsafe(32) 
        key_hash = generate_password_hash(raw_key) 
        
        try:
            new_key = APIKey(
                service_id=service.id,
                user_id=form.user_id.data,
                key_hash=key_hash, 
                
                # 💡 [핵심 수정]: 'status' 컬럼을 사용하고 폼 데이터 할당
                # 이전의 is_active 관련 코드를 이 status 코드로 대체합니다.
                status=form.status.data, 
                
                daily_limit=form.daily_limit.data,
                monthly_limit=form.monthly_limit.data
                
                # 만약 is_active 컬럼이 여전히 남아 있다면 제거하거나 default 처리 필요
            )
            db.session.add(new_key)
            db.session.commit()
            
            # 사용자에게 원본 키를 플래시 메시지로 보여주고 리디렉션
            flash(f'새 API Key 발급 완료. **실제 키 값 (1회만 표시): {raw_key}** (이 값은 다시 볼 수 없습니다!)', 'success')
            
        except Exception as e:
            db.session.rollback()
            flash(f'API Key 발급 오류: 데이터베이스 저장 중 문제가 발생했습니다. (오류: {str(e)})', 'danger')
            print(f"APIKey 발급 오류 상세: {e}") 
            
        return redirect(url_for('.manage_keys', service_id=service_id)) 
        
    # GET 요청 또는 폼 검증 실패 시:
    keys = APIKey.query.filter_by(service_id=service_id).order_by(APIKey.created_at.desc()).all()
    
    return render_template('servicemanager/manage_keys.html', service=service, form=form, keys=keys)
# ====================================================================
# 구독 (Subscription) 관리
# ====================================================================

@servicemanager.route('/<int:service_id>/subscribe', methods=['POST'])
def add_subscription(service_id):
    """구독 이력 등록/변경 처리 (서비스 상세 페이지에서 사용)"""
    form = SubscriptionForm()
    
    # 💡 폼 선택지 재설정 (views.py의 get_service_choices 대신, forms.py의 함수를 import 해야 함)
    # 이 로직은 일반적으로 필요하지 않지만, 기존 코드를 유지합니다.
    from .forms import get_service_choices 
    form.service_id.choices = get_service_choices()
    
    # 폼에서 전달된 service_id가 URL의 service_id와 일치하는지 확인 (선택 사항)
    if form.service_id.data != service_id:
        flash('오류: 폼 데이터의 서비스 ID가 URL 경로와 일치하지 않습니다.', 'danger')
        return redirect(url_for('servicemanager.service_detail', service_id=service_id))
    
    if form.validate_on_submit():
        try:
            # 1. 기존 구독 이력 검색
            sub = Subscription.query.filter_by(
                service_id=form.service_id.data, 
                user_id=form.user_id.data
            ).first()
            
            # 2. 업데이트 또는 신규 등록
            if sub:
                # 💡 [수정]: 'is_soft_deleted'가 아닌 'soft_delete' 컬럼을 사용한다고 가정
                # 해당 컬럼이 없다면 이 줄을 완전히 제거하세요.
                sub.soft_delete = (form.status.data == 'CANCELED') 
                
                # 💡 [수정]: status에 문자열 값을 할당 (Enum 변환 없이)
                sub.status = form.status.data 
                db.session.commit()
                
                # 💡 [핵심 수정]: flash 메시지에서 .value 제거
                # sub.status는 이미 문자열이므로 .value를 호출하면 오류 발생
                flash(f'사용자 {sub.user_id}의 구독 상태가 "{sub.status}"로 업데이트되었습니다.', 'info')
                
            else:
                new_sub = Subscription(
                    service_id=form.service_id.data,
                    user_id=form.user_id.data,
                    status=form.status.data
                    # is_soft_deleted 또는 soft_delete 컬럼이 있다면 여기에 기본값을 설정해야 합니다.
                )
                db.session.add(new_sub)
                db.session.commit()
                flash(f'새 구독 이력 (User: {new_sub.user_id}) 등록 완료.', 'success')

        except Exception as e:
            # IntegrityError 등의 데이터베이스 오류 처리 포함
            db.session.rollback()
            flash(f'구독 이력 처리 오류: {type(e).__name__} 발생. 상세: {str(e)}', 'danger')
            # 💡 개발 환경에서 오류를 출력하여 원인 파악을 돕습니다.
            print(f"Subscription 처리 오류 상세: {e}")
            
    # POST/GET 요청 모두 최종적으로 상세 페이지로 리디렉션
    return redirect(url_for('servicemanager.service_detail', service_id=service_id))


# ====================================================================
# 사용 로그 (UsageLog), 예측 결과 (PredictionResult), 모니터링 (MonitoringLog)
# ====================================================================

@servicemanager.route('/<int:service_id>/logs', methods=['GET'])
def prediction_log(service_id):
    """사용 로그 및 예측 결과 목록"""
    service = Service.query.get_or_404(service_id)
    
    # 예측 결과와 사용 로그를 함께 표시 (최신 순)
    # MonitoringLog와 PredictionResult를 함께 로드하여 N+1 쿼리 방지 (Eager Loading)
    results = PredictionResult.query.filter_by(service_id=service_id).order_by(PredictionResult.created_at.desc()).all()
    logs = UsageLog.query.filter_by(service_id=service_id).order_by(UsageLog.timestamp.desc()).limit(10).all()

    # 폼
    result_form = PredictionResultForm()
    from .forms import get_model_version_choices
    result_form.model_version_id.choices = get_model_version_choices()
    
    log_form = UsageLogForm()
    
    # NEW: 모니터링 폼 (서비스 ID 기반으로 PredictionResult 선택지 로드)
    monitoring_form = MonitoringLogForm(service_id=service_id)
    
    return render_template('servicemanager/prediction_log.html', 
                           service=service, 
                           results=results, 
                           logs=logs,
                           result_form=result_form,
                           log_form=log_form,
                           monitoring_form=monitoring_form)


@servicemanager.route('/<int:service_id>/logs/add_pred_result', methods=['POST'])
def add_prediction_result(service_id):
    """예측 결과 기록 추가"""
    form = PredictionResultForm()
    from .forms import get_model_version_choices
    form.model_version_id.choices = get_model_version_choices()
    
    if form.validate_on_submit():
        try:
            # JSON 데이터 유효성 검사 및 로드
            input_data_json = json.loads(form.input_data.data)
            output_result_json = json.loads(form.output_result.data)
            
            new_result = PredictionResult(
                service_id=service_id,
                api_key_id=form.api_key_id.data,
                model_version_id=form.model_version_id.data,
                user_id=form.user_id.data,
                input_data=input_data_json,
                output_result=output_result_json,
                is_success=form.is_success.data,
                error_detail=form.error_detail.data,
                feedback=form.feedback.data,
                satisfaction_score=form.satisfaction_score.data
            )
            db.session.add(new_result)
            db.session.commit()
            flash('예측 결과 기록 완료! (이 결과를 기반으로 모니터링 로그를 기록할 수 있습니다.)', 'success')
        except json.JSONDecodeError:
            flash('입력 데이터와 예측 결과는 유효한 JSON 형식이어야 합니다.', 'danger')
        except Exception as e:
            db.session.rollback()
            flash(f'예측 결과 기록 오류: {str(e)}', 'danger')
        
    return redirect(url_for('servicemanager.prediction_log', service_id=service_id))


@servicemanager.route('/<int:service_id>/logs/add_usage_log', methods=['POST'])
def add_usage_log(service_id):
    """사용 로그 기록 추가"""
    form = UsageLogForm()
    if form.validate_on_submit():
        try:
            # 가상으로 API Key 사용량 카운트 증가
            api_key_id = None
            if form.api_key_id.data:
                try:
                    api_key_id = int(form.api_key_id.data)
                    key = APIKey.query.get(api_key_id)
                    if key:
                        key.current_daily_usage += form.request_volume.data
                except ValueError:
                    flash('API Key ID는 숫자여야 합니다.', 'warning')
                    
            new_log = UsageLog(
                service_id=service_id,
                api_key_id=api_key_id, # DB 모델에 맞는 형식으로 저장
                endpoint=form.endpoint.data,
                request_volume=form.request_volume.data,
                is_error=form.is_error.data,
                error_message=form.error_message.data,
                latency_ms=form.latency_ms.data
            )
            db.session.add(new_log)
            db.session.commit()
            flash('사용 로그 기록 완료 및 API 사용량 카운트 업데이트.', 'success')
        except Exception as e:
            db.session.rollback()
            flash(f'사용 로그 기록 오류: {str(e)}', 'danger')
            
    return redirect(url_for('servicemanager.prediction_log', service_id=service_id))


# NEW: 모니터링 로그 추가
@servicemanager.route('/<int:service_id>/logs/add_monitoring_log', methods=['POST'])
def add_monitoring_log(service_id):
    """모니터링 로그 기록 추가"""
    # 폼 초기화 시 service_id를 전달하여 PredictionResult 목록을 필터링합니다.
    form = MonitoringLogForm(service_id=service_id) 
    
    # POST 요청 시, 폼의 choices를 다시 설정해야 유효성 검사 통과 가능
    from .forms import get_prediction_result_choices
    form.prediction_result_id.choices = get_prediction_result_choices(service_id)
    
    if form.validate_on_submit():
        try:
            new_mon_log = MonitoringLog(
                prediction_result_id=form.prediction_result_id.data,
                drift_score=form.drift_score.data,
                drift_threshold=form.drift_threshold.data,
                drift_status=form.drift_status.data,
                latency_ms=form.latency_ms.data,
                fail_count=form.fail_count.data,
                alert_level=form.alert_level.data,
                alert_message=form.alert_message.data
            )
            db.session.add(new_mon_log)
            db.session.commit()
            flash('모니터링 로그 기록 완료! (Prediction ID와 연결됨)', 'success')
        except Exception as e:
            db.session.rollback()
            flash(f'모니터링 로그 기록 오류: {str(e)}', 'danger')
        
    return redirect(url_for('servicemanager.prediction_log', service_id=service_id))
