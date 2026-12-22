from flask import Flask, render_template, request, redirect, url_for, session, jsonify, Response
from werkzeug.utils import secure_filename
import sqlite3
from datetime import datetime
import csv
import io
import os
import uuid

app = Flask(__name__)
app.secret_key = 'nie_mysuru_secret_key'
# CI/CD live demo check - build 1

UPLOAD_FOLDER = os.path.join('static', 'uploads')
os.makedirs(UPLOAD_FOLDER, exist_ok=True)
ALLOWED_EXTENSIONS = {'png', 'jpg', 'jpeg', 'webp'}

def allowed_file(filename):
    return '.' in filename and filename.rsplit('.', 1)[1].lower() in ALLOWED_EXTENSIONS

def init_db():
    conn = sqlite3.connect('complaints.db')
    c = conn.cursor()
    c.execute('''CREATE TABLE IF NOT EXISTS complaints (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    student_name TEXT NOT NULL,
                    room_no TEXT NOT NULL,
                    category TEXT NOT NULL,
                    description TEXT NOT NULL,
                    status TEXT DEFAULT 'Pending',
                    priority TEXT DEFAULT 'Medium',
                    admin_remark TEXT DEFAULT '',
                    created_at TEXT DEFAULT '',
                    campus TEXT DEFAULT 'South Campus',
                    image_filename TEXT DEFAULT ''
                )''')
    c.execute("PRAGMA table_info(complaints)")
    cols = [col[1] for col in c.fetchall()]
    for col_name, col_def in [
        ('priority', "TEXT DEFAULT 'Medium'"),
        ('admin_remark', "TEXT DEFAULT ''"),
        ('created_at', "TEXT DEFAULT ''"),
        ('campus', "TEXT DEFAULT 'South Campus'"),
        ('image_filename', "TEXT DEFAULT ''")
    ]:
        if col_name not in cols:
            c.execute(f"ALTER TABLE complaints ADD COLUMN {col_name} {col_def}")
    conn.commit()
    conn.close()

init_db()

def get_all_complaints():
    conn = sqlite3.connect('complaints.db')
    c = conn.cursor()
    c.execute("SELECT id, student_name, room_no, category, description, status, priority, admin_remark, created_at, campus, image_filename FROM complaints ORDER BY id DESC")
    rows = c.fetchall()
    conn.close()
    complaints = [
        {
            'id': r[0], 'student_name': r[1], 'room_no': r[2], 'category': r[3],
            'description': r[4], 'status': r[5], 'priority': r[6] or 'Medium',
            'admin_remark': r[7] or '', 'created_at': r[8] or 'Just now',
            'campus': r[9] or 'South Campus', 'image_filename': r[10] or ''
        }
        for r in rows
    ]
    categories = {}
    for x in complaints:
        categories[x['category']] = categories.get(x['category'], 0) + 1

    stats = {
        'total': len(complaints),
        'pending': sum(1 for x in complaints if x['status'] == 'Pending'),
        'process': sum(1 for x in complaints if x['status'] == 'Under Process'),
        'resolved': sum(1 for x in complaints if x['status'] == 'Resolved'),
        'categories': categories
    }
    return complaints, stats

@app.route('/', methods=['GET', 'POST'])
def login():
    error = None
    if request.method == 'POST':
        user_id = request.form['user_id'].strip()
        password = request.form['password'].strip()

        if user_id == 'admin' and password == 'admin123':
            session.permanent = True
            session['admin_logged_in'] = True
            return redirect(url_for('admin_page'))
        elif user_id == 'student' and password == '1234':
            session.permanent = True
            session['student_logged_in'] = True
            return redirect(url_for('student_page'))
        else:
            error = 'Invalid NIE User ID or Password.'
    return render_template('login.html', error=error)

@app.route('/student', methods=['GET', 'POST'])
def student_page():
    if not session.get('student_logged_in'):
        return redirect(url_for('login'))

    if request.method == 'POST':
        name = request.form['student_name']
        campus = request.form['campus']
        room = request.form['room_no']
        category = request.form['category']
        priority = request.form['priority']
        desc = request.form['description']
        now = datetime.now().strftime("%d %b %Y, %I:%M %p")

        image_filename = ''
        file = request.files.get('issue_image')
        if file and file.filename and allowed_file(file.filename):
            ext = file.filename.rsplit('.', 1)[1].lower()
            image_filename = f"{uuid.uuid4().hex}.{ext}"
            file.save(os.path.join(UPLOAD_FOLDER, secure_filename(image_filename)))

        conn = sqlite3.connect('complaints.db')
        c = conn.cursor()
        c.execute(
            "INSERT INTO complaints (student_name, campus, room_no, category, priority, description, created_at, image_filename) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
            (name, campus, room, category, priority, desc, now, image_filename)
        )
        conn.commit()
        conn.close()
        return redirect(url_for('student_page'))

    complaints, stats = get_all_complaints()
    return render_template('student.html', complaints=complaints, stats=stats)

@app.route('/admin')
def admin_page():
    if not session.get('admin_logged_in'):
        return redirect(url_for('login'))

    complaints, stats = get_all_complaints()
    return render_template('admin.html', complaints=complaints, stats=stats)

@app.route('/api/complaints')
def api_complaints():
    complaints, stats = get_all_complaints()
    return jsonify({'complaints': complaints, 'stats': stats})

@app.route('/update/<int:id>', methods=['POST'])
def update_status(id):
    if not session.get('admin_logged_in'):
        return jsonify({'error': 'Unauthorized'}), 401

    data = request.get_json()
    conn = sqlite3.connect('complaints.db')
    c = conn.cursor()
    if 'status' in data:
        c.execute("UPDATE complaints SET status = ? WHERE id = ?", (data['status'], id))
    if 'admin_remark' in data:
        c.execute("UPDATE complaints SET admin_remark = ? WHERE id = ?", (data['admin_remark'], id))
    conn.commit()
    conn.close()

    _, stats = get_all_complaints()
    return jsonify({'success': True, 'stats': stats})

@app.route('/delete/<int:id>', methods=['POST'])
def delete_complaint(id):
    if not session.get('admin_logged_in'):
        return jsonify({'error': 'Unauthorized'}), 401

    conn = sqlite3.connect('complaints.db')
    c = conn.cursor()
    c.execute("DELETE FROM complaints WHERE id = ?", (id,))
    conn.commit()
    conn.close()

    _, stats = get_all_complaints()
    return jsonify({'success': True, 'stats': stats})

@app.route('/export')
def export_csv():
    if not session.get('admin_logged_in'):
        return redirect(url_for('login'))

    complaints, _ = get_all_complaints()
    output = io.StringIO()
    writer = csv.writer(output)
    writer.writerow(['ID', 'Student Name & USN', 'Campus', 'Hostel / Block & Room', 'Category', 'Priority', 'Description', 'Status', 'Admin Remark', 'Submitted At'])
    for c in complaints:
        writer.writerow([c['id'], c['student_name'], c['campus'], c['room_no'], c['category'], c['priority'], c['description'], c['status'], c['admin_remark'], c['created_at']])

    return Response(
        output.getvalue(),
        mimetype="text/csv",
        headers={"Content-Disposition": "attachment;filename=NIE_Mysuru_Complaints_Report.csv"}
    )

@app.route('/logout/<role>')
def logout(role):
    if role == 'admin':
        session.pop('admin_logged_in', None)
    elif role == 'student':
        session.pop('student_logged_in', None)
    return redirect(url_for('login'))

if __name__ == '__main__':
    init_db()
    app.run(debug=True)