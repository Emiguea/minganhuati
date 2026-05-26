from datetime import datetime
from functools import wraps
from flask import Blueprint, render_template, request, redirect, url_for, flash, session, current_app

from app import db
from app.models import Submission

admin_bp = Blueprint('admin', __name__)


def login_required(f):
    @wraps(f)
    def decorated(*args, **kwargs):
        if not session.get('admin_logged_in'):
            flash('请先登录管理后台', 'warning')
            return redirect(url_for('admin.login'))
        return f(*args, **kwargs)
    return decorated


@admin_bp.route('/login', methods=['GET', 'POST'])
def login():
    if request.method == 'POST':
        username = request.form.get('username', '')
        password = request.form.get('password', '')

        if (username == current_app.config['ADMIN_USERNAME'] and
                password == current_app.config['ADMIN_PASSWORD']):
            session['admin_logged_in'] = True
            session['admin_user'] = username
            flash('登录成功', 'success')
            return redirect(url_for('admin.dashboard'))

        flash('用户名或密码错误', 'danger')

    return render_template('admin/login.html')


@admin_bp.route('/logout')
def logout():
    session.pop('admin_logged_in', None)
    session.pop('admin_user', None)
    flash('已退出登录', 'info')
    return redirect(url_for('main.index'))


@admin_bp.route('/')
@login_required
def dashboard():
    total_submissions = Submission.query.count()
    reviewed_count = Submission.query.filter_by(status='reviewed').count()
    priority_count = Submission.query.filter_by(is_priority=True, status='pending').count()

    return render_template('admin/dashboard.html',
                           total_submissions=total_submissions,
                           reviewed_count=reviewed_count,
                           priority_count=priority_count)


@admin_bp.route('/review/<int:id>', methods=['GET', 'POST'])
@login_required
def review(id):
    submission = Submission.query.get_or_404(id)

    if request.method == 'POST':
        sensitivity_level = request.form.get('sensitivity_level', type=int)
        reviewed_by = session.get('admin_user', 'admin')

        if sensitivity_level is None or not (0 <= sensitivity_level <= 5):
            flash('请选择有效的敏感等级 (0-5)', 'danger')
            return redirect(url_for('admin.review', id=id))

        submission.sensitivity_level = sensitivity_level
        submission.reviewed_by = reviewed_by
        submission.reviewed_at = datetime.now()
        submission.status = 'reviewed'
        db.session.commit()

        flash('审核完成，已入库', 'success')
        return redirect(url_for('admin.dashboard'))

    return render_template('admin/review.html', submission=submission)


@admin_bp.route('/keywords')
@login_required
def keywords():
    return render_template('admin/keywords.html')


@admin_bp.route('/whitelist')
@login_required
def whitelist():
    return render_template('admin/whitelist.html')


@admin_bp.route('/alerts')
@login_required
def alerts():
    return render_template('admin/alerts.html')


@admin_bp.route('/config')
@login_required
def config():
    return render_template('admin/config.html')
