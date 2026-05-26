import os
import sys
import csv
import jieba
import joblib
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.naive_bayes import MultinomialNB
from sklearn.pipeline import Pipeline

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DATA_PATH = os.path.join(BASE_DIR, 'data', 'sample_data.csv')
MODEL_PATH = os.path.join(BASE_DIR, 'model.pkl')


def tokenize(text):
    return ' '.join(jieba.cut(text))


def load_data():
    texts, labels = [], []
    with open(DATA_PATH, 'r', encoding='utf-8') as f:
        reader = csv.DictReader(f)
        for row in reader:
            texts.append(tokenize(row['text']))
            labels.append(row['label'])
    return texts, labels


def train():
    print("加载训练数据...")
    texts, labels = load_data()
    print(f"样本数量: {len(texts)} (敏感: {labels.count('sensitive')}, 正常: {labels.count('normal')})")

    pipeline = Pipeline([
        ('tfidf', TfidfVectorizer(max_features=5000)),
        ('clf', MultinomialNB(alpha=1.0))
    ])

    print("开始训练模型...")
    pipeline.fit(texts, labels)

    joblib.dump(pipeline, MODEL_PATH)
    print(f"模型已保存至: {MODEL_PATH}")


if __name__ == '__main__':
    train()
