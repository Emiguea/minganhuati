import re
from app.models import WhitelistEntry


def check_whitelist(word):
    entries = WhitelistEntry.query.filter_by(is_active=True).all()
    for entry in entries:
        if entry.pattern_type == 'exact' and word == entry.pattern:
            return True
        elif entry.pattern_type == 'contains' and entry.pattern in word:
            return True
        elif entry.pattern_type == 'regex':
            try:
                if re.search(entry.pattern, word):
                    return True
            except re.error:
                continue
    return False


def filter_whitelist(matched_words):
    return [w for w in matched_words if not check_whitelist(w['word'])]
