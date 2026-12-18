import sqlite3, io, base64, cups, qrcode
from urllib.parse import urlencode
import json, subprocess, threading, tempfile, re, secrets, os, time, hmac, getpass
from pathlib import Path
from datetime import timedelta
from werkzeug.security import generate_password_hash, check_password_hash
from flask import request, jsonify, session, render_template, redirect, abort
from pypdf import PdfReader, PdfWriter

QUEUE = os.getenv('PRINT_QUEUE','Canon2900')
VPA = os.getenv('UPI_ID','').strip()
PAYEE = os.getenv('UPI_NAME','').strip()
lock = threading.Lock()

def register_print(app):
    config = json.loads(Path(__file__).with_name('founder_secret.json').read_text())
    app.secret_key = config['key']
    app.config.update(SESSION_COOKIE_HTTPONLY=True, SESSION_COOKIE_SAMESITE='Strict', PERMANENT_SESSION_LIFETIME=timedelta(days=30))
    attempts = {}
    dbpath = Path(__file__).with_name('treasury.sqlite3')
    def db():
        c = sqlite3.connect(dbpath, timeout=10)
        c.row_factory = sqlite3.Row
        return c
    with db() as c:
        c.execute("CREATE TABLE IF NOT EXISTS orders (token TEXT PRIMARY KEY, jid TEXT, pages INTEGER, price INTEGER, payment TEXT, created REAL)")
        c.execute("CREATE TABLE IF NOT EXISTS settings (id INTEGER PRIMARY KEY, price INTEGER)")
        c.execute("INSERT OR IGNORE INTO settings VALUES (1,3)")
    def price():
        if not (VPA and PAYEE): return 0
        with db() as c: return c.execute('SELECT price FROM settings WHERE id=1').fetchone()[0]
    @app.get('/api/rate')
    def rate(): return jsonify(price=price())
    @app.get('/api/treasury')
    def treasury():
        if not session.get('founder'): abort(403)
        with db() as c: return jsonify(orders=[dict(r) for r in c.execute('SELECT * FROM orders ORDER BY created DESC')],price=price())
    @app.post('/api/treasury')
    def treasury_edit():
        if not session.get('founder'): abort(403)
        d=request.get_json()
        with db() as c:
            if 'price' in d:
                if type(d['price']) is not int or not 0 <= d['price'] <= 100: abort(400)
                c.execute('UPDATE settings SET price=? WHERE id=1',(d['price'],))
            elif d.get('payment') in ('verified','unpaid','waived'):
                c.execute("UPDATE orders SET payment=? WHERE token=? AND payment NOT IN ('founder','free')",(d['payment'],d.get('token')))
            else: abort(400)
        return jsonify(ok=True)
    @app.post('/api/checkout')
    def checkout():
        d=request.get_json(); n=d.get('pages')
        if type(n) is not int or not 1<=n<=50: abort(400)
        token=secrets.token_urlsafe(24); amount=n*price()
        session['quote']={'token':token,'pages':n,'amount':amount,'expires':time.time()+1800}
        if not amount: return jsonify(token=token,amount=0,qr=None)
        uri='upi://pay?'+urlencode({'pa':VPA,'pn':PAYEE,'am':str(amount)+'.00','cu':'INR','tn':'SmartPrint '+token[:10]})
        b=io.BytesIO(); qrcode.make(uri).save(b,format='PNG')
        return jsonify(token=token,amount=amount,qr='data:image/png;base64,'+base64.b64encode(b.getvalue()).decode())
    @app.before_request
    def protect_post():
        if request.method == 'POST' and request.path in ('/api/print','/founder','/founder/logout','/api/checkout','/api/treasury'):
            if request.headers.get('Origin') != request.host_url.rstrip('/'):
                abort(403)
    def founder():
        if session.get('founder'):
            return render_template('founder.html',power=os.getenv('ENABLE_POWER')=='yes')
        error = ''
        if request.method == 'POST':
            now = time.monotonic()
            ip = request.remote_addr
            recent = [t for t in attempts.get(ip, []) if now-t < 300]
            if len(recent) >= 5:
                return render_template('founder_login.html', error='Too many attempts. Try again in five minutes.'), 429
            attempts[ip] = recent + [now]
            if check_password_hash(config['password'], request.form.get('password','')[:256]):
                attempts.pop(ip, None)
                session.clear()
                session['founder'] = True
                session.permanent = request.form.get('remember') == 'yes'
                return redirect('/founder')
            error = 'Incorrect password.'
        return render_template('founder_login.html', error=error)
    app.view_functions['founder'] = founder
    app.add_url_rule('/founder', endpoint='founder_login_post', view_func=founder, methods=['POST'])
    @app.post('/founder/logout')
    def logout():
        session.clear()
        return redirect('/founder')
    @app.get('/api/status/<token>')
    def status(token):
        with db() as c: job=c.execute('SELECT * FROM orders WHERE token=?',(token,)).fetchone()
        if not job: return jsonify(state='unknown'),404
        if not job['jid']: return jsonify(state='unknown')
        try:
            attrs=cups.Connection().getJobAttributes(int(job['jid'].split('-')[-1]))
            state={3:'queued',4:'held',5:'processing',6:'held',7:'cancelled',8:'aborted',9:'completed'}.get(attrs.get('job-state'),'unknown')
            return jsonify(state=state)
        except Exception: return jsonify(state='unknown')

    @app.post('/api/print')
    def print_order():
        if request.form.get('founder') == '1' and not session.get('founder'):
            return jsonify(error='Founder login required'), 403
        if not lock.acquire(blocking=False):
            return jsonify(error='Another order is being prepared. Try again shortly.'), 429
        try:
            files = request.files.getlist('pdf')
            specs = json.loads(request.form.get('settings', '[]'))
            if not isinstance(specs, list) or not 1 <= len(files) == len(specs) <= 20:
                raise ValueError('Invalid document list')
            writer = PdfWriter()
            total = 0
            for file, spec in zip(files, specs):
                reader = PdfReader(file.stream)
                pages, copies = spec['pages'], spec['copies']
                if reader.is_encrypted or not 1 <= len(reader.pages) <= 2000:
                    raise ValueError('Unsupported PDF')
                if type(copies) is not int or not 1 <= copies <= 20 or not isinstance(pages, list) or not pages:
                    raise ValueError('Invalid selection or copies')
                if any(type(p) is not int or not 1 <= p <= len(reader.pages) for p in pages):
                    raise ValueError('Page outside document')
                pages = sorted(set(pages))
                total += len(pages) * copies
                if total > 50:
                    raise ValueError('SmartPrint permits at most 50 printed pages per order')
                for _ in range(copies):
                    for p in pages:
                        writer.add_page(reader.pages[p-1])
            owner=bool(session.get('founder') and request.form.get('founder')=='1')
            quote=session.get('quote',{})
            if not owner and (quote.get('token')!=request.form.get('quote') or quote.get('pages')!=total or quote.get('expires',0)<time.time() or quote.get('amount')!=total*price() or request.form.get('claimed')!='1'):
                return jsonify(error='Checkout expired or changed. Recalculate and confirm again.'),400
            token=secrets.token_urlsafe(24) if owner else quote['token']
            amount=0 if owner else quote['amount']
            with db() as c:
                if c.execute('SELECT 1 FROM orders WHERE token=?',(token,)).fetchone(): return jsonify(error='Order already submitted; check history.'),409
                c.execute('INSERT INTO orders VALUES (?,?,?,?,?,?)',(token,None,total,amount,'founder' if owner else ('pending' if amount else 'free'),time.time()))
            with tempfile.TemporaryFile() as output:
                writer.write(output)
                output.seek(0)
                result = subprocess.run(['lp','-d',QUEUE,'-o','PageSize=A4','-o','ColorModel=Gray','-o','Resolution=600dpi','-o','MediaType=Plain','-o','captManualDuplex=False','-o','captTonerSave=False','-o','fit-to-page','-t','SmartPrint order'], stdin=output, capture_output=True, text=True, timeout=60, check=True)
            match = re.search(re.escape(QUEUE)+r'-\d+', result.stdout)
            with db() as c: c.execute('UPDATE orders SET jid=? WHERE token=?',(match.group() if match else None,token))
            return jsonify(pages=total,price=amount,token=token,message='Sent to printer')
        except (ValueError, KeyError, TypeError):
            return jsonify(error='Invalid PDF or order settings; maximum 50 printed pages.'), 400
        except Exception:
            app.logger.exception('Print submission failed')
            return jsonify(error='Submission failed or status uncertain. Check CUPS before retrying.'), 500
        finally:
            lock.release()

if __name__ == '__main__':
    path = Path(__file__).with_name('founder_secret.json')
    if path.exists():
        raise SystemExit('Credentials already configured; not overwriting.')
    password = getpass.getpass('Choose Founder password (at least 12 characters): ')
    if len(password)<12 or password != getpass.getpass('Repeat password: '):
        raise SystemExit('Password too short or mismatch.')
    with os.fdopen(os.open(path, os.O_WRONLY|os.O_CREAT|os.O_EXCL, 0o600), 'w') as f:
        json.dump({'key':secrets.token_hex(32),'password':generate_password_hash(password)}, f)
    print('Founder credentials configured.')
