from datetime import datetime, date
from flask import Blueprint, render_template, request, redirect, url_for, flash
from app import db
from app.models import Submission, BatchJob
from app.services.classifier import classifier
from app.services.cache import get_cached_prediction, set_cached_prediction
from app.services.scoring import compute_risk_score
from app.services.alert import check_and_create_alert

main_bp = Blueprint('main', __name__)


@main_bp.route('/')
def index():
    stats = Submission.today_stats()

    return render_template('index.html',
                           total_today=stats['total'],
                           sensitive_today=stats['sensitive'],
                           pending_review=stats['pending'],
                           model_ready=classifier.is_ready())


@main_bp.route('/submit', methods=['POST'])
def submit():
    content = request.form.get('content', '').strip()
    source_type = request.form.get('source_type', 'other')

    if not content:
        flash('请输入文本内容', 'danger')
        return redirect(url_for('main.index'))

    if not classifier.is_ready():
        flash('分类模型尚未加载，请先运行 python ml/train.py 训练模型', 'warning')
        return redirect(url_for('main.index'))

    result = compute_risk_score(content)

    submission = Submission(
        content=content,
        source_type=source_type,
        submit_time=datetime.now(),
        prediction=result['prediction'],
        confidence=result['confidence'],
        risk_score=result['risk_score'],
        risk_level=result['risk_level'],
        keyword_hits=result['keyword_hits'],
        status='pending'
    )
    db.session.add(submission)
    db.session.commit()

    check_and_create_alert(submission.id)

    set_cached_prediction(content, result['prediction'], result['confidence'])

    return redirect(url_for('main.result', id=submission.id))


@main_bp.route('/result/<int:id>')
def result(id):
    submission = Submission.query.get_or_404(id)
    return render_template('result.html', submission=submission)


@main_bp.route('/batch')
def batch():
    return render_template('batch.html')
