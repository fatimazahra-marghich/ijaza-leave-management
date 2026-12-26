"""Réglages des tests : SQLite en mémoire, aucune clé réelle, ni .env ni PostgreSQL requis."""
import os

# Définies avant l'import : load_dotenv ne remplace pas une variable déjà présente.
os.environ['DJANGO_SECRET_KEY'] = 'cle-de-test-sans-valeur-0123456789abcdef'
os.environ['DB_PASSWORD'] = 'test'
os.environ['GROQ_API_KEY'] = ''

from .settings import *  # noqa: E402,F401,F403

DATABASES = {'default': {'ENGINE': 'django.db.backends.sqlite3', 'NAME': ':memory:'}}
PASSWORD_HASHERS = ['django.contrib.auth.hashers.MD5PasswordHasher']
GROQ_MODEL = 'modele-de-test'
ASSISTANT_SCORE_THRESHOLD = 0.82
ASSISTANT_TOP_K = 4
