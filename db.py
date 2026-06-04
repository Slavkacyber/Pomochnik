import sqlite3
from datetime import datetime, timedelta
from typing import Optional

DB_NAME = "bot_stats.db"

def init_db():
    conn = sqlite3.connect(DB_NAME)
    cursor = conn.cursor()

    # --- Создание таблиц (если их нет) ---
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS users (
            user_id INTEGER PRIMARY KEY,
            first_seen TEXT NOT NULL,
            username TEXT
        )
    ''')

    # Проверяем, есть ли колонка last_seen, и если нет — добавляем
    cursor.execute("PRAGMA table_info(users)")
    columns = [col[1] for col in cursor.fetchall()]
    if "last_seen" not in columns:
        cursor.execute("ALTER TABLE users ADD COLUMN last_seen TEXT")

    # Остальные таблицы
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS usage_stats (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            timestamp TEXT NOT NULL,
            module TEXT NOT NULL,
            submodule TEXT NOT NULL,
            user_id INTEGER
        )
    ''')
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS settings (
            key TEXT PRIMARY KEY,
            value TEXT
        )
    ''')
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS scheduled_messages (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            text TEXT NOT NULL,
            scheduled_time TEXT NOT NULL,
            sent INTEGER DEFAULT 0
        )
    ''')
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS error_logs (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            timestamp TEXT NOT NULL,
            module TEXT,
            error TEXT
        )
    ''')
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS promo_codes (
            code TEXT PRIMARY KEY,
            discount_percent INTEGER NOT NULL,
            max_uses INTEGER DEFAULT 1,
            used_count INTEGER DEFAULT 0,
            valid_until TEXT,
            created_by INTEGER
        )
    ''')
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS subscriptions (
            user_id INTEGER PRIMARY KEY,
            expires_at TEXT NOT NULL,
            payment_system TEXT,
            invoice_id TEXT
        )
    ''')
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS referrals (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            referrer_id INTEGER NOT NULL,
            referred_id INTEGER NOT NULL UNIQUE,
            timestamp TEXT NOT NULL
        )
    ''')
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS daily_bonus (
            user_id INTEGER PRIMARY KEY,
            last_claimed TEXT NOT NULL
        )
    ''')
    cursor.execute('''
    CREATE TABLE IF NOT EXISTS weather_alerts (
        user_id INTEGER PRIMARY KEY,
        city TEXT NOT NULL,
        time_str TEXT NOT NULL,
        lat REAL NOT NULL,
        lon REAL NOT NULL,
        active INTEGER DEFAULT 1
    )
    ''')

    # Значения по умолчанию
    cursor.execute("INSERT OR IGNORE INTO settings (key, value) VALUES ('greeting', '👋 Добро пожаловать в Универсального бота!\nВыберите нужный раздел:')")
    cursor.execute("INSERT OR IGNORE INTO settings (key, value) VALUES ('ad_text', '')")

    conn.commit()
    conn.close()

# ========== Работа с пользователями ==========
def add_user(user_id: int, username: str = None):
    conn = sqlite3.connect(DB_NAME)
    cursor = conn.cursor()
    cursor.execute(
        "INSERT OR IGNORE INTO users (user_id, first_seen, username) VALUES (?, ?, ?)",
        (user_id, datetime.now().isoformat(), username)
    )
    conn.commit()
    conn.close()

def get_users(order_desc: bool = True):
    conn = sqlite3.connect(DB_NAME)
    cursor = conn.cursor()
    order = "DESC" if order_desc else "ASC"
    cursor.execute(f"SELECT user_id, first_seen, username FROM users ORDER BY first_seen {order}")
    users = cursor.fetchall()
    conn.close()
    return users

def get_user_count():
    conn = sqlite3.connect(DB_NAME)
    cursor = conn.cursor()
    cursor.execute("SELECT COUNT(*) FROM users")
    count = cursor.fetchone()[0]
    conn.close()
    return count

# ========== Статистика использования ==========
def log_event(module: str, submodule: str, user_id: int = None):
    conn = sqlite3.connect(DB_NAME)
    cursor = conn.cursor()
    cursor.execute(
        "INSERT INTO usage_stats (timestamp, module, submodule, user_id) VALUES (?, ?, ?, ?)",
        (datetime.now().isoformat(), module, submodule, user_id)
    )
    conn.commit()
    conn.close()

def get_stats():
    conn = sqlite3.connect(DB_NAME)
    cursor = conn.cursor()
    stats = {}
    cursor.execute("SELECT module, submodule, COUNT(*) FROM usage_stats GROUP BY module, submodule ORDER BY module, submodule")
    for module, submodule, count in cursor.fetchall():
        if module not in stats:
            stats[module] = {}
        stats[module][submodule] = count
    cursor.execute("SELECT COUNT(*) FROM usage_stats")
    total = cursor.fetchone()[0]
    conn.close()
    return stats, total

def get_requests_last_minute():
    conn = sqlite3.connect(DB_NAME)
    cursor = conn.cursor()
    one_min_ago = (datetime.now().replace(second=0, microsecond=0) - timedelta(minutes=1)).isoformat()
    cursor.execute("SELECT COUNT(*) FROM usage_stats WHERE timestamp > ?", (one_min_ago,))
    count = cursor.fetchone()[0]
    conn.close()
    return count

def clean_old_stats(days: int = 30):
    conn = sqlite3.connect(DB_NAME)
    cursor = conn.cursor()
    threshold = datetime.now().replace(hour=0, minute=0, second=0, microsecond=0).isoformat()
    cursor.execute("DELETE FROM usage_stats WHERE timestamp < ?", (threshold,))
    conn.commit()
    conn.close()

# ========== Настройки ==========
def get_setting(key: str) -> str:
    conn = sqlite3.connect(DB_NAME)
    cursor = conn.cursor()
    cursor.execute("SELECT value FROM settings WHERE key = ?", (key,))
    row = cursor.fetchone()
    conn.close()
    return row[0] if row else ""

def update_setting(key: str, value: str):
    conn = sqlite3.connect(DB_NAME)
    cursor = conn.cursor()
    cursor.execute("INSERT OR REPLACE INTO settings (key, value) VALUES (?, ?)", (key, value))
    conn.commit()
    conn.close()

# ========== Рассылки ==========
def add_scheduled_message(text: str, scheduled_time: str):
    conn = sqlite3.connect(DB_NAME)
    cursor = conn.cursor()
    cursor.execute("INSERT INTO scheduled_messages (text, scheduled_time) VALUES (?, ?)", (text, scheduled_time))
    conn.commit()
    conn.close()

def get_pending_scheduled_messages():
    conn = sqlite3.connect(DB_NAME)
    cursor = conn.cursor()
    cursor.execute("SELECT id, text FROM scheduled_messages WHERE sent = 0 AND scheduled_time <= ?", (datetime.now().isoformat(),))
    msgs = cursor.fetchall()
    if msgs:
        ids = [m[0] for m in msgs]
        cursor.executemany("UPDATE scheduled_messages SET sent = 1 WHERE id = ?", [(i,) for i in ids])
        conn.commit()
    conn.close()
    return [m[1] for m in msgs]

# ========== Логи ошибок ==========
def log_error(module: str, error: str):
    conn = sqlite3.connect(DB_NAME)
    cursor = conn.cursor()
    cursor.execute("INSERT INTO error_logs (timestamp, module, error) VALUES (?, ?, ?)", (datetime.now().isoformat(), module, error))
    cursor.execute("DELETE FROM error_logs WHERE id NOT IN (SELECT id FROM error_logs ORDER BY id DESC LIMIT 100)")
    conn.commit()
    conn.close()

def get_error_logs(limit: int = 10):
    conn = sqlite3.connect(DB_NAME)
    cursor = conn.cursor()
    cursor.execute("SELECT timestamp, module, error FROM error_logs ORDER BY id DESC LIMIT ?", (limit,))
    rows = cursor.fetchall()
    conn.close()
    return rows

# ========== Промокоды ==========
def add_promo_code(code: str, discount_percent: int, max_uses: int = 1, valid_until: str = None, created_by: int = None):
    conn = sqlite3.connect(DB_NAME)
    cursor = conn.cursor()
    cursor.execute(
        "INSERT OR IGNORE INTO promo_codes (code, discount_percent, max_uses, used_count, valid_until, created_by) VALUES (?, ?, ?, 0, ?, ?)",
        (code.upper(), discount_percent, max_uses, valid_until, created_by)
    )
    conn.commit()
    conn.close()

def get_promo_code(code: str) -> dict | None:
    conn = sqlite3.connect(DB_NAME)
    cursor = conn.cursor()
    cursor.execute("SELECT code, discount_percent, max_uses, used_count, valid_until FROM promo_codes WHERE code = ?", (code.upper(),))
    row = cursor.fetchone()
    conn.close()
    if row:
        return {
            "code": row[0],
            "discount_percent": row[1],
            "max_uses": row[2],
            "used_count": row[3],
            "valid_until": row[4]
        }
    return None

def use_promo_code(code: str) -> bool:
    conn = sqlite3.connect(DB_NAME)
    cursor = conn.cursor()
    cursor.execute("SELECT max_uses, used_count FROM promo_codes WHERE code = ?", (code.upper(),))
    row = cursor.fetchone()
    if row:
        max_uses, used_count = row
        if used_count < max_uses:
            cursor.execute("UPDATE promo_codes SET used_count = used_count + 1 WHERE code = ?", (code.upper(),))
            conn.commit()
            conn.close()
            return True
    conn.close()
    return False

def list_promo_codes():
    conn = sqlite3.connect(DB_NAME)
    cursor = conn.cursor()
    cursor.execute("SELECT code, discount_percent, max_uses, used_count, valid_until FROM promo_codes ORDER BY code")
    rows = cursor.fetchall()
    conn.close()
    return rows

def delete_promo_code(code: str):
    conn = sqlite3.connect(DB_NAME)
    cursor = conn.cursor()
    cursor.execute("DELETE FROM promo_codes WHERE code = ?", (code.upper(),))
    conn.commit()
    conn.close()

# ========== Подписки ==========
def set_subscription(user_id: int, expires_at: str):
    """Установить или продлить подписку пользователю"""
    conn = sqlite3.connect(DB_NAME)
    cursor = conn.cursor()
    cursor.execute(
        "INSERT OR REPLACE INTO subscriptions (user_id, expires_at) VALUES (?, ?)",
        (user_id, expires_at)
    )
    conn.commit()
    conn.close()
    return True

def get_subscription(user_id: int) -> dict | None:
    conn = sqlite3.connect(DB_NAME)
    cursor = conn.cursor()
    cursor.execute("SELECT user_id, expires_at, payment_system FROM subscriptions WHERE user_id = ?", (user_id,))
    row = cursor.fetchone()
    conn.close()
    if row:
        return {
            "user_id": row[0],
            "expires_at": row[1],
            "payment_system": row[2]
        }
    return None

def has_active_subscription(user_id: int) -> bool:
    sub = get_subscription(user_id)
    if sub:
        expires = datetime.fromisoformat(sub["expires_at"])
        return datetime.now() < expires
    return False

def add_subscription_days(user_id: int, days: int) -> str:
    """Добавляет дни к текущей подписке (или создаёт новую). Возвращает новую дату окончания ISO."""
    sub = get_subscription(user_id)
    now = datetime.now()
    if sub:
        try:
            current_exp = datetime.fromisoformat(sub["expires_at"])
            if current_exp > now:
                new_exp = current_exp + timedelta(days=days)
            else:
                new_exp = now + timedelta(days=days)
        except:
            new_exp = now + timedelta(days=days)
    else:
        new_exp = now + timedelta(days=days)
    set_subscription(user_id, new_exp.isoformat())
    return new_exp.isoformat()

def update_last_seen(user_id: int, timestamp: str = None):
    """Обновляет время последней активности пользователя."""
    if timestamp is None:
        timestamp = datetime.now().isoformat()
    conn = sqlite3.connect(DB_NAME)
    cursor = conn.cursor()
    cursor.execute(
        "UPDATE users SET last_seen = ? WHERE user_id = ?",
        (timestamp, user_id)
    )
    conn.commit()
    conn.close()

def get_user_last_seen_by_id(user_id: int) -> Optional[str]:
    """Возвращает last_seen по ID или None."""
    conn = sqlite3.connect(DB_NAME)
    cursor = conn.cursor()
    cursor.execute("SELECT last_seen FROM users WHERE user_id = ?", (user_id,))
    row = cursor.fetchone()
    conn.close()
    return row[0] if row and row[0] else None

def get_user_id_by_username(username: str) -> Optional[int]:
    """Возвращает user_id по username (без @)."""
    conn = sqlite3.connect(DB_NAME)
    cursor = conn.cursor()
    cursor.execute("SELECT user_id FROM users WHERE username = ?", (username,))
    row = cursor.fetchone()
    conn.close()
    return row[0] if row else None

def get_or_create_trial(user_id: int) -> dict:
    """
    Проверяет, есть ли у пользователя подписка.
    Если пользователь НОВЫЙ (первый раз) — выдаёт 15 дней пробного периода.
    Возвращает словарь:
    {
        "has_access": True/False,
        "is_trial": True/False,
        "expires_at": "2026-06-16T15:30:00" или None,
        "message": "текст для пользователя"
    }
    """
    conn = sqlite3.connect(DB_NAME)
    cursor = conn.cursor()

    cursor.execute("SELECT expires_at FROM subscriptions WHERE user_id = ?", (user_id,))
    row = cursor.fetchone()

    if row:
        expires_at = row[0]
        try:
            expires_dt = datetime.fromisoformat(expires_at)
            if datetime.now() < expires_dt:
                conn.close()
                return {
                    "has_access": True,
                    "is_trial": False,
                    "expires_at": expires_at,
                    "message": f"✅ Ваша подписка активна до {expires_dt.strftime('%d.%m.%Y %H:%M')}"
                }
            else:
                conn.close()
                return {
                    "has_access": False,
                    "is_trial": False,
                    "expires_at": expires_at,
                    "message": "❌ Ваша подписка истекла.\n\n💎 Продлите подписку за 99₽ в главном меню → «💎 Купить подписку»."
                }
        except:
            pass
    else:
        cursor.execute("SELECT first_seen FROM users WHERE user_id = ?", (user_id,))
        user_row = cursor.fetchone()

        if user_row:
            conn.close()
            return {
                "has_access": False,
                "is_trial": False,
                "expires_at": None,
                "message": "❌ У вас нет активной подписки.\n\n💎 Оформите подписку за 99₽ в главном меню → «💎 Купить подписку»."
            }
        else:
            expires_dt = datetime.now() + timedelta(days=15)
            expires_str = expires_dt.isoformat()
            cursor.execute(
                "INSERT INTO subscriptions (user_id, expires_at, payment_system) VALUES (?, ?, ?)",
                (user_id, expires_str, "trial")
            )
            conn.commit()
            conn.close()
            return {
                "has_access": True,
                "is_trial": True,
                "expires_at": expires_str,
                "message": f"🎉 Вам предоставлен пробный период на 15 дней!\nПодписка активна до {expires_dt.strftime('%d.%m.%Y %H:%M')}"
            }

    conn.close()
    return {
        "has_access": False,
        "is_trial": False,
        "expires_at": None,
        "message": "❌ Произошла ошибка. Попробуйте позже."
    }

# ========== РЕФЕРАЛЫ ==========
def add_referral(referrer_id: int, referred_id: int) -> bool:
    """Записывает, кто кого пригласил (если ещё не записано)"""
    if referrer_id == referred_id:
        return False
    conn = sqlite3.connect(DB_NAME)
    cursor = conn.cursor()
    cursor.execute("SELECT referrer_id FROM referrals WHERE referred_id = ?", (referred_id,))
    if cursor.fetchone():
        conn.close()
        return False
    cursor.execute(
        "INSERT INTO referrals (referrer_id, referred_id, timestamp) VALUES (?, ?, ?)",
        (referrer_id, referred_id, datetime.now().isoformat())
    )
    conn.commit()
    conn.close()
    return True

def get_referral_count(user_id: int) -> int:
    """Количество приглашённых пользователей"""
    conn = sqlite3.connect(DB_NAME)
    cursor = conn.cursor()
    cursor.execute("SELECT COUNT(*) FROM referrals WHERE referrer_id = ?", (user_id,))
    count = cursor.fetchone()[0]
    conn.close()
    return count

def get_referral_list(user_id: int) -> list:
    """Список приглашённых (user_id, username, timestamp)"""
    conn = sqlite3.connect(DB_NAME)
    cursor = conn.cursor()
    cursor.execute("""
        SELECT u.user_id, u.username, r.timestamp
        FROM referrals r
        LEFT JOIN users u ON r.referred_id = u.user_id
        WHERE r.referrer_id = ?
        ORDER BY r.timestamp DESC
    """, (user_id,))
    rows = cursor.fetchall()
    conn.close()
    return rows

# ========== ЕЖЕДНЕВНЫЙ БОНУС ==========
def can_claim_daily_bonus(user_id: int) -> bool:
    """Проверяет, можно ли забрать ежемесячный бонус (прошло 30 дней с последнего получения)"""
    conn = sqlite3.connect(DB_NAME)
    cursor = conn.cursor()
    cursor.execute("SELECT last_claimed FROM daily_bonus WHERE user_id = ?", (user_id,))
    row = cursor.fetchone()
    conn.close()
    if not row:
        return True
    last = datetime.fromisoformat(row[0])
    return (datetime.now() - last).total_seconds() > 2592000  # 30 дней

def claim_daily_bonus(user_id: int) -> bool:
    """Записывает текущее время как последнее получение ежемесячного бонуса"""
    conn = sqlite3.connect(DB_NAME)
    cursor = conn.cursor()
    cursor.execute(
        "INSERT OR REPLACE INTO daily_bonus (user_id, last_claimed) VALUES (?, ?)",
        (user_id, datetime.now().isoformat())
    )
    conn.commit()
    conn.close()
    return True
def save_weather_alert(user_id: int, city: str, time_str: str, lat: float, lon: float):
    conn = sqlite3.connect(DB_NAME)
    cursor = conn.cursor()
    cursor.execute(
        """INSERT OR REPLACE INTO weather_alerts (user_id, city, time_str, lat, lon, active)
           VALUES (?, ?, ?, ?, ?, 1)""",
        (user_id, city, time_str, lat, lon)
    )
    conn.commit()
    conn.close()

def get_active_weather_alerts():
    conn = sqlite3.connect(DB_NAME)
    cursor = conn.cursor()
    cursor.execute("SELECT user_id, city, lat, lon FROM weather_alerts WHERE active = 1")
    rows = cursor.fetchall()
    conn.close()
    return rows

def get_weather_alert(user_id: int):
    conn = sqlite3.connect(DB_NAME)
    cursor = conn.cursor()
    cursor.execute("SELECT city, time_str, lat, lon, active FROM weather_alerts WHERE user_id = ?", (user_id,))
    row = cursor.fetchone()
    conn.close()
    return row

def delete_weather_alert(user_id: int):
    conn = sqlite3.connect(DB_NAME)
    cursor = conn.cursor()
    cursor.execute("DELETE FROM weather_alerts WHERE user_id = ?", (user_id,))
    conn.commit()
    conn.close()