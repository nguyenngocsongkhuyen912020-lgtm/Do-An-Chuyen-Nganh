# -*- coding: utf-8 -*-
"""Lớp truy cập cơ sở dữ liệu SQLite (3 bảng: users, invoices, invoice_items)."""
import sqlite3
from contextlib import contextmanager

import config

SCHEMA = """
CREATE TABLE IF NOT EXISTS users (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    username      TEXT    NOT NULL UNIQUE COLLATE NOCASE,
    password_hash TEXT    NOT NULL,
    created_at    TEXT    NOT NULL DEFAULT (datetime('now','localtime'))
);
CREATE TABLE IF NOT EXISTS invoices (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id       INTEGER,
    store_name    TEXT    NOT NULL DEFAULT '',
    invoice_date  TEXT,
    total         REAL    NOT NULL DEFAULT 0,
    image_file    TEXT,
    raw_text      TEXT,
    confidence    REAL,
    created_at    TEXT    NOT NULL DEFAULT (datetime('now','localtime')),
    updated_at    TEXT    NOT NULL DEFAULT (datetime('now','localtime'))
);
CREATE TABLE IF NOT EXISTS invoice_items (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    invoice_id  INTEGER NOT NULL REFERENCES invoices(id) ON DELETE CASCADE,
    name        TEXT    NOT NULL,
    quantity    REAL    NOT NULL DEFAULT 1,
    unit_price  REAL    NOT NULL DEFAULT 0,
    amount      REAL    NOT NULL DEFAULT 0
);
CREATE INDEX IF NOT EXISTS idx_items_invoice ON invoice_items(invoice_id);
"""


@contextmanager
def get_conn():
    conn = sqlite3.connect(str(config.DB_PATH))
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def init_db():
    config.DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    with get_conn() as conn:
        conn.executescript(SCHEMA)
        # Cơ sở dữ liệu cũ (tạo trước khi có đăng nhập) chưa có cột user_id -> thêm vào
        cols = [r["name"] for r in conn.execute("PRAGMA table_info(invoices)")]
        if "user_id" not in cols:
            conn.execute("ALTER TABLE invoices ADD COLUMN user_id INTEGER")
        conn.execute("CREATE INDEX IF NOT EXISTS idx_invoices_user ON invoices(user_id)")


# ---------------------------------------------------------------- Người dùng
def create_user(username, password_hash):
    """Tạo người dùng. Trả về id mới, hoặc None nếu tên đăng nhập đã tồn tại.
    Người dùng đầu tiên sẽ nhận luôn các hóa đơn cũ chưa có chủ (tạo trước khi có đăng nhập)."""
    try:
        with get_conn() as conn:
            is_first = conn.execute("SELECT COUNT(*) FROM users").fetchone()[0] == 0
            cur = conn.execute(
                "INSERT INTO users (username, password_hash) VALUES (?,?)",
                (username, password_hash))
            user_id = cur.lastrowid
            if is_first:
                conn.execute("UPDATE invoices SET user_id = ? WHERE user_id IS NULL", (user_id,))
    except sqlite3.IntegrityError:
        return None
    return user_id


def get_user_by_username(username):
    with get_conn() as conn:
        row = conn.execute("SELECT * FROM users WHERE username = ?", (username,)).fetchone()
    return dict(row) if row else None


def get_user_by_id(user_id):
    with get_conn() as conn:
        row = conn.execute("SELECT * FROM users WHERE id = ?", (user_id,)).fetchone()
    return dict(row) if row else None


# ---------------------------------------------------------------- Hóa đơn
def _insert_items(conn, invoice_id, items):
    conn.executemany(
        "INSERT INTO invoice_items (invoice_id, name, quantity, unit_price, amount) VALUES (?,?,?,?,?)",
        [(invoice_id, it["name"], it["quantity"], it["unit_price"], it["amount"]) for it in items],
    )


def create_invoice(data, user_id=None):
    with get_conn() as conn:
        cur = conn.execute(
            "INSERT INTO invoices (user_id, store_name, invoice_date, total, image_file, raw_text, confidence) "
            "VALUES (?,?,?,?,?,?,?)",
            (user_id, data["store_name"], data["invoice_date"], data["total"],
             data.get("image_file"), data.get("raw_text"), data.get("confidence")),
        )
        invoice_id = cur.lastrowid
        _insert_items(conn, invoice_id, data["items"])
    return invoice_id


def get_invoice(invoice_id, user_id=None):
    """Nếu truyền user_id thì chỉ lấy được hóa đơn của người đó."""
    sql = "SELECT * FROM invoices WHERE id = ?"
    params = [invoice_id]
    if user_id is not None:
        sql += " AND user_id = ?"
        params.append(user_id)
    with get_conn() as conn:
        row = conn.execute(sql, params).fetchone()
        if row is None:
            return None
        invoice = dict(row)
        invoice["items"] = [
            dict(r) for r in conn.execute(
                "SELECT name, quantity, unit_price, amount FROM invoice_items WHERE invoice_id = ? ORDER BY id",
                (invoice_id,))
        ]
    return invoice


def update_invoice(invoice_id, data, user_id=None):
    sql = ("UPDATE invoices SET store_name=?, invoice_date=?, total=?, image_file=COALESCE(?, image_file), "
           "updated_at=datetime('now','localtime') WHERE id=?")
    params = [data["store_name"], data["invoice_date"], data["total"], data.get("image_file"), invoice_id]
    if user_id is not None:
        sql += " AND user_id = ?"
        params.append(user_id)
    with get_conn() as conn:
        cur = conn.execute(sql, params)
        if cur.rowcount == 0:
            return False
        conn.execute("DELETE FROM invoice_items WHERE invoice_id = ?", (invoice_id,))
        _insert_items(conn, invoice_id, data["items"])
    return True


def delete_invoice(invoice_id, user_id=None):
    """Xóa hóa đơn; trả về tên file ảnh (để xóa khỏi ổ đĩa) hoặc None."""
    sql = "SELECT image_file FROM invoices WHERE id = ?"
    params = [invoice_id]
    if user_id is not None:
        sql += " AND user_id = ?"
        params.append(user_id)
    with get_conn() as conn:
        row = conn.execute(sql, params).fetchone()
        if row is None:
            return False, None
        conn.execute("DELETE FROM invoices WHERE id = ?", (invoice_id,))
    return True, row["image_file"]


def list_invoices(q="", date_from=None, date_to=None, user_id=None):
    """Danh sách hóa đơn (mới nhất trước). `q` tìm theo tên cửa hàng hoặc tên sản phẩm.
    Nếu truyền user_id thì chỉ liệt kê hóa đơn của người đó."""
    sql = (
        "SELECT i.id, i.store_name, i.invoice_date, i.total, i.created_at, "
        "COUNT(it.id) AS item_count, COALESCE(GROUP_CONCAT(it.name, ' | '), '') AS item_names "
        "FROM invoices i LEFT JOIN invoice_items it ON it.invoice_id = i.id WHERE 1=1"
    )
    params = []
    if user_id is not None:
        sql += " AND i.user_id = ?"
        params.append(user_id)
    if date_from:
        sql += " AND i.invoice_date >= ?"
        params.append(date_from)
    if date_to:
        sql += " AND i.invoice_date <= ?"
        params.append(date_to)
    sql += " GROUP BY i.id ORDER BY COALESCE(i.invoice_date, '') DESC, i.id DESC"
    with get_conn() as conn:
        rows = [dict(r) for r in conn.execute(sql, params)]
    q = (q or "").strip().casefold()   # lọc bằng Python để tìm kiếm tiếng Việt có dấu không phân biệt hoa/thường
    if q:
        rows = [r for r in rows if q in r["store_name"].casefold() or q in r["item_names"].casefold()]
    for r in rows:
        r.pop("item_names", None)
    return rows


def items_for_export(invoice_ids, user_id=None):
    if not invoice_ids:
        return []
    marks = ",".join("?" * len(invoice_ids))
    sql = (f"SELECT invoice_id, name, quantity, unit_price, amount FROM invoice_items "
           f"WHERE invoice_id IN ({marks})")
    params = list(invoice_ids)
    if user_id is not None:
        sql += " AND invoice_id IN (SELECT id FROM invoices WHERE user_id = ?)"
        params.append(user_id)
    sql += " ORDER BY invoice_id, id"
    with get_conn() as conn:
        return [dict(r) for r in conn.execute(sql, params)]


def referenced_images():
    with get_conn() as conn:
        return {r["image_file"] for r in conn.execute(
            "SELECT image_file FROM invoices WHERE image_file IS NOT NULL")}
