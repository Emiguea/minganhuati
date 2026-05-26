import os
import jieba
import joblib
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.naive_bayes import MultinomialNB
from sklearn.pipeline import Pipeline

MODEL_PATH = os.path.join(os.path.dirname(os.path.dirname(__file__)), 'ml', 'model.pkl')


def tokenize(text):
    return ' '.join(jieba.cut(text))


class TextClassifier:
    def __init__(self):
        self.model = None
        self.load_model()

    def load_model(self):
        if os.path.exists(MODEL_PATH):
            try:
                self.model = joblib.load(MODEL_PATH)
            except Exception as e:
                self.model = None
                self._load_error = str(e)

    def is_ready(self):
        return self.model is not None

    def predict(self, text):
        if self.model is None:
            return 'unknown', 0.0
        tokenized = tokenize(text)
        label = self.model.predict([tokenized])[0]
        proba = self.model.predict_proba([tokenized])
        confidence = float(max(proba[0]))
        return label, confidence


classifier = TextClassifier()
