# apps/dbmodels.py

import enum, uuid, json
from datetime import datetime
from flask_login import UserMixin
from sqlalchemy import func, JSON
from sqlalchemy.types import Enum as SQLAlchemyEnum 
from werkzeug.security import generate_password_hash, check_password_hash
from apps.extensions import db
from enum import Enum

# ====================================================================
# ENUM Definitions
# ====================================================================

# 🚨 DUMMY_USER_ID 상수를 최상위 레벨에 추가
DUMMY_USER_ID = 999  # 임시 사용자 ID로 사용할 적절한 값을 지정합니다.

class UserType(enum.Enum):
    USER = "user"
    EXPERT = "expert"
    ADMIN = "admin"

class UserLogType(enum.Enum):
    ACCOUNT_STATUS_CHANGE = "계정상태변경"
    USER_ROLE_CHANGE = "사용자역할변경"
    USER_INFO_MODIFY = "사용자정보수정"
    USER_ERASE = "사용자삭제"
    USER_CREATE = "사용자생성"

class UsageType(enum.Enum):
    API_KEY = "api_key"
    WEB_UI = "web_ui"

class MatchStatus(enum.Enum):
    UNASSIGNED = "unassigned"
    PENDING = "pending"
    IN_PROGRESS = "in_progress"
    COMPLETED = "completed"
    CANCELLED = "cancelled"
    # 💡 추가: archive 상태
    ARCHIVED = "archived"

class MatchLogType(enum.Enum):
    MATCH_CREATE = "매치생성"
    MATCH_ERASE = "매치삭제"
    MATCH_EXPERT_CHANGE = "매치전문가변경"
    MATCH_USER_ROLE_CHANGE = "사용자역할변경"
    MATCH_USER_ACCOUNT_DELETE = "계정삭제"
    MATCH_USER_ACCOUNT_INACTIVE = "계정비활성화"
    MATCH_USER_ACCOUNT_ACTIVE = "계정활성화"

class PermissionType(enum.Enum): # 💡 추가 (권한 타입 예시)
    READ = "read"
    WRITE = "write"
    ADMIN = "admin"
    MANAGE = "manage"

class ModelType(enum.Enum):
    CLASSIFICATION = "Classification"
    REGRESSION = "Regression"
    GENERATIVE = "Generative"

class TrainingStatus(enum.Enum):
    STARTED = 'Started'
    RUNNING = 'Running'
    COMPLETED = 'Completed'
    FAILED = 'Failed'
    STOPPED = "stopped"

class ServiceStatus(enum.Enum):
    PENDING = 'PENDING'
    RUNNING = 'RUNNING'
    #ACTIVE = 'ACTIVE'
    STOPPED = 'STOPPED'
    DELETED = 'DELETED' # 뷰 함수에서 사용 중
    FAILED = 'FAILED'

class APIKeyStatus(enum.Enum):
    ACTIVE = "ACTIVE"
    REVOKED = "REVOKED"
    
class SubscriptionStatus(enum.Enum):
    PENDING = "PENDING"
    APPROVED = "APPROVED"
    EXPIRED = "EXPIRED"
    CANCELED = "CANCELED"

class DriftStatus(enum.Enum): # 데이터 드리프트 상태
    NORMAL = "Normal"
    WARNING = "Warning"
    CRITICAL = "Critical"

class AlertLevel(enum.Enum): # 시스템 경고 수준
    NONE = "None"
    INFO = "Info"
    MEDIUM = "Medium"
    HIGH = "High"

# ====================================================================
# USER & LOGGING Models
# ====================================================================

class User(db.Model, UserMixin):
    __tablename__ = "users"
    id = db.Column(db.Integer, primary_key=True)
    username = db.Column(db.String, index=True)
    email = db.Column(db.String, unique=True, index=True, nullable=False)
    password_hash = db.Column(db.String, nullable=False)
    user_type = db.Column(db.Enum(UserType), nullable=False, default=UserType.USER)
    is_active = db.Column(db.Boolean, default=True)
    is_deleted = db.Column(db.Boolean, default=False)
    deleted_at = db.Column(db.DateTime, nullable=True) # 💡 추가
    usage_count = db.Column(db.Integer, default=0)
    daily_limit = db.Column(db.Integer, default=1000)
    monthly_limit = db.Column(db.Integer, default=5000)
    created_at = db.Column(db.DateTime, default=datetime.now)
    updated_at = db.Column(db.DateTime, default=datetime.now, onupdate=datetime.now)
    match_status = db.Column(db.Enum(MatchStatus), nullable=False, default=MatchStatus.UNASSIGNED)

    action_logs = db.relationship('Log', foreign_keys='Log.user_id', back_populates='actor', lazy='dynamic')
    targeted_logs = db.relationship('Log', foreign_keys='Log.target_user_id', back_populates='target_user', lazy='dynamic')
    api_keys = db.relationship("APIKey", back_populates="user", lazy=True, cascade="all, delete-orphan")
    usage_logs = db.relationship("UsageLog", back_populates="user", lazy=True, cascade="all, delete-orphan")
    subscriptions=db.relationship("Subscription", back_populates="user", lazy=True, cascade="all, delete-orphan")
    prediction_results = db.relationship("PredictionResult", back_populates="user", lazy=True, cascade="all, delete-orphan")
    matches_as_user = db.relationship('Match', foreign_keys='Match.user_id', back_populates='user', lazy='dynamic')
    matches_as_expert = db.relationship('Match', foreign_keys='Match.expert_id', back_populates='expert', lazy='dynamic')
    admin_logs = db.relationship('MatchLog', foreign_keys='MatchLog.admin_id', back_populates='admin', lazy='dynamic')
    user_match_logs = db.relationship('MatchLog', foreign_keys='MatchLog.user_id', back_populates='user', lazy='dynamic')
    expert_match_logs = db.relationship('MatchLog', foreign_keys='MatchLog.expert_id', back_populates='expert', lazy='dynamic')
    expert_profile = db.relationship('ExpertProfile', back_populates='user', uselist=False)

    # 💡 추가: 세분화된 사용 권한
    permissions = db.relationship("UserPermission", back_populates="user", lazy=True, cascade="all, delete-orphan")

    @property
    def password(self):
        raise AttributeError('password is not a readable attribute')
    @password.setter
    def password(self, password):
        self.password_hash = generate_password_hash(password)
    def verify_password(self, password):
        if self.password_hash is None:
            return False
        return check_password_hash(self.password_hash, password)
    def is_admin(self):
        return self.user_type == UserType.ADMIN
    def is_expert(self):
        return self.user_type == UserType.EXPERT
    def is_user(self):
        return self.user_type == UserType.USER
    def is_duplicate_email(self):
        query = User.query.filter_by(email=self.email)
        if self.id:
            query = query.filter(User.id != self.id)
        return query.first() is not None
    def soft_delete(self):
        self.is_deleted = True
        self.is_active = False
        self.deleted_at = datetime.now()
    def __repr__(self):
        return f'<User {self.username}>'

# 💡 추가: 유저별 권한, 세분화 (예: 특정 프로젝트/서비스에 권한 부여할 때)
class UserPermission(db.Model):
    __tablename__ = "user_permissions"
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=False)
    permission_type = db.Column(db.Enum(PermissionType), nullable=False, default=PermissionType.READ)
    service_id = db.Column(db.Integer, db.ForeignKey('services.id'), nullable=True)  # 서비스별 권한, null이면 전체
    created_at = db.Column(db.DateTime, default=datetime.now)

    user = db.relationship("User", back_populates="permissions")
    service = db.relationship("Service", back_populates="permissions")

    def __repr__(self):
        return f"<UserPermission(user_id={self.user_id}, type={self.permission_type}, service_id={self.service_id})>"

class ExpertProfile(db.Model):
    __tablename__ = "expert_profiles"
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey('users.id'), unique=True)
    bio = db.Column(db.Text)
    expertise_field = db.Column(db.String(100))
    career_years = db.Column(db.Integer)
    user = db.relationship('User', back_populates='expert_profile', uselist=False)

class Log(db.Model):
    __tablename__ = "logs"
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey('users.id'), index=True, comment="행위를 수행한 사용자 ID")
    target_user_id = db.Column(db.Integer, db.ForeignKey('users.id'), index=True, comment="행위의 대상이 된 사용자 ID")
    log_type = db.Column(db.Enum(UserLogType), nullable=False)
    actor = db.relationship('User', foreign_keys=[user_id], back_populates='action_logs')
    target_user = db.relationship('User', foreign_keys=[target_user_id], back_populates='targeted_logs')
    endpoint = db.Column(db.String(120), nullable=False)
    log_title = db.Column(db.String(50), nullable=False)
    log_summary = db.Column(db.Text)
    timestamp = db.Column(db.DateTime, default=datetime.now, index=True)
    remote_addr = db.Column(db.String(45))
    response_status_code = db.Column(db.Integer)
    # 💡 추가: 에러 정보 기록
    error_message = db.Column(db.Text, nullable=True)
    error_type = db.Column(db.String(128), nullable=True)

    def __repr__(self) -> str:
        return f"<Log(user_id={self.user_id}, target_user_id={self.target_user_id}, log_title='{self.log_title}')>"

# ====================================================================
# MATCHING Models
# ====================================================================
class Match(db.Model):
    __tablename__ = "matches"
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=False)
    expert_id = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=False)
    status = db.Column(db.Enum(MatchStatus), nullable=False, default=MatchStatus.IN_PROGRESS)
    created_at = db.Column(db.DateTime, default=datetime.now)
    closed_at = db.Column(db.DateTime, nullable=True)
    user_rating = db.Column(db.Integer, nullable=True)
    expert_notes = db.Column(db.Text, nullable=True)
    # 💡 추가: 소프트 아카이브/삭제
    is_deleted = db.Column(db.Boolean, default=False)
    deleted_at = db.Column(db.DateTime, nullable=True)
    is_archived = db.Column(db.Boolean, default=False)
    archived_at = db.Column(db.DateTime, nullable=True)

    user = db.relationship('User', foreign_keys=[user_id], back_populates='matches_as_user')
    expert = db.relationship('User', foreign_keys=[expert_id], back_populates='matches_as_expert')
    match_logs = db.relationship('MatchLog', back_populates='match', lazy=True)

    def soft_delete(self):
        self.is_deleted = True
        self.deleted_at = datetime.now()
    def archive(self):
        self.is_archived = True
        self.archived_at = datetime.now()
    def __repr__(self):
        return f'<Match {self.user_id} - {self.expert_id}>'

class MatchLog(db.Model):
    __tablename__ = 'match_logs'
    id = db.Column(db.Integer, primary_key=True)
    admin_id = db.Column(db.Integer, db.ForeignKey('users.id'))
    user_id = db.Column(db.Integer, db.ForeignKey('users.id'))
    expert_id = db.Column(db.Integer, db.ForeignKey('users.id'))
    match_id = db.Column(db.Integer, db.ForeignKey('matches.id'))
    match_status = db.Column(db.Enum(MatchStatus), nullable=False)
    log_title = db.Column(db.String(50), nullable=False)
    log_summary = db.Column(db.Text, nullable=True)
    timestamp = db.Column(db.DateTime, default=datetime.now)
    remote_addr = db.Column(db.String(45), nullable=True)
    response_code = db.Column(db.Integer, nullable=True)
    # 💡 추가: 에러 메시지
    error_message = db.Column(db.Text, nullable=True)
    error_type = db.Column(db.String(128), nullable=True)

    admin = db.relationship('User', foreign_keys=[admin_id], back_populates='admin_logs' )  # lazy='dynamic' 삭제
    user = db.relationship('User', foreign_keys=[user_id], back_populates='user_match_logs') # lazy='dynamic' 삭제
    expert = db.relationship('User', foreign_keys=[expert_id], back_populates='expert_match_logs') # lazy='dynamic' 삭제
    match = db.relationship('Match', foreign_keys=[match_id], back_populates='match_logs', lazy=True) 

    def __repr__(self):
        return f'<MatchLog {self.id}>'

# ====================================================================
# SERVICE & USAGE Models
# ====================================================================
class Service(db.Model):
    __tablename__ = "services"
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(128), unique=True, nullable=False)   #
    is_active = db.Column(db.Boolean, default=True)
    # ServiceStatus Enum을 사용하여 서비스의 상태를 관리합니다.
    status = db.Column(SQLAlchemyEnum(ServiceStatus), default=ServiceStatus.PENDING, nullable=False)    
    is_auto = db.Column(db.Boolean, default=True)
    price = db.Column(db.Integer, default=0, nullable=False)
    price_plan = db.Column(db.String(50), nullable=True) # 필드의 타입은 실제 데이터에 맞게 조정하세요.
    # 이 필드는 보통 'model_version' 테이블의 ID를 참조하는 외래 키(Foreign Key)입니다.
    current_model_version_id = db.Column(
        db.Integer, 
        db.ForeignKey('model_versions.id'), # 외래 키 설정 (모델 이름은 프로젝트에 따라 다를 수 있음)
        nullable=True # 필요에 따라 nullable 설정
    )
    description = db.Column(db.Text, nullable=False)
    keywords = db.Column(db.String(200), nullable=False)
    service_endpoint = db.Column(db.String(255), nullable=True)
    created_at = db.Column(db.DateTime, default=datetime.now)
    updated_at = db.Column(db.DateTime, default=datetime.now, onupdate=datetime.now)
    is_deleted = db.Column(db.Boolean, default=False) # 💡 추가
    deleted_at = db.Column(db.DateTime, nullable=True)
    is_archived = db.Column(db.Boolean, default=False) # 💡 추가
    archived_at = db.Column(db.DateTime, nullable=True)
    subscriptions = db.relationship('Subscription', back_populates='service', lazy=True, cascade="all, delete-orphan")
    usage_logs = db.relationship('UsageLog', back_populates='service', lazy=True, cascade="all, delete-orphan")
    prediction_results = db.relationship('PredictionResult', back_populates='service', lazy=True, cascade="all, delete-orphan")
    permissions = db.relationship('UserPermission', back_populates='service', lazy=True)
    # 💡 외래 키(current_model_version_id)를 사용하여 ModelVersion 객체를 쉽게 가져오기 위한 관계 설정
    # 이 관계를 추가해야 템플릿에서 'service.current_model_version' 접근이 가능해집니다.
    current_model_version = db.relationship(
        'ModelVersion', 
        foreign_keys=[current_model_version_id], 
        uselist=False
    )

    def soft_delete(self):
        self.is_deleted = True
        self.deleted_at = datetime.now()
    def archive(self):
        self.is_archived = True
        self.archived_at = datetime.now()
    def __repr__(self) -> str:
        return f"<Service(name='{self.servicename}')>"

class Subscription(db.Model):
    __tablename__ = "subscriptions"
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=False)
    service_id = db.Column(db.Integer, db.ForeignKey('services.id'), nullable=False)
    status = db.Column(db.String(20), default='pending', nullable=False)
    request_date = db.Column(db.DateTime, nullable=False, default=datetime.now)
    approval_date = db.Column(db.DateTime, nullable=True)
    is_deleted = db.Column(db.Boolean, default=False)  # 💡 추가
    deleted_at = db.Column(db.DateTime, nullable=True)

    user = db.relationship('User', back_populates='subscriptions')
    service = db.relationship('Service', back_populates='subscriptions')
    __table_args__ = (db.UniqueConstraint('user_id', 'service_id', name='_user_service_uc'),)

    def soft_delete(self):
        self.is_deleted = True
        self.deleted_at = datetime.now()
    def __repr__(self) -> str:
        return f"<Subscription(user_id={self.user_id}, service_id={self.service_id}, status='{self.status}')>"

class APIKey(db.Model):
    __tablename__ = "api_keys"
    id = db.Column(db.Integer, primary_key=True)
    # [핵심]: API 키의 해시 값을 저장할 컬럼을 'key_hash'로 명확히 정의
    key_hash = db.Column(db.String(256), nullable=False, unique=True)    
    key_string = db.Column(db.String(32), unique=True, nullable=False, default=lambda: str(uuid.uuid4()).replace('-', '')[:32])
    description = db.Column(db.String(100), nullable=True)
    user_id = db.Column(db.Integer, db.ForeignKey('users.id'), index=True, comment="Key 소유 사용자ID")
    service_id = db.Column(db.Integer, db.ForeignKey('services.id'), nullable=False) 
    is_active = db.Column(db.Boolean, default=True)
    # 'status' 컬럼을 Enum 또는 String으로 추가
    status = db.Column(db.String(50), default='ACTIVE', nullable=False)     
    created_at = db.Column(db.DateTime, default=datetime.now)
    last_used = db.Column(db.DateTime, default=datetime.now, onupdate=datetime.now)
    usage_count = db.Column(db.Integer, default=0)
    daily_limit = db.Column(db.Integer, default=1000)
    monthly_limit = db.Column(db.Integer, default=5000)
    is_deleted = db.Column(db.Boolean, default=False) # 💡 추가
    deleted_at = db.Column(db.DateTime, nullable=True)
    user = db.relationship("User", back_populates="api_keys")
    usage_logs = db.relationship('UsageLog', back_populates='api_key', lazy=True)
    prediction_results = db.relationship("PredictionResult", back_populates="api_key", lazy=True, cascade="all, delete-orphan")
    service = db.relationship('Service', backref=db.backref('api_keys', lazy=True))

    def generate_key(self) -> None:
        self.key_string = str(uuid.uuid4()).replace('-', '')[:32]
    def soft_delete(self):
        self.is_deleted = True
        self.deleted_at = datetime.now()
    def __repr__(self) -> str:
        return f"<APIKey(key_string='{self.key_string}')>"

class UsageLog(db.Model):
    __tablename__ = "usage_logs"
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey('users.id'), index=True, comment="행위 수행 사용자ID")
    service_id = db.Column(db.Integer, db.ForeignKey('services.id'), nullable=False)
    api_key_id = db.Column(db.Integer, db.ForeignKey('api_keys.id'), index=True, nullable=True, comment="KEY ID")
    endpoint = db.Column(db.String(120), nullable=False)
    usage_type = db.Column(db.Enum(UsageType), nullable=False)
    log_status = db.Column(db.String(10), default="추론", nullable=False)
    usage_count = db.Column(db.Integer, default=1, nullable=False)
    login_confirm = db.Column(db.String(10), nullable=True)
    inference_timestamp = db.Column(db.DateTime, index=True)
    timestamp = db.Column(db.DateTime, default=datetime.now, index=True)
    last_used = db.Column(db.DateTime, default=datetime.now, onupdate=datetime.now)
    remote_addr = db.Column(db.String(45))
    request_data_summary = db.Column(db.Text)
    response_status_code = db.Column(db.Integer)
    prediction_result_id = db.Column(db.Integer, db.ForeignKey('prediction_results.id'), nullable=True, index=True)
    # 💡 추가: 에러나 예외 정보
    error_message = db.Column(db.Text, nullable=True)
    error_type = db.Column(db.String(128), nullable=True)

    user = db.relationship('User', back_populates='usage_logs')
    api_key = db.relationship('APIKey', back_populates='usage_logs')
    service = db.relationship('Service', back_populates='usage_logs')
    prediction_result = db.relationship('PredictionResult', back_populates='usage_logs')
    def __repr__(self) -> str:
        return f"<UsageLog(service_id={self.service_id}, usage_type='{self.usage_type}', timestamp={self.timestamp})>"

# ====================================================================
# MLOPS & ML Models
# ====================================================================
class Dataset(db.Model):
    __tablename__ = "datasets"
    id = db.Column(db.Integer, primary_key=True)
    filename = db.Column(db.String(128), nullable=False)
    data = db.Column(JSON)
    storage_url = db.Column(db.String(512), nullable=True) # 💡 추가: S3 등 외부 저장경로
    created_at = db.Column(db.DateTime, default=datetime.now)
    is_deleted = db.Column(db.Boolean, default=False) # 💡 추가
    deleted_at = db.Column(db.DateTime, nullable=True)
    is_archived = db.Column(db.Boolean, default=False) # 💡 추가
    archived_at = db.Column(db.DateTime, nullable=True)
    preprocessing_infos = db.relationship('PreprocessingInfo', back_populates='dataset', lazy=True)
    training_runs = db.relationship('TrainingRun', back_populates='dataset', lazy=True)

    def soft_delete(self):
        self.is_deleted = True
        self.deleted_at = datetime.now()
    def archive(self):
        self.is_archived = True
        self.archived_at = datetime.now()

class PreprocessingInfo(db.Model):
    __tablename__ = "preprocessing_infos"
    id = db.Column(db.Integer, primary_key=True)
    dataset_id = db.Column(db.Integer, db.ForeignKey('datasets.id'))
    preprocessing_steps = db.Column(JSON)
    processed_data = db.Column(JSON)
    created_at = db.Column(db.DateTime, default=datetime.now)
    is_deleted = db.Column(db.Boolean, default=False) # 💡 추가
    deleted_at = db.Column(db.DateTime, nullable=True)

    dataset = db.relationship('Dataset', back_populates='preprocessing_infos')
    training_runs = db.relationship('TrainingRun', back_populates='preprocessing_info', lazy=True)

    def soft_delete(self):
        self.is_deleted = True
        self.deleted_at = datetime.now()

class ModelInfo(db.Model):
    __tablename__ = "model_infos"
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(64), nullable=False)
    model_type = db.Column(db.Enum(ModelType), nullable=False)  #
    project_name = db.Column(db.String(128), nullable=True) # 💡 추가: 프로젝트(도메인별 활용, 권한 등)
    #owner = db.Column(db.String(128), default="System")
    owner_id = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=True) # 💡 추가: 모델 소유자
    created_at = db.Column(db.DateTime, default=datetime.now)
    is_deleted = db.Column(db.Boolean, default=False)
    deleted_at = db.Column(db.DateTime, nullable=True)
    is_archived = db.Column(db.Boolean, default=False)
    archived_at = db.Column(db.DateTime, nullable=True)

    owner = db.relationship("User") # 권한 연동을 원하면 back_populates 추가 가능
    training_runs = db.relationship('TrainingRun', back_populates='model_info', lazy='dynamic')
    versions = db.relationship('ModelVersion', back_populates='model_info', lazy=True)

    def soft_delete(self):
        self.is_deleted = True
        self.deleted_at = datetime.now()
    def archive(self):
        self.is_archived = True
        self.archived_at = datetime.now()

class TrainingRun(db.Model):
    __tablename__ = "training_runs"
    id = db.Column(db.Integer, primary_key=True)
    run_name = db.Column(db.String(128), nullable=False)   # 
    model_info_id = db.Column(db.Integer, db.ForeignKey('model_infos.id'), nullable=False)
    dataset_id = db.Column(db.Integer, db.ForeignKey('datasets.id'), nullable=False)
    preprocessing_info_id = db.Column(db.Integer, db.ForeignKey('preprocessing_infos.id'), nullable=True)
    hyperparameters = db.Column(JSON)
    # status 컬럼을 db.Enum으로 변경합니다.
    # Enum 타입의 멤버 값(value)을 DB에 문자열로 저장합니다.
    #status = db.Column(db.Enum(TrainingStatus), 
    #             default=TrainingStatus.STARTED, 
    #             nullable=False)
    #status = db.Column(db.Enum(TrainingStatus, values_callable=lambda x: [e.value for e in x]), 
    #                   default=TrainingStatus.STARTED, 
    #                   nullable=False)
    status = db.Column(SQLAlchemyEnum(TrainingStatus, 
                                     values_callable=lambda x: [e.value for e in x], # DB에 저장된 값이 Enum의 .value라고 가정
                                     name='trainingstatus', 
                                     create_constraint=True,
                                     by_value=True),  # <-- 이 옵션이 핵심입니다!
                       default=TrainingStatus.STARTED.value, # default 값도 .value로 설정
                       nullable=False)          
    created_at = db.Column(db.DateTime, default=datetime.now)   #
    start_time = db.Column(db.DateTime, default=datetime.now)
    end_time = db.Column(db.DateTime, nullable=True)
    code_version = db.Column(db.String(64), nullable=True)
    error_message = db.Column(db.Text, nullable=True) # 💡 추가: 학습 중 오류
    error_type = db.Column(db.String(128), nullable=True)
    is_deleted = db.Column(db.Boolean, default=False)
    deleted_at = db.Column(db.DateTime, nullable=True)

    model_info = db.relationship('ModelInfo', back_populates='training_runs')
    dataset = db.relationship('Dataset', back_populates='training_runs')
    preprocessing_info = db.relationship('PreprocessingInfo', back_populates='training_runs')
    #하나의 TrainingRun은 최대 하나의 ModelVersion을 가진다
    model_version = db.relationship('ModelVersion', back_populates='training_run', uselist=False)

    def soft_delete(self):
        self.is_deleted = True
        self.deleted_at = datetime.now()

class ModelVersion(db.Model):
    __tablename__ = "model_versions"
    id = db.Column(db.Integer, primary_key=True)
    model_info_id = db.Column(db.Integer, db.ForeignKey('model_infos.id'), nullable=False)
    training_run_id = db.Column(db.Integer, db.ForeignKey('training_runs.id'), unique=True, nullable=False)
    version_number = db.Column(db.String(30), nullable=False)
    model_blob = db.Column(db.LargeBinary, nullable=True)
    artifact_url = db.Column(db.String(512), nullable=True) # 💡 추가: 외부저장경로
    primary_metric = db.Column(db.Float, nullable=False)
    metrics = db.Column(JSON)
    created_at = db.Column(db.DateTime, default=datetime.now)
    is_deployed = db.Column(db.Boolean, default=False)
    deployed_at = db.Column(db.DateTime, nullable=True) # 💡 추가
    deployment_url = db.Column(db.String(255), nullable=True) # 💡 추가: 서빙 api/url
    is_archived = db.Column(db.Boolean, default=False)
    archived_at = db.Column(db.DateTime, nullable=True)
    is_deleted = db.Column(db.Boolean, default=False) # 💡 추가
    deleted_at = db.Column(db.DateTime, nullable=True)

    model_info = db.relationship('ModelInfo', back_populates='versions')
    training_run = db.relationship('TrainingRun', back_populates='model_version')
    prediction_results = db.relationship('PredictionResult', back_populates='model_version', lazy=True)

    def soft_delete(self):
        self.is_deleted = True
        self.deleted_at = datetime.now()
    def archive(self):
        self.is_archived = True
        self.archived_at = datetime.now()

class MLResult(db.Model):
    __tablename__ = "ml_results"
    id = db.Column(db.Integer, primary_key=True)
    # 1회 실시
    #training_run_id = db.Column(db.Integer, db.ForeignKey('training_runs.id'), unique=True, nullable=False)
    # 다수 실시 unique=True 삭제
    training_run_id = db.Column(db.Integer, db.ForeignKey('training_runs.id'), nullable=False)
    result_type = db.Column(db.String(64), default='Test_Set')  #
    features_record = db.Column(JSON, nullable=True) 
    target_record = db.Column(JSON, nullable=True) 
    metrics_summary = db.Column(JSON, nullable=False) # DataRequired 였으므로 nullable=False 유지
    created_at = db.Column(db.DateTime, default=datetime.now)
    is_deleted = db.Column(db.Boolean, default=False) # 💡 추가
    deleted_at = db.Column(db.DateTime, nullable=True)
    training_run = db.relationship('TrainingRun', backref='ml_result') # TrainingRun에서 backref 처리 가능

    def soft_delete(self):
        self.is_deleted = True
        self.deleted_at = datetime.now()

class PredictionResult(db.Model):
    __tablename__ = "prediction_results"
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=False)
    service_id = db.Column(db.Integer, db.ForeignKey('services.id'), nullable=False)
    api_key_id = db.Column(db.Integer, db.ForeignKey('api_keys.id'), nullable=True)
    model_version_id = db.Column(db.Integer, db.ForeignKey('model_versions.id'), nullable=False)
    input_data = db.Column(JSON)
    prediction_output = db.Column(JSON)
    is_valid = db.Column(db.Boolean, default=True)
    created_at = db.Column(db.DateTime, default=datetime.now, index=True)
    confirmed_output = db.Column(JSON)
    confirm = db.Column(db.Boolean, default=False)
    confirmed_at = db.Column(db.DateTime, index=True)
    # 💡 추가: 피드백/평가
    feedback = db.Column(db.Text, nullable=True)
    satisfaction_score = db.Column(db.Integer, nullable=True)
    # 💡 추가: 실패/오류 등 상태
    error_message = db.Column(db.Text, nullable=True)
    error_type = db.Column(db.String(128), nullable=True)
    is_deleted = db.Column(db.Boolean, default=False) # 💡 추가
    deleted_at = db.Column(db.DateTime, nullable=True)
    # 💡 추가: 아카이빙
    is_archived = db.Column(db.Boolean, default=False)
    archived_at = db.Column(db.DateTime, nullable=True)

    user = db.relationship("User", back_populates="prediction_results")
    service = db.relationship("Service", back_populates="prediction_results")
    api_key = db.relationship("APIKey", back_populates="prediction_results")
    model_version = db.relationship("ModelVersion", back_populates="prediction_results")
    usage_logs = db.relationship("UsageLog", back_populates="prediction_result")
    monitoring_log = db.relationship("MonitoringLog", back_populates="prediction_result", uselist=False)

    def soft_delete(self):
        self.is_deleted = True
        self.deleted_at = datetime.now()
    def archive(self):
        self.is_archived = True
        self.archived_at = datetime.now()

    def __repr__(self):
        return f'<PredictionResult {self.id}>'

class MonitoringLog(db.Model):
    __tablename__ = "monitoring_logs"
    id = db.Column(db.Integer, primary_key=True)
    prediction_result_id = db.Column(db.Integer, db.ForeignKey('prediction_results.id'), unique=True, nullable=False)
    observed_target = db.Column(JSON, nullable=True)
    drift_score = db.Column(db.Float, nullable=True)
    drift_status = db.Column(db.String(32), default="normal")   # 💡 추가: drift 상태 (normal, warning, critical 등)
    drift_threshold = db.Column(db.Float, nullable=True)        # 💡 추가: 임계치
    latency_ms = db.Column(db.Integer, nullable=True)
    alert_level = db.Column(db.String(32), nullable=True)       # 💡 추가: warning/critical 등
    fail_count = db.Column(db.Integer, default=0)               # 💡 추가: 실패 횟수
    error_message = db.Column(db.Text, nullable=True)           # 💡 추가: 에러 메시지
    error_type = db.Column(db.String(128), nullable=True)       # 💡 추가: 에러 타입
    log_time = db.Column(db.DateTime, default=datetime.now)
    is_deleted = db.Column(db.Boolean, default=False)
    deleted_at = db.Column(db.DateTime, nullable=True)
    # 💡 추가: 아카이빙
    is_archived = db.Column(db.Boolean, default=False)
    archived_at = db.Column(db.DateTime, nullable=True)

    prediction_result = db.relationship("PredictionResult", back_populates="monitoring_log")

    def soft_delete(self):
        self.is_deleted = True
        self.deleted_at = datetime.now()
    def archive(self):
        self.is_archived = True
        self.archived_at = datetime.now()
