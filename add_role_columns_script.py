import os, sys
sys.path.append('e:/IntelliHire-AI')

from database.db import init_database, db
from sqlalchemy import inspect, text

def add_missing_columns():
    # Ensure DB connection is initialized (creates tables if missing, but we don't want to recreate)
    init_database(create_tables=False)
    engine = db.engine
    inspector = inspect(engine)
    columns = [c['name'] for c in inspector.get_columns('candidate_scores')]
    # Add predicted_role column if absent
    if 'predicted_role' not in columns:
        engine.execute(text('ALTER TABLE candidate_scores ADD COLUMN predicted_role VARCHAR(50)'))
        print('Added predicted_role column')
    else:
        print('predicted_role already exists')
    # Add role_confidence column if absent
    if 'role_confidence' not in columns:
        engine.execute(text('ALTER TABLE candidate_scores ADD COLUMN role_confidence FLOAT DEFAULT 0.0'))
        print('Added role_confidence column')
    else:
        print('role_confidence already exists')

if __name__ == '__main__':
    add_missing_columns()
