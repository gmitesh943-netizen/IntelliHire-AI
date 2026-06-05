import os
import sys
from flask import Flask

# Add project root to sys.path
PROJECT_ROOT = os.path.abspath('e:/IntelliHire-AI')
sys.path.append(PROJECT_ROOT)

from config import Config
from database.db import init_database
from database.upgrade_schema import upgrade_resume_parsing_columns

app = Flask(__name__)
app.config.from_object(Config)

# Initialize DB without creating tables or seeding
init_database(app, create_tables=False, seed=False)

# Apply upgrades
upgrade_resume_parsing_columns(app)
print('Database schema upgrade completed.')
