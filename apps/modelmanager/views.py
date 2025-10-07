from flask import Blueprint, render_template, redirect, request, url_for, flash
from apps.extensions import db
from apps.dbmodels import ModelInfo, ModelType, TrainingRun, MLResult, ModelVersion, TrainingStatus, Dataset, PreprocessingInfo
from .forms import ModelInfoForm, TrainingRunForm, MLResultForm, ModelVersionForm, get_dataset_choices, get_preproc_choices
import json
from sqlalchemy.exc import IntegrityError

from . import modelmanager # <--- 이 줄이 핵심입니다.

# --- ModelInfo (모델 생성 및 관리) ---

@modelmanager.route('/')
@modelmanager.route('/list')
def model_list():
    """모델 정보, 학습 실행, 모델 버전 목록 표시"""
    model_infos = ModelInfo.query.filter_by(is_deleted=False).order_by(ModelInfo.created_at.desc()).all()
    training_runs = TrainingRun.query.order_by(TrainingRun.start_time.desc()).all()
    model_versions = ModelVersion.query.order_by(ModelVersion.created_at.desc()).all()
    
    # 폼 인스턴스 생성 및 선택지 업데이트
    model_info_form = ModelInfoForm()
    
    run_form = TrainingRunForm()
    run_form.dataset_id.choices = get_dataset_choices()
    run_form.preprocessing_info_id.choices = [('', '--- 전처리 미적용 ---')] + get_preproc_choices()
    
    result_form = MLResultForm()
    version_form = ModelVersionForm()
    
    return render_template('modelmanager/model_list.html', 
                           model_infos=model_infos, 
                           training_runs=training_runs,
                           model_versions=model_versions,
                           model_info_form=model_info_form,
                           run_form=run_form,
                           result_form=result_form,
                           version_form=version_form)

@modelmanager.route('/add_model_info', methods=['POST'])
def add_model_info():
    """새 모델 정보 등록 처리"""
    form = ModelInfoForm()
    if form.validate_on_submit():
        try:
            # 1. model_type 처리: 문자열을 Enum 객체로 변환
            model_type_str = form.model_type.data
            model_type_enum = ModelType(model_type_str) 

            # 2. owner 처리: 
            # - ModelInfo 모델은 owner_id(FK)와 owner(relationship)를 가집니다.
            # - form.owner.data는 문자열이지만, ModelInfo의 생성자는 owner 관계 필드에
            #   User 객체를 기대하므로, form.owner.data를 직접 전달하면 안 됩니다.
            # - owner_id가 nullable=True이므로, owner_id 인자를 생략하면 됩니다.
            #   (만약 form.owner.data가 실제 ID라면, owner_id=int(form.owner.data)를 사용해야 합니다.)
            
            new_info = ModelInfo(
                name=form.name.data,
                model_type=model_type_enum, 
                project_name=form.project_name.data,
                
                # ********************************************************
                # form.owner.data를 전달하는 대신 owner_id를 직접 할당하거나 생략합니다.
                # 현재 폼 필드(StringField)는 DB의 owner_id(Integer, FK)와 맞지 않으므로, 
                # 임시로 기본값 1을 사용하거나 (실제 사용자가 있다면), 
                # owner_id=None (nullable=True이므로)으로 객체 생성 인자를 생략합니다.
                # 
                # 여기서는 form.owner.data를 로그에 남기고 owner_id를 생략하여 기본값(NULL)이 들어가도록 합니다.
                # form.owner.data는 현재 모델의 owner_id와 직접적으로 관련이 없으므로 인자에서 제외합니다.
                # ********************************************************
                
                # owner_id=1,  # 임시로 특정 사용자 ID를 할당하고 싶다면 이렇게 사용
                # owner_id=None, # nullable=True 이므로 생략 가능
            )

            db.session.add(new_info)
            db.session.commit()
            flash(f'모델 정보 "{new_info.name}" 등록 완료! (ID: {new_info.id})', 'success')
            
        except ValueError as e:
            # Enum 변환 실패 (model_type 오류)
            db.session.rollback()
            flash(f'모델 유형 오류: 유효하지 않은 값 "{model_type_str}"', 'danger')
        
        except Exception as e:
            # 기타 DB/SQLAlchemy 오류
            db.session.rollback()
            # 사용자에게 친절한 오류 메시지를 보여주기 위해 e를 직접 사용
            flash(f'모델 정보 등록 중 오류 발생: {type(e).__name__}', 'danger')
            # 디버깅을 위해 콘솔에 전체 오류를 출력
            print(f"등록 오류 상세: {e}") 
            
    return redirect(url_for('modelmanager.model_list'))

@modelmanager.route('/add_training_run', methods=['POST'])
def add_training_run():
    """새 학습 실행 등록 처리"""
    # 폼 선택지 재설정
    form = TrainingRunForm()
    form.dataset_id.choices = get_dataset_choices()
    form.preprocessing_info_id.choices = [('', '--- 전처리 미적용 ---')] + get_preproc_choices()
    
    if form.validate_on_submit():
        try:
            hyperparams_json = json.loads(form.hyperparameters.data or '{}')
            
            new_run = TrainingRun(
                run_name=form.run_name.data,
                model_info_id=form.model_info_id.data,
                dataset_id=form.dataset_id.data,
                preprocessing_info_id=form.preprocessing_info_id.data if form.preprocessing_info_id.data else None,
                hyperparameters=hyperparams_json,
                code_version=form.code_version.data,
                status=form.status.data
            )
            db.session.add(new_run)
            db.session.commit()
            flash(f'학습 실행 "{new_run.run_name}" 등록 완료! (ID: {new_run.id})', 'success')
        except json.JSONDecodeError:
            flash('하이퍼파라미터가 유효한 JSON 형식이 아닙니다.', 'danger')
        except Exception as e:
            db.session.rollback()
            flash(f'학습 실행 등록 오류: {str(e)}', 'danger')
            
    return redirect(url_for('modelmanager.model_list'))

@modelmanager.route('/<int:run_id>')
def training_run_detail(run_id):
    """특정 학습 실행 상세 및 연관 정보 표시"""
    run = TrainingRun.query.get_or_404(run_id)
    ml_results = MLResult.query.filter_by(training_run_id=run_id).order_by(MLResult.created_at.desc()).all()
    model_versions = ModelVersion.query.filter_by(training_run_id=run_id).order_by(ModelVersion.created_at.desc()).all()
    
    # 폼 인스턴스
    result_form = MLResultForm(training_run_id=run_id)
    version_form = ModelVersionForm(training_run_id=run_id)

    # MLResult 폼 선택지 재설정 (run_id는 hidden 필드로 전달되므로 생략)
    result_form.training_run_id.choices = [(str(run_id), f"Run {run_id}")]
    version_form.training_run_id.choices = [(str(run_id), f"Run {run_id}")]

    return render_template('modelmanager/training_run_detail.html', 
                           run=run, 
                           ml_results=ml_results,
                           model_versions=model_versions,
                           result_form=result_form,
                           version_form=version_form)

@modelmanager.route('/add_ml_result', methods=['POST'])
def add_ml_result():
    """ML 결과 기록 추가"""
    form = MLResultForm()
    # 폼 선택지 재설정 (유효성 검사를 위해 필요)
    if 'training_run_id' in request.form:
        run_id = int(request.form['training_run_id'])
        form.training_run_id.choices = [(str(run_id), f"Run {run_id}")]
    
    if form.validate_on_submit():
        try:
            metrics_json = json.loads(form.metrics_summary.data)
            features_json = json.loads(form.features_record.data or '{}')
            target_json = json.loads(form.target_record.data or '{}')
            
            new_result = MLResult(
                training_run_id=form.training_run_id.data,
                result_type=form.result_type.data,
                features_record=features_json,
                target_record=target_json,
                metrics_summary=metrics_json
            )
            db.session.add(new_result)
            db.session.commit()
            flash(f'ML 결과 기록 완료! (Run ID: {new_result.training_run_id})', 'success')
            return redirect(url_for('modelmanager.training_run_detail', run_id=new_result.training_run_id))
        except json.JSONDecodeError:
            flash('평가 지표, 특징 또는 타겟 요약이 유효한 JSON 형식이 아닙니다.', 'danger')
        except Exception as e:
            db.session.rollback()
            flash(f'ML 결과 기록 오류: {str(e)}', 'danger')
            
    # 에러 발생 시 원래 페이지로 리다이렉트 (run_id 필요)
    run_id = int(request.form['training_run_id']) if 'training_run_id' in request.form else None
    if run_id:
        return redirect(url_for('modelmanager.training_run_detail', run_id=run_id))
    return redirect(url_for('modelmanager.model_list'))


@modelmanager.route('/add_model_version', methods=['POST'])
def add_model_version():
    form = ModelVersionForm()
    if form.validate_on_submit():
        try:
            run_id = form.training_run_id.data

            # 1. TrainingRun 객체를 조회하여 model_info_id를 얻습니다.
            training_run = TrainingRun.query.get(run_id)
            if training_run is None:
                flash(f'오류: ID {run_id}인 학습 실행을 찾을 수 없습니다.', 'danger')
                return redirect(url_for('.model_list'))

            model_info_id = training_run.model_info_id 
            
            # 2. JSON 필드를 안전하게 처리 (NOT NULL 제약 조건 충족)
            # metrics 필드는 Optional이지만, 모델에서 NOT NULL이라면 빈 JSON 문자열을 전달합니다.
            metrics_json = form.metrics.data
            if not metrics_json:
                 # DB 모델이 NOT NULL이거나, JSON 타입이 아닌 TEXT/STRING이라면 필요
                 metrics_json = json.dumps({}) 
            
            # 3. ModelVersion 객체 생성 시 모든 필수 인자를 전달합니다.
            new_version = ModelVersion(
                # 필수 외래키 전달: NOT NULL 제약 조건 충족
                model_info_id=model_info_id, 
                
                training_run_id=run_id,
                version_number=form.version_number.data,
                artifact_url=form.artifact_url.data,
                primary_metric=form.primary_metric.data,
                
                # metrics 필드 전달 (DB에서 NOT NULL이라면 필수)
                metrics=metrics_json 
                
                # 참고: model_blob이 DB에서 NOT NULL이라면 여기서 기본값(예: 'N/A')을 전달해야 합니다.
            )

            db.session.add(new_version)
            db.session.commit()
            flash(f'모델 버전 {new_version.version_number} 등록 완료!', 'success')

        except Exception as e:
            db.session.rollback()
            flash(f'모델 버전 등록 오류: {type(e).__name__}', 'danger')
            print(f"등록 오류 상세: {e}") 
            
    return redirect(url_for('modelmanager.model_list'))
