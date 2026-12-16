from datetime import date

from flask import Flask, request, render_template, session, redirect, url_for
from werkzeug.security import generate_password_hash, check_password_hash
import mysql.connector
from mysql.connector import Error

app = Flask(__name__)
app.secret_key = 'PASTE-A-LONG-RANDOM-STRING-HERE'
app.config.update(SESSION_COOKIE_HTTPONLY=True, SESSION_COOKIE_SAMESITE='Lax')

DB = dict(host='127.0.0.1', user='root', password='Mulugeta#4185', database='church_db')
TYPES = ['Tithe', 'Building Fund', 'Other Gift']


def run(sql, params=(), write=False):
    """Run one SQL statement. SELECT returns rows; writes are committed."""
    conn = mysql.connector.connect(**DB)
    try:
        cur = conn.cursor(dictionary=True)
        cur.execute(sql, params)
        if write:
            conn.commit()
            return cur.lastrowid
        return cur.fetchall()
    finally:
        conn.close()


def member_options():
    return run('SELECT MemberID, CONCAT(LastName, ", ", FirstName) AS n FROM MEMBER ORDER BY LastName')


@app.template_filter('money')
def money(value):
    return '${:,.2f}'.format(float(value or 0))


# ======================================================== Login / Logout / Register
@app.before_request
def require_login():
    """Every page except login, register and static files needs a logged-in user."""
    if request.endpoint in ('login', 'register', 'static'):
        return None
    if 'user' not in session:
        return redirect(url_for('login', next=request.path))
    return None


def safe_next(target):
    """Only allow redirects to pages inside this site."""
    if target and target.startswith('/') and not target.startswith('//'):
        return target
    return url_for('dashboard')


@app.route('/login', methods=['GET', 'POST'])
def login():
    if 'user' in session:
        return redirect(url_for('dashboard'))
    msg = None
    nxt = request.values.get('next', '')
    if request.method == 'POST':
        username = request.form['username'].strip()
        rows = run('SELECT UserID, Username, PasswordHash FROM APP_USER WHERE Username=%s', (username,))
        if rows and check_password_hash(rows[0]['PasswordHash'], request.form['password']):
            session.clear()
            session['user'] = rows[0]['Username']
            session['uid'] = rows[0]['UserID']
            return redirect(safe_next(nxt))
        msg = ('err', 'Invalid username or password.')
    return render_template('login.html', title='Log in', msg=msg, next=nxt)


@app.route('/register', methods=['GET', 'POST'])
def register():
    msg = None
    if request.method == 'POST':
        username = request.form['username'].strip()
        email = request.form['email'].strip()
        pw, pw2 = request.form['password'], request.form['confirm']
        if len(username) < 3:
            msg = ('err', 'Username must be at least 3 characters.')
        elif '@' not in email or '.' not in email:
            msg = ('err', 'Please enter a valid email address.')
        elif len(pw) < 8:
            msg = ('err', 'Password must be at least 8 characters.')
        elif pw != pw2:
            msg = ('err', 'The two passwords do not match.')
        else:
            try:
                run('INSERT INTO APP_USER (Username, Email, PasswordHash) VALUES (%s,%s,%s)',
                    (username, email, generate_password_hash(pw)), write=True)
                return render_template('login.html', title='Log in',
                                       msg=('ok', 'Account created. Please log in.'), next='')
            except Error as e:
                if e.errno == 1062:
                    msg = ('err', 'That username or email is already taken.')
                else:
                    msg = ('err', 'Could not create account: ' + e.msg)
    return render_template('register.html', title='Create account', msg=msg)


@app.route('/logout', methods=['POST'])
def logout():
    session.clear()
    return redirect(url_for('login'))


# ---------------------------------------------------------------- Dashboard
@app.route('/')
def dashboard():
    scalar = lambda sql: list(run(sql)[0].values())[0]
    stats = {
        'members': scalar('SELECT COUNT(*) FROM MEMBER'),
        'clergy': scalar('SELECT COUNT(*) FROM CLERGY'),
        'council': scalar('SELECT COUNT(*) FROM PARISH_COUNCIL'),
        'ssm': scalar('SELECT COUNT(*) FROM SUNDAY_SCHOOL_MANAGEMENT'),
        'gifts': scalar('SELECT COUNT(*) FROM DONATION'),
        'total': scalar('SELECT COALESCE(SUM(Amount),0) FROM DONATION'),
        'events': scalar('SELECT COUNT(*) FROM CHURCH_EVENT'),
        'signups': scalar('SELECT COUNT(*) FROM PARTICIPATES_IN'),
    }
    by_type = run('SELECT DonationType AS name, SUM(Amount) AS total, COUNT(*) AS gifts '
                  'FROM DONATION GROUP BY DonationType ORDER BY total DESC')
    biggest = max([float(r['total']) for r in by_type], default=1) or 1
    for r in by_type:
        r['pct'] = round(float(r['total']) / biggest * 100)
    recent = run("SELECT d.DonationDate, d.DonationType, d.Amount, "
                 "COALESCE(CONCAT(m.FirstName,' ',m.LastName),'Anonymous') AS donor "
                 "FROM DONATION d LEFT JOIN MEMBER m ON m.MemberID = d.MemberID "
                 "ORDER BY d.DonationDate DESC, d.DonationID DESC LIMIT 6")
    top_donors = run("SELECT CONCAT(m.FirstName,' ',m.LastName) AS name, COUNT(*) AS gifts, SUM(d.Amount) AS total "
                     "FROM MEMBER m JOIN DONATION d ON d.MemberID = m.MemberID "
                     "GROUP BY m.MemberID, name ORDER BY total DESC LIMIT 5")
    events = run("SELECT e.EventName, e.DateOfEvent, e.Location, COUNT(p.MemberID) AS n "
                 "FROM CHURCH_EVENT e LEFT JOIN PARTICIPATES_IN p ON p.EventName = e.EventName "
                 "GROUP BY e.EventName, e.DateOfEvent, e.Location ORDER BY e.DateOfEvent DESC LIMIT 5")
    return render_template('dashboard.html', title='Dashboard', stats=stats, by_type=by_type,
                           recent=recent, top_donors=top_donors, events=events)


# ------------------------------------------------------------------ Members
@app.route('/members', methods=['GET', 'POST'])
def members():
    msg = None
    if request.method == 'POST':
        f, action = request.form, request.form.get('action')
        try:
            if action == 'add':
                run('INSERT INTO MEMBER (FirstName,MiddleName,LastName,Gender,DateOfBirth,Email,'
                    'PhoneNumber,JoinDate,Address) VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s)',
                    (f['first'], f['middle'] or None, f['last'], f['gender'], f['dob'],
                     f['email'], f['phone'], f['join'], f['address']), write=True)
                msg = ('ok', 'Member added.')
            elif action == 'update':
                run('UPDATE MEMBER SET Email=%s, PhoneNumber=%s, Address=%s WHERE MemberID=%s',
                    (f['email'], f['phone'], f['address'], f['id']), write=True)
                msg = ('ok', 'Member updated.')
            elif action == 'delete':
                run('DELETE FROM MEMBER WHERE MemberID=%s', (f['id'],), write=True)
                msg = ('ok', 'Member deleted.')
        except Error as e:
            msg = ('err', 'Rejected by database: ' + e.msg)
    s = request.args.get('q', '').strip()
    like = '%' + s + '%'
    rows = run('SELECT * FROM MEMBER WHERE FirstName LIKE %s OR LastName LIKE %s OR Email LIKE %s '
               'ORDER BY LastName, FirstName LIMIT 200', (like, like, like))
    return render_template('members.html', title='Members', msg=msg, rows=rows, s=s)


# ------------------------------------------------------------ Parish Council
@app.route('/council', methods=['GET', 'POST'])
def council():
    msg = None
    if request.method == 'POST':
        f, action = request.form, request.form.get('action')
        try:
            if action == 'add':
                run('INSERT INTO PARISH_COUNCIL (MemberID, Title, LeadResponsible, AdditionalResponsible) '
                    'VALUES (%s,%s,%s,%s)',
                    (f['member'], f['title'], f['lead'], f['extra'] or None), write=True)
                msg = ('ok', 'Council member added.')
            elif action == 'delete':
                run('DELETE FROM PARISH_COUNCIL WHERE MemberID=%s', (f['id'],), write=True)
                msg = ('ok', 'Council member removed.')
        except Error as e:
            msg = ('err', 'Rejected by database: ' + e.msg)
    rows = run("SELECT pc.MemberID, CONCAT(m.FirstName,' ',m.LastName) AS name, pc.Title, "
               "pc.LeadResponsible, pc.AdditionalResponsible, m.Email, m.PhoneNumber "
               "FROM PARISH_COUNCIL pc JOIN MEMBER m ON m.MemberID = pc.MemberID ORDER BY pc.Title")
    return render_template('council.html', title='Parish Council', msg=msg, rows=rows,
                           members_=member_options())


# --------------------------------------------------- Sunday School Management
@app.route('/sunday-school', methods=['GET', 'POST'])
def sunday_school():
    msg = None
    if request.method == 'POST':
        f, action = request.form, request.form.get('action')
        try:
            if action == 'add':
                run('INSERT INTO SUNDAY_SCHOOL_MANAGEMENT (MemberID, DeptChair, DeptName, DeptBudget, Responsible) '
                    'VALUES (%s,%s,%s,%s,%s)',
                    (f['member'], 1 if f.get('chair') else 0, f['dept'], f['budget'], f['responsible']),
                    write=True)
                msg = ('ok', 'Sunday school staff member added.')
            elif action == 'update':
                run('UPDATE SUNDAY_SCHOOL_MANAGEMENT SET DeptBudget=%s WHERE MemberID=%s',
                    (f['budget'], f['id']), write=True)
                msg = ('ok', 'Budget updated.')
            elif action == 'delete':
                run('DELETE FROM SUNDAY_SCHOOL_MANAGEMENT WHERE MemberID=%s', (f['id'],), write=True)
                msg = ('ok', 'Staff member removed.')
        except Error as e:
            msg = ('err', 'Rejected by database: ' + e.msg)
    rows = run("SELECT s.MemberID, CONCAT(m.FirstName,' ',m.LastName) AS name, s.DeptName, s.DeptChair, "
               "s.DeptBudget, s.Responsible FROM SUNDAY_SCHOOL_MANAGEMENT s "
               "JOIN MEMBER m ON m.MemberID = s.MemberID ORDER BY s.DeptBudget DESC")
    total = sum(float(r['DeptBudget']) for r in rows)
    return render_template('sunday_school.html', title='Sunday School Management', msg=msg,
                           rows=rows, total=total, members_=member_options())


# ------------------------------------------------- Clergy + Gospel Preaching
@app.route('/clergy', methods=['GET', 'POST'])
def clergy():
    msg = None
    if request.method == 'POST':
        f, action = request.form, request.form.get('action')
        try:
            if action == 'add':
                run('INSERT INTO CLERGY (MemberID, ClergyPosition, OrdinationDate, ServicesStartDate) '
                    'VALUES (%s,%s,%s,%s)', (f['member'], f['position'], f['ordained'], f['started']),
                    write=True)
                msg = ('ok', 'Clergy member added.')
            elif action == 'delete':
                run('DELETE FROM CLERGY WHERE ClergyID=%s', (f['id'],), write=True)
                msg = ('ok', 'Clergy member removed (their preachings were removed too).')
            elif action == 'add_preaching':
                nxt = run('SELECT COALESCE(MAX(PreacherID),100)+1 AS n FROM GOSPEL_PREACHING')[0]['n']
                run('INSERT INTO GOSPEL_PREACHING (ClergyID, PreacherID, PreacherName, PreachingDate) '
                    'VALUES (%s,%s,%s,%s)', (f['clergy'], nxt, f['preacher'], f['date']), write=True)
                msg = ('ok', 'Preaching recorded.')
            elif action == 'delete_preaching':
                run('DELETE FROM GOSPEL_PREACHING WHERE ClergyID=%s AND PreacherID=%s',
                    (f['clergy'], f['preacher_id']), write=True)
                msg = ('ok', 'Preaching removed.')
        except Error as e:
            msg = ('err', 'Rejected by database: ' + e.msg)
    rows = run("SELECT c.ClergyID, CONCAT(m.FirstName,' ',m.LastName) AS name, c.ClergyPosition, "
               "c.OrdinationDate, c.ServicesStartDate, COUNT(g.PreacherID) AS preachings "
               "FROM CLERGY c JOIN MEMBER m ON m.MemberID = c.MemberID "
               "LEFT JOIN GOSPEL_PREACHING g ON g.ClergyID = c.ClergyID "
               "GROUP BY c.ClergyID, name, c.ClergyPosition, c.OrdinationDate, c.ServicesStartDate "
               "ORDER BY c.OrdinationDate")
    preachings = run("SELECT g.ClergyID, g.PreacherID, g.PreacherName, g.PreachingDate, "
                     "CONCAT(m.FirstName,' ',m.LastName) AS host "
                     "FROM GOSPEL_PREACHING g JOIN CLERGY c ON c.ClergyID = g.ClergyID "
                     "JOIN MEMBER m ON m.MemberID = c.MemberID ORDER BY g.PreachingDate DESC")
    return render_template('clergy.html', title='Clergy', msg=msg, rows=rows, preachings=preachings,
                           members_=member_options())


# ------------------------------------------------------------- Departments
@app.route('/departments', methods=['GET', 'POST'])
def departments():
    msg = None
    if request.method == 'POST':
        f, action = request.form, request.form.get('action')
        try:
            if action == 'add':
                run('INSERT INTO MEMBER_DEPARTMENT (MemberID, Department) VALUES (%s,%s)',
                    (f['member'], f['dept']), write=True)
                msg = ('ok', 'Member added to department.')
            elif action == 'delete':
                run('DELETE FROM MEMBER_DEPARTMENT WHERE MemberID=%s AND Department=%s',
                    (f['member'], f['dept']), write=True)
                msg = ('ok', 'Member removed from department.')
        except Error as e:
            msg = ('err', 'Rejected by database: ' + e.msg)
    summary = run('SELECT Department, COUNT(*) AS members FROM MEMBER_DEPARTMENT '
                  'GROUP BY Department ORDER BY members DESC')
    rows = run("SELECT md.MemberID, CONCAT(m.FirstName,' ',m.LastName) AS name, md.Department "
               "FROM MEMBER_DEPARTMENT md JOIN MEMBER m ON m.MemberID = md.MemberID "
               "ORDER BY md.Department, m.LastName")
    return render_template('departments.html', title='Departments', msg=msg, summary=summary,
                           rows=rows, members_=member_options())


# ---------------------------------------------------------------- Donations
@app.route('/donations', methods=['GET', 'POST'])
def donations():
    msg = None
    if request.method == 'POST':
        f = request.form
        try:
            run('INSERT INTO DONATION (MemberID,DonationType,DonationDate,Amount) VALUES (%s,%s,%s,%s)',
                (f['member'] or None, f['type'], f['date'], f['amount']), write=True)
            msg = ('ok', 'Donation recorded.')
        except Error as e:
            msg = ('err', 'Rejected by database: ' + e.msg)
    t = request.args.get('type', '')
    rows = run('SELECT d.DonationID, d.DonationDate, d.DonationType, d.Amount, '
               'COALESCE(CONCAT(m.FirstName," ",m.LastName), "Anonymous") AS Donor '
               'FROM DONATION d LEFT JOIN MEMBER m ON m.MemberID = d.MemberID '
               'WHERE (%s = "" OR d.DonationType = %s) ORDER BY d.DonationDate DESC LIMIT 100', (t, t))
    return render_template('donations.html', title='Donations', msg=msg, members_=member_options(),
                           rows=rows, types=TYPES, t=t, today=date.today().isoformat())


# ------------------------------------------------------------------- Events
@app.route('/events', methods=['GET', 'POST'])
def events():
    msg = None
    if request.method == 'POST':
        try:
            run('INSERT INTO PARTICIPATES_IN (MemberID, EventName) VALUES (%s,%s)',
                (request.form['member'], request.form['event']), write=True)
            msg = ('ok', 'Participant registered.')
        except Error as e:
            msg = ('err', 'Rejected by database: ' + e.msg)
    ev = run('SELECT e.EventName, e.DateOfEvent, e.Location, e.EventType, COUNT(p.MemberID) AS n '
             'FROM CHURCH_EVENT e LEFT JOIN PARTICIPATES_IN p ON p.EventName = e.EventName '
             'GROUP BY e.EventName, e.DateOfEvent, e.Location, e.EventType ORDER BY e.DateOfEvent')
    view = request.args.get('view')
    people = run('SELECT m.FirstName, m.LastName, m.Email FROM PARTICIPATES_IN p '
                 'JOIN MEMBER m ON m.MemberID = p.MemberID WHERE p.EventName = %s ORDER BY m.LastName',
                 (view,)) if view else None
    return render_template('events.html', title='Church Events', msg=msg, ev=ev,
                           members_=member_options(), view=view, people=people)


# ------------------------------------------------------------------ Reports
REPORTS = {
    'Top donors': 'SELECT CONCAT(m.FirstName," ",m.LastName) AS Member, COUNT(*) AS Gifts, SUM(d.Amount) AS Total '
                  'FROM MEMBER m JOIN DONATION d ON d.MemberID=m.MemberID GROUP BY m.MemberID, Member '
                  'ORDER BY Total DESC LIMIT 10',
    'Giving by type and year': 'SELECT YEAR(DonationDate) AS Yr, DonationType, SUM(Amount) AS Total '
                               'FROM DONATION GROUP BY Yr, DonationType ORDER BY Yr, Total DESC',
    'Event attendance': 'SELECT e.EventName, e.DateOfEvent, COUNT(p.MemberID) AS Participants '
                        'FROM CHURCH_EVENT e LEFT JOIN PARTICIPATES_IN p ON p.EventName=e.EventName '
                        'GROUP BY e.EventName, e.DateOfEvent ORDER BY e.DateOfEvent',
    'Members who never donated': 'SELECT m.MemberID, m.FirstName, m.LastName, m.JoinDate FROM MEMBER m '
                                 'WHERE NOT EXISTS (SELECT 1 FROM DONATION d WHERE d.MemberID=m.MemberID)',
    'Clergy': 'SELECT CONCAT(m.FirstName," ",m.LastName) AS Clergy, c.ClergyPosition, c.OrdinationDate '
              'FROM CLERGY c JOIN MEMBER m ON m.MemberID=c.MemberID',
    'Donation audit log': 'SELECT * FROM DONATION_AUDIT ORDER BY AuditID DESC LIMIT 25',
}


@app.route('/reports')
def reports():
    results = [(name, run(sql)) for name, sql in REPORTS.items()]
    return render_template('reports.html', title='Reports', results=results)


if __name__ == '__main__':
    app.run(debug=True, use_reloader=False)