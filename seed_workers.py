"""Add sample worker profiles for local demonstrations. Safe to run repeatedly."""
import os
import secrets
from datetime import date, timedelta
from werkzeug.security import generate_password_hash
from app import app, db

WORKERS = [
    ('Bala', 'Plumbing', 'Pune, Maharashtra', 450),
    ('Sarathi', 'Electrical', 'Pune, Maharashtra', 500),
    ('Ram', 'Cleaning', 'Pune, Maharashtra', 350),
    ('Mano', 'Carpentry', 'Pune, Maharashtra', 550),
]
DETAILS={'Bala':(5,'ITI Plumbing'), 'Sarathi':(6,'ITI Electrical'),
         'Ram':(3,'Housekeeping training'), 'Mano':(4,'ITI Carpentry')}
BIOS={
    'Bala':'Plumbing professional based in Tamil Nadu, available for household plumbing services.',
    'Sarathi':'Electrical services professional based in Tamil Nadu.',
    'Dharan':'Local service worker based in Tamil Nadu. Service details are being updated.',
    'Abi':'Appliance repair professional based in Tamil Nadu.',
    'Dharshine':'Local service worker based in Tamil Nadu. Service details are being updated.',
    'Mano':'Carpentry professional based in Tamil Nadu.',
    'Karthi':'Local service worker based in Tamil Nadu. Service details are being updated.',
    'Ram':'Cleaning services professional available for household cleaning requests.',
    'Pradeep':'Painting professional with 5 years of experience.',
    'Roshan':'Gardening professional with 2 years of experience.',
}

if __name__ == '__main__':
    with app.app_context():
        conn=db()
        for name, skill, location, rate in WORKERS:
            email=name.lower()+'@example.test'
            existing=conn.execute('SELECT id FROM users WHERE email=?',(email,)).fetchone()
            if existing:
                experience,qualification=DETAILS[name]
                conn.execute("UPDATE worker_profiles SET category=?,experience=?,qualification=? WHERE user_id=? AND category=''",
                             (skill,experience,qualification,existing['id']))
                continue
            password=os.environ.get('DEMO_WORKER_PASSWORD') or secrets.token_urlsafe(32)
            cur=conn.execute("INSERT INTO users(name,email,password,role,location,bio) VALUES(?,?,?,'worker',?,?)",
                             (name,email,generate_password_hash(password),location,'Sample '+skill+' professional for demonstration.'))
            worker_id=cur.lastrowid
            experience,qualification=DETAILS[name]
            conn.execute('INSERT INTO worker_profiles(user_id,skills,rate,category,experience,qualification) VALUES(?,?,?,?,?,?)',
                         (worker_id,skill,rate,skill,experience,qualification))
            for offset in range(1,8):
                day=(date.today()+timedelta(days=offset)).isoformat()
                conn.execute('INSERT INTO availability(worker_id,day,start_time,end_time) VALUES(?,?,?,?)',(worker_id,day,'09:00','17:00'))
            print('Added',name)
        if not conn.execute('SELECT id FROM users WHERE email=?',('pradeep@example.test',)).fetchone():
            cur=conn.execute("INSERT INTO users(name,email,password,role) VALUES(?,?,?,'worker')",
                             ('Pradeep','pradeep@example.test',generate_password_hash(secrets.token_urlsafe(32))))
            conn.execute('INSERT INTO worker_profiles(user_id,skills,category,experience,rate,available) VALUES(?,?,?,?,?,0)',
                         (cur.lastrowid,'Painting','Painting',5,0))
            print('Added Pradeep')
        for name,category,experience,rate in [('Roshan','Gardening',2,500),('Abi','Appliance Repair',1,450)]:
            email=name.lower()+'@example.test'
            if conn.execute('SELECT id FROM users WHERE email=?',(email,)).fetchone():
                continue
            cur=conn.execute("INSERT INTO users(name,email,password,role) VALUES(?,?,?,'worker')",
                             (name,email,generate_password_hash(secrets.token_urlsafe(32))))
            conn.execute('INSERT INTO worker_profiles(user_id,skills,category,experience,rate,available) VALUES(?,?,?,?,?,0)',
                         (cur.lastrowid,category,category,experience,rate))
            print('Added',name)
        for name in ('Dharan','Dharshine','Karthi'):
            email=name.lower()+'@example.test'
            if not conn.execute('SELECT id FROM users WHERE email=?',(email,)).fetchone():
                cur=conn.execute("INSERT INTO users(name,email,password,role,location) VALUES(?,?,?,'worker',?)",
                                 (name,email,generate_password_hash(secrets.token_urlsafe(32)),'Tamil Nadu, India'))
                conn.execute('INSERT INTO worker_profiles(user_id,skills,category,rate,available) VALUES(?,?,?,0,0)',
                             (cur.lastrowid,'',''))
                print('Added',name)
        for name,bio in BIOS.items():
            conn.execute("UPDATE users SET bio=? WHERE email=? AND role='worker'",(bio,name.lower()+'@example.test'))
        for name in ('Bala','Sarathi','Dharan','Abi','Dharshine','Mano','Karthi'):
            conn.execute("UPDATE users SET location=? WHERE email=? AND role='worker'",
                         ('Tamil Nadu, India',name.lower()+'@example.test'))
        conn.execute("UPDATE worker_profiles SET rate=450 WHERE user_id=(SELECT id FROM users WHERE email='pradeep@example.test' AND role='worker')")
        for name,rate in [('Dharan',450),('Dharshine',500),('Karthi',400)]:
            conn.execute("UPDATE worker_profiles SET rate=? WHERE user_id=(SELECT id FROM users WHERE email=? AND role='worker')",
                         (rate,name.lower()+'@example.test'))
        for name in ('Ram','Pradeep','Roshan'):
            conn.execute("UPDATE users SET location=? WHERE email=? AND role='worker'",
                         ('Tamil Nadu, India',name.lower()+'@example.test'))
        conn.commit()
