from datetime import datetime, date
from app import db


class Submission(db.Model):
    __tablename__ = 'submissions'

    id = db.Column(db.Integer, primary_key=True, autoincrement=True)
    content = db.Column(db.Text, nullable=False)
    source_type = db.Column(db.String(50), nullable=False, default='other')
    submit_time = db.Column(db.DateTime, nullable=False, default=datetime.now)
    prediction = db.Column(db.String(20))
    confidence = db.Column(db.Float)
    status = db.Column(db.Enum('pending', 'reviewed'), default='pending')
    sensitivity_level = db.Column(db.Integer)
    reviewed_by = db.Column(db.String(50))
    reviewed_at = db.Column(db.DateTime)
    created_at = db.Column(db.DateTime, default=datetime.now)

    risk_score = db.Column(db.Float)
    risk_level = db.Column(db.Enum('low', 'medium', 'high', 'critical'))
    batch_id = db.Column(db.Integer, db.ForeignKey('batch_jobs.id'), nullable=True)
    keyword_hits = db.Column(db.JSON)
    is_priority = db.Column(db.Boolean, default=False)
    alert_sent = db.Column(db.Boolean, default=False)

    batch = db.relationship('BatchJob', backref='submissions')

    @classmethod
    def today_stats(cls):
        today_start = datetime.combine(date.today(), datetime.min.time())
        total = cls.query.filter(cls.created_at >= today_start).count()
        sensitive = cls.query.filter(
            cls.created_at >= today_start,
            cls.prediction == 'sensitive'
        ).count()
        pending = cls.query.filter_by(status='pending').count()
        return {'total': total, 'sensitive': sensitive, 'pending': pending}


class BatchJob(db.Model):
    __tablename__ = 'batch_jobs'

    id = db.Column(db.Integer, primary_key=True, autoincrement=True)
    total_count = db.Column(db.Integer, nullable=False, default=0)
    completed_count = db.Column(db.Integer, nullable=False, default=0)
    status = db.Column(db.Enum('pending', 'processing', 'completed', 'failed'), default='pending')
    source_type = db.Column(db.String(50), default='other')
    submitted_by = db.Column(db.String(50))
    celery_task_id = db.Column(db.String(200))
    created_at = db.Column(db.DateTime, default=datetime.now)
    completed_at = db.Column(db.DateTime)


class SensitiveWord(db.Model):
    __tablename__ = 'sensitive_words'

    id = db.Column(db.Integer, primary_key=True, autoincrement=True)
    word = db.Column(db.String(100), nullable=False, unique=True)
    category = db.Column(db.String(50), nullable=False, default='general')
    weight = db.Column(db.Float, nullable=False, default=5.0)
    is_active = db.Column(db.Boolean, default=True)
    created_by = db.Column(db.String(50))
    created_at = db.Column(db.DateTime, default=datetime.now)
    updated_at = db.Column(db.DateTime, default=datetime.now, onupdate=datetime.now)


class WhitelistEntry(db.Model):
    __tablename__ = 'whitelist'

    id = db.Column(db.Integer, primary_key=True, autoincrement=True)
    pattern = db.Column(db.String(200), nullable=False)
    pattern_type = db.Column(db.Enum('exact', 'contains', 'regex'), default='exact')
    reason = db.Column(db.String(200))
    is_active = db.Column(db.Boolean, default=True)
    created_by = db.Column(db.String(50))
    created_at = db.Column(db.DateTime, default=datetime.now)
    updated_at = db.Column(db.DateTime, default=datetime.now, onupdate=datetime.now)


class Alert(db.Model):
    __tablename__ = 'alerts'

    id = db.Column(db.Integer, primary_key=True, autoincrement=True)
    submission_id = db.Column(db.Integer, db.ForeignKey('submissions.id'), nullable=False)
    alert_type = db.Column(db.Enum('auto', 'manual'), default='auto')
    risk_score = db.Column(db.Float)
    risk_level = db.Column(db.String(20))
    message = db.Column(db.Text)
    is_read = db.Column(db.Boolean, default=False)
    created_at = db.Column(db.DateTime, default=datetime.now)
    read_by = db.Column(db.String(50))
    read_at = db.Column(db.DateTime)

    submission = db.relationship('Submission', backref='alerts')


class DetectionConfig(db.Model):
    __tablename__ = 'detection_config'

    id = db.Column(db.Integer, primary_key=True, autoincrement=True)
    config_key = db.Column(db.String(50), unique=True, nullable=False)
    config_value = db.Column(db.Text, nullable=False)
    description = db.Column(db.String(200))
    updated_by = db.Column(db.String(50))
    updated_at = db.Column(db.DateTime, default=datetime.now, onupdate=datetime.now)

    @classmethod
    def get_value(cls, key, default=None):
        entry = cls.query.filter_by(config_key=key).first()
        if entry:
            return entry.config_value
        return default

    @classmethod
    def set_value(cls, key, value, description=None, updated_by=None):
        from app import db as _db
        entry = cls.query.filter_by(config_key=key).first()
        if entry:
            entry.config_value = str(value)
            if description:
                entry.description = description
            if updated_by:
                entry.updated_by = updated_by
        else:
            entry = cls(
                config_key=key,
                config_value=str(value),
                description=description or '',
                updated_by=updated_by
            )
            _db.session.add(entry)
        _db.session.commit()
