"""Create a local development database and least-privilege application login."""
from getpass import getpass
from pathlib import Path
import secrets
import sys
from urllib.parse import quote

import psycopg
from psycopg import sql

ROOT = Path(__file__).resolve().parent
ENV = ROOT / '.env'
DB_NAME = 'smartmaint'
DB_USER = 'smartmaint_app'

def main():
    if ENV.exists():
        sys.exit('Backend/.env already exists. Preserve it; configure the database manually or move it aside before running this setup.')
    admin = input('PostgreSQL administrator username [postgres]: ').strip() or 'postgres'
    password = getpass('PostgreSQL administrator password (not displayed): ')
    app_password = secrets.token_urlsafe(24)
    try:
        with psycopg.connect(host='127.0.0.1', port=5432, dbname='postgres', user=admin, password=password, autocommit=True, connect_timeout=5) as conn:
            with conn.cursor() as cur:
                cur.execute('SELECT 1 FROM pg_roles WHERE rolname = %s', (DB_USER,))
                if cur.fetchone(): sys.exit(f'Role {DB_USER} already exists. No changes made; configure the existing role manually.')
                cur.execute('SELECT 1 FROM pg_database WHERE datname = %s', (DB_NAME,))
                if cur.fetchone(): sys.exit(f'Database {DB_NAME} already exists. No changes made; configure it manually.')
                cur.execute(sql.SQL('CREATE ROLE {} LOGIN PASSWORD {}').format(sql.Identifier(DB_USER), sql.Literal(app_password)))
                try:
                    cur.execute(sql.SQL('CREATE DATABASE {} OWNER {}').format(sql.Identifier(DB_NAME), sql.Identifier(DB_USER)))
                except Exception:
                    cur.execute(sql.SQL('DROP ROLE {}').format(sql.Identifier(DB_USER)))
                    raise
        database_url = f'postgresql+psycopg://{DB_USER}:{quote(app_password, safe="")}@127.0.0.1:5432/{DB_NAME}'
        env = f'DATABASE_URL={database_url}\nSECRET_KEY={secrets.token_urlsafe(48)}\nSMTP_HOST=smtp.gmail.com\nSMTP_PORT=587\nSMTP_USERNAME=your-sender@gmail.com\nSMTP_PASSWORD=your-new-app-password\nMAIL_FROM="SmartMaint AI <your-sender@gmail.com>"\nFRONTEND_ORIGIN=http://localhost:5173\nCOOKIE_SECURE=false\n'
        try:
            with ENV.open('x', encoding='utf-8') as file: file.write(env)
        except OSError:
            print('Database was created, but .env could not be written. Save these credentials now:', file=sys.stderr)
            print(f'Database: {DB_NAME}\nUsername: {DB_USER}\nPassword: {app_password}', file=sys.stderr)
            raise
        with psycopg.connect(host='127.0.0.1', port=5432, dbname=DB_NAME, user=DB_USER, password=app_password, connect_timeout=5) as conn:
            print('Database connection verified:', conn.execute('SELECT current_database(), current_user').fetchone())
        print(f'\nDatabase client settings:\nHost: 127.0.0.1\nPort: 5432\nDatabase: {DB_NAME}\nUsername: {DB_USER}\nPassword: {app_password}')
        print('\nCredentials are also saved in Backend/.env. Set SMTP_USERNAME, SMTP_PASSWORD and MAIL_FROM there before starting the backend.')
    except psycopg.Error as exc:
        sys.exit(f'PostgreSQL setup failed: {exc}')

if __name__ == '__main__': main()
