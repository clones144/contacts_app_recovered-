import sqlite3
from pathlib import Path
from urllib.parse import urlencode

from flask import Flask, abort, redirect, render_template, request, send_file, url_for

DB_PATH = Path(__file__).resolve().parent.parent / 'output' / 'contacts.db'
PHOTO_ROOT = Path(__file__).resolve().parent.parent

app = Flask(__name__)


def get_db_connection():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


def parse_filters(args):
    return {
        'with_photo': args.get('with_photo') == '1',
        'with_email': args.get('with_email') == '1',
        'with_phone': args.get('with_phone') == '1',
        'with_facebook': args.get('with_facebook') == '1',
    }


def build_filter_clause(filters):
    clauses = []
    if filters['with_photo']:
        clauses.append("photo_path != ''")
    if filters['with_email']:
        clauses.append("emails != ''")
    if filters['with_phone']:
        clauses.append("phones != ''")
    if filters['with_facebook']:
        clauses.append("facebook_url != ''")
    if not clauses:
        return '1=1'
    return ' AND '.join(clauses)


def fetch_contact(contact_id: int, filters):
    where_clause = build_filter_clause(filters)
    with get_db_connection() as conn:
        contact = conn.execute(
            f'SELECT * FROM contacts WHERE id = ? AND {where_clause}',
            (contact_id,),
        ).fetchone()
        if not contact:
            return None, None, None
        prev_id = conn.execute(
            f'SELECT id FROM contacts WHERE id < ? AND {where_clause} ORDER BY id DESC LIMIT 1',
            (contact_id,),
        ).fetchone()
        next_id = conn.execute(
            f'SELECT id FROM contacts WHERE id > ? AND {where_clause} ORDER BY id ASC LIMIT 1',
            (contact_id,),
        ).fetchone()
        return contact, (prev_id['id'] if prev_id else None), (next_id['id'] if next_id else None)


def first_matching_contact(filters):
    where_clause = build_filter_clause(filters)
    with get_db_connection() as conn:
        row = conn.execute(
            f'SELECT id FROM contacts WHERE {where_clause} ORDER BY id ASC LIMIT 1'
        ).fetchone()
    return row['id'] if row else None


def query_kwargs(filters):
    return {key: '1' for key, value in filters.items() if value}


def query_string(filters):
    return urlencode(query_kwargs(filters))


@app.route('/')
def index():
    filters = parse_filters(request.args)
    first = first_matching_contact(filters)
    if first is None:
        abort(404, 'No contacts match the current filters')
    return redirect(url_for('contact_detail', contact_id=first, **query_kwargs(filters)))


@app.route('/contact/<int:contact_id>')
def contact_detail(contact_id: int):
    filters = parse_filters(request.args)
    contact, prev_id, next_id = fetch_contact(contact_id, filters)
    if not contact:
        fallback = first_matching_contact(filters)
        if fallback is None:
            abort(404, 'No contacts match the current filters')
        return redirect(url_for('contact_detail', contact_id=fallback, **query_kwargs(filters)))
    qs = query_string(filters)
    return render_template(
        'contact.html',
        contact=contact,
        prev_id=prev_id,
        next_id=next_id,
        filters=filters,
        query_string=qs,
    )


@app.route('/photos/<int:contact_id>')
def serve_photo(contact_id: int):
    filters = {'with_photo': False, 'with_email': False, 'with_phone': False, 'with_facebook': False}
    contact, _, _ = fetch_contact(contact_id, filters)
    if not contact:
        abort(404)
    photo_path = contact['photo_path']
    if not photo_path:
        abort(404)
    filepath = PHOTO_ROOT / photo_path
    if not filepath.exists():
        abort(404)
    return send_file(filepath, mimetype=contact['photo_content_type'] or 'image/jpeg')




@app.post('/contact/<int:contact_id>/delete')
def delete_contact(contact_id: int):
    filters = parse_filters(request.args)
    contact, prev_id, next_id = fetch_contact(contact_id, filters)
    if not contact:
        abort(404)
    fallback = next_id or prev_id or first_matching_contact(filters)
    with get_db_connection() as conn:
        conn.execute('DELETE FROM contacts WHERE id = ?', (contact_id,))
        conn.commit()
    if fallback and fallback != contact_id:
        return redirect(url_for('contact_detail', contact_id=fallback, **query_kwargs(filters)))
    return redirect(url_for('index', **query_kwargs(filters)))

if __name__ == '__main__':
    app.run(debug=True)
