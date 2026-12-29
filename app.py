import os
import sqlite3
import tempfile
import calendar
import hashlib
import hmac
import math
import secrets
import smtplib
import json
import urllib.request
import urllib.parse
from email.message import EmailMessage
from itsdangerous import URLSafeTimedSerializer, BadSignature, SignatureExpired
from datetime import timedelta
from datetime import date, datetime, timedelta, timezone
from functools import wraps
from translations import LANGUAGES, translate

from flask import Flask, abort, flash, g, jsonify, redirect, render_template, request, session, url_for
from flask_babel import Babel
from werkzeug.security import check_password_hash, generate_password_hash

app = Flask(__name__)
IS_VERCEL = bool(os.environ.get('VERCEL'))
USE_DEMO_DATABASE = os.environ.get('USE_DEMO_DATABASE', '1' if IS_VERCEL else '0') == '1'
# Vercel's deployment bundle is read-only. Keep the mutable SQLite copy under
# /tmp even if DATABASE_PATH was configured for a local/persistent-disk host.
default_database = os.path.join(tempfile.gettempdir(), 'hyperlocal.db') if IS_VERCEL else os.path.join(app.root_path, 'instance', 'hyperlocal.db')
database_path = default_database if IS_VERCEL else (os.environ.get('DATABASE_PATH') or default_database)
app.config.update(SECRET_KEY=os.environ.get("SECRET_KEY") or secrets.token_hex(32), DATABASE=database_path)
app.config.update(SESSION_COOKIE_HTTPONLY=True, SESSION_COOKIE_SAMESITE='Lax', MAX_CONTENT_LENGTH=64 * 1024)
app.config['PERMANENT_SESSION_LIFETIME']=timedelta(days=30)
app.config['BABEL_DEFAULT_LOCALE']='en'
app.config['LANGUAGES']=list(LANGUAGES)

def get_locale():
    return session.get('lang') or request.accept_languages.best_match(app.config['LANGUAGES']) or app.config['BABEL_DEFAULT_LOCALE']

babel=Babel(app,locale_selector=get_locale)
CATEGORIES = ["Plumbing", "Electrical", "Cleaning", "Painting", "Carpentry", "Appliance Repair", "Gardening", "Moving"]

def db():
    if "db" not in g:
        os.makedirs(os.path.dirname(app.config["DATABASE"]), exist_ok=True)
        g.db = sqlite3.connect(app.config["DATABASE"])
        g.db.row_factory = sqlite3.Row
        g.db.execute("PRAGMA foreign_keys=ON")
    return g.db

@app.teardown_appcontext
def close_db(_=None):
    conn = g.pop("db", None)
    if conn is not None: conn.close()

@app.context_processor
def template_context():
    if 'csrf_token' not in session: session['csrf_token']=secrets.token_urlsafe(32)
    language=get_locale()
    return {"today": date.today().isoformat(), "csrf_token": session['csrf_token'],
            'language':language,'languages':LANGUAGES,'t':lambda value:translate(value,language)}

@app.route('/set_language/<lang>')
def set_language(lang):
    if lang not in app.config['LANGUAGES']: abort(404)
    session['lang']=lang
    target=request.args.get('next','/')
    return redirect(target if target.startswith('/') and not target.startswith('//') and '\\' not in target else url_for('welcome'))

def init_db():
    conn = db()
    conn.executescript('''
    CREATE TABLE IF NOT EXISTS users(id INTEGER PRIMARY KEY, name TEXT NOT NULL, email TEXT UNIQUE NOT NULL, password TEXT NOT NULL, role TEXT NOT NULL CHECK(role IN ('customer','worker','admin')), phone TEXT DEFAULT '', location TEXT DEFAULT '', bio TEXT DEFAULT '', created_at TEXT DEFAULT CURRENT_TIMESTAMP);
    CREATE TABLE IF NOT EXISTS worker_profiles(user_id INTEGER PRIMARY KEY REFERENCES users(id) ON DELETE CASCADE, skills TEXT NOT NULL, rate REAL NOT NULL DEFAULT 0, available INTEGER NOT NULL DEFAULT 1);
    CREATE TABLE IF NOT EXISTS bookings(id INTEGER PRIMARY KEY, customer_id INTEGER NOT NULL REFERENCES users(id), worker_id INTEGER NOT NULL REFERENCES users(id), category TEXT NOT NULL, details TEXT NOT NULL, service_date TEXT NOT NULL, service_time TEXT NOT NULL, address TEXT NOT NULL, status TEXT NOT NULL DEFAULT 'pending', created_at TEXT DEFAULT CURRENT_TIMESTAMP);
    CREATE TABLE IF NOT EXISTS availability(id INTEGER PRIMARY KEY, worker_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE, day TEXT NOT NULL, start_time TEXT NOT NULL, end_time TEXT NOT NULL, UNIQUE(worker_id,day,start_time));
    CREATE TABLE IF NOT EXISTS messages(id INTEGER PRIMARY KEY, booking_id INTEGER NOT NULL REFERENCES bookings(id) ON DELETE CASCADE, sender_id INTEGER NOT NULL REFERENCES users(id), body TEXT NOT NULL, created_at TEXT DEFAULT CURRENT_TIMESTAMP);
    CREATE TABLE IF NOT EXISTS reviews(id INTEGER PRIMARY KEY, booking_id INTEGER UNIQUE NOT NULL REFERENCES bookings(id), customer_id INTEGER NOT NULL REFERENCES users(id), worker_id INTEGER NOT NULL REFERENCES users(id), rating INTEGER NOT NULL CHECK(rating BETWEEN 1 AND 5), comment TEXT DEFAULT '', created_at TEXT DEFAULT CURRENT_TIMESTAMP);
    ''')
    # Add fields to databases created by earlier versions of the application.
    columns = {row['name'] for row in conn.execute('PRAGMA table_info(bookings)')}
    profile_columns={row['name'] for row in conn.execute('PRAGMA table_info(worker_profiles)')}
    for name,definition in {'category':"TEXT DEFAULT ''",'experience':'INTEGER DEFAULT 0',
                            'qualification':"TEXT DEFAULT ''",'profile_photo':"TEXT DEFAULT ''"}.items():
        if name not in profile_columns:
            conn.execute(f'ALTER TABLE worker_profiles ADD COLUMN {name} {definition}')
    conn.execute('''CREATE VIEW IF NOT EXISTS workers AS SELECT u.id worker_id,u.name,u.email,u.phone,
      u.location address,p.category,p.skills,p.experience,p.qualification,u.bio description,
      p.profile_photo,p.rate service_charge,CASE WHEN p.available THEN 'Available' ELSE 'Busy' END availability
      FROM users u JOIN worker_profiles p ON p.user_id=u.id WHERE u.role='worker' ''')
    for name, definition in {
        'duration_hours': 'REAL NOT NULL DEFAULT 1',
        'hourly_rate': 'REAL NOT NULL DEFAULT 0',
        'otp_nonce': 'TEXT', 'otp_expires': 'TEXT', 'otp_attempts': 'INTEGER NOT NULL DEFAULT 0'
    }.items():
        if name not in columns:
            conn.execute(f'ALTER TABLE bookings ADD COLUMN {name} {definition}')
            if name=='hourly_rate':
                conn.execute('UPDATE bookings SET hourly_rate=COALESCE((SELECT rate FROM worker_profiles WHERE user_id=bookings.worker_id),0)')
    if not conn.execute("SELECT id FROM users WHERE role='admin'").fetchone():
        conn.execute("INSERT INTO users(name,email,password,role) VALUES(?,?,?,'admin')", ("Administrator", "admin@local.test", generate_password_hash(os.environ.get("ADMIN_PASSWORD", "Admin123!"))))
    conn.commit()

@app.before_request
def load_user():
    if request.method=='POST':
        supplied=request.headers.get('X-CSRF-Token') or request.form.get('csrf_token','')
        expected=session.get('csrf_token','')
        if not expected or not supplied or not supplied.isascii() or not hmac.compare_digest(expected,supplied): abort(400)
    g.user = db().execute("SELECT * FROM users WHERE id=?", (session.get("user_id"),)).fetchone() if session.get("user_id") else None

def login_required(role=None):
    def deco(fn):
        @wraps(fn)
        def wrapped(*args, **kwargs):
            if not g.user:
                endpoint='customer_login' if role=='customer' else 'worker_login' if role=='worker' else 'login' if role=='admin' else 'welcome'
                return redirect(url_for(endpoint, next=request.path))
            if role and g.user['role'] != role: abort(403)
            return fn(*args, **kwargs)
        return wrapped
    return deco

def worker_card_query(category='', location=''):
    sql = '''SELECT u.*,p.skills,p.rate,p.available,p.category,p.experience,p.qualification,p.profile_photo,COALESCE(AVG(r.rating),0) rating,COUNT(DISTINCT r.id) review_count,
      (SELECT COUNT(*) FROM bookings b WHERE b.worker_id=u.id AND b.status IN ('pending','confirmed')) active_jobs,
      EXISTS(SELECT 1 FROM availability a WHERE a.worker_id=u.id AND a.day>=date('now','localtime')) has_slots
      FROM users u JOIN worker_profiles p ON p.user_id=u.id LEFT JOIN reviews r ON r.worker_id=u.id WHERE u.role='worker' '''
    args=[]
    if category: sql += " AND lower(p.skills) LIKE ?"; args.append('%'+category.lower()+'%')
    if location: sql += " AND lower(u.location) LIKE ?"; args.append('%'+location.lower()+'%')
    sql += " GROUP BY u.id ORDER BY (p.available AND has_slots) DESC, rating DESC, active_jobs ASC, u.name ASC"
    return db().execute(sql,args).fetchall()

def valid_day(value):
    try: return date.fromisoformat(value).isoformat() == value
    except (ValueError, TypeError): return False

def valid_time(value):
    try: return datetime.strptime(value, '%H:%M').strftime('%H:%M') == value
    except (ValueError, TypeError): return False

def valid_rate(value):
    try:
        rate = float(value)
        return rate if math.isfinite(rate) and 0 <= rate <= 100000 else None
    except (ValueError, TypeError): return None

def completion_code(booking_id, nonce):
    payload = f'{booking_id}:{nonce}'.encode()
    digest = hmac.new(str(app.config['SECRET_KEY']).encode(), payload, hashlib.sha256).digest()
    return f'{int.from_bytes(digest[:8], "big") % 1000000:06d}'

def otp_active(booking):
    return bool(booking['otp_nonce'] and booking['otp_expires'] and
                datetime.fromisoformat(booking['otp_expires']) > datetime.now(timezone.utc) and booking['otp_attempts'] < 5)

@app.route('/welcome')
def welcome():
    return render_template('welcome.html')

@app.route('/')
@app.route('/services')
def index():
    category=request.args.get('category','').strip()
    raw_location=request.args.get('location','').strip()
    display_location=raw_location or 'Erode, Tamil Nadu'
    filter_location='' if raw_location.lower() in ('', 'erode, tamil nadu', 'erode') else raw_location
    day=request.args.get('day',''); time=request.args.get('time',''); exclude=request.args.get('exclude',type=int)
    is_filtered=bool(category or filter_location or day or time or exclude)
    workers=worker_card_query(category,filter_location)
    if exclude: workers=[w for w in workers if w['id']!=exclude]
    if day and time and valid_day(day) and valid_time(time):
        workers=[w for w in workers if w['available'] and slot_fits(w['id'],day,time,1)]
    all_workers=worker_card_query()
    worker_map={w['name'].lower(): w for w in all_workers}
    return render_template(
        'index.html',
        categories=CATEGORIES,
        workers=workers,
        worker_map=worker_map,
        selected_category=category,
        location=display_location,
        raw_location=raw_location,
        selected_day=day,
        selected_time=time,
        is_filtered=is_filtered,
    )

def slot_fits(worker_id, day, time, duration):
    start=datetime.fromisoformat(day+'T'+time); end=start+timedelta(hours=duration)
    if start<=datetime.now(): return False
    slots=db().execute('SELECT start_time,end_time FROM availability WHERE worker_id=? AND day=?',(worker_id,day)).fetchall()
    if not any(datetime.fromisoformat(day+'T'+s['start_time'])<=start and end<=datetime.fromisoformat(day+'T'+s['end_time']) for s in slots): return False
    bookings=db().execute("SELECT service_time,duration_hours FROM bookings WHERE worker_id=? AND service_date=? AND status IN ('pending','confirmed')",(worker_id,day)).fetchall()
    return not any(start<datetime.fromisoformat(day+'T'+b['service_time'])+timedelta(hours=b['duration_hours']) and end>datetime.fromisoformat(day+'T'+b['service_time']) for b in bookings)

@app.route('/workers/<int:worker_id>')
def worker_detail(worker_id):
    worker=next((w for w in worker_card_query() if w['id']==worker_id),None)
    if not worker: abort(404)
    reviews=db().execute('SELECT r.rating,r.comment,r.created_at,u.name FROM reviews r JOIN users u ON u.id=r.customer_id WHERE r.worker_id=? ORDER BY r.created_at DESC',(worker_id,)).fetchall()
    slots=db().execute('SELECT * FROM availability WHERE worker_id=? AND day>=? ORDER BY day,start_time',(worker_id,date.today().isoformat())).fetchall()
    return render_template('worker.html',worker=worker,reviews=reviews,slots=slots)

@app.route('/register', methods=['GET','POST'])
def register():
    initial_role=request.args.get('role','customer')
    if request.method=='POST':
        name=request.form.get('name','').strip(); email=request.form.get('email','').strip().lower(); password=request.form.get('password',''); role=request.form.get('role','customer')
        location=request.form.get('location','').strip(); phone=request.form.get('phone','').strip(); skills=request.form.get('skills','').strip(); bio=request.form.get('bio','').strip()
        rate=valid_rate(request.form.get('rate') or '0')
        try: experience=int(request.form.get('experience') or 0)
        except ValueError: experience=-1
        category=request.form.get('category','').strip(); qualification=request.form.get('qualification','').strip(); photo=request.form.get('profile_photo','').strip()
        if phone and db().execute('SELECT id FROM users WHERE phone=?',(phone,)).fetchone():
            flash('That mobile number is already registered.', 'error')
            return render_template('auth.html',mode='register',initial_role=role)
        if not name or len(name)>100 or '@' not in email or len(email)>254 or len(password)<8 or role not in ('customer','worker') or (role=='worker' and (not skills or not location or rate is None or len(skills)>300 or len(location)>150 or len(bio)>500 or len(phone)>30 or not 0<=experience<=80 or len(category)>100 or len(qualification)>100 or len(photo)>255)):
            flash('Check your details. Use a valid email, an 8 character password, and add worker skills.', 'error')
        else:
            try:
                cur=db().execute('INSERT INTO users(name,email,password,role,location,phone,bio) VALUES(?,?,?,?,?,?,?)',(name,email,generate_password_hash(password),role,location,phone,bio))
                if role=='worker': db().execute('INSERT INTO worker_profiles(user_id,skills,rate,category,experience,qualification,profile_photo) VALUES(?,?,?,?,?,?,?)',(cur.lastrowid,skills,rate,category or skills.split(',')[0].strip(),experience,qualification,photo))
                db().commit(); session['user_id']=cur.lastrowid; flash('Your account is ready. Welcome!', 'success'); return redirect(url_for('dashboard'))
            except sqlite3.IntegrityError: flash('That email is already registered.', 'error')
            except ValueError: flash('Please enter a valid hourly rate.', 'error')
    return render_template('auth.html', mode='register', initial_role=initial_role)

@app.route('/login', methods=['GET','POST'])
def login():
    return handle_login('admin')

@app.route('/customer/login', methods=['GET','POST'])
def customer_login():
    return handle_login('customer')

@app.route('/worker/login',methods=['GET','POST'])
def worker_login():
    return handle_login('worker')

def handle_login(role=None):
    if request.method=='POST':
        identifier=request.form.get('email','').strip().lower()
        user=db().execute("SELECT * FROM users WHERE lower(email)=? OR (phone<>'' AND phone=?)",(identifier,identifier)).fetchone()
        if user and check_password_hash(user['password'],request.form.get('password','')) and (not role or user['role']==role):
            if role=='customer':
                address=request.form.get('address','').strip()
                if len(address)>300:
                    flash('Address must be 300 characters or fewer.', 'error')
                    return render_template('portal.html',role=role,google_enabled=bool(os.environ.get('GOOGLE_CLIENT_ID') and os.environ.get('GOOGLE_CLIENT_SECRET')))
                if address:
                    db().execute('UPDATE users SET location=? WHERE id=?',(address,user['id'])); db().commit()
            target=request.args.get('next','')
            language=get_locale(); session.clear(); session['lang']=language; session['user_id']=user['id']; session.permanent=request.form.get('remember')=='on'
            return redirect(target if target.startswith('/') and not target.startswith('//') and '\\' not in target else url_for('dashboard'))
        flash('Email or password is incorrect.', 'error')
    if role in ('customer','worker'): return render_template('portal.html',role=role,google_enabled=bool(os.environ.get('GOOGLE_CLIENT_ID') and os.environ.get('GOOGLE_CLIENT_SECRET')))
    return render_template('auth.html',mode='login')

def reset_serializer():
    return URLSafeTimedSerializer(app.config['SECRET_KEY'],salt='password-reset')

def password_version(user):
    return hashlib.sha256(user['password'].encode()).hexdigest()

def public_base_url():
    configured=os.environ.get('PUBLIC_BASE_URL','').strip().rstrip('/')
    if configured: return configured
    root=request.url_root.rstrip('/')
    if IS_VERCEL and root.startswith('http://'):
        root='https://'+root[len('http://'):]
    return root

@app.route('/forgot-password',methods=['GET','POST'])
def forgot_password():
    if request.method=='POST':
        email=request.form.get('email','').strip().lower()
        if not os.environ.get('SMTP_HOST') or not os.environ.get('MAIL_FROM'):
            flash('Password recovery email is not configured. Contact the platform administrator.', 'error')
        else:
            user=db().execute('SELECT * FROM users WHERE email=?',(email,)).fetchone()
            if user:
                token=reset_serializer().dumps({'id':user['id'],'version':password_version(user)})
                base=public_base_url()
                mail=EmailMessage(); mail['Subject']='Reset your Near & Now password'; mail['From']=os.environ['MAIL_FROM']; mail['To']=user['email']
                mail.set_content('Reset your password within 30 minutes: '+base+url_for('reset_password',token=token))
                try:
                    with smtplib.SMTP(os.environ['SMTP_HOST'],int(os.environ.get('SMTP_PORT','587')),timeout=10) as smtp:
                        smtp.starttls()
                        if os.environ.get('SMTP_USER'): smtp.login(os.environ['SMTP_USER'],os.environ.get('SMTP_PASSWORD',''))
                        smtp.send_message(mail)
                except (OSError,smtplib.SMTPException): app.logger.exception('Password recovery email delivery failed')
            flash('If that email is registered, a reset link will be sent.', 'success')
    return render_template('recovery.html',reset=False)

@app.route('/reset-password/<token>',methods=['GET','POST'])
def reset_password(token):
    try:
        payload=reset_serializer().loads(token,max_age=1800)
        user=db().execute('SELECT * FROM users WHERE id=?',(payload['id'],)).fetchone()
        if not user or not hmac.compare_digest(password_version(user),payload['version']): raise BadSignature('Invalid token')
    except (BadSignature,SignatureExpired,KeyError,TypeError):
        flash('This reset link is invalid or expired.', 'error'); return redirect(url_for('forgot_password'))
    if request.method=='POST':
        password=request.form.get('password','')
        if len(password)<8 or password!=request.form.get('confirm',''):
            flash('Use at least 8 characters and confirm the password.', 'error')
        else:
            db().execute('UPDATE users SET password=? WHERE id=?',(generate_password_hash(password),user['id'])); db().commit()
            session.clear(); flash('Password updated. Please sign in.', 'success'); return redirect(url_for('welcome'))
    return render_template('recovery.html',reset=True)

@app.route('/auth/google')
def google_start():
    if not os.environ.get('GOOGLE_CLIENT_ID') or not os.environ.get('GOOGLE_CLIENT_SECRET'): abort(404)
    state=secrets.token_urlsafe(32); session['google_state']=state
    params={'client_id':os.environ['GOOGLE_CLIENT_ID'],'redirect_uri':google_callback_url(),'response_type':'code','scope':'openid email profile','state':state}
    return redirect('https://accounts.google.com/o/oauth2/v2/auth?'+urllib.parse.urlencode(params))

def google_callback_url():
    return public_base_url()+url_for('google_callback')

@app.route('/auth/google/callback')
def google_callback():
    state=session.pop('google_state',''); supplied=request.args.get('state',''); code=request.args.get('code','')
    if not state or not supplied.isascii() or not hmac.compare_digest(state,supplied) or not code: abort(400)
    data=urllib.parse.urlencode({'code':code,'client_id':os.environ.get('GOOGLE_CLIENT_ID',''),'client_secret':os.environ.get('GOOGLE_CLIENT_SECRET',''),'redirect_uri':google_callback_url(),'grant_type':'authorization_code'}).encode()
    try:
        with urllib.request.urlopen('https://oauth2.googleapis.com/token',data=data,timeout=10) as response: token=json.load(response)['access_token']
        req=urllib.request.Request('https://openidconnect.googleapis.com/v1/userinfo',headers={'Authorization':'Bearer '+token})
        with urllib.request.urlopen(req,timeout=10) as response: info=json.load(response)
    except (OSError,ValueError,KeyError):
        flash('Google sign-in could not be completed.', 'error'); return redirect(url_for('customer_login'))
    if not info.get('email_verified') or not info.get('email'): abort(400)
    email=info['email'].strip().lower(); user=db().execute('SELECT * FROM users WHERE email=?',(email,)).fetchone()
    if user and user['role']!='customer':
        flash('This email belongs to a different account type.', 'error'); return redirect(url_for('customer_login'))
    if not user:
        cur=db().execute("INSERT INTO users(name,email,password,role) VALUES(?,?,?,'customer')",(str(info.get('name') or email)[:100],email,generate_password_hash(secrets.token_urlsafe(48))))
        db().commit(); user_id=cur.lastrowid
    else: user_id=user['id']
    language=get_locale(); session.clear(); session['lang']=language; session['user_id']=user_id; return redirect(url_for('dashboard'))

@app.route('/logout',methods=['POST'])
def logout():
    language=get_locale(); session.clear(); session['lang']=language
    return redirect(url_for('welcome'))

@app.route('/dashboard')
@login_required()
def dashboard():
    if g.user['role']=='admin': return redirect(url_for('admin'))
    if g.user['role']=='worker':
        bookings=db().execute('SELECT b.*,u.name customer_name FROM bookings b JOIN users u ON u.id=b.customer_id WHERE worker_id=? ORDER BY service_date,service_time',(g.user['id'],)).fetchall()
        slots=db().execute('SELECT * FROM availability WHERE worker_id=? AND day>=? ORDER BY day,start_time',(g.user['id'],date.today().isoformat())).fetchall()
        month=request.args.get('month',date.today().strftime('%Y-%m'))
        try: month_start=date.fromisoformat(month+'-01')
        except ValueError: month_start=date.today().replace(day=1)
        if not 2000<=month_start.year<=2100: month_start=date.today().replace(day=1)
        weeks=calendar.Calendar(firstweekday=0).monthdatescalendar(month_start.year,month_start.month)
        previous=(month_start-timedelta(days=1)).strftime('%Y-%m')
        following=(month_start.replace(day=28)+timedelta(days=4)).strftime('%Y-%m')
        earnings=sum(b['hourly_rate']*b['duration_hours'] for b in bookings if b['status']=='completed')
        return render_template('dashboard.html',bookings=bookings,slots=slots,kind='worker',weeks=weeks,month_start=month_start,previous=previous,following=following,earnings=earnings)
    bookings=db().execute('SELECT b.*,u.name worker_name,u.location worker_location FROM bookings b JOIN users u ON u.id=b.worker_id WHERE customer_id=? ORDER BY created_at DESC',(g.user['id'],)).fetchall()
    codes={b['id']:completion_code(b['id'],b['otp_nonce']) for b in bookings if b['status']=='confirmed' and otp_active(b)}
    return render_template('dashboard.html',bookings=bookings,slots=[],kind='customer',codes=codes)

@app.route('/profile',methods=['GET','POST'])
@login_required('worker')
def profile():
    if g.user['role']!='worker': abort(403)
    worker=db().execute('SELECT * FROM worker_profiles WHERE user_id=?',(g.user['id'],)).fetchone()
    if request.method=='POST':
        name=request.form.get('name','').strip(); location=request.form.get('location','').strip()
        skills=request.form.get('skills','').strip(); bio=request.form.get('bio','').strip(); phone=request.form.get('phone','').strip()
        rate=valid_rate(request.form.get('rate'))
        try: experience=int(request.form.get('experience') or 0)
        except ValueError: experience=-1
        category=request.form.get('category','').strip(); qualification=request.form.get('qualification','').strip(); photo=request.form.get('profile_photo','').strip()
        if not name or len(name)>100 or not location or len(location)>150 or not skills or len(skills)>300 or len(bio)>500 or len(phone)>30 or rate is None or not 0<=experience<=80 or len(category)>100 or len(qualification)>100 or len(photo)>255:
            flash('Check the profile fields and hourly rate.', 'error')
        else:
            db().execute('UPDATE users SET name=?,location=?,bio=?,phone=? WHERE id=?',(name,location,bio,phone,g.user['id']))
            db().execute('UPDATE worker_profiles SET skills=?,rate=?,available=?,category=?,experience=?,qualification=?,profile_photo=? WHERE user_id=?',(skills,rate,int(request.form.get('available')=='on'),category,experience,qualification,photo,g.user['id']))
            db().commit(); flash('Profile updated.', 'success'); return redirect(url_for('dashboard'))
    return render_template('profile.html',worker=worker)

@app.route('/api/workers/<int:worker_id>/availability')
def worker_availability(worker_id):
    worker=db().execute('SELECT rate,available FROM worker_profiles WHERE user_id=?',(worker_id,)).fetchone()
    if not worker: abort(404)
    slots=db().execute('SELECT day,start_time,end_time FROM availability WHERE worker_id=? AND day>=? ORDER BY day,start_time',(worker_id,date.today().isoformat())).fetchall()
    free=[]
    for s in slots:
        start=datetime.fromisoformat(s['day']+'T'+s['start_time']); end=datetime.fromisoformat(s['day']+'T'+s['end_time'])
        now=datetime.now().replace(second=0,microsecond=0)+timedelta(minutes=1)
        intervals=[(max(start,now),end)] if end>now else []
        jobs=db().execute("SELECT service_time,duration_hours FROM bookings WHERE worker_id=? AND service_date=? AND status IN ('pending','confirmed')",(worker_id,s['day'])).fetchall()
        for job in jobs:
            a=datetime.fromisoformat(s['day']+'T'+job['service_time']); b=a+timedelta(hours=job['duration_hours'])
            remaining=[]
            for left,right in intervals:
                if b<=left or a>=right: remaining.append((left,right))
                else:
                    if left<a: remaining.append((left,a))
                    if b<right: remaining.append((b,right))
            intervals=remaining
        for left,right in intervals:
            if left<right:
                free.append(dict(day=left.date().isoformat(),start_time=left.strftime('%H:%M'),end_time=right.strftime('%H:%M')))
    return jsonify(rate=worker['rate'],available=bool(worker['available']),slots=free if worker['available'] else [])

@app.route('/book/<int:worker_id>',methods=['POST'])
@login_required('customer')
def book(worker_id):
    worker=db().execute("SELECT u.id,u.location,p.skills,p.rate,p.available FROM users u JOIN worker_profiles p ON p.user_id=u.id WHERE u.id=?",(worker_id,)).fetchone()
    day=request.form.get('service_date',''); time=request.form.get('service_time',''); category=request.form.get('category','').strip(); details=request.form.get('details','').strip(); address=request.form.get('address','').strip()
    try: duration=float(request.form.get('duration_hours','1'))
    except ValueError: duration=0
    if not worker or not worker['available'] or not category or category.lower() not in worker['skills'].lower() or not details or not address or len(details)>1000 or len(address)>300 or not valid_day(day) or not valid_time(time) or day<date.today().isoformat() or not math.isfinite(duration) or not 0.5<=duration<=12:
        flash('Please check the service, address and date.', 'error'); return redirect(url_for('index'))
    start=datetime.fromisoformat(day+'T'+time); end=start+timedelta(hours=duration)
    if start<=datetime.now():
        flash('Choose a future start time.', 'error'); return redirect(url_for('index'))
    # Serialize checks and insertion so simultaneous requests cannot reserve the same time.
    db().execute('BEGIN IMMEDIATE')
    slots=db().execute('SELECT start_time,end_time FROM availability WHERE worker_id=? AND day=?',(worker_id,day)).fetchall()
    fits=any(datetime.fromisoformat(day+'T'+s['start_time'])<=start and end<=datetime.fromisoformat(day+'T'+s['end_time']) for s in slots)
    existing=db().execute("SELECT service_date,service_time,duration_hours FROM bookings WHERE worker_id=? AND service_date=? AND status IN ('pending','confirmed')",(worker_id,day)).fetchall()
    conflict=any(start<datetime.fromisoformat(b['service_date']+'T'+b['service_time'])+timedelta(hours=b['duration_hours']) and end>datetime.fromisoformat(b['service_date']+'T'+b['service_time']) for b in existing)
    if not fits or conflict:
        db().rollback(); flash('That time is unavailable. Here are other workers with an open slot.', 'error')
        return redirect(url_for('index',category=category,location=worker['location'],day=day,time=time,exclude=worker_id)+'#pros')
    db().execute('INSERT INTO bookings(customer_id,worker_id,category,details,service_date,service_time,address,duration_hours,hourly_rate) VALUES(?,?,?,?,?,?,?,?,?)',(g.user['id'],worker_id,category,details,day,time,address,duration,worker['rate'])); db().commit()
    flash('Booking request sent. You can message your worker from your dashboard.', 'success'); return redirect(url_for('dashboard'))

@app.route('/availability',methods=['POST'])
@login_required('worker')
def add_availability():
    day=request.form.get('day',''); start=request.form.get('start_time',''); end=request.form.get('end_time','')
    if not valid_day(day) or day<date.today().isoformat() or not valid_time(start) or not valid_time(end) or end<=start: flash('Choose a future date and a valid time range.', 'error')
    elif db().execute('SELECT id FROM availability WHERE worker_id=? AND day=? AND start_time<? AND end_time>?',(g.user['id'],day,end,start)).fetchone(): flash('This time overlaps an existing slot.', 'error')
    else:
        try: db().execute('INSERT INTO availability(worker_id,day,start_time,end_time) VALUES(?,?,?,?)',(g.user['id'],day,start,end)); db().commit(); flash('Availability added.', 'success')
        except sqlite3.IntegrityError: flash('That availability slot already exists.', 'error')
    return redirect(url_for('dashboard'))

@app.route('/availability/<int:slot_id>/remove',methods=['POST'])
@login_required('worker')
def remove_availability(slot_id):
    slot=db().execute('SELECT * FROM availability WHERE id=? AND worker_id=?',(slot_id,g.user['id'])).fetchone()
    if not slot: abort(403)
    if db().execute("SELECT id FROM bookings WHERE worker_id=? AND service_date=? AND status IN ('pending','confirmed') AND service_time>=? AND service_time<?",(g.user['id'],slot['day'],slot['start_time'],slot['end_time'])).fetchone():
        flash('This slot has an active booking and cannot be removed.', 'error')
    else:
        db().execute('DELETE FROM availability WHERE id=?',(slot_id,)); db().commit(); flash('Availability removed.', 'success')
    return redirect(url_for('dashboard',month=slot['day'][:7]))

@app.route('/booking/<int:booking_id>/status',methods=['POST'])
@login_required()
def booking_status(booking_id):
    booking=db().execute('SELECT * FROM bookings WHERE id=?',(booking_id,)).fetchone()
    if not booking or g.user['id'] not in (booking['worker_id'],booking['customer_id']) and g.user['role']!='admin': abort(403)
    status=request.form.get('status')
    allowed={'pending':['confirmed','declined','cancelled'],'confirmed':['cancelled']}
    if status not in allowed.get(booking['status'],[]): abort(400)
    if g.user['role']=='worker' and status not in ('confirmed','declined','completed'): abort(403)
    if g.user['role']=='customer' and status!='cancelled': abort(403)
    db().execute('UPDATE bookings SET status=? WHERE id=?',(status,booking_id)); db().commit(); flash('Booking updated.', 'success'); return redirect(url_for('dashboard'))

@app.route('/booking/<int:booking_id>/completion/request',methods=['POST'])
@login_required('worker')
def request_completion(booking_id):
    booking=db().execute("SELECT * FROM bookings WHERE id=? AND worker_id=? AND status='confirmed'",(booking_id,g.user['id'])).fetchone()
    if not booking: abort(403)
    if booking['otp_nonce'] and booking['otp_expires'] and datetime.fromisoformat(booking['otp_expires']) > datetime.now(timezone.utc):
        if booking['otp_attempts']>=5:
            flash('Too many attempts. Wait until the code expires before requesting another.', 'error')
        else:
            flash('A completion code is already active. Ask the customer for it.', 'success')
    else:
        expires=(datetime.now(timezone.utc)+timedelta(minutes=15)).isoformat()
        db().execute('UPDATE bookings SET otp_nonce=?,otp_expires=?,otp_attempts=0 WHERE id=?',(secrets.token_hex(24),expires,booking_id))
        db().commit(); flash('Completion code requested. The customer can see it on their dashboard for 15 minutes.', 'success')
    return redirect(url_for('dashboard'))

@app.route('/booking/<int:booking_id>/completion/verify',methods=['POST'])
@login_required('worker')
def verify_completion(booking_id):
    conn=db(); conn.execute('BEGIN IMMEDIATE')
    booking=conn.execute("SELECT * FROM bookings WHERE id=? AND worker_id=? AND status='confirmed'",(booking_id,g.user['id'])).fetchone()
    if not booking or not otp_active(booking):
        conn.rollback(); flash('Code expired or unavailable. Request a new code.', 'error')
    else:
        code=request.form.get('code','').strip()
        if len(code)==6 and code.isascii() and code.isdigit() and hmac.compare_digest(code,completion_code(booking_id,booking['otp_nonce'])):
            conn.execute("UPDATE bookings SET status='completed',otp_nonce=NULL,otp_expires=NULL,otp_attempts=0 WHERE id=?",(booking_id,))
            conn.commit(); flash('Service verified and completed.', 'success')
        else:
            conn.execute('UPDATE bookings SET otp_attempts=otp_attempts+1 WHERE id=?',(booking_id,)); conn.commit()
            flash('Incorrect code. After five attempts, request a new code.', 'error')
    return redirect(url_for('dashboard'))

@app.route('/booking/<int:booking_id>/review',methods=['POST'])
@login_required('customer')
def review(booking_id):
    booking=db().execute("SELECT * FROM bookings WHERE id=? AND customer_id=? AND status='completed'",(booking_id,g.user['id'])).fetchone()
    try: rating=int(request.form.get('rating','0'))
    except ValueError: rating=0
    comment=request.form.get('comment','').strip()
    if not booking or rating not in range(1,6) or len(comment)>1000: flash('Review could not be saved. Confirm the job is complete and rating is 1–5.', 'error')
    else:
        try: db().execute('INSERT INTO reviews(booking_id,customer_id,worker_id,rating,comment) VALUES(?,?,?,?,?)',(booking_id,g.user['id'],booking['worker_id'],rating,comment)); db().commit(); flash('Thanks for sharing your review.', 'success')
        except sqlite3.IntegrityError: flash('This booking already has a review.', 'error')
    return redirect(url_for('dashboard'))

@app.route('/api/booking/<int:booking_id>/messages',methods=['GET','POST'])
@login_required()
def messages(booking_id):
    booking=db().execute('SELECT * FROM bookings WHERE id=?',(booking_id,)).fetchone()
    if not booking or g.user['id'] not in (booking['customer_id'],booking['worker_id']) and g.user['role']!='admin': abort(403)
    if request.method=='POST':
        body=request.get_json(silent=True) or {}; message=str(body.get('body','')).strip()
        if not message or len(message)>1000: return jsonify(error='Message must be 1 to 1000 characters.'),400
        db().execute('INSERT INTO messages(booking_id,sender_id,body) VALUES(?,?,?)',(booking_id,g.user['id'],message)); db().commit()
    rows=db().execute('SELECT m.*,u.name sender FROM messages m JOIN users u ON u.id=m.sender_id WHERE booking_id=? ORDER BY m.id',(booking_id,)).fetchall()
    return jsonify([dict(id=r['id'],sender=r['sender'],sender_id=r['sender_id'],body=r['body'],created_at=r['created_at']) for r in rows])

@app.route('/admin')
@login_required('admin')
def admin():
    conn=db(); counts={x:conn.execute('SELECT COUNT(*) FROM users WHERE role=?',(x,)).fetchone()[0] for x in ('customer','worker')}; counts['bookings']=conn.execute('SELECT COUNT(*) FROM bookings').fetchone()[0]
    users=conn.execute('SELECT id,name,email,role,location,created_at FROM users ORDER BY created_at DESC LIMIT 100').fetchall()
    bookings=conn.execute('SELECT b.*,c.name customer_name,w.name worker_name FROM bookings b JOIN users c ON c.id=b.customer_id JOIN users w ON w.id=b.worker_id ORDER BY b.created_at DESC LIMIT 100').fetchall()
    return render_template('admin.html',counts=counts,users=users,bookings=bookings)

@app.route('/admin/booking/<int:booking_id>/status',methods=['POST'])
@login_required('admin')
def admin_status(booking_id):
    status=request.form.get('status')
    if status not in ('pending','confirmed','declined','cancelled'): abort(400)
    if db().execute("SELECT id FROM bookings WHERE id=? AND status='completed'",(booking_id,)).fetchone(): abort(400)
    db().execute('UPDATE bookings SET status=? WHERE id=?',(status,booking_id)); db().commit(); return redirect(url_for('admin'))

@app.errorhandler(403)
def forbidden(_): return render_template('error.html',code=403,message='You do not have access to this page.'),403
@app.errorhandler(404)
def not_found(_): return render_template('error.html',code=404,message='We could not find that page.'),404

def sync_demo_workers():
    """Add missing sample profiles without changing any existing account."""
    demo_path=os.path.join(app.root_path,'database','demo.sqlite3')
    if not os.path.isfile(demo_path) or os.path.abspath(demo_path)==os.path.abspath(app.config['DATABASE']): return
    source=sqlite3.connect(f'file:{demo_path.replace(chr(92), "/")}?mode=ro',uri=True)
    source.row_factory=sqlite3.Row
    try:
        rows=source.execute('''SELECT u.id source_id,u.name,u.email,u.password,u.phone,u.location,u.bio,
          p.skills,p.rate,p.available,p.category,p.experience,p.qualification,p.profile_photo
          FROM users u JOIN worker_profiles p ON p.user_id=u.id WHERE u.role='worker' ''').fetchall()
        allowed={name+'@example.test' for name in ('bala','sarathi','ram','mano','pradeep','roshan','abi','dharan','dharshine','karthi')}
        conn=db()
        for row in rows:
            if row['email'] not in allowed: continue
            # Do not adopt or overwrite an account that happens to use a demo
            # email address. This also makes repeated cold starts idempotent.
            existing=conn.execute('SELECT id FROM users WHERE lower(email)=lower(?)',(row['email'],)).fetchone()
            if existing: continue
            cur=conn.execute("INSERT INTO users(name,email,password,role,phone,location,bio) VALUES(?,?,?,'worker',?,?,?)",
                             (row['name'],row['email'],row['password'],row['phone'],row['location'],row['bio']))
            worker_id=cur.lastrowid
            conn.execute('''INSERT INTO worker_profiles(user_id,skills,rate,available,category,experience,qualification,profile_photo)
              VALUES(?,?,?,?,?,?,?,?)''',
              (worker_id,row['skills'],row['rate'],row['available'],row['category'],row['experience'],row['qualification'],row['profile_photo']))
            for slot in source.execute('SELECT day,start_time,end_time FROM availability WHERE worker_id=? AND day>=?',(row['source_id'],date.today().isoformat())):
                conn.execute('INSERT INTO availability(worker_id,day,start_time,end_time) VALUES(?,?,?,?)',
                             (worker_id,slot['day'],slot['start_time'],slot['end_time']))
        conn.commit()
    finally: source.close()

with app.app_context():
    init_db()
    if USE_DEMO_DATABASE: sync_demo_workers()

if __name__=='__main__': app.run(debug=os.environ.get('FLASK_DEBUG')=='1')
