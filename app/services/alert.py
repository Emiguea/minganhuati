from datetime import datetime
from app import db
from app.models import Alert, Submission, DetectionConfig


def get_alert_threshold():
    try:
        return float(DetectionConfig.get_value('alert_threshold', '70'))
    except (TypeError, ValueError):
        return 70.0


def get_priority_threshold():
    try:
        return float(DetectionConfig.get_value('priority_threshold', '80'))
    except (TypeError, ValueError):
        return 80.0


def check_and_create_alert(submission_id):
    submission = Submission.query.get(submission_id)
    if not submission or submission.risk_score is None:
        return None

    alert_threshold = get_alert_threshold()
    priority_threshold = get_priority_threshold()

    if submission.risk_score >= alert_threshold:
        if submission.risk_score >= priority_threshold:
            submission.is_priority = True

        alert = Alert(
            submission_id=submission.id,
            alert_type='auto',
            risk_score=submission.risk_score,
            risk_level=submission.risk_level,
            message=f'检测到高风险内容 (评分: {submission.risk_score:.1f}, 等级: {submission.risk_level})',
        )
        db.session.add(alert)
        submission.alert_sent = True
        db.session.commit()
        return alert

    return None


def get_unread_alert_count():
    return Alert.query.filter_by(is_read=False).count()


def mark_alert_read(alert_id, read_by=None):
    alert = Alert.query.get(alert_id)
    if alert and not alert.is_read:
        alert.is_read = True
        alert.read_by = read_by
        alert.read_at = datetime.now()
        db.session.commit()
    return alert
