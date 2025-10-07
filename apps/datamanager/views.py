import json
from datetime import datetime
from flask import Blueprint, render_template, redirect, url_for, flash, request
from apps import datamanager
from apps.extensions import db
from apps.dbmodels import Dataset, PreprocessingInfo
from .forms import DatasetForm, PreprocessingForm
from . import datamanager # <--- 이 줄이 핵심입니다.

@datamanager.route('/')
@datamanager.route('/datasets')
def dataset_list():
    """데이터셋 목록 및 등록 폼 표시"""
    datasets = Dataset.query.filter_by(is_deleted=False).order_by(Dataset.created_at.desc()).all()
    form = DatasetForm()
    return render_template('datamanager/dataset_list.html', datasets=datasets, form=form)

@datamanager.route('/datasets/add', methods=['POST'])
def add_dataset():
    """새 데이터셋 등록 처리"""
    form = DatasetForm()
    if form.validate_on_submit():
        try:
            # JSON 필드는 입력된 문자열을 Python 객체로 변환
            data_json = json.loads(form.data.data) if form.data.data else None
            
            new_dataset = Dataset(
                filename=form.filename.data,
                storage_url=form.storage_url.data,
                data=data_json
            )
            db.session.add(new_dataset)
            db.session.commit()
            flash(f'데이터셋 "{new_dataset.filename}" 등록 완료!', 'success')
        except json.JSONDecodeError:
            flash('원본 데이터 필드는 유효한 JSON 형식이어야 합니다.', 'danger')
        except Exception as e:
            db.session.rollback()
            flash(f'데이터셋 등록 오류: {str(e)}', 'danger')
        
    return redirect(url_for('datamanager.dataset_list'))

@datamanager.route('/datasets/<int:dataset_id>')
def dataset_detail(dataset_id):
    """특정 데이터셋 상세 및 전처리 이력 목록 표시"""
    dataset = Dataset.query.get_or_404(dataset_id)
    preprocessing_history = PreprocessingInfo.query.filter_by(dataset_id=dataset_id, is_deleted=False).order_by(PreprocessingInfo.created_at.desc()).all()
    
    # 아카이브 버튼 처리를 위한 폼 (실제 로직은 아래에서 구현)
    archive_action = request.args.get('action', None)
    
    return render_template('datamanager/dataset_detail.html', 
                           dataset=dataset, 
                           history=preprocessing_history,
                           archive_action=archive_action)

@datamanager.route('/datasets/<int:dataset_id>/archive', methods=['POST'])
def archive_dataset(dataset_id):
    """데이터셋 아카이빙/소프트 삭제 처리"""
    dataset = Dataset.query.get_or_404(dataset_id)
    action = request.form.get('action') # 'archive' or 'delete'

    if action == 'archive':
        dataset.archive()
        flash(f'데이터셋 "{dataset.filename}"이(가) 아카이브 처리되었습니다.', 'info')
    elif action == 'delete':
        dataset.soft_delete()
        flash(f'데이터셋 "{dataset.filename}"이(가) 소프트 삭제 처리되었습니다.', 'warning')
    
    db.session.commit()
    return redirect(url_for('datamanager.dataset_list'))

# --- 전처리 이력 관리 ---
@datamanager.route('/datasets/<int:dataset_id>/preprocess', methods=['GET', 'POST'])
def add_preprocessing(dataset_id):
    """전처리 이력 등록"""
    dataset = Dataset.query.get_or_404(dataset_id)
    form = PreprocessingForm()
    
    if form.validate_on_submit():
        try:
            # 전처리 단계 JSON 변환
            steps_json = json.loads(form.preprocessing_steps.data)
            
            # 전처리 결과 JSON 변환 (선택 사항)
            processed_data_json = json.loads(form.processed_data.data) if form.processed_data.data else None
            
            new_info = PreprocessingInfo(
                dataset_id=dataset.id,
                preprocessing_steps=steps_json,
                processed_data=processed_data_json,
                created_at=datetime.now() # 명시적 타임스탬프
            )
            db.session.add(new_info)
            db.session.commit()
            flash(f'데이터셋 "{dataset.filename}"에 대한 전처리 이력이 성공적으로 저장되었습니다.', 'success')
            return redirect(url_for('datamanager.dataset_detail', dataset_id=dataset.id))
        except json.JSONDecodeError:
            flash('전처리 단계와 결과 데이터는 유효한 JSON 형식이어야 합니다.', 'danger')
        except Exception as e:
            db.session.rollback()
            flash(f'전처리 이력 저장 오류: {str(e)}', 'danger')

    return render_template('datamanager/add_preprocessing.html', dataset=dataset, form=form)

