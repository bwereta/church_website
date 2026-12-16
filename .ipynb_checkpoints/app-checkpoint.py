from datetime import date

from flask import Flask, request, render_template
import mysql.connector
from mysql.connector import Error

app = Flask(__name__)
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


@app.template_filter('money')
def money(value):
    return '${:,.2f}'.format(float(value or 0))


# ---------------------------------------------------------------- Dashboard
@app.route('/')
def dashboard():
    scalar = lambda sql: list(run(sql)[0].values())[0]
    stats = {
        'members': scalar('SELECT COUNT(*) FROM MEMBER'),
        'clergy': scalar('SELECT COUNT(*) FROM CLERGY'),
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
    members_ = run('SELECT MemberID, CONCAT(LastName, ", ", FirstName) AS n FROM MEMBER ORDER BY LastName')
    rows = run('SELECT d.DonationID, d.DonationDate, d.DonationType, d.Amount, '
               'COALESCE(CONCAT(m.FirstName," ",m.LastName), "Anonymous") AS Donor '
               'FROM DONATION d LEFT JOIN MEMBER m ON m.MemberID = d.MemberID '
               'WHERE (%s = "" OR d.DonationType = %s) ORDER BY d.DonationDate DESC LIMIT 100', (t, t))
    return render_template('donations.html', title='Donations', msg=msg, members_=members_,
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
    members_ = run('SELECT MemberID, CONCAT(LastName, ", ", FirstName) AS n FROM MEMBER ORDER BY LastName')
    view = request.args.get('view')
    people = run('SELECT m.FirstName, m.LastName, m.Email FROM PARTICIPATES_IN p '
                 'JOIN MEMBER m ON m.MemberID = p.MemberID WHERE p.EventName = %s ORDER BY m.LastName',
                 (view,)) if view else None
    return render_template('events.html', title='Church Events', msg=msg, ev=ev,
                           members_=members_, view=view, people=people)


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