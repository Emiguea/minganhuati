from datetime import datetime
from functools import wraps
from flask import Blueprint, request, jsonify, session

from app import db
from app.models import (
    Submission, BatchJob, SensitiveWord, WhitelistEntry, Alert, DetectionConfig
)
from app.services.alert import mark_alert_read, get_unread_alert_count

api_bp = Blueprint('api', __name__)


def admin_api_required(f):
    @wraps(f)
    def decorated(*args, **kwargs):
        if not session.get('admin_logged_in'):
            return jsonify({'error': 'unauthorized'}), 401
        return f(*args, **kwargs)
    return decorated


def parse_datatables_params():
    draw = request.args.get('draw', 1, type=int)
    start = request.args.get('start', 0, type=int)
    length = request.args.get('length', 20, type=int)
    search_value = request.args.get('search[value]', '')
    order_column = request.args.get('order[0][column]', 0, type=int)
    order_dir = request.args.get('order[0][dir]', 'desc')
    return draw, start, length, search_value, order_column, order_dir


@api_bp.route('/submissions')
def list_submissions():
    draw, start, length, search_value, order_column, order_dir = parse_datatables_params()

    columns = ['id', 'content', 'source_type', 'prediction', 'confidence',
               'risk_score', 'risk_level', 'created_at']

    query = Submission.query
    records_total = query.count()

    if search_value:
        query = query.filter(Submission.content.like(f'%{search_value}%'))
    records_filtered = query.count()

    if order_column < len(columns):
        col = getattr(Submission, columns[order_column])
        query = query.order_by(col.desc() if order_dir == 'desc' else col.asc())
    else:
        query = query.order_by(Submission.created_at.desc())

    items = query.offset(start).limit(length).all()

    data = []
    for item in items:
        data.append({
            'id': item.id,
            'content': item.content[:50] + ('...' if len(item.content) > 50 else ''),
            'source_type': item.source_type,
            'prediction': item.prediction,
            'confidence': round(item.confidence * 100, 1) if item.confidence else 0,
            'risk_score': round(item.risk_score, 1) if item.risk_score else None,
            'risk_level': item.risk_level,
            'created_at': item.created_at.strftime('%Y-%m-%d %H:%M') if item.created_at else '',
        })

    return jsonify({
        'draw': draw,
        'recordsTotal': records_total,
        'recordsFiltered': records_filtered,
        'data': data,
    })


@api_bp.route('/submissions/batch', methods=['POST'])
def batch_submit():
    data = request.get_json()
    if not data or 'texts' not in data:
        return jsonify({'error': '请提供texts字段'}), 400

    texts = data['texts']
    source_type = data.get('source_type', 'other')

    if not texts or not isinstance(texts, list):
        return jsonify({'error': 'texts必须为非空数组'}), 400

    if len(texts) > 500:
        return jsonify({'error': '单次批量提交不得超过500条'}), 400

    batch = BatchJob(
        total_count=len(texts),
        source_type=source_type,
        submitted_by=session.get('admin_user', 'anonymous'),
    )
    db.session.add(batch)
    db.session.flush()

    for text in texts:
        text = text.strip()
        if not text:
            batch.total_count -= 1
            continue
        submission = Submission(
            content=text,
            source_type=source_type,
            submit_time=datetime.now(),
            batch_id=batch.id,
            status='pending',
        )
        db.session.add(submission)

    db.session.commit()

    from app.tasks.detection import process_batch
    task = process_batch.delay(batch.id)
    batch.celery_task_id = task.id
    db.session.commit()

    return jsonify({
        'batch_id': batch.id,
        'task_id': task.id,
        'total_count': batch.total_count,
    })


@api_bp.route('/batch/<int:batch_id>/status')
def batch_status(batch_id):
    batch = BatchJob.query.get_or_404(batch_id)
    return jsonify({
        'batch_id': batch.id,
        'status': batch.status,
        'total_count': batch.total_count,
        'completed_count': batch.completed_count,
        'created_at': batch.created_at.strftime('%Y-%m-%d %H:%M') if batch.created_at else '',
        'completed_at': batch.completed_at.strftime('%Y-%m-%d %H:%M') if batch.completed_at else None,
    })


@api_bp.route('/admin/pending')
@admin_api_required
def admin_pending():
    draw, start, length, search_value, order_column, order_dir = parse_datatables_params()

    columns = ['id', 'content', 'source_type', 'prediction', 'confidence',
               'risk_score', 'risk_level', 'is_priority', 'created_at']

    query = Submission.query.filter_by(status='pending')
    records_total = query.count()

    if search_value:
        query = query.filter(Submission.content.like(f'%{search_value}%'))
    records_filtered = query.count()

    if order_column < len(columns):
        col = getattr(Submission, columns[order_column], None)
        if col is not None:
            query = query.order_by(col.desc() if order_dir == 'desc' else col.asc())
    else:
        query = query.order_by(Submission.is_priority.desc(), Submission.risk_score.desc())

    items = query.offset(start).limit(length).all()

    data = []
    for item in items:
        data.append({
            'id': item.id,
            'content': item.content[:40] + ('...' if len(item.content) > 40 else ''),
            'source_type': item.source_type,
            'prediction': item.prediction,
            'confidence': round(item.confidence * 100, 1) if item.confidence else 0,
            'risk_score': round(item.risk_score, 1) if item.risk_score else None,
            'risk_level': item.risk_level,
            'is_priority': item.is_priority,
            'created_at': item.created_at.strftime('%Y-%m-%d %H:%M') if item.created_at else '',
        })

    return jsonify({
        'draw': draw,
        'recordsTotal': records_total,
        'recordsFiltered': records_filtered,
        'data': data,
    })


@api_bp.route('/admin/keywords', methods=['GET'])
@admin_api_required
def list_keywords():
    draw, start, length, search_value, order_column, order_dir = parse_datatables_params()

    columns = ['id', 'word', 'category', 'weight', 'is_active', 'created_at']

    query = SensitiveWord.query
    records_total = query.count()

    if search_value:
        query = query.filter(
            db.or_(
                SensitiveWord.word.like(f'%{search_value}%'),
                SensitiveWord.category.like(f'%{search_value}%')
            )
        )
    records_filtered = query.count()

    if order_column < len(columns):
        col = getattr(SensitiveWord, columns[order_column], None)
        if col is not None:
            query = query.order_by(col.desc() if order_dir == 'desc' else col.asc())

    items = query.offset(start).limit(length).all()

    data = []
    for item in items:
        data.append({
            'id': item.id,
            'word': item.word,
            'category': item.category,
            'weight': item.weight,
            'is_active': item.is_active,
            'created_by': item.created_by,
            'created_at': item.created_at.strftime('%Y-%m-%d %H:%M') if item.created_at else '',
        })

    return jsonify({
        'draw': draw,
        'recordsTotal': records_total,
        'recordsFiltered': records_filtered,
        'data': data,
    })


@api_bp.route('/admin/keywords', methods=['POST'])
@admin_api_required
def create_keyword():
    data = request.get_json()
    word = data.get('word', '').strip()
    if not word:
        return jsonify({'error': '关键词不能为空'}), 400

    existing = SensitiveWord.query.filter_by(word=word).first()
    if existing:
        return jsonify({'error': '关键词已存在'}), 400

    entry = SensitiveWord(
        word=word,
        category=data.get('category', 'general'),
        weight=float(data.get('weight', 5.0)),
        is_active=data.get('is_active', True),
        created_by=session.get('admin_user', 'admin'),
    )
    db.session.add(entry)
    db.session.commit()

    return jsonify({'id': entry.id, 'message': '添加成功'})


@api_bp.route('/admin/keywords/<int:id>', methods=['PUT'])
@admin_api_required
def update_keyword(id):
    entry = SensitiveWord.query.get_or_404(id)
    data = request.get_json()

    if 'word' in data:
        entry.word = data['word'].strip()
    if 'category' in data:
        entry.category = data['category']
    if 'weight' in data:
        entry.weight = float(data['weight'])
    if 'is_active' in data:
        entry.is_active = bool(data['is_active'])

    db.session.commit()
    return jsonify({'message': '更新成功'})


@api_bp.route('/admin/keywords/<int:id>', methods=['DELETE'])
@admin_api_required
def delete_keyword(id):
    entry = SensitiveWord.query.get_or_404(id)
    db.session.delete(entry)
    db.session.commit()
    return jsonify({'message': '删除成功'})


@api_bp.route('/admin/whitelist', methods=['GET'])
@admin_api_required
def list_whitelist():
    draw, start, length, search_value, order_column, order_dir = parse_datatables_params()

    columns = ['id', 'pattern', 'pattern_type', 'reason', 'is_active', 'created_at']

    query = WhitelistEntry.query
    records_total = query.count()

    if search_value:
        query = query.filter(
            db.or_(
                WhitelistEntry.pattern.like(f'%{search_value}%'),
                WhitelistEntry.reason.like(f'%{search_value}%')
            )
        )
    records_filtered = query.count()

    if order_column < len(columns):
        col = getattr(WhitelistEntry, columns[order_column], None)
        if col is not None:
            query = query.order_by(col.desc() if order_dir == 'desc' else col.asc())

    items = query.offset(start).limit(length).all()

    data = []
    for item in items:
        data.append({
            'id': item.id,
            'pattern': item.pattern,
            'pattern_type': item.pattern_type,
            'reason': item.reason,
            'is_active': item.is_active,
            'created_by': item.created_by,
            'created_at': item.created_at.strftime('%Y-%m-%d %H:%M') if item.created_at else '',
        })

    return jsonify({
        'draw': draw,
        'recordsTotal': records_total,
        'recordsFiltered': records_filtered,
        'data': data,
    })


@api_bp.route('/admin/whitelist', methods=['POST'])
@admin_api_required
def create_whitelist():
    data = request.get_json()
    pattern = data.get('pattern', '').strip()
    if not pattern:
        return jsonify({'error': '模式不能为空'}), 400

    entry = WhitelistEntry(
        pattern=pattern,
        pattern_type=data.get('pattern_type', 'exact'),
        reason=data.get('reason', ''),
        is_active=data.get('is_active', True),
        created_by=session.get('admin_user', 'admin'),
    )
    db.session.add(entry)
    db.session.commit()

    return jsonify({'id': entry.id, 'message': '添加成功'})


@api_bp.route('/admin/whitelist/<int:id>', methods=['PUT'])
@admin_api_required
def update_whitelist(id):
    entry = WhitelistEntry.query.get_or_404(id)
    data = request.get_json()

    if 'pattern' in data:
        entry.pattern = data['pattern'].strip()
    if 'pattern_type' in data:
        entry.pattern_type = data['pattern_type']
    if 'reason' in data:
        entry.reason = data['reason']
    if 'is_active' in data:
        entry.is_active = bool(data['is_active'])

    db.session.commit()
    return jsonify({'message': '更新成功'})


@api_bp.route('/admin/whitelist/<int:id>', methods=['DELETE'])
@admin_api_required
def delete_whitelist(id):
    entry = WhitelistEntry.query.get_or_404(id)
    db.session.delete(entry)
    db.session.commit()
    return jsonify({'message': '删除成功'})


@api_bp.route('/admin/alerts')
@admin_api_required
def list_alerts():
    draw, start, length, search_value, order_column, order_dir = parse_datatables_params()

    columns = ['id', 'submission_id', 'risk_score', 'risk_level', 'message', 'is_read', 'created_at']

    query = Alert.query
    records_total = query.count()

    if search_value:
        query = query.filter(Alert.message.like(f'%{search_value}%'))
    records_filtered = query.count()

    if order_column < len(columns):
        col = getattr(Alert, columns[order_column], None)
        if col is not None:
            query = query.order_by(col.desc() if order_dir == 'desc' else col.asc())
    else:
        query = query.order_by(Alert.is_read.asc(), Alert.created_at.desc())

    items = query.offset(start).limit(length).all()

    data = []
    for item in items:
        data.append({
            'id': item.id,
            'submission_id': item.submission_id,
            'risk_score': round(item.risk_score, 1) if item.risk_score else None,
            'risk_level': item.risk_level,
            'message': item.message,
            'is_read': item.is_read,
            'created_at': item.created_at.strftime('%Y-%m-%d %H:%M') if item.created_at else '',
        })

    return jsonify({
        'draw': draw,
        'recordsTotal': records_total,
        'recordsFiltered': records_filtered,
        'data': data,
    })


@api_bp.route('/admin/alerts/<int:id>/read', methods=['POST'])
@admin_api_required
def mark_alert_as_read(id):
    alert = mark_alert_read(id, read_by=session.get('admin_user'))
    if alert:
        return jsonify({'message': '已标记为已读'})
    return jsonify({'error': '预警不存在'}), 404


@api_bp.route('/admin/alerts/unread-count')
@admin_api_required
def unread_alert_count():
    count = get_unread_alert_count()
    return jsonify({'count': count})


@api_bp.route('/admin/config', methods=['GET'])
@admin_api_required
def get_config():
    configs = DetectionConfig.query.all()
    data = {}
    for c in configs:
        data[c.config_key] = {
            'value': c.config_value,
            'description': c.description,
        }
    return jsonify(data)


@api_bp.route('/admin/config', methods=['PUT'])
@admin_api_required
def update_config():
    data = request.get_json()
    updated_by = session.get('admin_user', 'admin')

    for key, value in data.items():
        DetectionConfig.set_value(key, value, updated_by=updated_by)

    return jsonify({'message': '配置已更新'})
