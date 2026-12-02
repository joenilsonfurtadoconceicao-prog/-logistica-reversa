import csv
import io
import os
import secrets
import sqlite3
from datetime import datetime
from functools import wraps
from pathlib import Path

from flask import Flask, abort, redirect, render_template, request, session, url_for, send_file
from PIL import Image, ImageOps, UnidentifiedImageError
from werkzeug.security import check_password_hash, generate_password_hash
from nfe import normalize_key, key_fields, valid_key, money_cents, suggestions

ROOT = Path(__file__).resolve().parent
DATA = Path(os.environ.get('DATA_DIR', str(ROOT / 'data')))
DATA.mkdir(parents=True, exist_ok=True)
SECRET = os.environ.get('APP_SECRET')
PASSWORD = os.environ.get('APP_PASSWORD')
if not SECRET or len(SECRET) < 32 or not PASSWORD or len(PASSWORD) < 12:
    raise RuntimeError('Defina APP_SECRET (32 caracteres ou mais) e APP_PASSWORD (12 caracteres ou mais).')
PASSWORD_HASH = generate_password_hash(PASSWORD)
app = Flask(__name__)
app.config.update(SECRET_KEY=SECRET, MAX_CONTENT_LENGTH=12*1024*1024,
                  SESSION_COOKIE_HTTPONLY=True, SESSION_COOKIE_SAMESITE='Lax',
                  SESSION_COOKIE_SECURE=os.environ.get('COOKIE_SECURE') == '1')
STATES = ['Solicitado', 'Coletado', 'Recebido', 'Conferido', 'Concluído', 'Cancelado']
REASONS = ['Avaria', 'Produto incorreto', 'Recusa do cliente', 'Excesso de mercadoria', 'Validade', 'Outros']

def db():
    connection = sqlite3.connect(DATA / 'reversa.sqlite3')
    connection.row_factory = sqlite3.Row
    return connection

with db() as connection:
    connection.executescript('''CREATE TABLE IF NOT EXISTS returns (
      id INTEGER PRIMARY KEY, created TEXT NOT NULL, nfe_key TEXT NOT NULL UNIQUE,
      number TEXT NOT NULL, series TEXT NOT NULL, issuer_cnpj TEXT NOT NULL,
      customer TEXT NOT NULL, total_cents INTEGER NOT NULL, hub TEXT NOT NULL,
      reason TEXT NOT NULL, notes TEXT NOT NULL, status TEXT NOT NULL, photo TEXT);
      CREATE TABLE IF NOT EXISTS events (
      id INTEGER PRIMARY KEY, return_id INTEGER NOT NULL, created TEXT NOT NULL,
      old_status TEXT NOT NULL, new_status TEXT NOT NULL);''')

@app.before_request
def security():
    if 'csrf' not in session:
        session['csrf'] = secrets.token_hex(32)
    if request.method == 'POST' and not secrets.compare_digest(session['csrf'], request.form.get('csrf', '')):
        abort(400, 'Formulário expirado. Atualize a página.')

@app.after_request
def headers(response):
    response.headers['Content-Security-Policy'] = "default-src 'self'; script-src 'none'; style-src 'self'; img-src 'self'; frame-ancestors 'none'; form-action 'self'"
    response.headers['X-Content-Type-Options'] = 'nosniff'
    response.headers['Cache-Control'] = 'no-store'
    return response

def authenticated(func):
    @wraps(func)
    def wrapper(*args, **kwargs):
        if not session.get('authenticated'):
            return redirect(url_for('login'))
        return func(*args, **kwargs)
    return wrapper

@app.context_processor
def context():
    return dict(csrf=session['csrf'], states=STATES, reasons=REASONS)

@app.template_filter('brl')
def brl(cents):
    return 'R$ ' + f'{cents/100:,.2f}'.replace(',', '_').replace('.', ',').replace('_', '.')

@app.route('/login', methods=['GET', 'POST'])
def login():
    error = None
    if request.method == 'POST':
        if check_password_hash(PASSWORD_HASH, request.form.get('password', '')):
            session.clear()
            session['authenticated'] = True
            session['csrf'] = secrets.token_hex(32)
            return redirect(url_for('index'))
        error = 'Senha incorreta.'
    return render_template('login.html', error=error)

@app.post('/logout')
def logout():
    session.clear()
    return redirect(url_for('login'))

@app.get('/')
@authenticated
def index():
    status = request.args.get('status', '')
    term = request.args.get('search', '')[:180]
    sql, params = 'SELECT * FROM returns WHERE 1=1', []
    if status in STATES:
        sql += ' AND status=?'; params.append(status)
    if term:
        sql += ' AND (customer LIKE ? OR number LIKE ? OR nfe_key LIKE ?)'
        params += ['%' + term + '%'] * 3
    with db() as connection:
        rows = connection.execute(sql + ' ORDER BY id DESC LIMIT 200', params).fetchall()
        stats = connection.execute("SELECT COUNT(*) qty, COALESCE(SUM(total_cents),0) amount, COALESCE(SUM(status NOT IN ('Concluído','Cancelado')),0) pending, COALESCE(SUM(status='Concluído'),0) done FROM returns").fetchone()
    return render_template('index.html', rows=rows, stats=stats, status=status, search=term)

@app.route('/novo', methods=['GET', 'POST'])
@authenticated
def new():
    values = dict(request.form) if request.method == 'POST' else {}
    error, notice = None, None
    photo = values.get('photo', '')
    if photo and not __import__('re').fullmatch(r'[a-f0-9]{32}\.jpg', photo):
        abort(400)
    if request.method == 'POST':
        try:
            action = request.form.get('action')
            if action == 'photo':
                upload = request.files.get('danfe')
                if not upload or not upload.filename:
                    raise ValueError('Selecione uma foto do DANFE.')
                Image.MAX_IMAGE_PIXELS = 25000000
                image = ImageOps.exif_transpose(Image.open(upload.stream)).convert('RGB')
                image.thumbnail((3000, 4000))
                photo = secrets.token_hex(16) + '.jpg'
                image.save(DATA / photo, quality=90)
                values['photo'] = photo
                try:
                    import zxingcpp
                    for result in zxingcpp.read_barcodes(image):
                        key = normalize_key(result.text)
                        if valid_key(key):
                            values['key'] = key
                            break
                except ImportError:
                    pass
                try:
                    import pytesseract
                    text = pytesseract.image_to_string(image, lang='por', timeout=30)
                    for field, value in suggestions(text).items():
                        if value and not values.get(field):
                            values[field] = value
                    notice = 'Leitura concluída. Confira todos os campos: a foto pode não permitir identificar o nome ou o valor com segurança.'
                except Exception:
                    notice = 'Foto recebida. Leitura de texto indisponível ou inconclusiva; preencha os campos manualmente.'
            elif action == 'key':
                fields = key_fields(normalize_key(values.get('key')))
                values.update(fields)
                notice = 'Número e série extraídos da chave. Nome e valor precisam da foto ou preenchimento manual.'
            elif action == 'save':
                fields = key_fields(normalize_key(values.get('key')))
                name = values.get('customer', '').strip()
                if not name or len(name) > 180:
                    raise ValueError('Informe o nome do cliente/destinatário (até 180 caracteres).')
                if values.get('confirm') != 'yes':
                    raise ValueError('Confirme a conferência do nome, valor e chave.')
                reason = values.get('reason', '')
                if reason not in REASONS:
                    raise ValueError('Selecione o motivo da devolução.')
                amount = money_cents(values.get('total'))
                with db() as connection:
                    cursor = connection.execute('INSERT INTO returns (created,nfe_key,number,series,issuer_cnpj,customer,total_cents,hub,reason,notes,status,photo) VALUES (?,?,?,?,?,?,?,?,?,?,?,?)',
                       (datetime.now().isoformat(timespec='seconds'), fields['key'], fields['number'], fields['series'], fields['issuer_cnpj'], name, amount,
                        values.get('hub','')[:80], reason, values.get('notes','')[:2000], 'Solicitado', photo or None))
                    rid = cursor.lastrowid
                return redirect(url_for('detail', rid=rid))
            if valid_key(normalize_key(values.get('key'))):
                values.update(key_fields(normalize_key(values['key'])))
        except sqlite3.IntegrityError:
            error = 'Esta nota já está registrada. Pesquise pela chave no painel para acompanhar a devolução existente.'
        except (ValueError, UnidentifiedImageError, Image.DecompressionBombError):
            import sys
            error = str(sys.exc_info()[1]) or 'Imagem inválida.'
    return render_template('new.html', values=values, photo=photo, error=error, notice=notice)

@app.route('/registro/<int:rid>', methods=['GET', 'POST'])
@authenticated
def detail(rid):
    with db() as connection:
        row = connection.execute('SELECT * FROM returns WHERE id=?', (rid,)).fetchone()
        if row is None: abort(404)
        if request.method == 'POST':
            status = request.form.get('status')
            if status not in STATES: abort(400)
            connection.execute('UPDATE returns SET status=? WHERE id=?', (status, rid))
            connection.execute('INSERT INTO events(return_id,created,old_status,new_status) VALUES (?,?,?,?)', (rid, datetime.now().isoformat(timespec='seconds'), row['status'], status))
            return redirect(url_for('detail', rid=rid))
        events = connection.execute('SELECT * FROM events WHERE return_id=? ORDER BY id DESC', (rid,)).fetchall()
    return render_template('detail.html', row=row, events=events)

@app.get('/foto/<name>')
@authenticated
def image_file(name):
    import re
    if not re.fullmatch(r'[a-f0-9]{32}\.jpg', name): abort(404)
    return send_file(DATA / name, mimetype='image/jpeg')

@app.get('/exportar')
@authenticated
def export():
    with db() as connection:
        rows = connection.execute('SELECT id,created,nfe_key,number,series,customer,total_cents,hub,reason,status,notes FROM returns ORDER BY id').fetchall()
    output = io.StringIO()
    writer = csv.writer(output, delimiter=';')
    writer.writerow(['Registro','Criado em','Chave NF-e','Número','Série','Cliente','Valor total da nota','HUB','Motivo','Status','Observações'])
    for row in rows:
        vals = list(row); vals[6] = f'{vals[6]/100:.2f}'.replace('.', ',')
        vals = ["'"+v if isinstance(v,str) and v.startswith(('=','+','-','@','\t','\r')) else v for v in vals]
        writer.writerow(vals)
    return send_file(io.BytesIO(('\ufeff'+output.getvalue()).encode()), mimetype='text/csv', as_attachment=True, download_name='logistica_reversa.csv')

@app.errorhandler(413)
def too_large(error):
    return 'Foto muito grande. Envie um arquivo de até 12 MB.', 413

if __name__ == '__main__':
    app.run(host='127.0.0.1', port=5000, debug=False)
