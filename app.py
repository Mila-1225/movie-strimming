from flask import Flask, render_template, request, redirect, url_for, session, flash, jsonify
from flask_socketio import SocketIO, join_room, leave_room, emit
from werkzeug.security import generate_password_hash, check_password_hash
from werkzeug.utils import secure_filename
import os
import json
import random
import string
import time
from datetime import datetime
from functools import wraps

# -------------------------
# INITIALIZATION
# -------------------------
app = Flask(__name__)
app.secret_key = "marvel_verse_secret_key_2025"

# SocketIO with threading mode (compatible with most environments)
socketio = SocketIO(app, async_mode='threading', cors_allowed_origins="*")

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DB_FILE = os.path.join(BASE_DIR, 'users.json')
UPLOAD_FOLDER = os.path.join(BASE_DIR, 'static/uploads')
ROOMS_FILE = os.path.join(BASE_DIR, 'rooms.json')

ALLOWED_EXTENSIONS = {'mp4', 'mkv', 'avi', 'mov', 'webm'}
MAX_FILE_SIZE = 500 * 1024 * 1024  # 500MB

app.config['UPLOAD_FOLDER'] = UPLOAD_FOLDER
app.config['MAX_CONTENT_LENGTH'] = MAX_FILE_SIZE

# Ensure folders exist
os.makedirs(UPLOAD_FOLDER, exist_ok=True)

# Marvel character avatars
MARVEL_AVATARS = [
    '🦸‍♂️', '🦸‍♀️', '🦹‍♂️', '🦹‍♀️', '🤖', '⚡', '🛡️', '🔨',
    '🧙‍♂️', '🐾', '🕷️', '💪', '🌌', '⭐', '🔥', '❄️'
]

# -------------------------
# JSON DATABASE HANDLERS
# -------------------------
def load_users():
    if not os.path.exists(DB_FILE):
        return {"users": []}
    try:
        with open(DB_FILE, 'r') as f:
            return json.load(f)
    except:
        return {"users": []}

def save_users(data):
    with open(DB_FILE, 'w') as f:
        json.dump(data, f, indent=4)

def load_rooms():
    if not os.path.exists(ROOMS_FILE):
        return {"rooms": {}}
    try:
        with open(ROOMS_FILE, 'r') as f:
            return json.load(f)
    except:
        return {"rooms": {}}

def save_rooms(data):
    with open(ROOMS_FILE, 'w') as f:
        json.dump(data, f, indent=4)

# -------------------------
# HELPER FUNCTIONS
# -------------------------
def allowed_file(filename):
    return '.' in filename and filename.rsplit('.', 1)[1].lower() in ALLOWED_EXTENSIONS

def login_required(f):
    @wraps(f)
    def decorated_function(*args, **kwargs):
        if 'username' not in session:
            flash('Please login to access this page!', 'danger')
            return redirect(url_for('login'))
        return f(*args, **kwargs)
    return decorated_function

def get_user_avatar(username):
    """Generate consistent avatar for user"""
    if not username:
        return MARVEL_AVATARS[0]
    # Use username to pick consistent avatar
    index = sum(ord(c) for c in username) % len(MARVEL_AVATARS)
    return MARVEL_AVATARS[index]

# -------------------------
# ROUTES
# -------------------------
@app.route('/')
def index():
    if 'username' in session:
        return redirect(url_for('movies'))
    return redirect(url_for('login'))

@app.route('/register', methods=['GET', 'POST'])
def register():
    if request.method == 'POST':
        username = request.form['username'].strip()
        password = request.form['password']
        confirm_password = request.form.get('confirm_password', '')

        if not username or not password:
            flash('Username and password required!', 'danger')
            return redirect(url_for('register'))

        if password != confirm_password:
            flash('Passwords do not match!', 'danger')
            return redirect(url_for('register'))

        if len(password) < 4:
            flash('Password must be at least 4 characters!', 'danger')
            return redirect(url_for('register'))

        data = load_users()

        if any(u['username'].lower() == username.lower() for u in data['users']):
            flash('Username already exists! Choose another hero name.', 'danger')
            return redirect(url_for('register'))

        data['users'].append({
            "username": username,
            "password": generate_password_hash(password),
            "created_at": datetime.now().isoformat(),
            "avatar": get_user_avatar(username)
        })

        save_users(data)
        flash(f'Welcome to MarvelVerse, {username}! Now login to begin.', 'success')
        return redirect(url_for('login'))

    return render_template('register.html')

@app.route('/login', methods=['GET', 'POST'])
def login():
    if request.method == 'POST':
        username = request.form['username'].strip()
        password = request.form['password']

        data = load_users()
        user = next((u for u in data['users'] if u['username'].lower() == username.lower()), None)

        if user and check_password_hash(user['password'], password):
            session['username'] = user['username']
            session['avatar'] = user.get('avatar', get_user_avatar(username))
            flash(f'⚡ Welcome back, {username}! Excelsior! ⚡', 'success')
            return redirect(url_for('movies'))

        flash('Invalid credentials! Check your hero ID and password.', 'danger')

    return render_template('login.html')

@app.route('/logout')
def logout():
    username = session.get('username', 'Guest')
    session.clear()
    flash(f'{username} has left the MarvelVerse. Until next time!', 'info')
    return redirect(url_for('login'))

@app.route('/movies', methods=['GET', 'POST'])
@login_required
def movies():
    if request.method == 'POST':
        file = request.files.get('movie')

        if not file or file.filename == '':
            flash('No file selected! Choose a Marvel moment to upload.', 'danger')
            return redirect(url_for('movies'))

        if file and allowed_file(file.filename):
            filename = secure_filename(file.filename)
            timestamp = int(time.time())
            unique_name = f"{timestamp}_{random.randint(1000,9999)}_{filename}"

            file_path = os.path.join(app.config['UPLOAD_FOLDER'], unique_name)
            file.save(file_path)

            flash(f'🎬 "{filename}" uploaded successfully! Added to the Marvel Vault.', 'success')
        else:
            flash('Invalid file type! Only MP4, MKV, AVI, MOV, WEBM are allowed.', 'danger')

    movies_list = []
    for f in os.listdir(app.config['UPLOAD_FOLDER']):
        if any(f.endswith(ext) for ext in ['.mp4', '.mkv', '.avi', '.mov', '.webm']):
            file_path = os.path.join(app.config['UPLOAD_FOLDER'], f)
            file_size = os.path.getsize(file_path)
            file_modified = os.path.getmtime(file_path)
            movies_list.append({
                'filename': f,
                'size': file_size,
                'size_mb': round(file_size / (1024 * 1024), 1),
                'modified': datetime.fromtimestamp(file_modified).strftime('%Y-%m-%d')
            })

    # Sort by newest first
    movies_list.sort(key=lambda x: x['modified'], reverse=True)

    return render_template('movies.html', movies=movies_list, username=session['username'], avatar=session.get('avatar'))

@app.route('/delete_movie/<filename>', methods=['POST'])
@login_required
def delete_movie(filename):
    path = os.path.join(app.config['UPLOAD_FOLDER'], filename)

    if os.path.exists(path):
        os.remove(path)
        flash(f'🗑️ Movie deleted from the Vault!', 'success')
    else:
        flash('File not found!', 'danger')

    return redirect(url_for('movies'))

@app.route('/create_room', methods=['POST'])
@login_required
def create_room():
    movie = request.form['movie']

    # Generate unique room code
    while True:
        room_code = ''.join(random.choices(string.ascii_uppercase + string.digits, k=6))
        rooms_data = load_rooms()
        if room_code not in rooms_data['rooms']:
            break

    # Store room info
    rooms_data = load_rooms()
    rooms_data['rooms'][room_code] = {
        'movie': movie,
        'created_by': session['username'],
        'created_at': datetime.now().isoformat(),
        'users': [],
        'current_time': 0,
        'is_playing': False
    }
    save_rooms(rooms_data)

    session['room'] = room_code
    session['movie'] = movie

    flash(f'🎉 Room created! Share code: {room_code} with your friends.', 'success')
    return redirect(url_for('room', room_code=room_code))

@app.route('/join_room', methods=['POST'])
@login_required
def join_room_route():
    room_code = request.form['room_code'].strip().upper()

    rooms_data = load_rooms()
    if room_code not in rooms_data['rooms']:
        flash('❌ Room not found! Check the code and try again.', 'danger')
        return redirect(url_for('movies'))

    room = rooms_data['rooms'][room_code]
    session['room'] = room_code
    session['movie'] = room['movie']

    flash(f'🚀 Joined room {room_code}! Watching {room["movie"]}', 'success')
    return redirect(url_for('room', room_code=room_code))

@app.route('/room/<room_code>')
@login_required
def room(room_code):
    rooms_data = load_rooms()
    if room_code not in rooms_data['rooms']:
        flash('Room no longer exists!', 'danger')
        return redirect(url_for('movies'))

    room_info = rooms_data['rooms'][room_code]
    movie = room_info['movie']

    return render_template(
        'room.html',
        room_code=room_code,
        username=session['username'],
        avatar=session.get('avatar'),
        movie=movie,
        created_by=room_info['created_by']
    )

@app.route('/rooms_list')
@login_required
def rooms_list():
    rooms_data = load_rooms()
    active_rooms = []

    for code, info in rooms_data['rooms'].items():
        active_rooms.append({
            'code': code,
            'movie': info['movie'],
            'created_by': info['created_by'],
            'users_count': len(info.get('users', [])),
            'created_at': info['created_at']
        })

    return render_template('rooms_list.html', rooms=active_rooms)

# -------------------------
# SOCKET EVENTS
# -------------------------
@socketio.on('join')
def handle_join(data):
    room = data['room']
    username = data['username']
    avatar = data.get('avatar', get_user_avatar(username))

    join_room(room)

    # Update room users list
    rooms_data = load_rooms()
    if room in rooms_data['rooms']:
        if username not in rooms_data['rooms'][room].get('users', []):
            rooms_data['rooms'][room].setdefault('users', []).append(username)
            save_rooms(rooms_data)

    # Send current video state to new user
    if room in rooms_data['rooms']:
        emit('sync_video', {
            'current_time': rooms_data['rooms'][room].get('current_time', 0),
            'is_playing': rooms_data['rooms'][room].get('is_playing', False)
        }, room=request.sid)

    # Notify room
    emit('message', {
        'user': 'System',
        'avatar': '🤖',
        'msg': f'{username} joined the watch party!',
        'timestamp': datetime.now().strftime('%H:%M')
    }, room=room)

    # Update user list
    emit('user_list', {
        'users': rooms_data['rooms'].get(room, {}).get('users', [])
    }, room=room)

@socketio.on('send_message')
def handle_message(data):
    emit('message', {
        'user': data['username'],
        'avatar': data.get('avatar', get_user_avatar(data['username'])),
        'msg': data['msg'],
        'timestamp': datetime.now().strftime('%H:%M')
    }, room=data['room'])

@socketio.on('video_control')
def handle_video_control(data):
    room = data['room']
    action = data['action']

    rooms_data = load_rooms()
    if room in rooms_data['rooms']:
        if action == 'play':
            rooms_data['rooms'][room]['is_playing'] = True
            save_rooms(rooms_data)
            emit('video_control', {'action': 'play'}, room=room, skip_sid=request.sid)
        elif action == 'pause':
            rooms_data['rooms'][room]['is_playing'] = False
            save_rooms(rooms_data)
            emit('video_control', {'action': 'pause'}, room=room, skip_sid=request.sid)
        elif action == 'seek':
            current_time = data.get('current_time', 0)
            rooms_data['rooms'][room]['current_time'] = current_time
            save_rooms(rooms_data)
            emit('video_control', {'action': 'seek', 'current_time': current_time}, room=room, skip_sid=request.sid)

@socketio.on('typing')
def handle_typing(data):
    emit('typing', {
        'username': data['username'],
        'avatar': data.get('avatar', get_user_avatar(data['username'])),
        'is_typing': data['is_typing']
    }, room=data['room'], skip_sid=request.sid)

@socketio.on('leave')
def handle_leave(data):
    room = data['room']
    username = data['username']

    leave_room(room)

    # Remove user from room list
    rooms_data = load_rooms()
    if room in rooms_data['rooms']:
        if username in rooms_data['rooms'][room].get('users', []):
            rooms_data['rooms'][room]['users'].remove(username)
            save_rooms(rooms_data)

    emit('message', {
        'user': 'System',
        'avatar': '🤖',
        'msg': f'{username} left the watch party',
        'timestamp': datetime.now().strftime('%H:%M')
    }, room=room)

    # Update user list
    if room in rooms_data['rooms']:
        emit('user_list', {
            'users': rooms_data['rooms'][room].get('users', [])
        }, room=room)

@socketio.on('disconnect')
def handle_disconnect():
    # Optional: handle cleanup
    pass

# -------------------------
# ERROR HANDLERS
# -------------------------
@app.errorhandler(413)
def too_large(e):
    flash('File too large! Maximum size is 500MB.', 'danger')
    return redirect(url_for('movies'))

@app.errorhandler(404)
def not_found(e):
    return render_template('404.html'), 404

# -------------------------
# RUN APPLICATION
# -------------------------
if __name__ == '__main__':
    print("⚡ MARVELVERSE - Starting up...")
    print(f"📁 Upload folder: {UPLOAD_FOLDER}")
    print(f"🌐 Server running at http://localhost:8000")
    socketio.run(app, host='0.0.0.0', port=8000, debug=True)
