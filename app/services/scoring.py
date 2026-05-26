import re
import jieba
from app.models import SensitiveWord, DetectionConfig
from app.services.classifier import classifier
from app.services.whitelist import filter_whitelist


NEGATION_WORDS = ['不是', '并非', '没有', '不会', '未曾', '不存在', '并不', '绝非']
INTENSITY_WORDS = ['极其', '非常', '严重', '极度', '高度', '特别', '十分', '格外']


def get_scoring_weights():
    try:
        w1 = float(DetectionConfig.get_value('weight_keyword', '0.35'))
        w2 = float(DetectionConfig.get_value('weight_ml', '0.40'))
        w3 = float(DetectionConfig.get_value('weight_context', '0.25'))
    except (TypeError, ValueError):
        w1, w2, w3 = 0.35, 0.40, 0.25
    return w1, w2, w3


def compute_keyword_score(text):
    words = list(jieba.cut(text))
    total_words = len(words) if words else 1

    sensitive_words = SensitiveWord.query.filter_by(is_active=True).all()
    keyword_dict = {sw.word: sw for sw in sensitive_words}

    matched = []
    for i, w in enumerate(words):
        if w in keyword_dict:
            sw = keyword_dict[w]
            matched.append({
                'word': w,
                'weight': sw.weight,
                'category': sw.category,
                'position': i
            })

    matched = filter_whitelist(matched)

    if not matched:
        return 0.0, matched

    total_weight = sum(m['weight'] * 10 for m in matched)
    density = len(matched) / total_words
    score = min(100.0, total_weight * (1 + density))

    return score, matched


def compute_ml_score(text):
    if not classifier.is_ready():
        return 50.0, 'unknown', 0.5

    label, confidence = classifier.predict(text)
    if label == 'sensitive':
        ml_score = confidence * 100
    else:
        ml_score = (1 - confidence) * 100

    return ml_score, label, confidence


def compute_context_score(text, matched_keywords):
    score = 50.0

    if not matched_keywords:
        return max(0, min(100, score))

    keyword_positions = {m['word']: m['position'] for m in matched_keywords}

    for kw, pos in keyword_positions.items():
        prefix = text[:text.find(kw)] if kw in text else ''
        tail = prefix[-10:] if len(prefix) > 10 else prefix
        for neg in NEGATION_WORDS:
            if neg in tail:
                score -= 12
                break

    chinese_quotes = re.findall(r'[""「」『』【】]', text)
    if chinese_quotes:
        quoted_sections = re.findall(r'["“「『【](.*?)["”」』】]', text)
        for section in quoted_sections:
            for kw in keyword_positions:
                if kw in section:
                    score -= 8

    for intensifier in INTENSITY_WORDS:
        if intensifier in text:
            for kw in keyword_positions:
                kw_idx = text.find(kw)
                int_idx = text.find(intensifier)
                if abs(kw_idx - int_idx) < 10:
                    score += 10
                    break

    word_counts = {}
    for m in matched_keywords:
        word_counts[m['word']] = word_counts.get(m['word'], 0) + 1
    for count in word_counts.values():
        if count > 1:
            score += (count - 1) * 5

    return max(0.0, min(100.0, score))


def compute_risk_score(text):
    w1, w2, w3 = get_scoring_weights()

    keyword_score, matched = compute_keyword_score(text)
    ml_score, label, confidence = compute_ml_score(text)
    context_score = compute_context_score(text, matched)

    risk_score = w1 * keyword_score + w2 * ml_score + w3 * context_score

    if risk_score <= 25:
        risk_level = 'low'
    elif risk_score <= 50:
        risk_level = 'medium'
    elif risk_score <= 75:
        risk_level = 'high'
    else:
        risk_level = 'critical'

    return {
        'risk_score': round(risk_score, 2),
        'risk_level': risk_level,
        'prediction': label,
        'confidence': confidence,
        'keyword_hits': matched,
        'details': {
            'keyword_score': round(keyword_score, 2),
            'ml_score': round(ml_score, 2),
            'context_score': round(context_score, 2),
        }
    }
