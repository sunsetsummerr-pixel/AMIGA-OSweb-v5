"""
Run this ONCE after replacing app.py to rehash existing plain text passwords.
Usage: python rehash_passwords.py
"""
import sqlite3
from werkzeug.security import generate_password_hash, check_password_hash

DATABASE = 'inventory.db'

def rehash_passwords():
    conn = sqlite3.connect(DATABASE)
    conn.row_factory = sqlite3.Row
    c = conn.cursor()

    users = c.execute('SELECT id, username, password FROM users').fetchall()
    updated = 0

    for user in users:
        pwd = user['password']
        # Only rehash if not already hashed (werkzeug hashes start with 'scrypt:' or 'pbkdf2:')
        if not (pwd.startswith('scrypt:') or pwd.startswith('pbkdf2:')):
            hashed = generate_password_hash(pwd)
            c.execute('UPDATE users SET password = ? WHERE id = ?', (hashed, user['id']))
            print(f"  Rehashed password for: {user['username']}")
            updated += 1
        else:
            print(f"  Already hashed, skipping: {user['username']}")

    conn.commit()
    conn.close()
    print(f"\nDone! {updated} password(s) rehashed.")

if __name__ == '__main__':
    rehash_passwords()
