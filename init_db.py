from app import create_app, db
from app.models import DetectionConfig


def init_database():
    app = create_app()
    with app.app_context():
        db.create_all()

        defaults = [
            ('alert_threshold', '70', '预警触发阈值(0-100)'),
            ('priority_threshold', '80', '优先审核阈值(0-100)'),
            ('weight_keyword', '0.35', '关键词评分权重'),
            ('weight_ml', '0.40', 'ML模型评分权重'),
            ('weight_context', '0.25', '上下文分析权重'),
        ]
        for key, value, desc in defaults:
            existing = DetectionConfig.query.filter_by(config_key=key).first()
            if not existing:
                db.session.add(DetectionConfig(
                    config_key=key, config_value=value, description=desc, updated_by='system'
                ))
        db.session.commit()

        print("数据库表创建成功，默认配置已写入！")


if __name__ == '__main__':
    init_database()
