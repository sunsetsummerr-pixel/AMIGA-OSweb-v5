from flask import Flask, render_template, request, redirect, url_for, session, flash, Response
from werkzeug.security import generate_password_hash, check_password_hash
from datetime import datetime, timedelta
import sqlite3
from functools import wraps
import os
import csv
import io

app = Flask(__name__)
app.secret_key = os.environ.get('SECRET_KEY', 'amiga-construction-inventory-2024-secure-key')
app.permanent_session_lifetime = timedelta(hours=8)

DATABASE = 'inventory.db'

def get_db():
    conn = sqlite3.connect(DATABASE)
    conn.row_factory = sqlite3.Row
    return conn

def init_db():
    with app.app_context():
        db = get_db()
        c = db.cursor()
        
        # Create users table with all columns
        c.execute('''CREATE TABLE IF NOT EXISTS users (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            username TEXT UNIQUE NOT NULL,
            password TEXT NOT NULL,
            role TEXT NOT NULL
        )''')
        
        # Check if full_name column exists, add if not
        c.execute("PRAGMA table_info(users)")
        columns = [col[1] for col in c.fetchall()]
        
        if 'full_name' not in columns:
            c.execute('ALTER TABLE users ADD COLUMN full_name TEXT')
            print("✓ Added full_name column to users table")
        
        if 'created_at' not in columns:
            c.execute('ALTER TABLE users ADD COLUMN created_at TIMESTAMP')
            print("✓ Added created_at column to users table")
        
        # Create inventory table
        c.execute('''CREATE TABLE IF NOT EXISTS inventory (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            item_code TEXT UNIQUE NOT NULL,
            item_name TEXT NOT NULL,
            category TEXT NOT NULL,
            unit TEXT NOT NULL,
            current_stock REAL DEFAULT 0,
            min_stock_level REAL DEFAULT 10,
            unit_price REAL DEFAULT 0,
            location TEXT,
            last_updated TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )''')
        
        # Create budget table
        c.execute('''CREATE TABLE IF NOT EXISTS budget (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            transaction_type TEXT NOT NULL,
            amount REAL NOT NULL,
            description TEXT,
            reference TEXT,
            transaction_date TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            performed_by TEXT
        )''')
        
        # Create stock_movements table
        c.execute('''CREATE TABLE IF NOT EXISTS stock_movements (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            item_code TEXT NOT NULL,
            item_name TEXT NOT NULL,
            movement_type TEXT NOT NULL,
            quantity REAL NOT NULL,
            unit_cost REAL DEFAULT 0,
            reference_number TEXT,
            supplier TEXT,
            project_site TEXT,
            requested_by TEXT,
            notes TEXT,
            movement_date TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )''')
        
        # Check if performed_by column exists in stock_movements
        c.execute("PRAGMA table_info(stock_movements)")
        columns = [col[1] for col in c.fetchall()]
        if 'performed_by' not in columns:
            c.execute('ALTER TABLE stock_movements ADD COLUMN performed_by TEXT')
            print("✓ Added performed_by column to stock_movements table")
        
        # Create suppliers table
        c.execute('''CREATE TABLE IF NOT EXISTS suppliers (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            supplier_name TEXT NOT NULL,
            contact_person TEXT,
            phone TEXT,
            email TEXT,
            address TEXT,
            category TEXT,
            notes TEXT,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )''')

        # Create reorder_requests table
        c.execute('''CREATE TABLE IF NOT EXISTS reorder_requests (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            item_code TEXT NOT NULL,
            item_name TEXT NOT NULL,
            current_stock REAL NOT NULL,
            requested_qty REAL NOT NULL,
            supplier_id INTEGER,
            supplier_name TEXT,
            status TEXT DEFAULT 'Pending',
            priority TEXT DEFAULT 'Normal',
            notes TEXT,
            requested_by TEXT NOT NULL,
            requested_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            updated_by TEXT
        )''')

        # Create activity log table
        c.execute('''CREATE TABLE IF NOT EXISTS activity_log (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            username TEXT NOT NULL,
            action TEXT NOT NULL,
            details TEXT,
            timestamp TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )''')
        
        # Migrate old roles to new roles
        c.execute("SELECT * FROM users WHERE username IN ('owner', 'admin')")
        old_admin = c.fetchone()
        
        c.execute("SELECT * FROM users WHERE username = 'ceo'")
        ceo_exists = c.fetchone()
        
        if old_admin and not ceo_exists:
            # Convert old admin/owner to CEO
            c.execute("UPDATE users SET username = 'ceo', role = 'ceo', full_name = 'Chief Executive Officer' WHERE username = ?", 
                     (old_admin['username'],))
            print(f"✓ Converted {old_admin['username']} to CEO")
        elif not ceo_exists:
            # Create new CEO account
            c.execute("INSERT INTO users (username, password, role, full_name) VALUES (?, ?, ?, ?)",
                     ('ceo', generate_password_hash('ceo123'), 'ceo', 'Chief Executive Officer'))
            print("✓ Created CEO account")
        
        # Migrate assistant to foreman
        c.execute("SELECT * FROM users WHERE username = 'assistant'")
        old_assistant = c.fetchone()
        
        c.execute("SELECT * FROM users WHERE username = 'foreman'")
        foreman_exists = c.fetchone()
        
        if old_assistant and not foreman_exists:
            # Convert assistant to foreman
            c.execute("UPDATE users SET username = 'foreman', role = 'foreman', full_name = 'Site Foreman' WHERE username = 'assistant'")
            print("✓ Converted assistant to Foreman")
        elif not foreman_exists:
            # Create new foreman account
            c.execute("INSERT INTO users (username, password, role, full_name) VALUES (?, ?, ?, ?)",
                     ('foreman', generate_password_hash('foreman123'), 'foreman', 'Site Foreman'))
            print("✓ Created Foreman account")
        
        # Initialize sample inventory if empty (optional)
        c.execute("SELECT COUNT(*) as count FROM inventory")
        if c.fetchone()['count'] == 0:
            materials = [
                ('PVC-P-2', 'PVC Pipe 2"', 'PVC Pipes', 'pcs', 50, 10, 45.00, 'Warehouse A'),
                ('PVC-P-3', 'PVC Pipe 3"', 'PVC Pipes', 'pcs', 40, 10, 75.00, 'Warehouse A'),
                ('PVC-P-4', 'PVC Pipe 4"', 'PVC Pipes', 'pcs', 30, 10, 120.00, 'Warehouse A'),
                ('PPR-P-20', 'PPR Pipe 20mm PN20', 'PPR Pipes', 'pcs', 60, 15, 85.00, 'Warehouse B'),
                ('PPR-P-25', 'PPR Pipe 25mm PN20', 'PPR Pipes', 'pcs', 50, 15, 125.00, 'Warehouse B'),
                ('VLV-GK-1', 'Gate Valve Kitz Brand 1"', 'Valves', 'pcs', 10, 3, 350.00, 'Warehouse C'),
                ('CHM-SC', 'Solvent Cement', 'Chemicals', 'pcs', 30, 10, 125.00, 'Storage'),
                ('PNT-RO-QT', 'Red Oxide Paint', 'Paint', 'quart', 25, 8, 165.00, 'Storage'),
            ]
            
            for mat in materials:
                c.execute('''INSERT INTO inventory 
                    (item_code, item_name, category, unit, current_stock, min_stock_level, unit_price, location) 
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?)''', mat)
            print("✓ Added sample inventory items")
        
        db.commit()
        db.close()
        print("\n✅ Database initialized successfully!")

def log_activity(username, action, details=''):
    """Log user activities for audit trail"""
    try:
        db = get_db()
        db.execute('INSERT INTO activity_log (username, action, details) VALUES (?, ?, ?)',
                  (username, action, details))
        db.commit()
        db.close()
    except:
        pass  # Don't fail if logging fails


def apply_date_filter(query, params, date_col, date_filter, date_from, date_to):
    """Apply date filter to a query."""
    if date_filter == 'today':
        query += f' AND DATE({date_col}) = DATE("now")'
    elif date_filter == 'month':
        query += f' AND strftime("%Y-%m", {date_col}) = strftime("%Y-%m", "now")'
    elif date_filter == 'year':
        query += f' AND strftime("%Y", {date_col}) = strftime("%Y", "now")'
    elif date_filter == 'range' and date_from and date_to:
        query += f' AND DATE({date_col}) BETWEEN ? AND ?'
        params = params + [date_from, date_to]
    return query, params
def login_required(f):
    @wraps(f)
    def decorated_function(*args, **kwargs):
        if 'user_id' not in session:
            flash('Please login to access this page.', 'error')
            return redirect(url_for('login'))
        return f(*args, **kwargs)
    return decorated_function

def ceo_required(f):
    @wraps(f)
    def decorated_function(*args, **kwargs):
        if 'user_id' not in session:
            return redirect(url_for('login'))
        if session.get('role') != 'ceo':
            flash('Access denied. CEO privileges required.', 'error')
            return redirect(url_for('dashboard'))
        return f(*args, **kwargs)
    return decorated_function

@app.route('/')
def index():
    if 'user_id' in session:
        return redirect(url_for('dashboard'))
    return render_template('splash.html')

@app.route('/login', methods=['GET', 'POST'])
def login():
    if request.method == 'POST':
        username = request.form.get('username', '').strip()
        password = request.form.get('password', '')
        
        if not username or not password:
            flash('Please enter both username and password.', 'error')
            return render_template('login.html')
        
        db = get_db()
        user = db.execute('SELECT * FROM users WHERE username = ?',
                         (username,)).fetchone()
        db.close()

        if user and check_password_hash(user['password'], password):
            session.permanent = True
            session['user_id'] = user['id']
            session['username'] = user['username']
            session['role'] = user['role']
            session['full_name'] = user['full_name'] if user['full_name'] else user['username']
            
            log_activity(username, 'LOGIN', f'User logged in as {user["role"]}')
            flash(f'Welcome back, {session["full_name"]}!', 'success')
            return redirect(url_for('dashboard'))
        else:
            flash('Invalid credentials. Please try again.', 'error')
            log_activity(username, 'LOGIN_FAILED', 'Invalid credentials')
    
    return render_template('login.html')

@app.route('/logout')
def logout():
    username = session.get('username', 'Unknown')
    log_activity(username, 'LOGOUT', 'User logged out')
    session.clear()
    flash('You have been logged out successfully.', 'success')
    return redirect(url_for('login'))

@app.route('/dashboard')
@login_required
def dashboard():
    db = get_db()
    
    total_items = db.execute('SELECT COUNT(*) as count FROM inventory').fetchone()['count']
    total_value = db.execute('SELECT SUM(current_stock * unit_price) as value FROM inventory').fetchone()['value'] or 0
    low_stock = db.execute('SELECT COUNT(*) as count FROM inventory WHERE current_stock <= min_stock_level AND current_stock > 0').fetchone()['count']
    out_of_stock = db.execute('SELECT COUNT(*) as count FROM inventory WHERE current_stock = 0').fetchone()['count']
    
    low_stock_items = db.execute('''SELECT * FROM inventory 
        WHERE current_stock <= min_stock_level 
        ORDER BY current_stock ASC LIMIT 10''').fetchall()
    
    recent_movements = db.execute('''SELECT * FROM stock_movements 
        ORDER BY movement_date DESC LIMIT 10''').fetchall()

    chart_movements = db.execute('''
        SELECT item_name,
            SUM(CASE WHEN movement_type = "IN" THEN quantity ELSE 0 END) as total_in,
            SUM(CASE WHEN movement_type = "OUT" THEN quantity ELSE 0 END) as total_out
        FROM stock_movements
        GROUP BY item_name
        ORDER BY (total_in + total_out) DESC LIMIT 6
    ''').fetchall()

    chart_categories = db.execute('''
        SELECT category, SUM(current_stock * unit_price) as value
        FROM inventory
        GROUP BY category
        ORDER BY value DESC LIMIT 6
    ''').fetchall()

    chart_movement_labels = [r['item_name'] for r in chart_movements]
    chart_movement_in = [r['total_in'] for r in chart_movements]
    chart_movement_out = [r['total_out'] for r in chart_movements]
    chart_category_labels = [r['category'] for r in chart_categories]
    chart_category_values = [round(r['value'], 2) for r in chart_categories]

    db.close()
    return render_template('dashboard.html',
                         total_items=total_items,
                         total_value=total_value,
                         low_stock=low_stock,
                         out_of_stock=out_of_stock,
                         low_stock_items=low_stock_items,
                         recent_movements=recent_movements,
                         chart_movement_labels=chart_movement_labels,
                         chart_movement_in=chart_movement_in,
                         chart_movement_out=chart_movement_out,
                         chart_category_labels=chart_category_labels,
                         chart_category_values=chart_category_values)

@app.route('/inventory')
@login_required
def inventory():
    db = get_db()
    
    category_filter = request.args.get('category', '')
    search = request.args.get('search', '')
    
    query = 'SELECT * FROM inventory WHERE 1=1'
    params = []
    
    if category_filter:
        query += ' AND category = ?'
        params.append(category_filter)
    
    if search:
        query += ' AND (item_code LIKE ? OR item_name LIKE ?)'
        params.extend([f'%{search}%', f'%{search}%'])
    
    query += ' ORDER BY item_name'

    PER_PAGE = 10
    page = int(request.args.get('page', 1))
    offset = (page - 1) * PER_PAGE

    total_count = db.execute('SELECT COUNT(*) as c FROM inventory WHERE 1=1' +
        (' AND category = ?' if category_filter else '') +
        (' AND (item_code LIKE ? OR item_name LIKE ?)' if search else ''),
        [p for p in ([category_filter] if category_filter else []) +
         ([f'%{search}%', f'%{search}%'] if search else [])]
    ).fetchone()['c']

    items = db.execute(query + ' LIMIT ? OFFSET ?', params + [PER_PAGE, offset]).fetchall()
    categories = db.execute('SELECT DISTINCT category FROM inventory ORDER BY category').fetchall()
    total_pages = (total_count + PER_PAGE - 1) // PER_PAGE

    db.close()
    return render_template('inventory.html', items=items, categories=categories,
                         page=page, total_pages=total_pages, total_count=total_count,
                         search=search, category_filter=category_filter)

@app.route('/inventory/add', methods=['POST'])
@login_required
def add_inventory():
    item_code = request.form.get('item_code', '').strip().upper()
    item_name = request.form.get('item_name', '').strip()
    category = request.form.get('category', '').strip()
    unit = request.form.get('unit', '').strip()
    try:
        min_stock_level = float(request.form.get('min_stock_level', 10))
        unit_price = float(request.form.get('unit_price', 0))
    except ValueError:
        flash('Unit price and minimum stock level must be valid numbers.', 'error')
        return redirect(url_for('inventory'))
    location = request.form.get('location', '').strip()
    
    # Validation
    if not all([item_code, item_name, category, unit]):
        flash('Please fill in all required fields.', 'error')
        return redirect(url_for('inventory'))
    
    db = get_db()
    
    # Check for duplicate item code
    existing = db.execute('SELECT * FROM inventory WHERE item_code = ?', (item_code,)).fetchone()
    if existing:
        flash(f'Error: Item code "{item_code}" already exists! Please use a different code.', 'error')
        db.close()
        return redirect(url_for('inventory'))
    
    # Check for duplicate item name
    existing_name = db.execute('SELECT * FROM inventory WHERE LOWER(item_name) = LOWER(?)', (item_name,)).fetchone()
    if existing_name:
        flash(f'Warning: An item with similar name already exists (Code: {existing_name["item_code"]}). Please verify if this is a duplicate.', 'warning')
    
    try:
        db.execute('''INSERT INTO inventory 
            (item_code, item_name, category, unit, min_stock_level, unit_price, location) 
            VALUES (?, ?, ?, ?, ?, ?, ?)''',
            (item_code, item_name, category, unit, min_stock_level, unit_price, location))
        db.commit()
        
        log_activity(session['username'], 'ADD_ITEM', f'Added new item: {item_code} - {item_name}')
        flash(f'Item "{item_name}" added successfully!', 'success')
    except sqlite3.IntegrityError:
        flash('Error: This item already exists in the system.', 'error')
    finally:
        db.close()
    
    return redirect(url_for('inventory'))

@app.route('/inventory/update/<item_code>', methods=['POST'])
@login_required
def update_inventory(item_code):
    try:
        unit_price = float(request.form.get('unit_price'))
        min_stock_level = float(request.form.get('min_stock_level'))
    except ValueError:
        flash('Unit price and minimum stock level must be valid numbers.', 'error')
        return redirect(url_for('inventory'))
    location = request.form.get('location', '')
    
    db = get_db()
    db.execute('''UPDATE inventory 
        SET unit_price = ?, min_stock_level = ?, location = ?, last_updated = CURRENT_TIMESTAMP 
        WHERE item_code = ?''',
        (unit_price, min_stock_level, location, item_code))
    db.commit()
    db.close()
    
    log_activity(session['username'], 'UPDATE_ITEM', f'Updated item: {item_code}')
    flash('Item updated successfully!', 'success')
    return redirect(url_for('inventory'))

@app.route('/inventory/delete/<item_code>')
@login_required
@ceo_required
def delete_inventory(item_code):
    db = get_db()
    item = db.execute('SELECT * FROM inventory WHERE item_code = ?', (item_code,)).fetchone()
    
    if item:
        db.execute('DELETE FROM inventory WHERE item_code = ?', (item_code,))
        db.commit()
        log_activity(session['username'], 'DELETE_ITEM', f'Deleted item: {item_code} - {item["item_name"]}')
        flash(f'Item "{item["item_name"]}" deleted successfully!', 'success')
    else:
        flash('Item not found.', 'error')
    
    db.close()
    return redirect(url_for('inventory'))

@app.route('/stock-in')
@login_required
def stock_in():
    db = get_db()
    items = db.execute('SELECT * FROM inventory ORDER BY item_name').fetchall()
    
    date_filter = request.args.get('filter', 'all')
    date_from   = request.args.get('date_from', '')
    date_to     = request.args.get('date_to', '')
    query  = 'SELECT * FROM stock_movements WHERE movement_type = "IN"'
    params = []
    query, params = apply_date_filter(query, params, 'movement_date', date_filter, date_from, date_to)
    query += ' ORDER BY movement_date DESC'

    PER_PAGE    = 10
    page        = int(request.args.get('page', 1))
    offset      = (page - 1) * PER_PAGE
    count_query = query.replace('SELECT *', 'SELECT COUNT(*) as c')
    total_count = db.execute(count_query, params).fetchone()['c']
    recent      = db.execute(query + ' LIMIT ? OFFSET ?', params + [PER_PAGE, offset]).fetchall()
    total_pages = (total_count + PER_PAGE - 1) // PER_PAGE

    db.close()
    return render_template('stock_in.html', items=items, recent=recent,
                         current_filter=date_filter, date_from=date_from, date_to=date_to,
                         page=page, total_pages=total_pages, total_count=total_count)

@app.route('/stock-in/add', methods=['POST'])
@login_required
def add_stock_in():
    item_code = request.form.get('item_code')
    try:
        quantity = float(request.form.get('quantity', 0))
    except ValueError:
        flash('Quantity must be a valid number.', 'error')
        return redirect(url_for('stock_in'))
    if quantity <= 0:
        flash('Quantity must be greater than zero.', 'error')
        return redirect(url_for('stock_in'))
    
    db = get_db()
    item = db.execute('SELECT * FROM inventory WHERE item_code = ?', (item_code,)).fetchone()
    
    if not item:
        flash('Item not found.', 'error')
        db.close()
        return redirect(url_for('stock_in'))
    
    total_cost = quantity * item['unit_price']
    
    db.execute('''INSERT INTO stock_movements 
        (item_code, item_name, movement_type, quantity, unit_cost, reference_number, supplier, notes, performed_by) 
        VALUES (?, ?, "IN", ?, ?, ?, ?, ?, ?)''',
        (item_code, item['item_name'], quantity, item['unit_price'],
         request.form.get('reference_number', ''),
         request.form.get('supplier', ''),
         request.form.get('notes', ''),
         session['username']))
    
    db.execute('UPDATE inventory SET current_stock = current_stock + ?, last_updated = CURRENT_TIMESTAMP WHERE item_code = ?',
        (quantity, item_code))
    
    # Deduct from budget if CEO
    if session.get('role') == 'ceo':
        db.execute('''INSERT INTO budget 
            (transaction_type, amount, description, reference, performed_by) 
            VALUES (?, ?, ?, ?, ?)''',
            ('WITHDRAW', total_cost, 
             f'Stock In: {item["item_name"]} ({quantity} {item["unit"]})',
             request.form.get('reference_number', 'N/A'),
             session['username']))
    
    db.commit()
    db.close()
    
    log_activity(session['username'], 'STOCK_IN', f'{item["item_name"]} - Qty: {quantity}')
    flash(f'Received {quantity} {item["unit"]} of {item["item_name"]} successfully!', 'success')
    return redirect(url_for('stock_in'))

@app.route('/stock-out')
@login_required
def stock_out():
    db = get_db()
    items = db.execute('SELECT * FROM inventory WHERE current_stock > 0 ORDER BY item_name').fetchall()
    
    date_filter = request.args.get('filter', 'all')
    date_from   = request.args.get('date_from', '')
    date_to     = request.args.get('date_to', '')
    query  = 'SELECT * FROM stock_movements WHERE movement_type = "OUT"'
    params = []
    query, params = apply_date_filter(query, params, 'movement_date', date_filter, date_from, date_to)
    query += ' ORDER BY movement_date DESC'

    PER_PAGE    = 10
    page        = int(request.args.get('page', 1))
    offset      = (page - 1) * PER_PAGE
    count_query = query.replace('SELECT *', 'SELECT COUNT(*) as c')
    total_count = db.execute(count_query, params).fetchone()['c']
    recent      = db.execute(query + ' LIMIT ? OFFSET ?', params + [PER_PAGE, offset]).fetchall()
    total_pages = (total_count + PER_PAGE - 1) // PER_PAGE

    db.close()
    return render_template('stock_out.html', items=items, recent=recent,
                         current_filter=date_filter, date_from=date_from, date_to=date_to,
                         page=page, total_pages=total_pages, total_count=total_count)

@app.route('/stock-out/add', methods=['POST'])
@login_required
def add_stock_out():
    item_code = request.form.get('item_code')
    try:
        quantity = float(request.form.get('quantity', 0))
    except ValueError:
        flash('Quantity must be a valid number.', 'error')
        return redirect(url_for('stock_out'))
    if quantity <= 0:
        flash('Quantity must be greater than zero.', 'error')
        return redirect(url_for('stock_out'))
    
    db = get_db()
    item = db.execute('SELECT * FROM inventory WHERE item_code = ?', (item_code,)).fetchone()
    
    if not item:
        flash('Item not found.', 'error')
        db.close()
        return redirect(url_for('stock_out'))
    
    if item['current_stock'] < quantity:
        flash(f'Insufficient stock! Available: {item["current_stock"]} {item["unit"]}', 'error')
        db.close()
        return redirect(url_for('stock_out'))
    
    db.execute('''INSERT INTO stock_movements 
        (item_code, item_name, movement_type, quantity, project_site, requested_by, notes, performed_by) 
        VALUES (?, ?, "OUT", ?, ?, ?, ?, ?)''',
        (item_code, item['item_name'], quantity,
         request.form.get('project_site', ''),
         request.form.get('requested_by', ''),
         request.form.get('notes', ''),
         session['username']))
    
    db.execute('UPDATE inventory SET current_stock = current_stock - ?, last_updated = CURRENT_TIMESTAMP WHERE item_code = ?',
        (quantity, item_code))
    
    db.commit()
    db.close()
    
    log_activity(session['username'], 'STOCK_OUT', f'{item["item_name"]} - Qty: {quantity}')
    flash(f'Released {quantity} {item["unit"]} of {item["item_name"]} successfully!', 'success')
    return redirect(url_for('stock_out'))

@app.route('/reports')
@login_required
def reports():
    db = get_db()
    
    date_filter    = request.args.get('filter', 'all')
    date_from      = request.args.get('date_from', '')
    date_to        = request.args.get('date_to', '')
    date_condition = ''
    date_params    = []

    if date_filter == 'today':
        date_condition = ' WHERE DATE(movement_date) = DATE("now")'
    elif date_filter == 'month':
        date_condition = ' WHERE strftime("%Y-%m", movement_date) = strftime("%Y-%m", "now")'
    elif date_filter == 'year':
        date_condition = ' WHERE strftime("%Y", movement_date) = strftime("%Y", "now")'
    elif date_filter == 'range' and date_from and date_to:
        date_condition = ' WHERE DATE(movement_date) BETWEEN ? AND ?'
        date_params    = [date_from, date_to]
    
    category_summary = db.execute('''
        SELECT category, COUNT(*) as items, SUM(current_stock * unit_price) as value
        FROM inventory GROUP BY category ORDER BY value DESC
    ''').fetchall()

    top_movements = db.execute(
        'SELECT item_name, ' +
        'SUM(CASE WHEN movement_type = "IN" THEN quantity ELSE 0 END) as total_in, ' +
        'SUM(CASE WHEN movement_type = "OUT" THEN quantity ELSE 0 END) as total_out ' +
        'FROM stock_movements' + date_condition +
        ' GROUP BY item_name ORDER BY (total_in + total_out) DESC LIMIT 10',
        date_params
    ).fetchall()

    # Total stock in vs out over time (last 7 days) for line chart
    daily_movements = db.execute('''
        SELECT DATE(movement_date) as day,
            SUM(CASE WHEN movement_type = "IN" THEN quantity ELSE 0 END) as total_in,
            SUM(CASE WHEN movement_type = "OUT" THEN quantity ELSE 0 END) as total_out
        FROM stock_movements
        WHERE movement_date >= DATE("now", "-6 days")
        GROUP BY DATE(movement_date)
        ORDER BY day ASC
    ''').fetchall()

    report_cat_labels  = [r['category'] for r in category_summary]
    report_cat_values  = [round(r['value'] or 0, 2) for r in category_summary]
    report_cat_items   = [r['items'] for r in category_summary]
    report_day_labels  = [r['day'] for r in daily_movements]
    report_day_in      = [r['total_in'] for r in daily_movements]
    report_day_out     = [r['total_out'] for r in daily_movements]

    db.close()
    return render_template('reports.html',
                         category_summary=category_summary,
                         top_movements=top_movements,
                         current_filter=date_filter,
                         date_from=date_from, date_to=date_to,
                         report_cat_labels=report_cat_labels,
                         report_cat_values=report_cat_values,
                         report_cat_items=report_cat_items,
                         report_day_labels=report_day_labels,
                         report_day_in=report_day_in,
                         report_day_out=report_day_out)


@app.route('/reports/export/inventory-csv')
@login_required
def export_inventory_csv():
    db = get_db()
    rows = db.execute('''
        SELECT category, COUNT(*) as items, SUM(current_stock * unit_price) as value
        FROM inventory GROUP BY category ORDER BY value DESC
    ''').fetchall()
    db.close()
    output = io.StringIO()
    writer = csv.writer(output)
    writer.writerow(['Category', 'Number of Items', 'Total Value (PHP)'])
    for row in rows:
        writer.writerow([row['category'], row['items'], f"{row['value']:.2f}"])
    output.seek(0)
    log_activity(session['username'], 'EXPORT_CSV', 'Exported inventory category report')
    return Response(output.getvalue(), mimetype='text/csv',
        headers={'Content-Disposition': 'attachment; filename=inventory_by_category.csv'})

@app.route('/reports/export/movements-csv')
@login_required
def export_movements_csv():
    date_filter = request.args.get('filter', 'all')
    date_condition = ''
    if date_filter == 'today':
        date_condition = ' WHERE DATE(movement_date) = DATE("now")'
    elif date_filter == 'month':
        date_condition = ' WHERE strftime("%Y-%m", movement_date) = strftime("%Y-%m", "now")'
    elif date_filter == 'year':
        date_condition = ' WHERE strftime("%Y", movement_date) = strftime("%Y", "now")'
    db = get_db()
    rows = db.execute(
        'SELECT item_name, ' +
        'SUM(CASE WHEN movement_type = "IN" THEN quantity ELSE 0 END) as total_in, ' +
        'SUM(CASE WHEN movement_type = "OUT" THEN quantity ELSE 0 END) as total_out ' +
        'FROM stock_movements' + date_condition +
        ' GROUP BY item_name ORDER BY (total_in + total_out) DESC'
    ).fetchall()
    db.close()
    output = io.StringIO()
    writer = csv.writer(output)
    writer.writerow(['Item Name', 'Total Received', 'Total Released', 'Net Movement'])
    for row in rows:
        writer.writerow([row['item_name'], row['total_in'], row['total_out'], row['total_in'] - row['total_out']])
    output.seek(0)
    log_activity(session['username'], 'EXPORT_CSV', 'Exported stock movements report')
    return Response(output.getvalue(), mimetype='text/csv',
        headers={'Content-Disposition': f'attachment; filename=stock_movements_{date_filter}.csv'})

@app.route('/reports/export/full-inventory-csv')
@login_required
def export_full_inventory_csv():
    db = get_db()
    rows = db.execute('SELECT * FROM inventory ORDER BY category, item_name').fetchall()
    db.close()
    output = io.StringIO()
    writer = csv.writer(output)
    writer.writerow(['Item Code', 'Item Name', 'Category', 'Unit', 'Current Stock',
                     'Min Stock Level', 'Unit Price (PHP)', 'Total Value (PHP)', 'Location', 'Last Updated'])
    for row in rows:
        writer.writerow([row['item_code'], row['item_name'], row['category'], row['unit'],
            row['current_stock'], row['min_stock_level'], f"{row['unit_price']:.2f}",
            f"{row['current_stock'] * row['unit_price']:.2f}", row['location'] or '', row['last_updated']])
    output.seek(0)
    log_activity(session['username'], 'EXPORT_CSV', 'Exported full inventory list')
    return Response(output.getvalue(), mimetype='text/csv',
        headers={'Content-Disposition': 'attachment; filename=full_inventory.csv'})

@app.route('/budget')
@login_required
@ceo_required
def budget():
    db = get_db()
    
    deposits = db.execute('SELECT COALESCE(SUM(amount), 0) as total FROM budget WHERE transaction_type = "DEPOSIT"').fetchone()['total']
    withdrawals = db.execute('SELECT COALESCE(SUM(amount), 0) as total FROM budget WHERE transaction_type = "WITHDRAW"').fetchone()['total']
    current_balance = deposits - withdrawals
    
    date_filter = request.args.get('filter', 'all')
    date_from   = request.args.get('date_from', '')
    date_to     = request.args.get('date_to', '')
    query  = 'SELECT * FROM budget WHERE 1=1'
    params = []
    query, params = apply_date_filter(query, params, 'transaction_date', date_filter, date_from, date_to)
    query += ' ORDER BY transaction_date DESC'
    transactions = db.execute(query, params).fetchall()

    db.close()
    return render_template('budget.html',
                         current_balance=current_balance,
                         total_deposits=deposits,
                         total_withdrawals=withdrawals,
                         transactions=transactions,
                         current_filter=date_filter,
                         date_from=date_from, date_to=date_to)

@app.route('/budget/add', methods=['POST'])
@login_required
@ceo_required
def add_budget_transaction():
    transaction_type = request.form.get('transaction_type')
    try:
        amount = float(request.form.get('amount', 0))
    except ValueError:
        flash('Amount must be a valid number.', 'error')
        return redirect(url_for('budget'))
    description = request.form.get('description', '')
    reference = request.form.get('reference', '')
    
    if amount <= 0:
        flash('Amount must be greater than zero.', 'error')
        return redirect(url_for('budget'))
    
    db = get_db()
    db.execute('''INSERT INTO budget 
        (transaction_type, amount, description, reference, performed_by) 
        VALUES (?, ?, ?, ?, ?)''',
        (transaction_type, amount, description, reference, session['username']))
    db.commit()
    db.close()
    
    log_activity(session['username'], 'BUDGET_TRANSACTION', f'{transaction_type}: ₱{amount:.2f}')
    flash(f'{transaction_type.capitalize()}: ₱{amount:.2f} recorded successfully!', 'success')
    return redirect(url_for('budget'))


@app.route('/users')
@login_required
@ceo_required
def users():
    db = get_db()
    all_users = db.execute('SELECT id, username, role, full_name, created_at FROM users ORDER BY role, username').fetchall()
    db.close()
    return render_template('users.html', all_users=all_users)

@app.route('/users/add', methods=['POST'])
@login_required
@ceo_required
def add_user():
    username = request.form.get('username', '').strip().lower()
    password = request.form.get('password', '')
    confirm  = request.form.get('confirm_password', '')
    role     = request.form.get('role', 'foreman')
    full_name = request.form.get('full_name', '').strip()

    if not all([username, password, full_name]):
        flash('Please fill in all required fields.', 'error')
        return redirect(url_for('users'))
    if len(password) < 6:
        flash('Password must be at least 6 characters.', 'error')
        return redirect(url_for('users'))
    if password != confirm:
        flash('Passwords do not match.', 'error')
        return redirect(url_for('users'))

    db = get_db()
    existing = db.execute('SELECT id FROM users WHERE username = ?', (username,)).fetchone()
    if existing:
        flash(f'Username "{username}" is already taken.', 'error')
        db.close()
        return redirect(url_for('users'))

    db.execute(
        'INSERT INTO users (username, password, role, full_name, created_at) VALUES (?, ?, ?, ?, ?)',
        (username, generate_password_hash(password), role, full_name, datetime.now())
    )
    db.commit()
    db.close()
    log_activity(session['username'], 'ADD_USER', f'Created user: {username} ({role})')
    flash(f'User "{username}" created successfully!', 'success')
    return redirect(url_for('users'))

@app.route('/users/delete/<int:user_id>')
@login_required
@ceo_required
def delete_user(user_id):
    if user_id == session['user_id']:
        flash('You cannot delete your own account.', 'error')
        return redirect(url_for('users'))
    db = get_db()
    user = db.execute('SELECT * FROM users WHERE id = ?', (user_id,)).fetchone()
    if user:
        db.execute('DELETE FROM users WHERE id = ?', (user_id,))
        db.commit()
        log_activity(session['username'], 'DELETE_USER', f'Deleted user: {user["username"]}')
        flash(f'User "{user["username"]}" deleted successfully.', 'success')
    else:
        flash('User not found.', 'error')
    db.close()
    return redirect(url_for('users'))

@app.route('/change-password', methods=['GET', 'POST'])
@login_required
def change_password():
    if request.method == 'POST':
        current_password  = request.form.get('current_password', '')
        new_password      = request.form.get('new_password', '')
        confirm_password  = request.form.get('confirm_password', '')

        if not all([current_password, new_password, confirm_password]):
            flash('Please fill in all fields.', 'error')
            return render_template('change_password.html')
        if len(new_password) < 6:
            flash('New password must be at least 6 characters.', 'error')
            return render_template('change_password.html')
        if new_password != confirm_password:
            flash('New passwords do not match.', 'error')
            return render_template('change_password.html')

        db = get_db()
        user = db.execute('SELECT * FROM users WHERE id = ?', (session['user_id'],)).fetchone()

        if not check_password_hash(user['password'], current_password):
            flash('Current password is incorrect.', 'error')
            db.close()
            return render_template('change_password.html')

        db.execute('UPDATE users SET password = ? WHERE id = ?',
                  (generate_password_hash(new_password), session['user_id']))
        db.commit()
        db.close()
        log_activity(session['username'], 'CHANGE_PASSWORD', 'Password changed successfully')
        flash('Password changed successfully!', 'success')
        return redirect(url_for('dashboard'))

    return render_template('change_password.html')

@app.route('/activity-log')
@login_required
@ceo_required
def activity_log():
    db = get_db()
    action_filter = request.args.get('action', 'all')
    user_filter   = request.args.get('user', 'all')
    date_filter   = request.args.get('filter', 'all')
    query  = 'SELECT * FROM activity_log WHERE 1=1'
    params = []
    if action_filter != 'all':
        query += ' AND action = ?'
        params.append(action_filter)
    if user_filter != 'all':
        query += ' AND username = ?'
        params.append(user_filter)
    date_from = request.args.get('date_from', '')
    date_to   = request.args.get('date_to', '')
    query, params = apply_date_filter(query, params, 'timestamp', date_filter, date_from, date_to)
    PER_PAGE    = 20
    page        = int(request.args.get('page', 1))
    offset      = (page - 1) * PER_PAGE
    count_query = query.replace('SELECT *', 'SELECT COUNT(*) as c')
    total_count = db.execute(count_query, params).fetchone()['c']
    logs        = db.execute(query + ' ORDER BY timestamp DESC LIMIT ? OFFSET ?',
                             params + [PER_PAGE, offset]).fetchall()
    total_pages = (total_count + PER_PAGE - 1) // PER_PAGE
    all_actions = db.execute('SELECT DISTINCT action FROM activity_log ORDER BY action').fetchall()
    all_users   = db.execute('SELECT DISTINCT username FROM activity_log ORDER BY username').fetchall()
    today_count = db.execute('SELECT COUNT(*) as c FROM activity_log WHERE DATE(timestamp)=DATE("now")').fetchone()['c']
    week_count  = db.execute('SELECT COUNT(*) as c FROM activity_log WHERE timestamp >= DATE("now","-6 days")').fetchone()['c']
    login_count = db.execute('SELECT COUNT(*) as c FROM activity_log WHERE action="LOGIN"').fetchone()['c']
    error_count = db.execute('SELECT COUNT(*) as c FROM activity_log WHERE action="LOGIN_FAILED"').fetchone()['c']
    db.close()
    return render_template('activity_log.html',
                           logs=logs, page=page, total_pages=total_pages,
                           total_count=total_count, action_filter=action_filter,
                           user_filter=user_filter, date_filter=date_filter,
                           date_from=date_from, date_to=date_to,
                           all_actions=all_actions, all_users=all_users,
                           today_count=today_count, week_count=week_count,
                           login_count=login_count, error_count=error_count)

# ════════════════════════════════════════════════════════
#  SUPPLIERS
# ════════════════════════════════════════════════════════

@app.route('/suppliers')
@login_required
@ceo_required
def suppliers():
    db = get_db()
    search   = request.args.get('search', '')
    category = request.args.get('category', '')
    query    = 'SELECT * FROM suppliers WHERE 1=1'
    params   = []
    if search:
        query += ' AND (supplier_name LIKE ? OR contact_person LIKE ? OR phone LIKE ?)'
        params += [f'%{search}%', f'%{search}%', f'%{search}%']
    if category:
        query += ' AND category = ?'
        params.append(category)
    query += ' ORDER BY supplier_name'
    all_suppliers = db.execute(query, params).fetchall()
    categories    = db.execute('SELECT DISTINCT category FROM suppliers WHERE category IS NOT NULL AND category != "" ORDER BY category').fetchall()
    total         = db.execute('SELECT COUNT(*) as c FROM suppliers').fetchone()['c']
    db.close()
    return render_template('suppliers.html', suppliers=all_suppliers,
                           categories=categories, search=search,
                           category_filter=category, total=total)

@app.route('/suppliers/add', methods=['POST'])
@login_required
@ceo_required
def add_supplier():
    name     = request.form.get('supplier_name', '').strip()
    contact  = request.form.get('contact_person', '').strip()
    phone    = request.form.get('phone', '').strip()
    email    = request.form.get('email', '').strip()
    address  = request.form.get('address', '').strip()
    category = request.form.get('category', '').strip()
    notes    = request.form.get('notes', '').strip()
    if not name:
        flash('Supplier name is required.', 'error')
        return redirect(url_for('suppliers'))
    db = get_db()
    db.execute('INSERT INTO suppliers (supplier_name,contact_person,phone,email,address,category,notes) VALUES (?,?,?,?,?,?,?)',
               (name, contact, phone, email, address, category, notes))
    db.commit()
    db.close()
    log_activity(session['username'], 'ADD_SUPPLIER', f'Added supplier: {name}')
    flash(f'Supplier "{name}" added successfully!', 'success')
    return redirect(url_for('suppliers'))

@app.route('/suppliers/edit/<int:supplier_id>', methods=['POST'])
@login_required
@ceo_required
def edit_supplier(supplier_id):
    name     = request.form.get('supplier_name', '').strip()
    contact  = request.form.get('contact_person', '').strip()
    phone    = request.form.get('phone', '').strip()
    email    = request.form.get('email', '').strip()
    address  = request.form.get('address', '').strip()
    category = request.form.get('category', '').strip()
    notes    = request.form.get('notes', '').strip()
    if not name:
        flash('Supplier name is required.', 'error')
        return redirect(url_for('suppliers'))
    db = get_db()
    db.execute('UPDATE suppliers SET supplier_name=?,contact_person=?,phone=?,email=?,address=?,category=?,notes=? WHERE id=?',
               (name, contact, phone, email, address, category, notes, supplier_id))
    db.commit()
    db.close()
    log_activity(session['username'], 'EDIT_SUPPLIER', f'Edited supplier: {name}')
    flash(f'Supplier "{name}" updated successfully!', 'success')
    return redirect(url_for('suppliers'))

@app.route('/suppliers/delete/<int:supplier_id>')
@login_required
@ceo_required
def delete_supplier(supplier_id):
    db = get_db()
    s = db.execute('SELECT * FROM suppliers WHERE id=?', (supplier_id,)).fetchone()
    if s:
        db.execute('DELETE FROM suppliers WHERE id=?', (supplier_id,))
        db.commit()
        log_activity(session['username'], 'DELETE_SUPPLIER', f'Deleted supplier: {s["supplier_name"]}')
        flash(f'Supplier "{s["supplier_name"]}" deleted.', 'success')
    else:
        flash('Supplier not found.', 'error')
    db.close()
    return redirect(url_for('suppliers'))

# ════════════════════════════════════════════════════════
#  ITEM HISTORY
# ════════════════════════════════════════════════════════

@app.route('/inventory/<item_code>/history')
@login_required
def item_history(item_code):
    db   = get_db()
    item = db.execute('SELECT * FROM inventory WHERE item_code=?', (item_code,)).fetchone()
    if not item:
        flash('Item not found.', 'error')
        return redirect(url_for('inventory'))

    date_filter = request.args.get('filter', 'all')
    query  = 'SELECT * FROM stock_movements WHERE item_code=?'
    params = [item_code]
    if date_filter == 'today':
        query += ' AND DATE(movement_date)=DATE("now")'
    elif date_filter == 'month':
        query += ' AND strftime("%Y-%m",movement_date)=strftime("%Y-%m","now")'
    elif date_filter == 'year':
        query += ' AND strftime("%Y",movement_date)=strftime("%Y","now")'

    PER_PAGE    = 15
    page        = int(request.args.get('page', 1))
    offset      = (page - 1) * PER_PAGE
    count_q     = query.replace('SELECT *', 'SELECT COUNT(*) as c')
    total_count = db.execute(count_q, params).fetchone()['c']
    movements   = db.execute(query + ' ORDER BY movement_date DESC LIMIT ? OFFSET ?',
                             params + [PER_PAGE, offset]).fetchall()
    total_pages = (total_count + PER_PAGE - 1) // PER_PAGE

    total_in  = db.execute('SELECT COALESCE(SUM(quantity),0) as t FROM stock_movements WHERE item_code=? AND movement_type="IN"',  (item_code,)).fetchone()['t']
    total_out = db.execute('SELECT COALESCE(SUM(quantity),0) as t FROM stock_movements WHERE item_code=? AND movement_type="OUT"', (item_code,)).fetchone()['t']

    chart = db.execute('''
        SELECT DATE(movement_date) as day,
            SUM(CASE WHEN movement_type="IN"  THEN quantity ELSE 0 END) as din,
            SUM(CASE WHEN movement_type="OUT" THEN quantity ELSE 0 END) as dout
        FROM stock_movements WHERE item_code=?
        AND movement_date >= DATE("now","-6 days")
        GROUP BY DATE(movement_date) ORDER BY day
    ''', (item_code,)).fetchall()

    chart_labels = [r['day']  for r in chart]
    chart_in     = [r['din']  for r in chart]
    chart_out    = [r['dout'] for r in chart]

    reorders  = db.execute('SELECT * FROM reorder_requests WHERE item_code=? ORDER BY requested_at DESC LIMIT 5', (item_code,)).fetchall()
    all_suppliers = db.execute('SELECT * FROM suppliers ORDER BY supplier_name').fetchall()

    db.close()
    return render_template('item_history.html',
                           item=item, movements=movements,
                           page=page, total_pages=total_pages,
                           total_count=total_count, date_filter=date_filter,
                           total_in=total_in, total_out=total_out,
                           chart_labels=chart_labels, chart_in=chart_in,
                           chart_out=chart_out, reorders=reorders,
                           all_suppliers=all_suppliers)

# ════════════════════════════════════════════════════════
#  REORDER REQUESTS
# ════════════════════════════════════════════════════════

@app.route('/reorders')
@login_required
def reorders():
    db = get_db()
    status_filter = request.args.get('status', 'all')
    query  = 'SELECT * FROM reorder_requests WHERE 1=1'
    params = []
    if status_filter != 'all':
        query += ' AND status=?'
        params.append(status_filter)
    query += ' ORDER BY CASE priority WHEN "Urgent" THEN 1 WHEN "High" THEN 2 WHEN "Normal" THEN 3 ELSE 4 END, requested_at DESC'
    all_reorders  = db.execute(query, params).fetchall()
    pending       = db.execute('SELECT COUNT(*) as c FROM reorder_requests WHERE status="Pending"').fetchone()['c']
    ordered       = db.execute('SELECT COUNT(*) as c FROM reorder_requests WHERE status="Ordered"').fetchone()['c']
    received      = db.execute('SELECT COUNT(*) as c FROM reorder_requests WHERE status="Received"').fetchone()['c']
    all_items     = db.execute('SELECT item_code, item_name, current_stock, unit, min_stock_level FROM inventory ORDER BY item_name').fetchall()
    all_suppliers = db.execute('SELECT * FROM suppliers ORDER BY supplier_name').fetchall()
    db.close()
    return render_template('reorders.html', reorders=all_reorders,
                           status_filter=status_filter,
                           pending=pending, ordered=ordered, received=received,
                           all_items=all_items, all_suppliers=all_suppliers)

@app.route('/reorders/add', methods=['POST'])
@login_required
def add_reorder():
    item_code = request.form.get('item_code', '').strip()
    try:
        requested_qty = float(request.form.get('requested_qty', 0))
    except ValueError:
        flash('Requested quantity must be a valid number.', 'error')
        return redirect(request.referrer or url_for('reorders'))
    supplier_id = request.form.get('supplier_id') or None
    priority    = request.form.get('priority', 'Normal')
    notes       = request.form.get('notes', '').strip()
    if not item_code or requested_qty <= 0:
        flash('Item and quantity are required.', 'error')
        return redirect(request.referrer or url_for('reorders'))
    db   = get_db()
    item = db.execute('SELECT * FROM inventory WHERE item_code=?', (item_code,)).fetchone()
    if not item:
        flash('Item not found.', 'error')
        db.close()
        return redirect(request.referrer or url_for('reorders'))
    supplier_name = ''
    if supplier_id:
        s = db.execute('SELECT supplier_name FROM suppliers WHERE id=?', (supplier_id,)).fetchone()
        if s:
            supplier_name = s['supplier_name']
    db.execute('''INSERT INTO reorder_requests
        (item_code,item_name,current_stock,requested_qty,supplier_id,supplier_name,priority,notes,requested_by)
        VALUES (?,?,?,?,?,?,?,?,?)''',
        (item_code, item['item_name'], item['current_stock'],
         requested_qty, supplier_id, supplier_name, priority, notes, session['username']))
    db.commit()
    db.close()
    log_activity(session['username'], 'REORDER_REQUEST', f'Reorder: {item["item_name"]} x{requested_qty}')
    flash(f'Reorder request for "{item["item_name"]}" submitted!', 'success')
    return redirect(request.referrer or url_for('reorders'))

@app.route('/reorders/update/<int:req_id>', methods=['POST'])
@login_required
@ceo_required
def update_reorder(req_id):
    new_status = request.form.get('status')
    db = get_db()
    r  = db.execute('SELECT * FROM reorder_requests WHERE id=?', (req_id,)).fetchone()
    if r:
        db.execute('UPDATE reorder_requests SET status=?, updated_at=CURRENT_TIMESTAMP, updated_by=? WHERE id=?',
                   (new_status, session['username'], req_id))
        db.commit()
        log_activity(session['username'], 'REORDER_UPDATE', f'Reorder #{req_id} set to {new_status}')
        flash(f'Status updated to "{new_status}".', 'success')
    else:
        flash('Reorder request not found.', 'error')
    db.close()
    return redirect(url_for('reorders'))

@app.route('/reorders/delete/<int:req_id>')
@login_required
@ceo_required
def delete_reorder(req_id):
    db = get_db()
    r  = db.execute('SELECT * FROM reorder_requests WHERE id=?', (req_id,)).fetchone()
    if r:
        db.execute('DELETE FROM reorder_requests WHERE id=?', (req_id,))
        db.commit()
        log_activity(session['username'], 'REORDER_DELETE', f'Deleted reorder #{req_id}')
        flash('Reorder request deleted.', 'success')
    else:
        flash('Not found.', 'error')
    db.close()
    return redirect(url_for('reorders'))


if __name__ == '__main__':
    init_db()
    app.run(debug=True, host='0.0.0.0', port=5000)
