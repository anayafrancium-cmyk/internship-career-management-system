"""Settings for running the test-suite without Oracle:
    python manage.py test --settings=internship_system.settings_test
"""
from .settings import *  # noqa

DATABASES = {'default': {'ENGINE': 'django.db.backends.sqlite3', 'NAME': ':memory:'}}

# Historical migrations 0005/0006 contain Oracle-specific raw SQL; build test tables from models.
MIGRATION_MODULES = {'portal': None}
