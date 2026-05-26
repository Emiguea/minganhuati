import logging
from datetime import datetime
from app.celery_app import celery
from app import db
from app.models import Submission, BatchJob
from app.services.scoring import compute_risk_score
from app.services.alert import check_and_create_alert

logger = logging.getLogger(__name__)

BATCH_CHUNK_SIZE = 30


@celery.task(bind=True)
def process_single_text(self, submission_id):
    submission = Submission.query.get(submission_id)
    if not submission:
        return {'error': 'submission not found'}

    result = compute_risk_score(submission.content)

    submission.prediction = result['prediction']
    submission.confidence = result['confidence']
    submission.risk_score = result['risk_score']
    submission.risk_level = result['risk_level']
    submission.keyword_hits = result['keyword_hits']
    db.session.commit()

    check_and_create_alert(submission.id)

    return {
        'submission_id': submission.id,
        'risk_score': result['risk_score'],
        'risk_level': result['risk_level'],
    }


@celery.task(bind=True)
def process_batch(self, batch_id):
    batch = BatchJob.query.get(batch_id)
    if not batch:
        return {'error': 'batch not found'}

    batch.status = 'processing'
    db.session.commit()

    submissions = Submission.query.filter_by(batch_id=batch_id).all()
    total = len(submissions)
    errors = []
    committed_count = 0
    alert_queue = []

    for chunk_start in range(0, total, BATCH_CHUNK_SIZE):
        chunk = submissions[chunk_start:chunk_start + BATCH_CHUNK_SIZE]
        chunk_succeeded_ids = []

        for submission in chunk:
            try:
                result = compute_risk_score(submission.content)
                submission.prediction = result['prediction']
                submission.confidence = result['confidence']
                submission.risk_score = result['risk_score']
                submission.risk_level = result['risk_level']
                submission.keyword_hits = result['keyword_hits']
                chunk_succeeded_ids.append(submission.id)
            except Exception as e:
                logger.error('批量检测失败 submission_id=%d: %s', submission.id, e, exc_info=True)
                errors.append({
                    'submission_id': submission.id,
                    'content_preview': submission.content[:50],
                    'error': str(e),
                })
                db.session.expunge(submission)

        batch.completed_count = committed_count + len(chunk_succeeded_ids)

        try:
            db.session.commit()
        except Exception as e:
            db.session.rollback()
            logger.error('批量检测chunk提交失败 batch_id=%d chunk_start=%d: %s', batch_id, chunk_start, e)
            for sub in chunk:
                if sub.id not in [err['submission_id'] for err in errors]:
                    errors.append({
                        'submission_id': sub.id,
                        'content_preview': sub.content[:50],
                        'error': f'数据库提交失败: {e}',
                    })
            chunk_succeeded_ids = []
            continue

        committed_count += len(chunk_succeeded_ids)
        alert_queue.extend(chunk_succeeded_ids)

        self.update_state(state='PROGRESS', meta={
            'current': committed_count,
            'total': batch.total_count,
            'failed': len(errors),
        })

    for sid in alert_queue:
        try:
            check_and_create_alert(sid)
        except Exception as e:
            logger.warning('预警创建失败 submission_id=%d: %s', sid, e)

    batch.completed_count = committed_count
    batch.status = 'completed'
    batch.completed_at = datetime.now()
    db.session.commit()

    return {
        'batch_id': batch_id,
        'total': batch.total_count,
        'committed': committed_count,
        'failed_count': len(errors),
        'errors': errors[:100],
        'status': 'completed',
    }
