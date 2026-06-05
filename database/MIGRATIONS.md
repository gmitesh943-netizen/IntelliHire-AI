# Database Migrations (Flask-Migrate)

## First-time setup

```powershell
cd e:\IntelliHire-AI
.\venv\Scripts\activate
$env:FLASK_APP = "app.py"

# Initialize migration repository (once — already done if migrations/ exists)
flask db init

# Generate migration from models
flask db migrate -m "Initial schema"

# Apply to MySQL or SQLite
flask db upgrade
```

## Common commands

| Command | Description |
|---------|-------------|
| `flask db migrate -m "message"` | Autogenerate migration from model changes |
| `flask db upgrade` | Apply pending migrations |
| `flask db downgrade` | Revert last migration |
| `flask db current` | Show current revision |
| `flask db history` | List migration history |

## Test connection

```powershell
python -m database.init_db test
```
