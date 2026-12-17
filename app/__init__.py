
from flask import Flask
from flask_sqlalchemy import SQLAlchemy
from flask_login import LoginManager
from dotenv import load_dotenv
from urllib.parse import quote_plus
import os

load_dotenv()

db = SQLAlchemy()
login_manager = LoginManager()


def _migrate_member_columns():
    """Add new member columns if they don't exist."""

    from sqlalchemy import text, inspect

    inspector = inspect(db.engine)

    if 'members' not in inspector.get_table_names():
        return

    existing = {
        col['name']
        for col in inspector.get_columns('members')
    }

    new_cols = {
        'updated_by': 'INTEGER',
        'inactive_date': 'TIMESTAMP',
        'deleted_date': 'TIMESTAMP',
        'deleted_by': 'INTEGER',
    }

    with db.engine.begin() as conn:
        for col, col_type in new_cols.items():
            if col not in existing:
                try:
                    conn.execute(
                        text(
                            f'''
                            ALTER TABLE members
                            ADD COLUMN IF NOT EXISTS {col} {col_type}
                            '''
                        )
                    )
                except Exception as e:
                    print(f'Member migration error: {e}')


def _migrate_user_columns():
    """Add new user columns if they don't exist."""

    from sqlalchemy import text, inspect

    inspector = inspect(db.engine)

    if 'users' not in inspector.get_table_names():
        return

    existing = {
        col['name']
        for col in inspector.get_columns('users')
    }

    new_cols = {
        'failed_login_attempts': 'INTEGER DEFAULT 0',
        'account_locked_until': 'TIMESTAMP',
    }

    with db.engine.begin() as conn:
        for col, col_type in new_cols.items():
            if col not in existing:
                try:
                    conn.execute(
                        text(
                            f'''
                            ALTER TABLE users
                            ADD COLUMN IF NOT EXISTS {col} {col_type}
                            '''
                        )
                    )
                except Exception as e:
                    print(f'User migration error: {e}')


def get_database_uri():

    database_url = os.environ.get('DATABASE_URL')

    if database_url:

        database_url = database_url.strip()

        if database_url.startswith("postgres://"):
            database_url = database_url.replace(
                "postgres://", "postgresql+psycopg2://", 1
            )
        elif database_url.startswith("postgresql://"):
            database_url = database_url.replace(
                "postgresql://", "postgresql+psycopg2://", 1
            )
        elif database_url.startswith("postgresql+psycopg://"):
            database_url = database_url.replace(
                "postgresql+psycopg://", "postgresql+psycopg2://", 1
            )
        return database_url

    user = os.environ.get('DB_USER', 'postgres')
    password = os.environ.get('DB_PASSWORD', '')
    host = os.environ.get('DB_HOST', 'localhost')
    port = os.environ.get('DB_PORT', '5432')
    name = os.environ.get('DB_NAME', 'heartfulness')

    encoded_password = quote_plus(password)

    return (
        f'postgresql://{user}:{encoded_password}@{host}:{port}/{name}'
    )


def create_app():

    app = Flask(
        __name__,
        template_folder='templates',
        static_folder='static'
    )

    # --------------------------------------------------
    # BASIC CONFIGURATION
    # --------------------------------------------------

    app.config['SECRET_KEY'] = os.environ.get(
        'SECRET_KEY',
        'heartfulness-ngo-secret-key-2024'
    )

    app.config['SQLALCHEMY_DATABASE_URI'] = get_database_uri()

    app.config['SQLALCHEMY_TRACK_MODIFICATIONS'] = False

    # --------------------------------------------------
    # INSTANCE FOLDER
    # Vercel filesystem is read-only except /tmp
    # --------------------------------------------------

    if os.environ.get('VERCEL'):

        instance_folder = '/tmp/instance'

    else:

        instance_folder = os.path.join(
            os.path.dirname(os.path.dirname(__file__)),
            'instance'
        )

    app.config['UPLOAD_FOLDER'] = os.path.join(
        instance_folder,
        'uploads'
    )

    app.config['BACKUP_FOLDER'] = os.path.join(
        instance_folder,
        'backups'
    )

    os.makedirs(
        app.config['UPLOAD_FOLDER'],
        exist_ok=True
    )

    os.makedirs(
        app.config['BACKUP_FOLDER'],
        exist_ok=True
    )

    # --------------------------------------------------
    # INITIALIZE EXTENSIONS
    # --------------------------------------------------

    db.init_app(app)

    login_manager.init_app(app)

    login_manager.login_view = 'auth.login'

    login_manager.login_message = (
        'Please log in to access this page.'
    )

    login_manager.login_message_category = 'warning'

    # --------------------------------------------------
    # USER LOADER
    # --------------------------------------------------

    from app.models import User

    @login_manager.user_loader
    def load_user(user_id):

        return User.query.get(int(user_id))

    # --------------------------------------------------
    # BLUEPRINT IMPORTS
    # --------------------------------------------------

    from app.routes.auth import auth_bp
    from app.routes.dashboard import dashboard_bp
    from app.routes.members import members_bp
    from app.routes.categories import categories_bp
    from app.routes.sessions import sessions_bp
    from app.routes.attendance import attendance_bp
    from app.routes.reports import reports_bp
    from app.routes.users import users_bp
    from app.routes.audit import audit_bp
    from app.routes.backup import backup_bp
    from app.routes.csv_import import csv_import_bp

    # --------------------------------------------------
    # REGISTER BLUEPRINTS
    # --------------------------------------------------

    app.register_blueprint(auth_bp)
    app.register_blueprint(dashboard_bp)
    app.register_blueprint(members_bp)
    app.register_blueprint(categories_bp)
    app.register_blueprint(sessions_bp)
    app.register_blueprint(attendance_bp)
    app.register_blueprint(reports_bp)
    app.register_blueprint(users_bp)
    app.register_blueprint(audit_bp)
    app.register_blueprint(backup_bp)
    app.register_blueprint(csv_import_bp)

    # --------------------------------------------------
    # DATABASE INITIALIZATION
    # --------------------------------------------------

    # On Vercel, wait until DATABASE_URL is configured.
    # Do not try connecting to localhost from Vercel.

    database_url = os.environ.get('DATABASE_URL')

    if not os.environ.get('VERCEL') or database_url:

        with app.app_context():

            try:

                # Create database tables
                db.create_all()

                # Run migrations
                _migrate_user_columns()
                _migrate_member_columns()

                # Ensure tables exist
                db.create_all()

                # Seed initial data
                from app.utils.seed import seed_data

                seed_data()

                print('Database initialization completed.')

            except Exception as e:

                print(f'Database initialization error: {e}')

    else:

        print(
            'Vercel detected: DATABASE_URL not configured. '
            'Database initialization skipped.'
        )

    return app
