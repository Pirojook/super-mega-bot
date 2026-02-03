import logging
import sqlite3
from telegram import (
    Update,
    InlineKeyboardMarkup,
    InlineKeyboardButton,
    KeyboardButton,
    ReplyKeyboardMarkup,
    ReplyKeyboardRemove,
    InputMediaPhoto
)
from telegram.ext import (
    Application,
    CommandHandler,
    MessageHandler,
    CallbackQueryHandler,
    filters,
    ContextTypes,
    ChatMemberHandler
)
import os
import asyncio
import uuid
from inst_poster import InstagramPublisher
from facebook_poster import FacebookPublisher
from regions_manager import *
from datetime import datetime

# ================= LOGGING =================
logging.basicConfig(
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
    level=logging.INFO
)

# ================= НАСТРОЙКИ =================
MODERATION_GROUP_ID = -5079461046
PHOTOS_DIR = "photos"
RESULTS_PER_PAGE = 10
REQUIRED_REFERRALS = 1
TELEGRAM_CHANNEL_ID = -1002437644104
regions_manager = RegionsManager()

# Создаем директории, если их нет
if not os.path.exists(PHOTOS_DIR):
    os.makedirs(PHOTOS_DIR)

INSTAGRAM_ACCESS_TOKEN = "EAAUBwVJFwUkBQsURnZCfHtYzpa8QtOgsVhMgAlUISWFZAZAHiGrrCEIw9wZC71e0pKOvDd8F5d4sPlZBBxqEqZAjJaybdsjTsb4boKoLeloDZB5SioLS9Y830xZAoPBfKjYy9zZA7PwDeo7ZBN45MC8VSgO6qZBeEw1IpceNnbgQmsAp4rwvaqOLZAkFz5gichOv0hhbgh7QzbvK9xo4ZBsq3m7tMAZBV6ic29AvjcftscXNMogTG2gZBoaXrSvnhFcCGdhaZCSnyybiEizSyb1Yz7i7PgfqQAZDZD"
IMGBB_API_KEY = "030553f8aae20adb0921f9630516a6cc"
FACEBOOK_ACCESS_TOKEN = "EAAKyArOotr8BQvJHIjhX6Rhwy1OiCekZAcNeJ5ZC1sXNZCzBNFxAjvP2pecSGMba5u5scqDinlI4Um8TrZBuQ0JygYlqwSDE0ZCwH1c6iZAMJHNqKrGXWd85jYVeSETIWETqVv9UPjjkYjguqzTZBfzglCruRqdc1c4vy70HTgAkfgAfaP51Gq8qtNw3sevEdb06GBYPPaaf5ZAd7dbHcFhQuchKLZCBYM5xauC9qqKyqa5ycHDWjXVAuWw3Ld4KCOGFDWaYcwx8BanZBAsT53Yw4x"

instagram_publisher = InstagramPublisher(
    access_token=INSTAGRAM_ACCESS_TOKEN,
    imgbb_api_key=IMGBB_API_KEY
)

facebook_publisher = FacebookPublisher(
    access_token=FACEBOOK_ACCESS_TOKEN,
    imgbb_api_key=IMGBB_API_KEY
)

# ================= DATABASE =================
DB_PATH = "database.db"

def init_db():
    """Инициализация таблиц базы данных"""
    conn = get_db()
    cur = conn.cursor()
    
    # Таблица пользователей
    cur.execute("""
        CREATE TABLE IF NOT EXISTS user_data (
            user_id INTEGER PRIMARY KEY,
            username TEXT,
            Name TEXT,
            SurName TEXT,
            lang_code TEXT
        )
    """)
    
    # Таблица объявлений
    cur.execute("""
        CREATE TABLE IF NOT EXISTS advertisements (
            ad_id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER,
            category TEXT,
            oblast TEXT,
            region TEXT,
            nedv_type TEXT,
            sale_type TEXT,
            currency TEXT,
            price TEXT,
            kvart_type TEXT,
            room_count TEXT,
            quality TEXT,
            phone TEXT,
            description TEXT,
            photos TEXT,
            status TEXT DEFAULT 'pending',
            is_vip BOOLEAN DEFAULT 0,
            moderation_message_id INTEGER,
            instagram_post_url TEXT,
            facebook_post_url TEXT,
            square TEXT,
            floor TEXT,
            building_floors TEXT,
            contact_role TEXT,
            contact_name TEXT,
            housing_type TEXT,
            building_type TEXT,
            nearby_facilities TEXT,
            apartment_facilities TEXT,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (user_id) REFERENCES user_data(user_id)
        )
    """)
    
    # Таблица VIP-заявок
    cur.execute("""
        CREATE TABLE IF NOT EXISTS vip_requests (
            request_id INTEGER PRIMARY KEY AUTOINCREMENT,
            ad_id INTEGER,
            user_id INTEGER,
            referral_code TEXT UNIQUE,
            invite_link TEXT,
            invite_link_hash TEXT, 
            referral_count INTEGER DEFAULT 0,
            required_referrals INTEGER DEFAULT 3,
            status TEXT DEFAULT 'pending',
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            completed_at TIMESTAMP NULL,
            FOREIGN KEY (ad_id) REFERENCES advertisements(ad_id),
            FOREIGN KEY (user_id) REFERENCES user_data(user_id)
        )
    """)
    
    # Таблица рефералов
    cur.execute("""
        CREATE TABLE IF NOT EXISTS referrals (
            referral_id INTEGER PRIMARY KEY AUTOINCREMENT,
            request_id INTEGER,
            user_id INTEGER,
            username TEXT,
            invite_link_hash TEXT,
            joined_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (request_id) REFERENCES vip_requests(request_id)
        )
    """)
    
    conn.commit()
    conn.close()

def get_db():
    return sqlite3.connect(DB_PATH)

def get_user_lang_db(user_id: int):
    conn = get_db()
    cur = conn.cursor()
    cur.execute(
        "SELECT lang_code FROM user_data WHERE user_id = ?",
        (user_id,)
    )
    row = cur.fetchone()
    conn.close()
    return row[0] if row else None

def save_user_db(user, lang=None):
    conn = get_db()
    cur = conn.cursor()
    lang_code = lang or (user.language_code if user.language_code in ('ru', 'uz') else 'ru')
    cur.execute("""
        INSERT OR REPLACE INTO user_data
        (user_id, username, Name, SurName, lang_code)
        VALUES (?, ?, ?, ?, ?)
    """, (
        user.id,
        user.username,
        user.first_name,
        user.last_name,
        lang_code
    ))
    conn.commit()
    conn.close()

def update_lang_db(user_id: int, lang: str):
    conn = get_db()
    cur = conn.cursor()
    cur.execute(
        "UPDATE user_data SET lang_code = ? WHERE user_id = ?",
        (lang, user_id)
    )
    conn.commit()
    conn.close()

def save_advertisement(user_id: int, ad_data: dict, mod_msg_id: int = None, photo_path: str = None, is_vip: bool = False):
    """Сохранение объявления в БД"""
    conn = get_db()
    cur = conn.cursor()
    
    # Дебаг-лог для проверки данных
    logging.info(f"Сохранение объявления для user_id={user_id}:")
    logging.info(f"Категория: {ad_data.get('category')}")
    logging.info(f"Область: {ad_data.get('oblast')}")
    logging.info(f"Регион: {ad_data.get('region')}")
    logging.info(f"Тип недвижимости: {ad_data.get('nedv_type')}")
    logging.info(f"Тип сделки: {ad_data.get('sale_type')}")
    logging.info(f"Валюта: {ad_data.get('currency')}")
    logging.info(f"Цена: {ad_data.get('price')}")
    logging.info(f"Площадь: {ad_data.get('square')}")
    logging.info(f"Этаж: {ad_data.get('floor')}")
    logging.info(f"Этажность: {ad_data.get('building_floors')}")
    logging.info(f"Роль: {ad_data.get('contact_role')}")
    logging.info(f"Имя: {ad_data.get('contact_name')}")
    logging.info(f"Тип жилья: {ad_data.get('housing_type')}")
    logging.info(f"Тип строения: {ad_data.get('building_type')}")
    logging.info(f"Удобства в квартире: {ad_data.get('apartment_facilities')}")
    logging.info(f"Объекты рядом: {ad_data.get('nearby_facilities')}")
    
    # Сохраняем оригинальный путь к фото
    if photo_path and "_watermarked" in photo_path:
        original_photo_path = photo_path.replace("_watermarked", "_original")
    else:
        original_photo_path = photo_path
    
    # Преобразуем списки в строки
    nearby_facilities = ad_data.get('nearby_facilities', [])
    nearby_facilities_str = ','.join(nearby_facilities) if nearby_facilities else ''
    
    apartment_facilities = ad_data.get('apartment_facilities', [])
    apartment_facilities_str = ','.join(apartment_facilities) if apartment_facilities else ''
    
    # Исправляем значения по умолчанию для пустых полей
    housing_type = ad_data.get('housing_type', '') or ''
    building_type = ad_data.get('building_type', '') or ''
    contact_role = ad_data.get('contact_role', '') or ''
    contact_name = ad_data.get('contact_name', '') or ''
    
    cur.execute("""
        INSERT INTO advertisements 
        (user_id, category, oblast, region, nedv_type, sale_type, 
         currency, price, kvart_type, room_count, quality, phone, description, photos, 
         square, floor, building_floors, contact_role, contact_name, housing_type, building_type,
         is_vip, moderation_message_id, 
         instagram_post_url, facebook_post_url, nearby_facilities, apartment_facilities)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
    """, (
        user_id,
        ad_data.get('category', ''),
        ad_data.get('oblast', ''),
        ad_data.get('region', ''),
        ad_data.get('nedv_type', ''),
        ad_data.get('sale_type', ''),
        ad_data.get('currency', ''),
        ad_data.get('price', ''),
        ad_data.get('kvart_type', ''),
        ad_data.get('room_count', ''),
        ad_data.get('quality', ''),
        ad_data.get('phone', ''),
        ad_data.get('description', ''),
        original_photo_path,
        ad_data.get('square', ''),
        ad_data.get('floor', ''),
        ad_data.get('building_floors', ''),
        contact_role,
        contact_name,
        housing_type,
        building_type,
        is_vip,
        mod_msg_id,
        None,
        None,
        nearby_facilities_str,
        apartment_facilities_str
    ))
    ad_id = cur.lastrowid
    conn.commit()
    conn.close()
    
    logging.info(f"Объявление сохранено с ID: {ad_id}")
    return ad_id
def update_instagram_post_url(ad_id: int, post_url: str):
    """Обновление ссылки на Instagram пост"""
    conn = get_db()
    cur = conn.cursor()
    cur.execute(
        "UPDATE advertisements SET instagram_post_url = ? WHERE ad_id = ?",
        (post_url, ad_id)
    )
    conn.commit()
    conn.close()

def update_facebook_post_url(ad_id: int, post_url: str):
    """Обновление ссылки на Facebook пост"""
    conn = get_db()
    cur = conn.cursor()
    cur.execute(
        "UPDATE advertisements SET facebook_post_url = ? WHERE ad_id = ?",
        (post_url, ad_id)
    )
    conn.commit()
    conn.close()

async def create_vip_request(ad_id: int, user_id: int, context: ContextTypes.DEFAULT_TYPE):
    """Создание VIP-заявки с одноразовыми инвайт-ссылками"""
    conn = get_db()
    cur = conn.cursor()
    
    # Генерируем уникальный реферальный код
    referral_code = str(uuid.uuid4())[:8]
    
    # Создаем 3 одноразовые инвайт-ссылки для канала
    invite_links = []
    for i in range(REQUIRED_REFERRALS):
        try:
            invite = await context.bot.create_chat_invite_link(
                chat_id=TELEGRAM_CHANNEL_ID,
                member_limit=1,
                name=f"VIP_{referral_code}_{i+1}"
            )
            invite_links.append(invite.invite_link)
            await asyncio.sleep(1)
        except Exception as e:
            logging.error(f"Ошибка при создании инвайт-ссылки: {e}")
            invite_links.append(f"https://t.me/{TELEGRAM_CHANNEL_ID}?start=r_{referral_code}_{i+1}")
    
    # Сохраняем первую ссылку для показа пользователю
    invite_link = invite_links[0] if invite_links else f"https://t.me/{TELEGRAM_CHANNEL_ID}"
    invite_link_hash = str(uuid.uuid4())[:16]
    
    cur.execute("""
        INSERT INTO vip_requests 
        (ad_id, user_id, referral_code, invite_link, invite_link_hash, required_referrals)
        VALUES (?, ?, ?, ?, ?, ?)
    """, (
        ad_id,
        user_id,
        referral_code,
        invite_link,
        invite_link_hash,
        REQUIRED_REFERRALS
    ))
    
    request_id = cur.lastrowid
    conn.commit()
    conn.close()
    
    return request_id, invite_link, referral_code, invite_link_hash

def get_vip_request_by_hash(invite_link_hash: str):
    """Получение VIP-заявки по хэшу инвайт-ссылки"""
    conn = get_db()
    cur = conn.cursor()
    cur.execute(
        "SELECT * FROM vip_requests WHERE invite_link_hash = ?",
        (invite_link_hash,)
    )
    row = cur.fetchone()
    conn.close()
    return row

def get_vip_request(request_id: int):
    """Получение VIP-заявки по ID"""
    conn = get_db()
    cur = conn.cursor()
    cur.execute(
        "SELECT * FROM vip_requests WHERE request_id = ?",
        (request_id,)
    )
    row = cur.fetchone()
    conn.close()
    return row

def get_vip_request_by_ad(ad_id: int):
    """Получение VIP-заявки по ID объявления"""
    conn = get_db()
    cur = conn.cursor()
    cur.execute(
        "SELECT * FROM vip_requests WHERE ad_id = ?",
        (ad_id,)
    )
    row = cur.fetchone()
    conn.close()
    return row

def check_user_in_referrals(request_id: int, user_id: int):
    """Проверяет, есть ли пользователь уже в рефералах"""
    conn = get_db()
    cur = conn.cursor()
    cur.execute("""
        SELECT referral_id FROM referrals 
        WHERE request_id = ? AND user_id = ?
    """, (request_id, user_id))
    
    existing = cur.fetchone()
    conn.close()
    return existing is not None

async def add_referral_and_check_completion(request_id: int, user_id: int, username: str, invite_link_hash: str, context: ContextTypes.DEFAULT_TYPE):
    """Добавляет нового реферала, обновляет счетчик и проверяет завершение"""
    conn = get_db()
    cur = conn.cursor()
    
    try:
        # Проверяем, не добавляли ли уже этого пользователя
        cur.execute("""
            SELECT referral_id FROM referrals 
            WHERE request_id = ? AND user_id = ?
        """, (request_id, user_id))
        
        if cur.fetchone():
            conn.close()
            return False, 0, 0
        
        # Добавляем нового реферала
        cur.execute("""
            INSERT INTO referrals (request_id, user_id, username, invite_link_hash)
            VALUES (?, ?, ?, ?)
        """, (request_id, user_id, username, invite_link_hash))
        
        # Обновляем счетчик в vip_requests
        cur.execute("""
            UPDATE vip_requests 
            SET referral_count = referral_count + 1 
            WHERE request_id = ?
        """, (request_id,))
        
        # Получаем текущее количество рефералов
        cur.execute("""
            SELECT referral_count, required_referrals, user_id 
            FROM vip_requests 
            WHERE request_id = ?
        """, (request_id,))
        
        result = cur.fetchone()
        if not result:
            conn.rollback()
            conn.close()
            return False, 0, 0
        
        referral_count = result[0] or 0
        required_referrals = result[1] or 0
        vip_user_id = result[2]
        
        conn.commit()
        conn.close()
        
        # Уведомляем реферера о новом подписчике
        await notify_referrer_new_subscriber(vip_user_id, username, referral_count, required_referrals, context)
        
        # Проверяем, достигнут ли лимит
        if referral_count >= required_referrals:
            return True, referral_count, vip_user_id
        else:
            return False, referral_count, vip_user_id
            
    except Exception as e:
        logging.error(f"Ошибка при добавлении реферала: {e}")
        conn.rollback()
        conn.close()
        return False, 0, 0

async def notify_referrer_new_subscriber(vip_user_id: int, new_subscriber_username: str, current_count: int, required_count: int, context: ContextTypes.DEFAULT_TYPE):
    """Уведомляет реферера о новом подписчике"""
    try:
        user_lang = get_user_lang_db(vip_user_id) or 'ru'
        
        message = f"🎉 <b>{TRANSLATIONS[user_lang]['new_subscriber']}</b>\n\n"
        message += f"👤 {TRANSLATIONS[user_lang]['subscriber_info'].format(new_subscriber_username)}\n\n"
        message += f"📊 {TRANSLATIONS[user_lang]['current_progress'].format(current_count, required_count)}"
        
        await context.bot.send_message(
            chat_id=vip_user_id,
            text=message,
            parse_mode='HTML'
        )
    except Exception as e:
        logging.error(f"Не удалось уведомить реферера {vip_user_id}: {e}")

def mark_vip_request_approved(request_id: int):
    """Пометить VIP-заявку как одобренной"""
    conn = get_db()
    cur = conn.cursor()
    
    try:
        # Обновляем статус заявки
        cur.execute("""
            UPDATE vip_requests 
            SET status = 'approved', completed_at = CURRENT_TIMESTAMP 
            WHERE request_id = ?
        """, (request_id,))
        
        # Получаем ID объявления
        cur.execute("""
            SELECT ad_id FROM vip_requests WHERE request_id = ?
        """, (request_id,))
        
        result = cur.fetchone()
        if not result:
            conn.rollback()
            conn.close()
            return None
        
        ad_id = result[0]
        
        # Обновляем объявление как VIP
        cur.execute("""
            UPDATE advertisements 
            SET is_vip = 1, status = 'approved'
            WHERE ad_id = ?
        """, (ad_id,))
        
        conn.commit()
        conn.close()
        
        return ad_id
        
    except Exception as e:
        logging.error(f"Ошибка при пометке VIP-заявки как одобренной: {e}")
        conn.rollback()
        conn.close()
        return None

def update_ad_status(ad_id: int, status: str):
    """Обновление статуса объявления"""
    conn = get_db()
    cur = conn.cursor()
    cur.execute(
        "UPDATE advertisements SET status = ? WHERE ad_id = ?",
        (status, ad_id)
    )
    conn.commit()
    conn.close()

def delete_advertisement(ad_id: int):
    """Удаление объявления из БД"""
    conn = get_db()
    cur = conn.cursor()
    cur.execute(
        "DELETE FROM advertisements WHERE ad_id = ?",
        (ad_id,)
    )
    conn.commit()
    deleted = cur.rowcount > 0
    conn.close()
    return deleted

def get_advertisement(ad_id: int):
    """Получение объявления по ID"""
    conn = get_db()
    cur = conn.cursor()
    cur.execute(
        "SELECT * FROM advertisements WHERE ad_id = ?",
        (ad_id,)
    )
    row = cur.fetchone()
    conn.close()
    return row

def search_advertisements(filters: dict, page: int = 0):
    """Поиск объявлений по фильтрам"""
    conn = get_db()
    cur = conn.cursor()
    
    # Базовый запрос
    query = "SELECT * FROM advertisements WHERE status = 'approved'"
    params = []
    
    # Добавляем фильтры
    if filters.get('category'):
        query += " AND category = ?"
        params.append(filters['category'])
    
    if filters.get('nedv_type'):
        query += " AND nedv_type = ?"
        params.append(filters['nedv_type'])
    
    if filters.get('oblast'):
        query += " AND oblast = ?"
        params.append(filters['oblast'])
    
    if filters.get('region'):
        query += " AND region = ?"
        params.append(filters['region'])
    
    if filters.get('housing_type'):
        query += " AND housing_type = ?"
        params.append(filters['housing_type'])
    
    if filters.get('building_type'):
        query += " AND building_type = ?"
        params.append(filters['building_type'])
    
    if filters.get('room_count'):
        query += " AND room_count = ?"
        params.append(filters['room_count'])
    
    if filters.get('floor'):
        query += " AND floor = ?"
        params.append(filters['floor'])
    
    # Добавляем сортировку и пагинацию
    query += " ORDER BY created_at DESC LIMIT ? OFFSET ?"
    params.extend([RESULTS_PER_PAGE, page * RESULTS_PER_PAGE])
    
    cur.execute(query, params)
    rows = cur.fetchall()
    
    # Получаем общее количество для пагинации
    count_query = query.replace("SELECT *", "SELECT COUNT(*)").replace(" ORDER BY created_at DESC LIMIT ? OFFSET ?", "")
    count_params = params[:-2]
    cur.execute(count_query, count_params)
    total = cur.fetchone()[0]
    
    conn.close()
    
    return rows, total

def get_advertisements_by_ids(ad_ids: list):
    """Получение объявлений по списку ID"""
    if not ad_ids:
        return []
    
    conn = get_db()
    cur = conn.cursor()
    
    placeholders = ','.join(['?'] * len(ad_ids))
    query = f"SELECT * FROM advertisements WHERE ad_id IN ({placeholders}) AND status = 'approved' ORDER BY created_at DESC"
    
    cur.execute(query, ad_ids)
    rows = cur.fetchall()
    conn.close()
    
    return rows

# ================= TRANSLATIONS =================
TRANSLATIONS = {
    'ru': {
        'lang': 'Выберите язык | Tilni tanlang:',
        'hello': '<blockquote>Добро пожаловать</blockquote>',
        'choose': 'Выбери:',
        'choose_cat': 'Выбери категорию:',
        'choose_city': 'Выберите город/область:',
        'choose_district': 'Выберите район: Выберите район: Выберите район:',
        'choose_obl': 'Выберите область:',
        'choose_region': 'Выберите регион:',
        'choose_district_for_city': 'Выберите район {}:',
        'choose_region_for_city': 'Выберите регион {}:',
        'city_genitive': 'Город/Область',
        'district_genitive': 'Район',
        'post_ad': 'Дать объявление',
        'find_ad': 'Найти объявления',
        'restart': 'Перезапуск Бота',
        'help': 'Помощь',
        'nedv': 'Недвижимость',
        'avto': 'Автомобили',
        'tech': 'Бытовая техника',
        'ru_button': '🇷🇺 Русский',
        'uz_button': "🇺🇿 O'zbek",
        'back': 'Назад',
        'kvart': 'Квартира',
        'house': 'Дома',
        'zemlya': 'Земля',
        'kom_pom': 'Коммерческие помещения',
        'prodat': 'Продажа',
        'arenda': 'Аренда',
        'sum': 'Сум',
        'dol': 'у.е.',
        'novostroy': 'Новостройка',
        'vtorichka': 'Вторичный рынок',
        'panel': 'Панельный',
        'block': 'Блочный',
        'kirpich': 'Кирпичный',
        'other': 'Другой',
        'q_room': 'Сколько комнат?',
        'q_quality': 'Какое состояние?',
        'euro_r': 'Евроремонт',
        'med_r': 'Средний',
        'need_r': 'Требует Ремонта',
        'chern_r': 'Черновая отделка',
        'enter_price': 'Введите цену:',
        'enter_square': 'Введите площадь квартиры в квадратных метрах:',
        'enter_floor': 'Введите этаж квартиры:',
        'enter_building_floors': 'Введите этажность дома:',
        'enter_contact_role': 'По отношению к объекту вы:',
        'enter_contact_name': 'Как к вам обращаться? (до 15 символов):',
        'enter_description': 'Введите описание объявления (до 50 символов) или нажмите "Пропустить":',
        'enter_phone': 'Введите номер телефона или поделитесь контактом:',
        'phone_format_error': 'Неверный формат. Используйте формат: +998001234567',
        'price_format_error': 'Неверный формат. Введите только цифры для цены.',
        'square_format_error': 'Неверный формат. Введите только цифры для площади.',
        'floor_format_error': 'Неверный формат. Введите только цифры для этажа',
        'building_floors_error': 'Неверный формат. Введите только цифры для этажности дома.',
        'contact_name_error': 'Слишком длинное имя. Используйте до 15 символов.',
        'description_too_long': 'Описание слишком длинное. Используются только первые 50 символов.',
        'ad_sent_moderation': 'Ваше объявление отправлено на модерацию!',
        'ad_sent_vip': 'Ваше объявление опубликовано как VIP!',
        'vip_request_created': '✅ Запрос на VIP-публикацию создан!',
        'vip_instructions': 'Для публикации объявления как VIP вам нужно пригласить 3 друзей в наш телеграм канал.',
        'vip_link_info': 'Отправьте эту ссылку друзьям. Каждая ссылка одноразовая. Как только 3 человека присоединятся, ваше объявление будет опубликовано как VIP!',
        'join_channel': '📢 Присоединиться к каналу',
        'referral_progress': '📊 Прогресс приглашений:',
        'referral_completed': '🎉 Поздравляем! Вы пригласили 3 человек. Ваше объявление отправлено на модерацию как VIP!',
        'already_joined': 'Вы уже присоединились к каналу по этой ссылке ранее.',
        'thank_for_joining': 'Спасибо за присоединение к каналу!',
        'ad_approved': '✅ Ваше объявление одобрено и опубликовано!',
        'ad_rejected': '❌ Ваше объявление отклонено модератором.',
        'new_ad': 'НОВОЕ ОБЪЯВЛЕНИЕ',
        'vip_ad': '⭐ VIP ЗАЯВКА',
        'ad_preview': '👁‍🗨 ПРЕДВАРИТЕЛЬНЫЙ ПРОСМОТР',
        'send_to_moderation': '✅ Опубликовать',
        'publish_as_vip': '⭐ Опубликовать как VIP',
        'edit_ad': '✏️ Редактировать',
        'approve': '✅ Одобрить',
        'reject': '❌ Отклонить',
        'enter_photo': 'Отправьте одно фото для объявления:',
        'photo_received': '✅ Фото получено. Теперь введите описание или нажмите "Пропустить"',
        'skip_description': '⏭ Пропустить',
        'what_to_edit': 'Что вы хотите отредактировать?',
        'edit_title': '✏️ Редактирование',
        'edit_cancel': '❌ Отмена',
        'edit_done': '✅ Готово',
        'back_to_main': 'В главное меню',
        'new_subscriber': 'Новый подписчик по вашей ссылке!',
        'subscriber_info': 'Пользователь @{} присоединился по вашей ссылке.',
        'current_progress': 'Текущий прогресс: {}/{}',
        'need_more_subscribers': 'Нужно еще {} подписчиков для VIP-публикации.',
        'vip_first_moderation': '⭐ ЗАЯВКА НА VIP ПУБЛИКАЦИЮ (этап 1)',
        'vip_second_moderation': '⭐ VIP ЗАЯВКА ГОТОВА К ПУБЛИКАЦИИ',
        'create_new_invite': '🔗 Создать новую ссылку',
        'instagram_publishing': '📤 Публикация в Instagram...',
        'facebook_publishing': '📤 Публикация в Facebook...',
        'instagram_uploading': '⏫ Загрузка на ImgBB: {}',
        'instagram_uploaded': '✅ Файл загружен',
        'instagram_container': '📦 Создание контейнера...',
        'instagram_container_created': '✅ Контейнер создан',
        'instagram_processing': '⏳ Обработка изображения...',
        'instagram_publishing_post': '📝 Публикация поста...',
        'instagram_published': '✅ Пост опубликован в Instagram!',
        'facebook_published': '✅ Пост опубликован в Facebook!',
        'instagram_post_link': '🔗 Ссылка на пост Instagram: {}',
        'facebook_post_link': '🔗 Ссылка на пост Facebook: {}',
        'instagram_error': '❌ Ошибка публикации в Instagram: {}',
        'facebook_error': '❌ Ошибка публикации в Facebook: {}',
        'city': 'Город/Область',
        'cancel_ad': '❌ Отменить',
        'district': 'Район',
        'all_oblasts': 'Все области',
        'all_regions': 'Все регионы',
        'square': 'Площадь',
        'floor': 'Этаж',
        'building_floors': 'Этажность дома',
        'contact_role': 'Роль',
        'contact_name': 'Имя для обращения',
        'owner': 'Собственник',
        'agent': 'Посредник',
        'nearby_facilities': 'Рядом есть:',
        'pharmacy': 'Аптека',
        'clinic': 'Поликлиника',
        'kindergarten': 'Детский сад',
        'school': 'Школа',
        'parking': 'Парковка',
        'playground': 'Детская площадка',
        'price_too_long': 'Слишком большое число. Введите до 10 цифр.',
        'confirm_nearby': '✅ Подтвердить',
        'select_facilities': 'Выберите объекты, которые есть рядом (можно выбрать несколько):',
        'selected_facilities': 'Выбрано: {}',
        'no_facilities_selected': 'Рядом ничего не выбрано',
        'apartment_facilities': 'В квартире есть:',
        'warm_floor': 'Теплый пол',
        'air_conditioner': 'Кондиционер',
        'internet': 'Интернет',
        'furniture': 'Мебель',
        'confirm_apartment': '✅ Подтвердить',
        'select_apartment_facilities': 'В квартире есть (можно выбрать несколько):',
        'selected_apartment_facilities': 'В квартире есть: {}',
        'choose_housing_type': 'Выбери тип жилья:',
        'choose_building_type': 'Выбери тип строение дома:',
        'search_results': '🔍 Результаты поиска:',
        'no_ads_found': 'По вашему запросу ничего не найдено.',
        'search_all_floors': 'Все этажи',
        'select_floor': 'Выберите этаж квартиры:',
        'prev_page': '⬅️ Назад',
        'skip_description': "Пропустить",
        'next_page': '➡️ Вперед',
        'show_results': 'Показать результаты',
        'search_filters': 'Фильтры поиска:',
        'search_category': 'Категория: {}',
        'search_nedv_type': 'Тип недвижимости: {}',
        'search_location': 'Местоположение: {}',
        'search_housing_type': 'Тип жилья: {}',
        'search_building_type': 'Тип строения: {}',
        'search_room_count': 'Количество комнат: {}',
        'search_floor': 'Этаж: {}',
        'clear_filters': '🗑️ Очистить фильтры',
        'apply_filters': '✅ Применить фильтры'
    },
    'uz': {
        'lang': 'Tilni tanlang:',
        'hello': 'Assalomu Alaykum',
        'choose': 'Tanlang:',
        'choose_cat': 'Kategoriyani tanlang:',
        'choose_city': "Shahar/viloyatni tanlang:",
        'choose_district': "Tumanni tanlang:",
        'choose_obl': 'Hududni tanlang:',
        'choose_region': 'Mintaqani tanlang:',
        'post_ad': "E'lon bering",
        'find_ad': "E'lonlarni topish",
        'restart': 'Bot Restart',
        'help': 'Yordam',
        'nedv': "Ko'chmas mulk",
        'avto': 'Avtomobillar',
        'choose_district_for_city': '{} туманини танланг:',
        'choose_region_for_city': '{} худудини танланг:',
        'tech': 'Maishiy texnika',
        'city_genitive': 'Шахар/Вилоят',
        'district_genitive': 'Туман',
        'ru_button': '🇷🇺 Русский',
        'uz_button': "🇺🇿 O'zbek",
        'back': 'Orqaga',
        'kvart': 'Kvartira',
        'house': 'Uylar',
        'zemlya': 'Yer',
        'kom_pom': 'Tijorat binolari',
        'prodat': 'Sotish',
        'arenda': 'Ijaraga berish',
        'sum': "So'm",
        'dol': 'y.e.',
        'price_too_long': 'Juda katta raqam. 10 ta raqamgacha kiriting.',
        'novostroy': 'Yangi bino',
        'vtorichka': "Ikkinchi bozor",
        'panel': 'Panel',
        'block': 'Blok',
        'kirpich': 'G\'ishtli',
        'other': 'Boshqa',
        'q_room': 'Nechta xona?',
        'q_quality': 'Qanday holat?',
        'euro_r': 'Evro ta\'mir',
        'med_r': "O'rtacha",
        'need_r': "Ta'mir talab qiladi",
        'chern_r': 'Qoʻpol ta\'mir',
        'enter_price': 'Narxni kiriting (faqat raqamlar):',
        'enter_square': 'Kvartira maydonini kvadrat metrlarda kiriting (faqat raqamlar, 5 ta raqamgacha):',
        'enter_floor': 'Kvartira qavatini kiriting (faqat raqamlar, 3 ta raqamgacha):',
        'enter_building_floors': 'Uyning qavatlari qancha? (faqat raqamlar, 3 ta raqamgacha):',
        'enter_contact_role': 'Ob\'ektga nisbatan siz:',
        'enter_contact_name': 'Sizga qanday murojaat qilish kerak? (15 ta belgigacha):',
        'enter_description': "E'lon tavsifini kiriting (50 ta belgigacha) yoki \"O'tkazib yuborish\" tugmasini bosing:",
        'enter_phone': 'Telefon raqamingizni kiriting yoki kontaktni ulashing:',
        'phone_format_error': '❌ Noto\'g\'ri format. Format: +998001234567',
        'price_format_error': '❌ Noto\'g\'ri format. Narx uchun faqat raqamlarni kiriting.',
        'square_format_error': '❌ Noto\'g\'ri format. Maydon uchun faqat raqamlarni kiriting (5 ta raqamgacha).',
        'floor_format_error': '❌ Noto\'g\'ri format. Qavat uchun faqat raqamlarni kiriting (3 ta raqamgacha).',
        'building_floors_error': '❌ Noto\'g\'ri format. Uyning qavatlari uchun faqat raqamlarni kiriting (3 ta raqamgacha).',
        'contact_name_error': 'Ism juda uzun. 15 ta belgigacha ishlating.',
        'description_too_long': 'Tavsif juda uzun. Faqat dastlabki 50 ta belgi ishlatiladi.',
        'ad_sent_moderation': "✅ E'loningiz moderatsiyaga yuborildi!",
        'ad_sent_vip': "✅ E'loningiz VIP sifatida nashr qilindi!",
        'vip_request_created': "✅ VIP nashr uchun so'rov yaratildi!",
        'vip_instructions': "E'lonni VIP sifatida nashr qilish uchun siz 3 do'stingizni telegram kanalimizga taklif qilishingiz kerak.",
        'vip_link_info': "Ushbu havolani do'stlaringizga yuboring. Har bir havola bir martalik. 3 kishi sizning havolangiz orqali qo'shilgandan so'ng, e'loningiz VIP sifatida nashr qilinadi!",
        'join_channel': "📢 Kanalga qo'shilish",
        'referral_progress': "📊 Takliflar jarayoni:",
        'referral_completed': "🎉 Tabriklaymiz! Siz 3 kishini taklif qildingiz. E'loningiz VIP sifatida moderatsiyaga yuborildi!",
        'already_joined': "Siz oldin ushbu havola orqali kanalga qo'shilgansiz.",
        'thank_for_joining': "Kanalga qo'shilganingiz uchun rahmat!",
        'ad_approved': "✅ E'loningiz tasdiqlandi va nashr qilindi!",
        'ad_rejected': "❌ E'loningiz moderator tomonidan rad etildi.",
        'new_ad': "YANGI E'LON",
        'vip_ad': "⭐ VIP SO'ROV",
        'ad_preview': "👁‍🗨 OLDINDAN KO'RISH",
        'send_to_moderation': "📤 Moderatsiyaga yuborish",
        'publish_as_vip': "⭐ VIP sifatida nashr qilish",
        'edit_ad': "✏️ Tahrirlash",
        'approve': '✅ Tasdiqlash',
        'reject': '❌ Rad etish',
        'enter_photo': "E'lon uchun bitta rasm yuboring:",
        'photo_received': "✅ Rasm qabul qilindi. Endi tavsifni kiriting yoki \"O'tkazib yuborish\" tugmasini bosing",
        'skip_description': "⏭ O'tkazib yuborish",
        'what_to_edit': 'Nimani tahrirlamoqchisiz?',
        'edit_title': '✏️ Tahrirlash',
        'edit_cancel': '❌ Bekor qilish',
        'cancel_ad': '❌ Bekor qilish',
        'edit_done': '✅ Tayyor',
        'back_to_main': 'Asosiy menyuga',
        'new_subscriber': "Sizning havolangiz orqali yangi obunachi!",
        'subscriber_info': "Foydalanuvchi @{} sizning havolangiz orqali qo'shildi.",
        'current_progress': "Joriy holat: {}/{}",
        'need_more_subscribers': "VIP nashr uchun yana {} obunachi kerak.",
        'vip_first_moderation': "⭐ VIP NASHRI UCHUN SO'ROV (bosqich 1)",
        'vip_second_moderation': "⭐ VIP SO'ROV NASHRI UCHUN TAYYOR",
        'create_new_invite': "🔗 Yangi havola yaratish",
        'instagram_publishing': "📤 Instagram'da nashr qilish...",
        'facebook_publishing': "📤 Facebook'da nashr qilish...",
        'instagram_uploading': "⏫ ImgBB'ga yuklanmoqda: {}",
        'instagram_uploaded': "✅ Fayl yuklandi",
        'skip_description': "O'tkazib yuborish",
        'instagram_container': "📦 Konteyner yaratilmoqda...",
        'instagram_container_created': "✅ Konteyner yaratildi",
        'instagram_processing': "⏳ Rasm qayta ishlanmoqda...",
        'instagram_publishing_post': "📝 Post nashr qilinmoqda...",
        'instagram_published': "✅ Instagram'da post nashr qilindi!",
        'facebook_published': "✅ Facebook'da post nashr qilindi!",
        'instagram_post_link': "🔗 Instagram post havolasi: {}",
        'facebook_post_link': "🔗 Facebook post havolasi: {}",
        'instagram_error': "❌ Instagram'da nashrda xatolik: {}",
        'facebook_error': "❌ Facebook'da nashrда xatolik: {}",
        'city': "Shahar/Viloyat",
        'district': "Tuman",
        'all_oblasts': ' Barcha hududlar',
        'all_regions': ' Barcha mintaqalar',
        'square': 'Maydon',
        'floor': 'Qavat',
        'building_floors': "Uyning qavatlari",
        'contact_role': 'Rol',
        'contact_name': 'Murojaat uchun ism',
        'owner': 'Egasi',
        'agent': 'Vakil',
        'nearby_facilities': 'Yaqin atrofda bor:',
        'pharmacy': 'Dorixona',
        'clinic': 'Klinika',
        'kindergarten': 'Bolalar bog\'chasi',
        'school': 'Maktab',
        'parking': 'Parkovka',
        'playground': 'Bolalar maydonchasi',
        'confirm_nearby': '✅ Tasdiqlash',
        'select_facilities': 'Yaqin atrofда bor obyektlarni tanlang (bir nechtasini tanlash mumkin):',
        'selected_facilities': 'Tanlangan: {}',
        'no_facilities_selected': 'Hech narsa tanlanmagan',
        'apartment_facilities': 'Kvartira bor:',
        'warm_floor': 'Issiq pol',
        'air_conditioner': 'Konditsioner',
        'internet': 'Internet',
        'furniture': 'Mebel',
        'confirm_apartment': '✅ Tasdiqlash',
        'select_apartment_facilities': 'Квартира бор (бир нечтасини танлаш мумкин):',
        'selected_apartment_facilities': 'Квартира бор: {}',
        'choose_housing_type': "Turar joy turini tanlang:",
        'choose_building_type': "Uyning qurilish turini tanlang:",
        'search_results': "🔍 Qidiruv natijalari:",
        'no_ads_found': "Sizning so'rovingiz bo'yicha hech narsa topilmadi.",
        'search_all_floors': "Barcha qavatlar",
        'select_floor': "Kvartira qavatini tanlang:",
        'prev_page': "⬅️ Oldingi",
        'next_page': "➡️ Keyingi",
        'show_results': "Natijalarni ko'rsatish",
        'search_filters': "Qidiruv filtrlari:",
        'search_category': "Kategoriya: {}",
        'search_nedv_type': "Ko'chmas mulk turi: {}",
        'search_location': "Manzil: {}",
        'search_housing_type': "Turar joy turi: {}",
        'search_building_type': "Qurilish turi: {}",
        'search_room_count': "Xonalar soni: {}",
        'search_floor': "Qavat: {}",
        'clear_filters': "🗑️ Filtrlarni tozalash",
        'apply_filters': "✅ Filtrlarni qo'llash"
    }
}

# ================= LANGUAGE =================
def get_user_language(context: ContextTypes.DEFAULT_TYPE):
    if context is None:
        return 'ru'
    return context.user_data.get('language', 'ru')

def set_user_language(context: ContextTypes.DEFAULT_TYPE, lang: str):
    context.user_data['language'] = lang

def t(context: ContextTypes.DEFAULT_TYPE, key: str):
    return TRANSLATIONS[get_user_language(context)].get(key, key)


# ================= KEYBOARDS =================
def get_language_keyboard():
    return InlineKeyboardMarkup([
        [
            InlineKeyboardButton("🇷🇺 Русский", callback_data='lang_ru'),
            InlineKeyboardButton("🇺🇿 O'zbek", callback_data='lang_uz')
        ]
    ])

def get_reply_keyboard(lang='ru'):
    return ReplyKeyboardMarkup(
        [
            [KeyboardButton(TRANSLATIONS[lang]['post_ad']),
             KeyboardButton(TRANSLATIONS[lang]['find_ad'])],
            [KeyboardButton(TRANSLATIONS[lang]['restart']),
             KeyboardButton(TRANSLATIONS[lang]['help'])]
        ],
        resize_keyboard=True
    )

def get_category_keyboard(lang='ru', for_search=False):
    keyboard = []
    
    keyboard.append([InlineKeyboardButton(
        TRANSLATIONS[lang]['nedv'], 
        callback_data='nedv_q' if not for_search else 'nedv_search'
    )])
    keyboard.append([InlineKeyboardButton(
        TRANSLATIONS[lang]['avto'], 
        callback_data='avto_q' if not for_search else 'avto_search'
    )])
    keyboard.append([InlineKeyboardButton(
        TRANSLATIONS[lang]['tech'], 
        callback_data='tech_q' if not for_search else 'tech_search'
    )])
    
    return InlineKeyboardMarkup(keyboard)

def get_cities_keyboard(lang='ru', for_search=False):
    """Клавиатура городов/областей из JSON файла"""
    keyboard = []
    
    cities = regions_manager.get_all_cities()
    cities_per_row = regions_manager.get_default_cities_per_row()
    
    for i in range(0, len(cities), cities_per_row):
        row = []
        for j in range(cities_per_row):
            if i + j < len(cities):
                row.append(InlineKeyboardButton(
                    cities[i + j], 
                    callback_data=f'obl_{cities[i + j]}' if not for_search else f'obl_search_{cities[i + j]}'
                ))
        
        if row:
            keyboard.append(row)
    
    return InlineKeyboardMarkup(keyboard)

def get_districts_keyboard(city_name: str, lang='ru', for_search=False, context: ContextTypes.DEFAULT_TYPE = None):
    """Клавиатура районов для выбранного города"""
    keyboard = []
    
    # Получаем название города в родительном падеже
    city_genitive = regions_manager.get_genitive_case(city_name, lang)
    
    districts = regions_manager.get_districts_by_city(city_name)
    
    if not districts:
        keyboard.append([InlineKeyboardButton(
            city_name, 
            callback_data=f'region_{city_name}' if not for_search else f'region_search_{city_name}'
        )])
        return InlineKeyboardMarkup(keyboard)
    
    # Получаем индивидуальную конфигурацию рядов
    rows_config = regions_manager.get_city_rows_config(city_name)
    
    if not rows_config:
        districts_per_row = regions_manager.get_default_districts_per_row()
        
        for i in range(0, len(districts), districts_per_row):
            row = []
            for j in range(districts_per_row):
                if i + j < len(districts):
                    row.append(InlineKeyboardButton(
                        districts[i + j], 
                        callback_data=f'region_{districts[i + j]}' if not for_search else f'region_search_{districts[i + j]}'
                    ))
            
            if row:
                keyboard.append(row)
    else:
        district_index = 0
        
        for row_size in rows_config:
            if district_index >= len(districts):
                break
            
            row = []
            for j in range(row_size):
                if district_index + j < len(districts):
                    row.append(InlineKeyboardButton(
                        districts[district_index + j], 
                        callback_data=f'region_{districts[district_index + j]}' if not for_search else f'region_search_{districts[district_index + j]}'
                    ))
            
            if row:
                keyboard.append(row)
            
            district_index += row_size
        
        if district_index < len(districts):
            remaining_districts = districts[district_index:]
            districts_per_row = regions_manager.get_default_districts_per_row()
            
            for i in range(0, len(remaining_districts), districts_per_row):
                row = []
                for j in range(districts_per_row):
                    if i + j < len(remaining_districts):
                        row.append(InlineKeyboardButton(
                            remaining_districts[i + j], 
                            callback_data=f'region_{remaining_districts[i + j]}' if not for_search else f'region_search_{remaining_districts[i + j]}'
                        ))
                
                if row:
                    keyboard.append(row)
    
    return InlineKeyboardMarkup(keyboard)

def get_preview_keyboard(lang='ru'):
    return InlineKeyboardMarkup([
        [
            InlineKeyboardButton(TRANSLATIONS[lang]['send_to_moderation'], callback_data='send_to_moderation')
        ],
        [
            InlineKeyboardButton(TRANSLATIONS[lang]['cancel_ad'], callback_data='cancel_ad')
        ]
    ])

def get_join_channel_keyboard(invite_link: str, lang='ru'):
    return InlineKeyboardMarkup([
        [InlineKeyboardButton(
            TRANSLATIONS[lang]['join_channel'],
            url=invite_link
        )],
        [InlineKeyboardButton(
            TRANSLATIONS[lang]['create_new_invite'],
            callback_data='create_new_invite'
        )]
    ])

def get_edit_keyboard(lang='ru'):
    return InlineKeyboardMarkup([
        [InlineKeyboardButton(TRANSLATIONS[lang]['edit_title'], callback_data='edit_start')],
        [InlineKeyboardButton(TRANSLATIONS[lang]['edit_cancel'], callback_data='edit_cancel')]
    ])

def get_nedv_category_keyboard(lang='ru', for_search=False):
    return InlineKeyboardMarkup([
        [InlineKeyboardButton(TRANSLATIONS[lang]['kvart'], callback_data='kvart_q' if not for_search else 'kvart_search')],
        [InlineKeyboardButton(TRANSLATIONS[lang]['house'], callback_data='house_q' if not for_search else 'house_search')],
        [InlineKeyboardButton(TRANSLATIONS[lang]['zemlya'], callback_data='zemlya_q' if not for_search else 'zemlya_search')],
        [InlineKeyboardButton(TRANSLATIONS[lang]['kom_pom'], callback_data='kom_pom_q' if not for_search else 'kom_pom_search')]
    ])

def get_prod_arend_keyboard(lang='ru'):
    return InlineKeyboardMarkup([
        [InlineKeyboardButton(TRANSLATIONS[lang]['prodat'], callback_data='prodat_q'),
        InlineKeyboardButton(TRANSLATIONS[lang]['arenda'], callback_data='arenda_q')]
    ])

def get_currency_keyboard(lang='ru'):
    return InlineKeyboardMarkup([
        [InlineKeyboardButton(TRANSLATIONS[lang]['sum'], callback_data='sum_q'),
        InlineKeyboardButton(TRANSLATIONS[lang]['dol'], callback_data='dol_q')]
    ])

def get_housing_type_keyboard(lang='ru', for_search=False):
    """Клавиатура для выбора типа жилья"""
    return InlineKeyboardMarkup([
        [InlineKeyboardButton(TRANSLATIONS[lang]['novostroy'], callback_data='housing_novostroy_q' if not for_search else 'housing_novostroy_search'),
        InlineKeyboardButton(TRANSLATIONS[lang]['vtorichka'], callback_data='housing_vtorichka_q' if not for_search else 'housing_vtorichka_search')]
    ])

def get_building_type_keyboard(lang='ru', for_search=False):
    """Клавиатура для выбора типа строения дома"""
    return InlineKeyboardMarkup([
        [InlineKeyboardButton(TRANSLATIONS[lang]['kirpich'], callback_data='building_kirpich_q' if not for_search else 'building_kirpich_search'),
        InlineKeyboardButton(TRANSLATIONS[lang]['panel'], callback_data='building_panel_q' if not for_search else 'building_panel_search')],
        [InlineKeyboardButton(TRANSLATIONS[lang]['block'], callback_data='building_block_q' if not for_search else 'building_block_search'),
        InlineKeyboardButton(TRANSLATIONS[lang]['other'], callback_data='building_other_q' if not for_search else 'building_other_search')]
    ])

def get_room_num_keyboard(lang='ru', for_search=False):
    keyboard = []
    for i in range(1, 6, 2):
        keyboard.append([
            InlineKeyboardButton(str(i), callback_data=f'room_{i}' if not for_search else f'room_search_{i}'),
            InlineKeyboardButton(str(i + 1), callback_data=f'room_{i + 1}' if not for_search else f'room_search_{i + 1}')
        ])
    keyboard.append([InlineKeyboardButton('7 и более', callback_data='room_6' if not for_search else 'room_search_6')])
    return InlineKeyboardMarkup(keyboard)

def get_floor_keyboard(lang='ru'):
    """Клавиатура для выбора этажа"""
    keyboard = []
    rows = [
        [1, 2, 3, 4, 5],
        [6, 7, 8, 9, 10],
        [11, 12, 13, 14, 15],
        [16, 17, 18, 19, 20]
    ]
    
    for row in rows:
        keyboard_row = []
        for floor in row:
            keyboard_row.append(InlineKeyboardButton(str(floor), callback_data=f'floor_search_{floor}'))
        keyboard.append(keyboard_row)
    
    # Добавляем кнопку "Все этажи"
    keyboard.append([InlineKeyboardButton(TRANSLATIONS[lang]['search_all_floors'], callback_data='floor_search_all')])
    
    return InlineKeyboardMarkup(keyboard)

def get_qual_kvart_keyboard(lang='ru'):
    return InlineKeyboardMarkup([
        [InlineKeyboardButton(TRANSLATIONS[lang]['euro_r'], callback_data='euro_r_q'),
        InlineKeyboardButton(TRANSLATIONS[lang]['med_r'], callback_data='med_r_q')],
        [InlineKeyboardButton(TRANSLATIONS[lang]['need_r'], callback_data='need_r_q'),
        InlineKeyboardButton(TRANSLATIONS[lang]['chern_r'], callback_data='chern_r_q')],
        [InlineKeyboardButton(TRANSLATIONS[lang]['other'], callback_data='other_qual_q')]
    ])

def get_contact_role_keyboard(lang='ru'):
    return InlineKeyboardMarkup([
        [InlineKeyboardButton(TRANSLATIONS[lang]['owner'], callback_data='owner_q'),
         InlineKeyboardButton(TRANSLATIONS[lang]['agent'], callback_data='agent_q')]
    ])

def get_phone_keyboard(lang='ru'):
    share_text = 'Поделиться контактом' if lang == 'ru' else 'Kontaktni ulashish'
    return ReplyKeyboardMarkup(
        [[KeyboardButton(share_text, request_contact=True)]],
        resize_keyboard=True,
        one_time_keyboard=True
    )

def get_photo_keyboard(lang='ru'):
    return ReplyKeyboardMarkup([], resize_keyboard=True)

def get_description_keyboard(lang='ru'):
    return ReplyKeyboardMarkup(
        [[KeyboardButton(TRANSLATIONS[lang]['skip_description'])]],
        resize_keyboard=True,
        one_time_keyboard=True
    )

def get_moderation_keyboard(ad_id: int, request_id: int = None, is_vip: bool = False, is_vip_ready: bool = False):
    if is_vip_ready and request_id:
        return InlineKeyboardMarkup([
            [
                InlineKeyboardButton("✅ Одобрить VIP + Instagram + Facebook", callback_data=f'approve_vip_{ad_id}_{request_id}'),
                InlineKeyboardButton("❌ Отклонить VIP", callback_data=f'reject_{ad_id}')
            ]
        ])
    else:
        return InlineKeyboardMarkup([
            [
                InlineKeyboardButton("✅ Одобрить (только в каталог)", callback_data=f'approve_normal_{ad_id}'),
                InlineKeyboardButton("❌ Отклонить", callback_data=f'reject_{ad_id}')
            ]
        ])

def get_nearby_facilities_keyboard(lang='ru', selected_facilities=None):
    """Клавиатура для выбора объектов рядом"""
    if selected_facilities is None:
        selected_facilities = []
    
    facilities = [
        ('pharmacy', TRANSLATIONS[lang]['pharmacy']),
        ('clinic', TRANSLATIONS[lang]['clinic']),
        ('kindergarten', TRANSLATIONS[lang]['kindergarten']),
        ('school', TRANSLATIONS[lang]['school']),
        ('parking', TRANSLATIONS[lang]['parking']),
        ('playground', TRANSLATIONS[lang]['playground'])
    ]
    
    keyboard = []
    
    # Добавляем объекты по 2 в строку
    for i in range(0, len(facilities), 2):
        row = []
        for j in range(2):
            if i + j < len(facilities):
                facility_id, facility_name = facilities[i + j]
                if facility_id in selected_facilities:
                    facility_name = f"✅ {facility_name}"
                row.append(InlineKeyboardButton(
                    facility_name,
                    callback_data=f'nearby_{facility_id}'
                ))
        if row:
            keyboard.append(row)
    
    # Добавляем кнопку Пропустить/Подтвердить
    if selected_facilities:
        # Если есть выбранные объекты - показываем "Подтвердить"
        keyboard.append([
            InlineKeyboardButton(
                TRANSLATIONS[lang]['confirm_nearby'],
                callback_data='nearby_confirm'
            )
        ])
    else:
        # Если ничего не выбрано - показываем "Пропустить"
        keyboard.append([
            InlineKeyboardButton(
                TRANSLATIONS[lang]['skip_description'],  # Используем существующий перевод
                callback_data='nearby_skip'
            )
        ])
    
    return InlineKeyboardMarkup(keyboard)

def get_apartment_facilities_keyboard(lang='ru', selected_facilities=None):
    """Клавиатура для выбора удобств в квартире"""
    if selected_facilities is None:
        selected_facilities = []
    
    facilities = [
        ('warm_floor', TRANSLATIONS[lang]['warm_floor']),
        ('air_conditioner', TRANSLATIONS[lang]['air_conditioner']),
        ('internet', TRANSLATIONS[lang]['internet']),
        ('furniture', TRANSLATIONS[lang]['furniture'])
    ]
    
    keyboard = []
    
    for i in range(0, len(facilities), 2):
        row = []
        for j in range(2):
            if i + j < len(facilities):
                facility_id, facility_name = facilities[i + j]
                if facility_id in selected_facilities:
                    facility_name = f"✅ {facility_name}"
                row.append(InlineKeyboardButton(
                    facility_name,
                    callback_data=f'apartment_{facility_id}'
                ))
        if row:
            keyboard.append(row)
    
    # Добавляем кнопку Пропустить/Подтвердить
    if selected_facilities:
        # Если есть выбранные удобства - показываем "Подтвердить"
        keyboard.append([
            InlineKeyboardButton(
                TRANSLATIONS[lang]['confirm_apartment'],
                callback_data='apartment_confirm'
            )
        ])
    else:
        # Если ничего не выбрано - показываем "Пропустить"
        keyboard.append([
            InlineKeyboardButton(
                TRANSLATIONS[lang]['skip_description'],  # Используем существующий перевод
                callback_data='apartment_skip'
            )
        ])
    
    return InlineKeyboardMarkup(keyboard)

def get_search_results_keyboard(page: int, total_pages: int, lang: str):
    """Клавиатура для навигации по результатам поиска"""
    keyboard = []
    
    if total_pages > 1:
        navigation_buttons = []
        if page > 0:
            navigation_buttons.append(InlineKeyboardButton(
                TRANSLATIONS[lang]['prev_page'],
                callback_data=f'search_page_{page - 1}'
            ))
        
        navigation_buttons.append(InlineKeyboardButton(
            f"{page + 1}/{total_pages}",
            callback_data='current_page'
        ))
        
        if page < total_pages - 1:
            navigation_buttons.append(InlineKeyboardButton(
                TRANSLATIONS[lang]['next_page'],
                callback_data=f'search_page_{page + 1}'
            ))
        
        if navigation_buttons:
            keyboard.append(navigation_buttons)
    
    keyboard.append([
        InlineKeyboardButton(
            TRANSLATIONS[lang]['back_to_main'],
            callback_data='back_to_main'
        )
    ])
    
    return InlineKeyboardMarkup(keyboard)

def get_search_filters_keyboard(lang: str, filters: dict = None):
    """Клавиатура для отображения фильтров поиска"""
    if filters is None:
        filters = {}
    
    keyboard = []
    
    # Добавляем текущие фильтры как текст
    filter_text = f"<b>{TRANSLATIONS[lang]['search_filters']}</b>\n\n"
    
    if filters.get('category'):
        filter_text += f"📂 {TRANSLATIONS[lang]['search_category'].format(filters['category'])}\n"
    
    if filters.get('nedv_type'):
        filter_text += f"🏠 {TRANSLATIONS[lang]['search_nedv_type'].format(filters['nedv_type'])}\n"
    
    if filters.get('oblast'):
        location = filters['oblast']
        if filters.get('region'):
            location += f" / {filters['region']}"
        filter_text += f"📍 {TRANSLATIONS[lang]['search_location'].format(location)}\n"
    
    if filters.get('housing_type'):
        filter_text += f"🏗 {TRANSLATIONS[lang]['search_housing_type'].format(filters['housing_type'])}\n"
    
    if filters.get('building_type'):
        filter_text += f"🏢 {TRANSLATIONS[lang]['search_building_type'].format(filters['building_type'])}\n"
    
    if filters.get('room_count'):
        filter_text += f"🚪 {TRANSLATIONS[lang]['search_room_count'].format(filters['room_count'])}\n"
    
    if filters.get('floor'):
        if filters['floor'] == 'all':
            filter_text += f"📊 {TRANSLATIONS[lang]['search_floor'].format(TRANSLATIONS[lang]['search_all_floors'])}\n"
        else:
            filter_text += f"📊 {TRANSLATIONS[lang]['search_floor'].format(filters['floor'])}\n"
    
    # Кнопки действий
    if filters:
        keyboard.append([
            InlineKeyboardButton(
                TRANSLATIONS[lang]['show_results'],
                callback_data='apply_search_filters'
            ),
            InlineKeyboardButton(
                TRANSLATIONS[lang]['clear_filters'],
                callback_data='clear_search_filters'
            )
        ])
    else:
        keyboard.append([
            InlineKeyboardButton(
                TRANSLATIONS[lang]['show_results'],
                callback_data='apply_search_filters'
            )
        ])
    
    return filter_text, InlineKeyboardMarkup(keyboard)

# ================= ФОРМАТИРОВАНИЕ ОБЪЯВЛЕНИЯ =================
def format_advertisement_preview(ad_data: dict, lang: str) -> str:
    text = "👁‍🗨 <b>ПРЕДВАРИТЕЛЬНЫЙ ПРОСМОТР</b>\n\n"
    
    # Формируем строку локации в формате {город}\{район}
    location_parts = []
    if ad_data.get('oblast'):
        location_parts.append(ad_data['oblast'])
    
    if ad_data.get('region'):
        oblast = ad_data.get('oblast', '')
        districts = regions_manager.get_districts_by_city(oblast) if oblast else []
        
        if districts and ad_data['region'] in districts and ad_data['region'] != oblast:
            location_parts.append(ad_data['region'])
    
    if location_parts:
        location_str = ' / '.join(location_parts)
        text += f"📍 <b>{location_str}</b>\n"
    
    # Цена
    if ad_data.get('price') and ad_data.get('currency'):
        text += f"💰 <b>Цена:</b> {ad_data['price']} {ad_data['currency']}\n"
    
    # Площадь
    if ad_data.get('square'):
        text += f"📐 <b>Площадь:</b> {ad_data['square']} м²\n"
    
    # Этаж и этажность дома
    if ad_data.get('floor') and ad_data.get('building_floors'):
        text += f"🏢 <b>{ad_data['floor']} этаж / {ad_data['building_floors']} этажный дом</b>\n"
    elif ad_data.get('floor'):
        text += f"🏢 <b>Этаж:</b> {ad_data['floor']}\n"
    elif ad_data.get('building_floors'):
        text += f"🏢 <b>Этажность дома:</b> {ad_data['building_floors']}\n"
    
    # Количество комнат
    if ad_data.get('room_count'):
        text += f"🚪 <b>Количество комнат:</b> {ad_data['room_count']}\n"
    
    # Роль, тип жилья и тип строения
    role_housing_building = []
    if ad_data.get('contact_role'):
        role_housing_building.append(ad_data['contact_role'])
    if ad_data.get('housing_type'):
        role_housing_building.append(ad_data['housing_type'])
    if ad_data.get('building_type'):
        role_housing_building.append(ad_data['building_type'])
    
    if role_housing_building:
        text += f"🏗 <b>{' / '.join(role_housing_building)}</b>\n"
    
    # Состояние
    if ad_data.get('quality'):
        text += f"✨ <b>Состояние:</b> {ad_data['quality']}\n"
    
    # Отображаем выбранные удобства в квартире
    apartment_facilities = ad_data.get('apartment_facilities', [])
    if apartment_facilities:
        facility_names = {
            'warm_floor': TRANSLATIONS[lang]['warm_floor'],
            'air_conditioner': TRANSLATIONS[lang]['air_conditioner'],
            'internet': TRANSLATIONS[lang]['internet'],
            'furniture': TRANSLATIONS[lang]['furniture']
        }
        selected_names = [facility_names[fac] for fac in apartment_facilities if fac in facility_names]
        if selected_names:
            text += f"🏠 <b>В квартире есть:</b> {', '.join(selected_names)}\n"
    
    # Отображаем выбранные объекты рядом
    nearby_facilities = ad_data.get('nearby_facilities', [])
    if nearby_facilities:
        facility_names = {
            'pharmacy': TRANSLATIONS[lang]['pharmacy'],
            'clinic': TRANSLATIONS[lang]['clinic'],
            'kindergarten': TRANSLATIONS[lang]['kindergarten'],
            'school': TRANSLATIONS[lang]['school'],
            'parking': TRANSLATIONS[lang]['parking'],
            'playground': TRANSLATIONS[lang]['playground']
        }
        selected_names = [facility_names[fac] for fac in nearby_facilities if fac in facility_names]
        if selected_names:
            text += f"📍 <b>Рядом есть:</b> {', '.join(selected_names)}"
    
    # Описание
    if ad_data.get('description'):
        text += f"\n📝 <b>Описание:</b> {ad_data['description']}\n"
    
    # Контактная информация
    if ad_data.get('phone'):
        contact_line = f"📞 <b>Телефон для связи:</b> {ad_data['phone']}"
        if ad_data.get('contact_name'):
            contact_line += f" | {ad_data['contact_name']}"
        text += f"{contact_line}\n"
    
    return text

def format_advertisement_simple(ad_row, show_phone: bool = False) -> str:
    columns = ['ad_id', 'user_id', 'category', 'oblast', 'region', 'nedv_type', 
               'sale_type', 'currency', 'price', 'kvart_type', 'room_count', 
               'quality', 'phone', 'description', 'photos', 'status', 'is_vip', 
               'moderation_message_id', 'instagram_post_url', 'facebook_post_url', 
               'square', 'floor', 'building_floors', 'contact_role', 'contact_name',
               'housing_type', 'building_type', 'nearby_facilities', 'apartment_facilities', 'created_at']
    
    ad_dict = dict(zip(columns, ad_row))
    
    text = "<blockquote expandable>"
    
    if ad_dict.get('is_vip'):
        text += "⭐ <b>VIP ОБЪЯВЛЕНИЕ</b>\n\n"
    
    # Формируем строку локации в формате {город}\{район}
    location_parts = []
    if ad_dict.get('oblast'):
        location_parts.append(ad_dict['oblast'])
    
    if ad_dict.get('region'):
        oblast = ad_dict.get('oblast', '')
        districts = regions_manager.get_districts_by_city(oblast) if oblast else []
        
        if districts and ad_dict['region'] in districts and ad_dict['region'] != oblast:
            location_parts.append(ad_dict['region'])
    
    if location_parts:
        location_str = ' / '.join(location_parts)
        text += f"📍 <b>{location_str}</b>\n"
    
    # Цена
    if ad_dict.get('price'):
        currency = ad_dict.get('currency', '')
        text += f"💰 <b>Цена:</b> {ad_dict['price']} {currency}\n"
    
    # Площадь
    if ad_dict.get('square'):
        text += f"📐 <b>Площадь:</b> {ad_dict['square']} м²\n"
    
    # Этаж и этажность дома
    if ad_dict.get('floor') and ad_dict.get('building_floors'):
        text += f"🏢 <b>{ad_dict['floor']} этаж / {ad_dict['building_floors']} этажный дом</b>\n"
    elif ad_dict.get('floor'):
        text += f"🏢 <b>Этаж:</b> {ad_dict['floor']}\n"
    elif ad_dict.get('building_floors'):
        text += f"🏢 <b>Этажность дома:</b> {ad_dict['building_floors']}\n"
    
    # Количество комнат
    if ad_dict.get('room_count'):
        text += f"🚪 <b>Количество комнат:</b> {ad_dict['room_count']}\n"
    
    # Роль, тип жилья и тип строения
    role_housing_building = []
    if ad_dict.get('contact_role'):
        role_housing_building.append(ad_dict['contact_role'])
    if ad_dict.get('housing_type'):
        role_housing_building.append(ad_dict['housing_type'])
    if ad_dict.get('building_type'):
        role_housing_building.append(ad_dict['building_type'])
    
    if role_housing_building:
        text += f"🏗 <b>{' / '.join(role_housing_building)}</b>\n"
    
    # Состояние
    if ad_dict.get('quality'):
        text += f"✨ <b>Состояние:</b> {ad_dict['quality']}\n"
    
    # Отображаем выбранные удобства в квартире
    apartment_facilities_str = ad_dict.get('apartment_facilities', '')
    if apartment_facilities_str:
        facilities = apartment_facilities_str.split(',')
        facility_names = {
            'warm_floor': TRANSLATIONS['ru']['warm_floor'],
            'air_conditioner': TRANSLATIONS['ru']['air_conditioner'],
            'internet': TRANSLATIONS['ru']['internet'],
            'furniture': TRANSLATIONS['ru']['furniture']
        }
        selected_names = [facility_names[fac] for fac in facilities if fac in facility_names]
        if selected_names:
            text += f"🏠 <b>В квартире есть:</b> {', '.join(selected_names)}\n"
    
    # Отображаем выбранные объекты рядом
    nearby_facilities_str = ad_dict.get('nearby_facilities', '')
    if nearby_facilities_str:
        facilities = nearby_facilities_str.split(',')
        facility_names = {
            'pharmacy': TRANSLATIONS['ru']['pharmacy'],
            'clinic': TRANSLATIONS['ru']['clinic'],
            'kindergarten': TRANSLATIONS['ru']['kindergarten'],
            'school': TRANSLATIONS['ru']['school'],
            'parking': TRANSLATIONS['ru']['parking'],
            'playground': TRANSLATIONS['ru']['playground']
        }
        selected_names = [facility_names[fac] for fac in facilities if fac in facility_names]
        if selected_names:
            text += f"📍 <b>Рядом есть:</b> {', '.join(selected_names)} "
    
    # Описание
    if ad_dict.get('description'):
        text += f"\n📝 <b>Описание:</b> {ad_dict['description']}\n"
    
    # Контактная информация
    if show_phone and ad_dict.get('phone'):
        contact_line = f"📞 <b>Телефон для связи:</b> {ad_dict['phone']}"
        if ad_dict.get('contact_name'):
            contact_line += f" | {ad_dict['contact_name']}"
        text += f"{contact_line}\n"
    elif not show_phone:
        text += f"📞 <b>Телефон для связи:</b> {ad_dict.get('phone', 'Не указан')}\n"
    
    if ad_dict.get('instagram_post_url'):
        text += f"\n📸 Instagram: {ad_dict['instagram_post_url']}\n"
    
    if ad_dict.get('facebook_post_url'):
        text += f"\n📘 Facebook: {ad_dict['facebook_post_url']}\n"
    
    text += "</blockquote>"
    
    return text

def format_advertisement_search(ad_row) -> str:
    """Форматирование объявления для результатов поиска"""
    columns = ['ad_id', 'user_id', 'category', 'oblast', 'region', 'nedv_type', 
               'sale_type', 'currency', 'price', 'kvart_type', 'room_count', 
               'quality', 'phone', 'description', 'photos', 'status', 'is_vip', 
               'moderation_message_id', 'instagram_post_url', 'facebook_post_url', 
               'square', 'floor', 'building_floors', 'contact_role', 'contact_name',
               'housing_type', 'building_type', 'nearby_facilities', 'apartment_facilities', 'created_at']
    
    ad_dict = dict(zip(columns, ad_row))
    
    text = ""
    
    if ad_dict.get('is_vip'):
        text += "⭐ <b>VIP ОБЪЯВЛЕНИЕ</b>\n\n"
    
    
    # Формируем строку локации в формате {город}\{район}
    location_parts = []
    if ad_dict.get('oblast'):
        location_parts.append(ad_dict['oblast'])
    
    if ad_dict.get('region'):
        oblast = ad_dict.get('oblast', '')
        districts = regions_manager.get_districts_by_city(oblast) if oblast else []
        
        if districts and ad_dict['region'] in districts and ad_dict['region'] != oblast:
            location_parts.append(ad_dict['region'])
    
    if location_parts:
        location_str = ' / '.join(location_parts)
        text += f"📍 <b>{location_str}</b>\n"
    
    # Цена
    if ad_dict.get('price'):
        currency = ad_dict.get('currency', '')
        text += f"💰 <b>Цена:</b> {ad_dict['price']} {currency}\n"
    
    # Площадь
    if ad_dict.get('square'):
        text += f"📐 <b>Площадь:</b> {ad_dict['square']} м²\n"
    
    # Этаж и этажность дома
    if ad_dict.get('floor') and ad_dict.get('building_floors'):
        text += f"🏢 <b>{ad_dict['floor']} этаж / {ad_dict['building_floors']} этажный дом</b>\n"
    elif ad_dict.get('floor'):
        text += f"🏢 <b>Этаж:</b> {ad_dict['floor']}\n"
    elif ad_dict.get('building_floors'):
        text += f"🏢 <b>Этажность дома:</b> {ad_dict['building_floors']}\n"
    
    # Количество комнат
    if ad_dict.get('room_count'):
        text += f"🚪 <b>Количество комнат:</b> {ad_dict['room_count']}\n"
    
    # Роль, тип жилья и тип строения
    role_housing_building = []
    if ad_dict.get('contact_role'):
        role_housing_building.append(ad_dict['contact_role'])
    if ad_dict.get('housing_type'):
        role_housing_building.append(ad_dict['housing_type'])
    if ad_dict.get('building_type'):
        role_housing_building.append(ad_dict['building_type'])
    
    if role_housing_building:
        text += f"🏗 <b>{' / '.join(role_housing_building)}</b>\n"
    
    # Состояние
    if ad_dict.get('quality'):
        text += f"✨ <b>Состояние:</b> {ad_dict['quality']}\n"
    
    # Отображаем выбранные удобства в квартире
    apartment_facilities_str = ad_dict.get('apartment_facilities', '')
    if apartment_facilities_str:
        facilities = apartment_facilities_str.split(',')
        facility_names = {
            'warm_floor': TRANSLATIONS['ru']['warm_floor'],
            'air_conditioner': TRANSLATIONS['ru']['air_conditioner'],
            'internet': TRANSLATIONS['ru']['internet'],
            'furniture': TRANSLATIONS['ru']['furniture']
        }
        selected_names = [facility_names[fac] for fac in facilities if fac in facility_names]
        if selected_names:
            text += f"🏠 <b>В квартире есть:</b> {', '.join(selected_names)}\n"
    
    # Отображаем выбранные объекты рядом
    nearby_facilities_str = ad_dict.get('nearby_facilities', '')
    if nearby_facilities_str:
        facilities = nearby_facilities_str.split(',')
        facility_names = {
            'pharmacy': TRANSLATIONS['ru']['pharmacy'],
            'clinic': TRANSLATIONS['ru']['clinic'],
            'kindergarten': TRANSLATIONS['ru']['kindergarten'],
            'school': TRANSLATIONS['ru']['school'],
            'parking': TRANSLATIONS['ru']['parking'],
            'playground': TRANSLATIONS['ru']['playground']
        }
        selected_names = [facility_names[fac] for fac in facilities if fac in facility_names]
        if selected_names:
            text += f"📍 <b>Рядом есть:</b> {', '.join(selected_names)} "
    
    # Описание
    if ad_dict.get('description'):
        text += f"\n📝 <b>Описание:</b> {ad_dict['description']}\n"
    
    # Контактная информация
    if ad_dict.get('phone'):
        contact_line = f"📞 <b>Телефон для связи:</b> {ad_dict['phone']}"
        if ad_dict.get('contact_name'):
            contact_line += f" | {ad_dict['contact_name']}"
        text += f"{contact_line}\n"
    
    text += f"\n─────────────────────\n"
    
    return text

def format_advertisement(ad_data: dict, lang: str, is_vip: bool = False, is_vip_ready: bool = False) -> str:
    if is_vip_ready:
        text = f"⭐ <b>{TRANSLATIONS[lang]['vip_second_moderation']}</b>\n\n"
    elif is_vip:
        text = f"📢 <b>{TRANSLATIONS[lang]['new_ad']}</b>\n\n"
    else:
        text = f"📢 <b>{TRANSLATIONS[lang]['new_ad']}</b>\n\n"
    
    if ad_data.get('category'):
        text += f"📂 Категория: {ad_data['category']}\n"
    
    # Формируем строку локации в формате {город}\{район}
    location_parts = []
    if ad_data.get('oblast'):
        location_parts.append(ad_data['oblast'])
    
    if ad_data.get('region'):
        oblast = ad_data.get('oblast', '')
        districts = regions_manager.get_districts_by_city(oblast) if oblast else []
        
        if districts and ad_data['region'] in districts and ad_data['region'] != oblast:
            location_parts.append(ad_data['region'])
    
    if location_parts:
        location_str = ' / '.join(location_parts)
        text += f"📍 {location_str}\n"
    
    # Цена
    if ad_data.get('price'):
        currency = ad_data.get('currency', '')
        text += f"💰 Цена: {ad_data['price']} {currency}\n"
    
    # Площадь
    if ad_data.get('square'):
        text += f"📐 Площадь: {ad_data['square']} м²\n"
    
    # Этаж и этажность дома
    if ad_data.get('floor') and ad_data.get('building_floors'):
        text += f"🏢 {ad_data['floor']} этаж / {ad_data['building_floors']} этажный дом\n"
    elif ad_data.get('floor'):
        text += f"🏢 Этаж: {ad_data['floor']}\n"
    elif ad_data.get('building_floors'):
        text += f"🏢 Этажность дома: {ad_data['building_floors']}\n"
    
    # Количество комнат
    if ad_data.get('room_count'):
        text += f"🚪 Количество комнат: {ad_data['room_count']}\n"
    
    # Роль, тип жилья и тип строения
    role_housing_building = []
    if ad_data.get('contact_role'):
        role_housing_building.append(ad_data['contact_role'])
    if ad_data.get('housing_type'):
        role_housing_building.append(ad_data['housing_type'])
    if ad_data.get('building_type'):
        role_housing_building.append(ad_data['building_type'])
    
    if role_housing_building:
        text += f"🏗 {' / '.join(role_housing_building)}\n"
    
    # Состояние
    if ad_data.get('quality'):
        text += f"✨ Состояние: {ad_data['quality']}\n"
    
    
    # Отображаем выбранные удобства в квартире
    apartment_facilities = ad_data.get('apartment_facilities', [])
    if apartment_facilities:
        facility_names = {
            'warm_floor': TRANSLATIONS[lang]['warm_floor'],
            'air_conditioner': TRANSLATIONS[lang]['air_conditioner'],
            'internet': TRANSLATIONS[lang]['internet'],
            'furniture': TRANSLATIONS[lang]['furniture']
        }
        selected_names = [facility_names[fac] for fac in apartment_facilities if fac in facility_names]
        if selected_names:
            text += f"🏠 В квартире есть: {', '.join(selected_names)}\n"
    
    # Отображаем выбранные объекты рядом
    nearby_facilities = ad_data.get('nearby_facilities', [])
    if nearby_facilities:
        facility_names = {
            'pharmacy': TRANSLATIONS[lang]['pharmacy'],
            'clinic': TRANSLATIONS[lang]['clinic'],
            'kindergarten': TRANSLATIONS[lang]['kindergarten'],
            'school': TRANSLATIONS[lang]['school'],
            'parking': TRANSLATIONS[lang]['parking'],
            'playground': TRANSLATIONS[lang]['playground']
        }
        selected_names = [facility_names[fac] for fac in nearby_facilities if fac in facility_names]
        if selected_names:
            text += f"📍 Рядом есть: {', '.join(selected_names)} "
    
    # Описание
    if ad_data.get('description'):
        text += f"\n📝 Описание: {ad_data['description']}\n"
    
    # Контактная информация
    if ad_data.get('phone'):
        contact_line = f"📞 Телефон для связи: {ad_data['phone']}"
        if ad_data.get('contact_name'):
            contact_line += f" | {ad_data['contact_name']}"
        text += f"{contact_line}\n"
    
    if ad_data.get('user_id'):
        text += f"\n👤 От пользователя: {ad_data['user_id']}"
    
    return text

def build_instagram_caption(ad_row: tuple) -> str:
    columns = [
        'ad_id', 'user_id', 'category', 'oblast', 'region',
        'nedv_type', 'sale_type', 'currency', 'price',
        'kvart_type', 'room_count', 'quality',
        'phone', 'description', 'photos', 'status', 'is_vip',
        'moderation_message_id', 'instagram_post_url', 'facebook_post_url',
        'square', 'floor', 'building_floors', 'contact_role', 'contact_name',
        'housing_type', 'building_type', 'nearby_facilities', 'apartment_facilities', 'created_at'
    ]

    ad = dict(zip(columns, ad_row))

    # Формируем строку локации
    location_parts = []
    if ad.get('oblast'):
        location_parts.append(ad['oblast'])
    if ad.get('region'):
        oblast = ad.get('oblast', '')
        districts = regions_manager.get_districts_by_city(oblast) if oblast else []
        if districts and ad['region'] in districts and ad['region'] != oblast:
            location_parts.append(ad['region'])
    
    location_str = '\\'.join(location_parts) if location_parts else ''
    
    caption = ""
    if location_str:
        caption += f"📍 {location_str}\n"
    
    if ad.get('price'):
        currency = ad.get('currency', '')
        caption += f"💰 Цена: {ad['price']} {currency}\n"
    
    if ad.get('square'):
        caption += f"📐 Площадь: {ad['square']} м²\n"
    
    if ad.get('floor') and ad.get('building_floors'):
        caption += f"🏢 {ad['floor']} этаж / {ad['building_floors']} этажный дом\n"
    
    if ad.get('room_count'):
        caption += f"🚪 Количество комнат: {ad['room_count']}\n"
    
    role_housing_building = []
    if ad.get('contact_role'):
        role_housing_building.append(ad['contact_role'])
    if ad.get('housing_type'):
        role_housing_building.append(ad['housing_type'])
    if ad.get('building_type'):
        role_housing_building.append(ad['building_type'])
    
    if role_housing_building:
        caption += f"🏗 {' / '.join(role_housing_building)}\n"
    
    if ad.get('quality'):
        caption += f"✨ Состояние: {ad['quality']}\n"
    
    # Тип сделки и тип недвижимости
    sale_nedv = []
    if ad.get('sale_type'):
        sale_nedv.append(ad['sale_type'])
    if ad.get('nedv_type'):
        sale_nedv.append(ad['nedv_type'])
    
    if sale_nedv:
        caption += f"🏠 {' / '.join(sale_nedv)}\n"
    
    # Добавляем информацию об удобствах в квартире
    apartment_facilities_str = ad.get('apartment_facilities', '')
    if apartment_facilities_str:
        facilities = apartment_facilities_str.split(',')
        facility_names = {
            'warm_floor': '🔥 Теплый пол',
            'air_conditioner': '❄️ Кондиционер',
            'internet': '🌐 Интернет',
            'furniture': '🪑 Мебель'
        }
        selected_names = [facility_names[fac] for fac in facilities if fac in facility_names]
        if selected_names:
            caption += f"🏠 В квартире есть: {' '.join(selected_names)}\n"
    
    # Добавляем информацию об объектах рядом
    nearby_facilities_str = ad.get('nearby_facilities', '')
    if nearby_facilities_str:
        facilities = nearby_facilities_str.split(',')
        facility_names = {
            'pharmacy': '🏥 Аптека',
            'clinic': '🏥 Поликлиника',
            'kindergarten': '👶 Детский сад',
            'school': '📚 Школа',
            'parking': '🅿️ Парковка',
            'playground': '🎪 Детская площадка'
        }
        selected_names = [facility_names[fac] for fac in facilities if fac in facility_names]
        if selected_names:
            caption += f"📍 Рядом есть: {' '.join(selected_names)}\n"
    
    # Описание
    if ad.get('description'):
        caption += f"\n{ad.get('description', '')}\n\n"
    
    contact_line = ""
    if ad.get('phone'):
        contact_line = f"📞 Телефон для связи: {ad['phone']}"
        if ad.get('contact_name'):
            contact_line += f" | {ad['contact_name']}"
        caption += f"{contact_line}\n"
    
    caption += f"#недвижимость #узбекистан"

    if ad.get('is_vip'):
        caption = f"⭐ VIP ОБЪЯВЛЕНИЕ ⭐\n\n" + caption

    return caption

def build_facebook_caption(ad_row: tuple) -> str:
    columns = [
        'ad_id', 'user_id', 'category', 'oblast', 'region',
        'nedv_type', 'sale_type', 'currency', 'price',
        'kvart_type', 'room_count', 'quality',
        'phone', 'description', 'photos', 'status', 'is_vip',
        'moderation_message_id', 'instagram_post_url', 'facebook_post_url',
        'square', 'floor', 'building_floors', 'contact_role', 'contact_name',
        'housing_type', 'building_type', 'nearby_facilities', 'apartment_facilities', 'created_at'
    ]

    ad = dict(zip(columns, ad_row))

    # Формируем строку локации
    location_parts = []
    if ad.get('oblast'):
        location_parts.append(ad['oblast'])
    if ad.get('region'):
        oblast = ad.get('oblast', '')
        districts = regions_manager.get_districts_by_city(oblast) if oblast else []
        if districts and ad['region'] in districts and ad['region'] != oblast:
            location_parts.append(ad['region'])
    
    location_str = '\\'.join(location_parts) if location_parts else ''
    
    caption = f"🏠 Недвижимость в Узбекистане\n\n"
    
    if location_str:
        caption += f"📍 {location_str}\n"
    
    if ad.get('price'):
        currency = ad.get('currency', '')
        caption += f"💰 Цена: {ad['price']} {currency}\n"
    
    if ad.get('square'):
        caption += f"📐 Площадь: {ad['square']} м²\n"
    
    if ad.get('floor') and ad.get('building_floors'):
        caption += f"🏢 {ad['floor']} этаж / {ad['building_floors']} этажный дом\n"
    
    if ad.get('room_count'):
        caption += f"🚪 Количество комнат: {ad['room_count']}\n"
    
    role_housing_building = []
    if ad.get('contact_role'):
        role_housing_building.append(ad['contact_role'])
    if ad.get('housing_type'):
        role_housing_building.append(ad['housing_type'])
    if ad.get('building_type'):
        role_housing_building.append(ad['building_type'])
    
    if role_housing_building:
        caption += f"🏗 {' / '.join(role_housing_building)}\n"
    
    if ad.get('quality'):
        caption += f"✨ Состояние: {ad['quality']}\n"
    
    # Тип сделки и тип недвижимости
    sale_nedv = []
    if ad.get('sale_type'):
        sale_nedv.append(ad['sale_type'])
    if ad.get('nedv_type'):
        sale_nedv.append(ad['nedv_type'])
    
    if sale_nedv:
        caption += f"🏠 {' / '.join(sale_nedv)}\n"
    
    # Добавляем информацию об удобствах в квартире
    apartment_facilities_str = ad.get('apartment_facilities', '')
    if apartment_facilities_str:
        facilities = apartment_facilities_str.split(',')
        facility_names = {
            'warm_floor': '🔥 Теплый пол',
            'air_conditioner': '❄️ Кондиционер',
            'internet': '🌐 Интернет',
            'furniture': '🪑 Мебель'
        }
        selected_names = [facility_names[fac] for fac in facilities if fac in facility_names]
        if selected_names:
            caption += f"🏠 В квартире есть: {' '.join(selected_names)}\n"
    
    # Добавляем информацию об объектах рядом
    nearby_facilities_str = ad.get('nearby_facilities', '')
    if nearby_facilities_str:
        facilities = nearby_facilities_str.split(',')
        facility_names = {
            'pharmacy': '🏥 Аптека',
            'clinic': '🏥 Поликлиника',
            'kindergarten': '👶 Детский сад',
            'school': '📚 Школа',
            'parking': '🅿️ Парковка',
            'playground': '🎪 Детская площадка'
        }
        selected_names = [facility_names[fac] for fac in facilities if fac in facility_names]
        if selected_names:
            caption += f"📍 Рядом есть: {' '.join(selected_names)}\n"
    
    # Описание
    if ad.get('description'):
        caption += f"\n{ad.get('description', '')}\n\n"
    
    contact_line = ""
    if ad.get('phone'):
        contact_line = f"📞 Телефон для связи: {ad['phone']}"
        if ad.get('contact_name'):
            contact_line += f" | {ad['contact_name']}"
        caption += f"{contact_line}\n\n"
    
    if ad.get('is_vip'):
        caption = f"⭐ VIP ОБЪЯВЛЕНИЕ ⭐\n\n" + caption
        caption += "#VIPнедвижимость #УзбекистанНедвижимость #VIPУзбекистан\n"
    else:
        caption += "#недвижимостьузбекистан #арендаузбекистан #продажаузбекистан\n"
    
    caption += "#недвижимость #аренда #продажа #квартира #дом #узбекистан"

    return caption

# ================= ПУБЛИКАЦИЯ В СОЦСЕТЯХ =================
async def publish_to_instagram_with_progress(photo_path: str, caption: str, ad_id: int, user_id: int, context: ContextTypes.DEFAULT_TYPE):
    """Публикация в Instagram с отображением прогресса в группе модераторов"""
    progress_msg = None
    try:
        ad = get_advertisement(ad_id)
        if not ad:
            logging.error(f"Объявление {ad_id} не найдено")
            return None
        
        columns = ['ad_id', 'user_id', 'category', 'oblast', 'region', 'nedv_type', 
                  'sale_type', 'currency', 'price', 'kvart_type', 'room_count', 
                  'quality', 'phone', 'description', 'photos', 'status', 'is_vip', 
                  'moderation_message_id', 'instagram_post_url', 'facebook_post_url',
                  'square', 'floor', 'building_floors', 'contact_role', 'contact_name',
                  'nearby_facilities', 'apartment_facilities', 'created_at']
        ad_dict = dict(zip(columns, ad))
        
        short_description = f"{ad_dict.get('nedv_type', '')} в {ad_dict.get('oblast', '')}"
        
        if not photo_path:
            logging.error(f"Путь к фото не указан для объявления {ad_id}")
            await context.bot.send_message(
                chat_id=MODERATION_GROUP_ID,
                text=f"❌ <b>Ошибка: путь к фото не указан</b>\n{short_description}",
                parse_mode='HTML'
            )
            return None
        
        if not os.path.exists(photo_path):
            filename = os.path.basename(photo_path)
            user_photos_dir = os.path.join(PHOTOS_DIR, str(user_id))
            alternative_path = os.path.join(user_photos_dir, filename)
            
            if os.path.exists(alternative_path):
                photo_path = alternative_path
            else:
                logging.error(f"Файл не найден: {photo_path}")
                await context.bot.send_message(
                    chat_id=MODERATION_GROUP_ID,
                    text=f"❌ <b>Ошибка: файл не найден</b>\n{short_description}\nПуть: {photo_path}",
                    parse_mode='HTML'
                )
                return None
        
        progress_msg = await context.bot.send_message(
            chat_id=MODERATION_GROUP_ID,
            text=f"📤 <b>Начало публикации в Instagram</b>\n{short_description}",
            parse_mode='HTML'
        )
        
        filename = os.path.basename(photo_path)
        await progress_msg.edit_text(
            f"⏫ <b>Загрузка на ImgBB</b>\n{short_description}\nФайл: {filename[:20]}{'...' if len(filename) > 20 else ''}",
            parse_mode='HTML'
        )
        
        logging.info(f"Начинаю публикацию: {filename}")
        
        loop = asyncio.get_event_loop()
        
        try:
            result = await loop.run_in_executor(
                None,
                lambda: instagram_publisher.publish_image(
                    image_source=photo_path,
                    caption=caption
                )
            )
            
            logging.info(f"Результат публикации Instagram: {type(result)} - {result}")
            
            post_url = None
            
            if isinstance(result, dict):
                if result.get('success') and result.get('url'):
                    post_url = result.get('url')
                elif result.get('id'):
                    post_id = result.get('id')
                    post_url = f"https://www.instagram.com/p/{post_id}/"
                elif result.get('permalink'):
                    permalink = result.get('permalink')
                    if not permalink.startswith('http'):
                        post_url = f"https://www.instagram.com{permalink}"
                    else:
                        post_url = permalink
                else:
                    for key, value in result.items():
                        if isinstance(value, str) and ('instagram.com' in value or 'instagr.am' in value):
                            post_url = value
                            break
            elif isinstance(result, str):
                import re
                urls = re.findall(r'https?://(?:www\.)?instagram\.com/p/[a-zA-Z0-9_-]+', result)
                if urls:
                    post_url = urls[0]
            
            if post_url:
                if not post_url.startswith('http'):
                    post_url = f'https://www.instagram.com/p/{post_url}/'
                
                update_instagram_post_url(ad_id, post_url)
                
                await progress_msg.edit_text(
                    f"✅ <b>Пост опубликован в Instagram!</b>\n{short_description}\n🔗 <a href='{post_url}'>Ссылка на пост</a>",
                    parse_mode='HTML',
                    disable_web_page_preview=False
                )
                
                user_lang = get_user_lang_db(user_id) or 'ru'
                try:
                    user_message = f"✅ Ваше VIP-объявление опубликовано в Instagram!\n\n"
                    user_message += f"<b>{TRANSLATIONS[user_lang]['instagram_post_link'].format(post_url)}</b>\n"
                    user_message += f"<a href='{post_url}'>Посмотреть пост</a>"
                    
                    await context.bot.send_message(
                        chat_id=user_id,
                        text=user_message,
                        parse_mode='HTML',
                        disable_web_page_preview=False,
                        reply_markup=get_reply_keyboard(user_lang)
                    )
                except Exception as e:
                    logging.error(f"Не удалось отправить ссылку пользователю {user_id}: {e}")
                
                return post_url
            else:
                if isinstance(result, dict) and result.get('success'):
                    post_id = result.get('id') or result.get('media_id')
                    if post_id:
                        post_url = f"https://www.instagram.com/p/{post_id}/"
                        update_instagram_post_url(ad_id, post_url)
                        
                        await progress_msg.edit_text(
                            f"✅ <b>Пост опубликован в Instagram!</b>\n{short_description}\n🔗 ID поста: {post_id}\n⚠️ <i>Ссылка сгенерирована по ID</i>",
                            parse_mode='HTML'
                        )
                        return post_url
                
                error_msg = result.get('message', str(result)) if isinstance(result, dict) else str(result)
                
                await progress_msg.edit_text(
                    f"⚠️ <b>Пост опубликован в Instagram, но ссылка не получена</b>\n{short_description}\nОтвет сервера: {error_msg[:100]}...",
                    parse_mode='HTML'
                )
                logging.warning(f"Instagram опубликован, но URL не получен: {result}")
                return "Опубликовано в Instagram, но ссылка не получена"
                
        except Exception as e:
            logging.error(f"Исключение при публикации в Instagram: {e}", exc_info=True)
            await progress_msg.edit_text(
                f"❌ <b>Ошибка публикации в Instagram</b>\n{short_description}\nОшибка: {str(e)[:200]}",
                parse_mode='HTML'
            )
            return None
            
    except Exception as e:
        logging.error(f"Общая ошибка при публикации в Instagram: {e}", exc_info=True)
        try:
            if progress_msg:
                await progress_msg.edit_text(
                    f"❌ <b>Ошибка публикации в Instagram</b>\nОшибка: {str(e)[:200]}",
                    parse_mode='HTML'
                )
        except:
            pass
        return None

async def publish_to_facebook_with_progress(photo_path: str, caption: str, ad_id: int, user_id: int, context: ContextTypes.DEFAULT_TYPE, method="auto"):
    """Публикация в Facebook с отображением прогресса в группе модераторов"""
    progress_msg = None
    try:
        ad = get_advertisement(ad_id)
        if not ad:
            logging.error(f"Объявление {ad_id} не найдено")
            return None
        
        columns = ['ad_id', 'user_id', 'category', 'oblast', 'region', 'nedv_type', 
                  'sale_type', 'currency', 'price', 'kvart_type', 'room_count', 
                  'quality', 'phone', 'description', 'photos', 'status', 'is_vip', 
                  'moderation_message_id', 'instagram_post_url', 'facebook_post_url',
                  'square', 'floor', 'building_floors', 'contact_role', 'contact_name',
                  'nearby_facilities', 'apartment_facilities', 'created_at']
        ad_dict = dict(zip(columns, ad))
        
        short_description = f"{ad_dict.get('nedv_type', '')} в {ad_dict.get('oblast', '')}"
        
        if not photo_path:
            logging.error(f"Путь к фото не указан для объявления {ad_id}")
            await context.bot.send_message(
                chat_id=MODERATION_GROUP_ID,
                text=f"❌ <b>Ошибка: путь к фото не указан</b>\n{short_description}",
                parse_mode='HTML'
            )
            return None
        
        if not os.path.exists(photo_path):
            filename = os.path.basename(photo_path)
            user_photos_dir = os.path.join(PHOTOS_DIR, str(user_id))
            alternative_path = os.path.join(user_photos_dir, filename)
            
            if os.path.exists(alternative_path):
                photo_path = alternative_path
            else:
                logging.error(f"Файл не найден: {photo_path}")
                await context.bot.send_message(
                    chat_id=MODERATION_GROUP_ID,
                    text=f"❌ <b>Ошибка: файл не найден</b>\n{short_description}\nПуть: {photo_path}",
                    parse_mode='HTML'
                )
                return None
        
        progress_msg = await context.bot.send_message(
            chat_id=MODERATION_GROUP_ID,
            text=f"📤 <b>Начало публикации в Facebook</b>\n{short_description}\nМетод: {method}",
            parse_mode='HTML'
        )
        
        filename = os.path.basename(photo_path)
        await progress_msg.edit_text(
            f"⏫ <b>Загрузка на ImgBB</b>\n{short_description}\nФайл: {filename[:20]}{'...' if len(filename) > 20 else ''}",
            parse_mode='HTML'
        )
        
        logging.info(f"Начинаю публикацию в Facebook: {filename}, метод: {method}")
        
        loop = asyncio.get_event_loop()
        
        try:
            result = await loop.run_in_executor(
                None,
                lambda: facebook_publisher.publish_image(
                    image_source=photo_path,
                    caption=caption,
                    method=method
                )
            )
            
            logging.info(f"Результат публикации Facebook: {type(result)} - {result}")
            
            post_url = None
            
            if isinstance(result, dict):
                if result.get('success'):
                    if result.get('post_id'):
                        post_id = result.get('post_id')
                        post_url = f"https://www.facebook.com/{post_id}"
                    elif result.get('id'):
                        post_id = result.get('id')
                        post_url = f"https://www.facebook.com/{post_id}"
                    else:
                        for key, value in result.items():
                            if isinstance(value, str) and 'facebook.com' in value:
                                post_url = value
                                break
                else:
                    error_msg = result.get('error', 'Неизвестная ошибка')
                    if isinstance(error_msg, dict):
                        error_msg = error_msg.get('message', str(error_msg))
                    
                    await progress_msg.edit_text(
                        f"❌ <b>Ошибка публикации в Facebook</b>\n{short_description}\nОшибка: {str(error_msg)[:200]}",
                        parse_mode='HTML'
                    )
                    return None
            
            if post_url:
                update_facebook_post_url(ad_id, post_url)
                
                await progress_msg.edit_text(
                    f"✅ <b>Пост опубликован в Facebook!</b>\n{short_description}\n🔗 <a href='{post_url}'>Ссылка на пост</a>\nМетод: {method}",
                    parse_mode='HTML',
                    disable_web_page_preview=False
                )
                
                user_lang = get_user_lang_db(user_id) or 'ru'
                try:
                    user_message = f"✅ Ваше VIP-объявление опубликовано в Facebook!\n\n"
                    user_message += f"<b>{TRANSLATIONS[user_lang]['facebook_post_link'].format(post_url)}</b>\n"
                    user_message += f"<a href='{post_url}'>Посмотреть пост</a>"
                    
                    await context.bot.send_message(
                        chat_id=user_id,
                        text=user_message,
                        parse_mode='HTML',
                        disable_web_page_preview=False,
                        reply_markup=get_reply_keyboard(user_lang)
                    )
                except Exception as e:
                    logging.error(f"Не удалось отправить ссылку пользователю {user_id}: {e}")
                
                return post_url
            else:
                if isinstance(result, dict) and result.get('success'):
                    if result.get('post_id') or result.get('id'):
                        post_id = result.get('post_id') or result.get('id')
                        
                        await progress_msg.edit_text(
                            f"✅ <b>Пост опубликован в Facebook!</b>\n{short_description}\n🔗 ID поста: {post_id}\n⚠️ <i>Ссылка не сформирована</i>\nМетод: {method}",
                            parse_mode='HTML'
                        )
                        return f"Опубликовано в Facebook (ID: {post_id})"
                
                error_msg = result.get('error', str(result)) if isinstance(result, dict) else str(result)
                
                await progress_msg.edit_text(
                    f"⚠️ <b>Пост опубликован в Facebook, но ссылка не получена</b>\n{short_description}\nОтвет сервера: {error_msg[:100]}...\nМетод: {method}",
                    parse_mode='HTML'
                )
                logging.warning(f"Facebook опубликован, но URL не получен: {result}")
                return "Опубликовано в Facebook, но ссылка не получена"
                
        except Exception as e:
            logging.error(f"Исключение при публикации в Facebook: {e}", exc_info=True)
            await progress_msg.edit_text(
                f"❌ <b>Ошибка публикации в Facebook</b>\n{short_description}\nОшибка: {str(e)[:200]}",
                parse_mode='HTML'
            )
            return None
            
    except Exception as e:
        logging.error(f"Общая ошибка при публикации в Facebook: {e}", exc_info=True)
        try:
            if progress_msg:
                await progress_msg.edit_text(
                    f"❌ <b>Ошибка публикации в Facebook</b>\nОшибка: {str(e)[:200]}",
                    parse_mode='HTML'
                )
        except:
            pass
        return None

# ================= ОБРАБОТКА VIP ЗАЯВОК =================
async def process_vip_request(update: Update, context: ContextTypes.DEFAULT_TYPE, ad_id: int = None):
    """Обработка запроса на VIP-публикацию"""
    if not ad_id:
        lang = get_user_language(context)
        ad_data = context.user_data.get('ad_data', {})
        user_id = ad_data.get('user_id') or update.effective_user.id
        
        photo_path = context.user_data.get('photo_path')
        ad_id = save_advertisement(
            user_id,
            ad_data,
            None,
            photo_path,
            False
        )
    
    user_id = update.effective_user.id
    request_id, invite_link, referral_code, invite_link_hash = await create_vip_request(ad_id, user_id, context)
    
    lang = get_user_language(context)
    
    message_text = f"✅ {t(context, 'vip_request_created')}\n\n"
    message_text += f"{t(context, 'vip_instructions')}\n\n"
    message_text += f"{t(context, 'vip_link_info')}\n\n"
    message_text += f"🔗 <b>Первая ссылка (одноразовая):</b>\n<code>{invite_link}</code>\n\n"
    message_text += f"📊 {t(context, 'referral_progress')} 0/{REQUIRED_REFERRALS}\n"
    message_text += f"ℹ️ <i>Нажмите 'Создать новую ссылку' для генерации дополнительных инвайтов.</i>"
    
    if update.callback_query:
        await update.callback_query.edit_message_caption(
            caption=update.callback_query.message.caption + f"\n\n{message_text}",
            parse_mode='HTML',
            reply_markup=get_join_channel_keyboard(invite_link, lang)
        )
    else:
        await update.message.reply_text(
            message_text,
            parse_mode='HTML',
            reply_markup=get_join_channel_keyboard(invite_link, lang)
        )
    
    await send_vip_to_first_moderation(update, context, ad_id)
    
    context.user_data.pop('ad_data', None)
    context.user_data.pop('photo_path', None)
    context.user_data.pop('waiting_for', None)
    context.user_data.pop('preview_message_id', None)
    
    return request_id, referral_code

async def send_vip_to_first_moderation(update: Update, context: ContextTypes.DEFAULT_TYPE, ad_id: int):
    """Отправка VIP-объявления на первый этап модерации (как обычное)"""
    ad = get_advertisement(ad_id)
    if not ad:
        return
    
    columns = ['ad_id', 'user_id', 'category', 'oblast', 'region', 'nedv_type', 
              'sale_type', 'currency', 'price', 'kvart_type', 'room_count', 
              'quality', 'phone', 'description', 'photos', 'status', 'is_vip', 
              'moderation_message_id', 'instagram_post_url', 'facebook_post_url',
              'square', 'floor', 'building_floors', 'contact_role', 'contact_name',
              'nearby_facilities', 'apartment_facilities', 'created_at']
    
    ad_dict = dict(zip(columns, ad))
    
    ad_data = {
        'category': ad_dict['category'],
        'oblast': ad_dict['oblast'],
        'region': ad_dict['region'],
        'nedv_type': ad_dict['nedv_type'],
        'sale_type': ad_dict['sale_type'],
        'currency': ad_dict['currency'],
        'price': ad_dict['price'],
        'kvart_type': ad_dict['kvart_type'],
        'room_count': ad_dict['room_count'],
        'quality': ad_dict['quality'],
        'phone': ad_dict['phone'],
        'description': ad_dict['description'],
        'square': ad_dict['square'],
        'floor': ad_dict['floor'],
        'building_floors': ad_dict['building_floors'],
        'contact_role': ad_dict['contact_role'],
        'contact_name': ad_dict['contact_name'],
        'housing_type': ad_dict.get('housing_type', ''),
        'building_type': ad_dict.get('building_type', ''),
        'nearby_facilities': ad_dict['nearby_facilities'].split(',') if ad_dict['nearby_facilities'] else [],
        'apartment_facilities': ad_dict['apartment_facilities'].split(',') if ad_dict['apartment_facilities'] else [],
        'user_id': ad_dict['user_id']
    }
    
    ad_text = format_advertisement(ad_data, 'ru', is_vip=False, is_vip_ready=False)
    
    try:
        photo_path = ad_dict['photos']
        
        if photo_path and os.path.exists(photo_path):
            with open(photo_path, 'rb') as photo_file:
                mod_message = await context.bot.send_photo(
                    chat_id=MODERATION_GROUP_ID,
                    photo=photo_file,
                    caption=ad_text,
                    parse_mode='HTML',
                    reply_markup=get_moderation_keyboard(ad_id, None, is_vip=False, is_vip_ready=False)
                )
        else:
            mod_message = await context.bot.send_message(
                chat_id=MODERATION_GROUP_ID,
                text=ad_text,
                parse_mode='HTML',
                reply_markup=get_moderation_keyboard(ad_id, None, is_vip=False, is_vip_ready=False)
            )
        
        conn = get_db()
        cur = conn.cursor()
        cur.execute("""
            UPDATE advertisements 
            SET moderation_message_id = ? 
            WHERE ad_id = ?
        """, (mod_message.message_id, ad_id))
        conn.commit()
        conn.close()
        
    except Exception as e:
        logging.error(f"Ошибка при отправке VIP-объявления на первый этап модерации: {e}")

async def send_vip_to_second_moderation(update: Update, context: ContextTypes.DEFAULT_TYPE, vip_request_info):
    """Отправка VIP-объявления на второй этап модерации"""
    try:
        if len(vip_request_info) < 27:
            logging.error(f"Некорректная структура vip_request_info: {vip_request_info}")
            return
        
        columns_vip = ['request_id', 'ad_id', 'user_id', 'referral_code', 'invite_link', 
                      'invite_link_hash', 'referral_count', 'required_referrals', 
                      'status', 'created_at', 'completed_at']
        
        expected_columns = len(columns_vip) + 27
        if len(vip_request_info) < expected_columns:
            logging.error(f"Недостаточно данных в vip_request_info. Ожидалось {expected_columns}, получено {len(vip_request_info)}")
            return
        
        vip_data = vip_request_info[:11]
        ad_data = vip_request_info[11:]
        
        if len(ad_data) < 27:
            logging.error(f"Недостаточно данных для объявления. Ожидалось 27, получено {len(ad_data)}")
            return
        
        vip_dict = dict(zip(columns_vip, vip_data))
        
        columns_ad = ['ad_id', 'user_id', 'category', 'oblast', 'region', 'nedv_type', 
                     'sale_type', 'currency', 'price', 'kvart_type', 'room_count', 
                     'quality', 'phone', 'description', 'photos', 'status', 'is_vip', 
                     'moderation_message_id', 'instagram_post_url', 'facebook_post_url',
                     'square', 'floor', 'building_floors', 'contact_role', 'contact_name',
                     'nearby_facilities', 'apartment_facilities', 'created_at']
        ad_dict = dict(zip(columns_ad, ad_data))
        
        ad_data_formatted = {
            'category': ad_dict.get('category', ''),
            'oblast': ad_dict.get('oblast', ''),
            'region': ad_dict.get('region', ''),
            'nedv_type': ad_dict.get('nedv_type', ''),
            'sale_type': ad_dict.get('sale_type', ''),
            'currency': ad_dict.get('currency', ''),
            'price': ad_dict.get('price', ''),
            'kvart_type': ad_dict.get('kvart_type', ''),
            'room_count': ad_dict.get('room_count', ''),
            'quality': ad_dict.get('quality', ''),
            'phone': ad_dict.get('phone', ''),
            'description': ad_dict.get('description', ''),
            'square': ad_dict.get('square', ''),
            'floor': ad_dict.get('floor', ''),
            'building_floors': ad_dict.get('building_floors', ''),
            'contact_role': ad_dict.get('contact_role', ''),
            'contact_name': ad_dict.get('contact_name', ''),
            'housing_type': ad_dict.get('housing_type', ''),
            'building_type': ad_dict.get('building_type', ''),
            'nearby_facilities': ad_dict.get('nearby_facilities', '').split(',') if ad_dict.get('nearby_facilities') else [],
            'apartment_facilities': ad_dict.get('apartment_facilities', '').split(',') if ad_dict.get('apartment_facilities') else [],
            'user_id': ad_dict.get('user_id', '')
        }
        
        ad_text = format_advertisement(ad_data_formatted, 'ru', is_vip=True, is_vip_ready=True)
        
        ad_text += f"\n\n📊 <b>Реферальная программа ВЫПОЛНЕНА</b>\n"
        ad_text += f"• Приглашено пользователей: {vip_dict.get('referral_count', 0)}/{vip_dict.get('required_referrals', 0)}\n"
        ad_text += f"• Реферальный код: {vip_dict.get('referral_code', 'Нет')}\n"
        ad_text += f"• ID заявки: {vip_dict.get('request_id', 'Нет')}"
        
        photo_path = ad_dict.get('photos')
        
        if photo_path and os.path.exists(photo_path):
            with open(photo_path, 'rb') as photo_file:
                mod_message = await context.bot.send_photo(
                    chat_id=MODERATION_GROUP_ID,
                    photo=photo_file,
                    caption=ad_text,
                    parse_mode='HTML',
                    reply_markup=get_moderation_keyboard(ad_dict.get('ad_id'), vip_dict.get('request_id'), is_vip=True, is_vip_ready=True)
                )
        else:
            mod_message = await context.bot.send_message(
                chat_id=MODERATION_GROUP_ID,
                text=ad_text,
                parse_mode='HTML',
                reply_markup=get_moderation_keyboard(ad_dict.get('ad_id'), vip_dict.get('request_id'), is_vip=True, is_vip_ready=True)
            )
        
        conn = get_db()
        cur = conn.cursor()
        cur.execute("""
            UPDATE advertisements 
            SET moderation_message_id = ? 
            WHERE ad_id = ?
        """, (mod_message.message_id, ad_dict.get('ad_id')))
        conn.commit()
        conn.close()
        
    except Exception as e:
        logging.error(f"Ошибка при отправке VIP-объявления на второй этап модерации: {e}", exc_info=True)

async def track_channel_subscriptions(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Отслеживание подписок на канал по инвайт-ссылкам"""
    try:
        chat_member = update.chat_member
        if not chat_member:
            return
        
        if chat_member.chat.id != TELEGRAM_CHANNEL_ID:
            return
        
        user = chat_member.new_chat_member.user
        user_id = user.id
        username = user.username or user.first_name or f"Пользователь {user_id}"
        
        if chat_member.new_chat_member.status in ['member', 'administrator', 'creator']:
            conn = get_db()
            cur = conn.cursor()
            cur.execute("""
                SELECT request_id, invite_link_hash, user_id, 
                       referral_count, required_referrals, ad_id
                FROM vip_requests 
                WHERE status = 'pending'
            """)
            
            vip_requests = cur.fetchall()
            conn.close()
            
            for vip_request in vip_requests:
                try:
                    if len(vip_request) < 6:
                        continue
                    
                    request_id, invite_link_hash, vip_user_id, current_count, required_count, ad_id = vip_request
                    
                    if not check_user_in_referrals(request_id, user_id):
                        completed, new_count, vip_user_id = await add_referral_and_check_completion(
                            request_id, user_id, username, invite_link_hash, context
                        )
                        
                        if completed:
                            conn = get_db()
                            cur = conn.cursor()
                            cur.execute("""
                                SELECT vr.*, a.* 
                                FROM vip_requests vr
                                JOIN advertisements a ON vr.ad_id = a.ad_id
                                WHERE vr.request_id = ?
                            """, (request_id,))
                            
                            result = cur.fetchall()
                            conn.close()
                            
                            if result and len(result) > 0:
                                vip_request_info = result[0]
                                await send_vip_to_second_moderation(update, context, vip_request_info)
                            
                            vip_user_lang = get_user_lang_db(vip_user_id) or 'ru'
                            try:
                                await context.bot.send_message(
                                    chat_id=vip_user_id,
                                    text=TRANSLATIONS[vip_user_lang]['referral_completed'],
                                    reply_markup=get_reply_keyboard(vip_user_lang)
                                )
                            except Exception as e:
                                logging.error(f"Не удалось уведомить реферера о завершении: {e}")
                            
                            break
                except Exception as e:
                    logging.error(f"Ошибка при обработке VIP-заявки {vip_request}: {e}")
                    continue
    
    except Exception as e:
        logging.error(f"Ошибка при отслеживании подписок: {e}", exc_info=True)

async def generate_new_invite_link(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Генерация новой одноразовой инвайт-ссылки"""
    query = update.callback_query
    await query.answer()
    
    try:
        user_id = update.effective_user.id
        
        conn = get_db()
        cur = conn.cursor()
        cur.execute("""
            SELECT request_id, referral_count, required_referrals 
            FROM vip_requests 
            WHERE user_id = ? AND status = 'pending'
        """, (user_id,))
        
        vip_request = cur.fetchone()
        conn.close()
        
        if not vip_request:
            await query.edit_message_text(
                "У вас нет активной VIP-заявки.",
                parse_mode='HTML'
            )
            return
        
        request_id, current_count, required_count = vip_request
        
        if current_count >= required_count:
            await query.edit_message_text(
                "Вы уже пригласили достаточное количество друзей! Ожидайте публикации вашего VIP-объявления.",
                parse_mode='HTML'
            )
            return
        
        invite = await context.bot.create_chat_invite_link(
            chat_id=TELEGRAM_CHANNEL_ID,
            member_limit=1,
            name=f"VIP_extra_{user_id}_{datetime.now().strftime('%H%M%S')}"
        )
        
        user_lang = get_user_lang_db(user_id) or 'ru'
        
        message = f"✅ <b>Новая одноразовая ссылка создана!</b>\n\n"
        message += f"🔗 <code>{invite.invite_link}</code>\n\n"
        message += f"📊 {TRANSLATIONS[user_lang]['current_progress'].format(current_count, required_count)}\n"
        message += f"ℹ️ {TRANSLATIONS[user_lang]['need_more_subscribers'].format(required_count - current_count)}"
        
        await query.edit_message_text(
            message,
            parse_mode='HTML',
            reply_markup=get_join_channel_keyboard(invite.invite_link, user_lang)
        )
        
    except Exception as e:
        logging.error(f"Ошибка при создании новой ссылки: {e}")
        await query.edit_message_text(
            f"❌ Ошибка при создании ссылки: {e}",
            parse_mode='HTML'
        )

# ================= ПОИСК ОБЪЯВЛЕНИЙ =================
async def start_search(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Начало поиска объявлений"""
    lang = get_user_language(context)
    
    # Инициализируем данные для поиска
    context.user_data['search_data'] = {}
    context.user_data['search_page'] = 0
    
    await update.message.reply_text(
        t(context, 'choose_cat'),
        reply_markup=get_category_keyboard(lang, for_search=True)
    )

async def show_search_results(update: Update, context: ContextTypes.DEFAULT_TYPE, page: int = 0):
    """Показать результаты поиска"""
    query = update.callback_query
    lang = get_user_language(context)
    chat_id = update.effective_chat.id
    
    search_data = context.user_data.get('search_data', {})
    
    # Ищем объявления по фильтрам
    ads, total = search_advertisements(search_data, page)
    
    if not ads:
        message = f"❌ {t(context, 'no_ads_found')}"
        
        if query:
            await query.edit_message_text(
                message,
                parse_mode='HTML',
                reply_markup=get_search_results_keyboard(page, 0, lang)
            )
        else:
            await context.bot.send_message(
                chat_id=chat_id,
                text=message,
                parse_mode='HTML',
                reply_markup=get_search_results_keyboard(page, 0, lang)
            )
        return
    
    total_pages = (total + RESULTS_PER_PAGE - 1) // RESULTS_PER_PAGE
    
    # Если это callback запрос (навигация по страницам), редактируем последнее сообщение
    if query:
        # Удаляем сообщение с инлайн-клавиатурой
        await query.message.delete()
    
    # Отправляем каждое объявление отдельным сообщением
    for ad in ads:
        await send_advertisement_as_separate_message(ad, chat_id, context)
    
    # После всех объявлений отправляем сообщение с навигацией
    nav_message = f"📊 Найдено объявлений: {total}"
    if total_pages > 1:
        nav_message += f"\n📄 Страница: {page + 1}/{total_pages}"
    
    await context.bot.send_message(
        chat_id=chat_id,
        text=nav_message,
        parse_mode='HTML',
        reply_markup=get_search_results_keyboard(page, total_pages, lang)
    )

def format_advertisement_for_search(ad_row):
    """Форматирует объявление для результатов поиска (VIP и обычные)"""
    columns = ['ad_id', 'user_id', 'category', 'oblast', 'region', 'nedv_type', 
               'sale_type', 'currency', 'price', 'kvart_type', 'room_count', 
               'quality', 'phone', 'description', 'photos', 'status', 'is_vip', 
               'moderation_message_id', 'instagram_post_url', 'facebook_post_url', 
               'square', 'floor', 'building_floors', 'contact_role', 'contact_name',
               'housing_type', 'building_type', 'nearby_facilities', 'apartment_facilities', 'created_at']
    
    ad_dict = dict(zip(columns, ad_row))
    
    text = ""
    
    # Добавляем VIP-метку в начало
    if ad_dict.get('is_vip'):
        text += "⭐️ <b>VIP ОБЪЯВЛЕНИЕ</b>\n\n"
    
    text += "<blockquote expandable>"
    
    # Формируем строку локации
    location_parts = []
    if ad_dict.get('oblast'):
        location_parts.append(ad_dict['oblast'])
    
    if ad_dict.get('region'):
        oblast = ad_dict.get('oblast', '')
        districts = regions_manager.get_districts_by_city(oblast) if oblast else []
        
        if districts and ad_dict['region'] in districts and ad_dict['region'] != oblast:
            location_parts.append(ad_dict['region'])
    
    if location_parts:
        location_str = ' / '.join(location_parts)
        text += f"📍 <b>{location_str}</b>\n"
    
    # Цена
    if ad_dict.get('price'):
        currency = ad_dict.get('currency', '')
        currency_text = 'Сум' if currency == 'Сум' else 'у.е.'  # Упрощаем отображение
        text += f"💰 <b>Цена:</b> {ad_dict['price']} {currency_text}\n"
    
    # Площадь
    if ad_dict.get('square'):
        text += f"📐 <b>Площадь:</b> {ad_dict['square']} м²\n"
    
    # Этаж и этажность дома
    if ad_dict.get('floor') and ad_dict.get('building_floors'):
        text += f"🏢 <b>{ad_dict['floor']} этаж / {ad_dict['building_floors']} этажный дом</b>\n"
    elif ad_dict.get('floor'):
        text += f"🏢 <b>Этаж:</b> {ad_dict['floor']}\n"
    elif ad_dict.get('building_floors'):
        text += f"🏢 <b>Этажность дома:</b> {ad_dict['building_floors']}\n"
    
    # Количество комнат
    if ad_dict.get('room_count'):
        text += f"🚪 <b>Количество комнат:</b> {ad_dict['room_count']}\n"
    
    # Роль, тип жилья и тип строения
    role_housing_building = []
    
    if ad_dict.get('contact_role'):
        role_text = ad_dict['contact_role']
        if role_text == 'Собственник':
            role_housing_building.append('Собственник')
        elif role_text == 'Посредник':
            role_housing_building.append('Посредник')
    
    if ad_dict.get('housing_type'):
        housing_text = ad_dict['housing_type']
        if housing_text == 'Новостройка':
            role_housing_building.append('Новостройка')
        elif housing_text == 'Вторичный рынок':
            role_housing_building.append('Вторичный рынок')
    
    if ad_dict.get('building_type'):
        building_text = ad_dict['building_type']
        if building_text == 'Кирпичный':
            role_housing_building.append('Кирпичный')
        elif building_text == 'Панельный':
            role_housing_building.append('Панельный')
        elif building_text == 'Блочный':
            role_housing_building.append('Блочный')
        elif building_text == 'Другой':
            role_housing_building.append('Другой')
    
    if role_housing_building:
        text += f"🏗 <b>{' / '.join(role_housing_building)}</b>\n"
    
    # Состояние
    if ad_dict.get('quality'):
        quality_text = ad_dict['quality']
        if quality_text == 'Евроремонт':
            text += f"✨ <b>Состояние:</b> Евроремонт\n"
        elif quality_text == 'Средний':
            text += f"✨ <b>Состояние:</b> Средний\n"
        elif quality_text == 'Требует ремонта':
            text += f"✨ <b>Состояние:</b> Требует ремонта\n"
        elif quality_text == 'Черновая':
            text += f"✨ <b>Состояние:</b> Черновая\n"
        elif quality_text == 'Другое':
            text += f"✨ <b>Состояние:</b> Другое\n"
    
    # Отображаем выбранные удобства в квартире
    apartment_facilities_str = ad_dict.get('apartment_facilities', '')
    if apartment_facilities_str and apartment_facilities_str.strip():
        facilities = [f.strip() for f in apartment_facilities_str.split(',') if f.strip()]
        if facilities:
            facility_names = []
            for fac in facilities:
                if fac == 'warm_floor':
                    facility_names.append('Теплый пол')
                elif fac == 'air_conditioner':
                    facility_names.append('Кондиционер')
                elif fac == 'internet':
                    facility_names.append('Интернет')
                elif fac == 'furniture':
                    facility_names.append('Мебель')
                else:
                    facility_names.append(fac)
            
            if facility_names:
                text += f"🏠 <b>В квартире есть:</b> {', '.join(facility_names)}\n"
    
    # Отображаем выбранные объекты рядом
    nearby_facilities_str = ad_dict.get('nearby_facilities', '')
    if nearby_facilities_str and nearby_facilities_str.strip():
        facilities = [f.strip() for f in nearby_facilities_str.split(',') if f.strip()]
        if facilities:
            facility_names = []
            for fac in facilities:
                if fac == 'pharmacy':
                    facility_names.append('Аптека')
                elif fac == 'clinic':
                    facility_names.append('Поликлиника')
                elif fac == 'kindergarten':
                    facility_names.append('Детский сад')
                elif fac == 'school':
                    facility_names.append('Школа')
                elif fac == 'parking':
                    facility_names.append('Парковка')
                elif fac == 'playground':
                    facility_names.append('Детская площадка')
                else:
                    facility_names.append(fac)
            
            if facility_names:
                text += f"📍 <b>Рядом есть:</b> {', '.join(facility_names)}\n"
    
    # Описание
    if ad_dict.get('description'):
        text += f"\n📝 <b>Описание:</b> {ad_dict['description']}\n"
    
    # Контактная информация
    if ad_dict.get('phone'):
        contact_line = f"📞 <b>Телефон для связи:</b> {ad_dict['phone']}"
        if ad_dict.get('contact_name'):
            contact_line += f" | {ad_dict['contact_name']}"
        text += f"{contact_line}"
    
    # Ссылки на соцсети (только для VIP)
    if ad_dict.get('is_vip'):
        if ad_dict.get('instagram_post_url') and ad_dict['instagram_post_url'] not in (None, 'None', ''):
            insta_url = ad_dict['instagram_post_url']
            text += f"\n\n📸 <b>Instagram:</b> <a href='{insta_url}'>Смотреть пост</a>"
        
        if ad_dict.get('facebook_post_url') and ad_dict['facebook_post_url'] not in (None, 'None', ''):
            fb_url = ad_dict['facebook_post_url']
            text += f"\n📘 <b>Facebook:</b> <a href='{fb_url}'>Смотреть пост</a>"
    
    text += "</blockquote>"
    
    return text

async def send_advertisement_as_separate_message(ad_row, chat_id: int, context: ContextTypes.DEFAULT_TYPE):
    """Отправляет объявление как отдельное сообщение с фото"""
    try:
        # Форматируем текст объявления
        ad_text = format_advertisement_for_search(ad_row)
        
        columns = ['ad_id', 'user_id', 'category', 'oblast', 'region', 'nedv_type', 
                   'sale_type', 'currency', 'price', 'kvart_type', 'room_count', 
                   'quality', 'phone', 'description', 'photos', 'status', 'is_vip', 
                   'moderation_message_id', 'instagram_post_url', 'facebook_post_url', 
                   'square', 'floor', 'building_floors', 'contact_role', 'contact_name',
                   'housing_type', 'building_type', 'nearby_facilities', 'apartment_facilities', 'created_at']
        
        ad_dict = dict(zip(columns, ad_row))
        
        # Получаем путь к фото
        photo_path = ad_dict.get('photos')
        
        # Если объявление VIP и есть фото - отправляем с фото
        if ad_dict.get('is_vip') and photo_path and os.path.exists(photo_path):
            try:
                with open(photo_path, 'rb') as photo_file:
                    await context.bot.send_photo(
                        chat_id=chat_id,
                        photo=photo_file,
                        caption=ad_text,
                        parse_mode='HTML'
                    )
            except Exception as e:
                logging.error(f"Ошибка при отправке фото VIP-объявления {ad_dict.get('ad_id')}: {e}")
                # Если не удалось отправить с фото, отправляем текст
                await context.bot.send_message(
                    chat_id=chat_id,
                    text=ad_text,
                    parse_mode='HTML',
                    disable_web_page_preview=False
                )
        else:
            # Для обычных объявлений или если нет фото - отправляем только текст
            await context.bot.send_message(
                chat_id=chat_id,
                text=ad_text,
                parse_mode='HTML',
                disable_web_page_preview=False
            )
    except Exception as e:
        logging.error(f"Ошибка при отправке объявления {ad_dict.get('ad_id')}: {e}")
async def show_search_filters(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Показать текущие фильтры поиска (теперь не используется в основном потоке)"""
    query = update.callback_query
    lang = get_user_language(context)
    
    search_data = context.user_data.get('search_data', {})
    
    filter_text = f"<b>{TRANSLATIONS[lang]['search_filters']}</b>\n\n"
    
    if search_data.get('category'):
        filter_text += f"📂 {TRANSLATIONS[lang]['search_category'].format(search_data['category'])}\n"
    
    if search_data.get('nedv_type'):
        filter_text += f"🏠 {TRANSLATIONS[lang]['search_nedv_type'].format(search_data['nedv_type'])}\n"
    
    if search_data.get('oblast'):
        location = search_data['oblast']
        if search_data.get('region'):
            location += f" / {search_data['region']}"
        filter_text += f"📍 {TRANSLATIONS[lang]['search_location'].format(location)}\n"
    
    if search_data.get('housing_type'):
        filter_text += f"🏗 {TRANSLATIONS[lang]['search_housing_type'].format(search_data['housing_type'])}\n"
    
    if search_data.get('building_type'):
        filter_text += f"🏢 {TRANSLATIONS[lang]['search_building_type'].format(search_data['building_type'])}\n"
    
    if search_data.get('room_count'):
        filter_text += f"🚪 {TRANSLATIONS[lang]['search_room_count'].format(search_data['room_count'])}\n"
    
    if search_data.get('floor'):
        if search_data['floor'] == 'all':
            filter_text += f"📊 {TRANSLATIONS[lang]['search_floor'].format(TRANSLATIONS[lang]['search_all_floors'])}\n"
        else:
            filter_text += f"📊 {TRANSLATIONS[lang]['search_floor'].format(search_data['floor'])}\n"
    
    keyboard = [[
        InlineKeyboardButton(
            TRANSLATIONS[lang]['show_results'],
            callback_data='apply_search_filters'
        ),
        InlineKeyboardButton(
            TRANSLATIONS[lang]['clear_filters'],
            callback_data='clear_search_filters'
        )
    ]]
    
    await query.edit_message_text(
        filter_text,
        parse_mode='HTML',
        reply_markup=InlineKeyboardMarkup(keyboard)
    )

def get_search_filters_keyboard(lang: str, filters: dict = None):
    """Клавиатура для отображения фильтров поиска"""
    if filters is None:
        filters = {}
    
    keyboard = []
    
    # Добавляем текущие фильтры как текст
    filter_text = f"<b>{TRANSLATIONS[lang]['search_filters']}</b>\n\n"
    
    if filters.get('category'):
        filter_text += f"📂 {TRANSLATIONS[lang]['search_category'].format(filters['category'])}\n"
    
    if filters.get('nedv_type'):
        filter_text += f"🏠 {TRANSLATIONS[lang]['search_nedv_type'].format(filters['nedv_type'])}\n"
    
    if filters.get('oblast'):
        location = filters['oblast']
        if filters.get('region'):
            location += f" / {filters['region']}"
        filter_text += f"📍 {TRANSLATIONS[lang]['search_location'].format(location)}\n"
    
    if filters.get('housing_type'):
        filter_text += f"🏗 {TRANSLATIONS[lang]['search_housing_type'].format(filters['housing_type'])}\n"
    
    if filters.get('building_type'):
        filter_text += f"🏢 {TRANSLATIONS[lang]['search_building_type'].format(filters['building_type'])}\n"
    
    if filters.get('room_count'):
        filter_text += f"🚪 {TRANSLATIONS[lang]['search_room_count'].format(filters['room_count'])}\n"
    
    if filters.get('floor'):
        if filters['floor'] == 'all':
            filter_text += f"📊 {TRANSLATIONS[lang]['search_floor'].format(TRANSLATIONS[lang]['search_all_floors'])}\n"
        else:
            filter_text += f"📊 {TRANSLATIONS[lang]['search_floor'].format(filters['floor'])}\n"
    
    # Кнопки действий
    if filters:
        keyboard.append([
            InlineKeyboardButton(
                TRANSLATIONS[lang]['show_results'],
                callback_data='apply_search_filters'
            ),
            InlineKeyboardButton(
                TRANSLATIONS[lang]['clear_filters'],
                callback_data='clear_search_filters'
            )
        ])
    else:
        keyboard.append([
            InlineKeyboardButton(
                TRANSLATIONS[lang]['show_results'],
                callback_data='apply_search_filters'
            )
        ])
    
    return filter_text, InlineKeyboardMarkup(keyboard)

def get_search_results_keyboard(page: int, total_pages: int, lang: str):
    """Клавиатура для навигации по результатам поиска"""
    keyboard = []
    
    if total_pages > 1:
        navigation_buttons = []
        if page > 0:
            navigation_buttons.append(InlineKeyboardButton(
                TRANSLATIONS[lang]['prev_page'],
                callback_data=f'search_page_{page - 1}'
            ))
        
        navigation_buttons.append(InlineKeyboardButton(
            f"{page + 1}/{total_pages}",
            callback_data='current_page'
        ))
        
        if page < total_pages - 1:
            navigation_buttons.append(InlineKeyboardButton(
                TRANSLATIONS[lang]['next_page'],
                callback_data=f'search_page_{page + 1}'
            ))
        
        if navigation_buttons:
            keyboard.append(navigation_buttons)
    
    keyboard.append([
        InlineKeyboardButton(
            TRANSLATIONS[lang]['back_to_main'],
            callback_data='back_to_main'
        ),
        InlineKeyboardButton(
            TRANSLATIONS[lang]['clear_filters'],
            callback_data='clear_search_filters'
        )
    ])
    
    return InlineKeyboardMarkup(keyboard)

# ================= ОТПРАВКА ПРЕВЬЮ ОБЪЯВЛЕНИЯ =================
async def send_ad_preview(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Отправка предварительного просмотра объявления"""
    lang = get_user_language(context)
    ad_data = context.user_data.get('ad_data', {})
    
    ad_text = format_advertisement_preview(ad_data, lang)
    
    try:
        photo_path = context.user_data.get('photo_path')
        
        if photo_path and os.path.exists(photo_path):
            with open(photo_path, 'rb') as photo_file:
                preview_message = await context.bot.send_photo(
                    chat_id=update.effective_chat.id,
                    photo=photo_file,
                    caption=ad_text,
                    parse_mode='HTML',
                    reply_markup=get_preview_keyboard(lang)
                )
        else:
            preview_message = await context.bot.send_message(
                chat_id=update.effective_chat.id,
                text=ad_text,
                parse_mode='HTML',
                reply_markup=get_preview_keyboard(lang)
            )
        
        context.user_data['preview_message_id'] = preview_message.message_id
        
    except Exception as e:
        logging.error(f"Ошибка при отправке превью: {e}")
        await update.message.reply_text(
            "❌ Произошла ошибка при создании превью",
            reply_markup=get_reply_keyboard(lang)
        )

# ================= ОТПРАВКА НА МОДЕРАЦИЮ =================
async def send_to_moderation(update: Update, context: ContextTypes.DEFAULT_TYPE, is_vip: bool = False):
    """Отправка объявления на модерацию"""
    query = update.callback_query
    await query.answer()
    
    if is_vip:
        await process_vip_request(update, context)
        return
    
    lang = get_user_language(context)
    ad_data = context.user_data.get('ad_data', {})
    user_id = ad_data.get('user_id') or update.effective_user.id
    
    ad_text = format_advertisement(ad_data, lang, is_vip=False, is_vip_ready=False)
    
    try:
        photo_path = context.user_data.get('photo_path')
        
        if photo_path and os.path.exists(photo_path):
            with open(photo_path, 'rb') as photo_file:
                mod_message = await context.bot.send_photo(
                    chat_id=MODERATION_GROUP_ID,
                    photo=photo_file,
                    caption=ad_text,
                    parse_mode='HTML',
                    reply_markup=get_moderation_keyboard(0, None, is_vip=False, is_vip_ready=False)
                )
        else:
            mod_message = await context.bot.send_message(
                chat_id=MODERATION_GROUP_ID,
                text=ad_text,
                parse_mode='HTML',
                reply_markup=get_moderation_keyboard(0, None, is_vip=False, is_vip_ready=False)
            )
        
        ad_id = save_advertisement(
            user_id,
            ad_data,
            mod_message.message_id,
            photo_path,
            False
        )
        
        if photo_path:
            await mod_message.edit_caption(
                caption=ad_text,
                parse_mode='HTML',
                reply_markup=get_moderation_keyboard(ad_id, None, is_vip=False, is_vip_ready=False)
            )
        else:
            await mod_message.edit_text(
                text=ad_text,
                parse_mode='HTML',
                reply_markup=get_moderation_keyboard(ad_id, None, is_vip=False, is_vip_ready=False)
            )
        
        await query.edit_message_caption(
            caption=query.message.caption + f"\n\n✅ {t(context, 'ad_sent_moderation')}",
            parse_mode='HTML',
            reply_markup=None
        )
        await context.bot.send_message(
            chat_id=user_id,
            text=t(context, 'ad_sent_moderation'),
            reply_markup=get_reply_keyboard(lang)
        )
        
        context.user_data.pop('ad_data', None)
        context.user_data.pop('photo_path', None)
        context.user_data.pop('waiting_for', None)
        context.user_data.pop('preview_message_id', None)
        
    except Exception as e:
        logging.error(f"Ошибка при отправке на модерацию: {e}")
        await query.edit_message_caption(
            caption=query.message.caption + "\n\n❌ Произошла ошибка",
            parse_mode='HTML',
            reply_markup=None
        )

# ================= START =================
async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user = update.effective_user
    db_lang = get_user_lang_db(user.id)
    
    context.user_data.clear()
    
    if db_lang:
        set_user_language(context, db_lang)
        save_user_db(user, db_lang)
        
        await update.message.reply_text(
            t(context, 'hello'),
            reply_markup=get_reply_keyboard(db_lang),
            parse_mode='html'
        )
    else:
        await update.message.reply_text(
            TRANSLATIONS['ru']['lang'],
            reply_markup=get_language_keyboard()
        )

# ================= CALLBACK =================
async def button_callback(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()
    user = query.from_user
    lang = get_user_language(context)
    
    # Определяем, это операция поиска или публикации
    is_search = query.data.endswith('_search') or '_search_' in query.data
    
    # Обработка для поиска объявлений
    if query.data.startswith('room_search_'):
        room_num = query.data.split('_')[2]
        room_map = {'6': '7+'}
        context.user_data['search_data']['room_count'] = room_map.get(room_num, room_num)
        
        # После выбора количества комнат спрашиваем этаж
        await query.edit_message_text(
            t(context, 'select_floor'),
            reply_markup=get_floor_keyboard(lang)
        )
        return
    
    # Обработка для публикации объявлений
    if query.data.startswith('room_') and not is_search:
        room_num = query.data.split('_')[1]
        room_map = {'6': '7+'}
        context.user_data['ad_data']['room_count'] = room_map.get(room_num, room_num)
        
        context.user_data['waiting_for'] = 'square'
        
        await query.edit_message_text(t(context, 'enter_square'))
        return
    
    # Обработка выбора этажа для поиска
    if query.data.startswith('floor_search_'):
        floor = query.data.split('_')[2]
        if floor == 'all':
            context.user_data['search_data']['floor'] = 'all'
        else:
            context.user_data['search_data']['floor'] = floor
        
        # Сразу показываем результаты после выбора этажа
        await show_search_results(update, context, 0)
        return

    if query.data == 'cancel_ad':
        await query.message.delete()
        
        # Полностью очищаем данные о текущем объявлении
        context.user_data.pop('ad_data', None)
        context.user_data.pop('photo_path', None)
        context.user_data.pop('waiting_for', None)
        context.user_data.pop('preview_message_id', None)
        context.user_data.pop('last_inline_message', None)
        
        await query.message.reply_text(
            "❌ Публикация объявления отменена.",
            reply_markup=get_reply_keyboard(lang)
        )
        return

    if query.data == 'create_new_invite':
        await generate_new_invite_link(update, context)
        return

    if query.data == 'send_to_moderation':
        await send_to_moderation(update, context, is_vip=False)
        return
    
    if query.data == 'publish_as_vip':
        await send_to_moderation(update, context, is_vip=True)
        return
    
    if query.data == 'edit_ad':
        await query.message.reply_text(
            t(context, 'what_to_edit'),
            reply_markup=get_edit_keyboard(lang)
        )
        return
    
    if query.data == 'edit_cancel':
        await query.message.delete()
        await query.message.reply_text(
            t(context, 'choose'),
            reply_markup=get_reply_keyboard(lang)
        )
        return

    if query.data.startswith('approve_') or query.data.startswith('reject_'):
        action_parts = query.data.split('_')
        
        if len(action_parts) < 2:
            await query.answer("❌ Неверный формат команды")
            return
        
        if len(action_parts) == 2:
            action, ad_id = action_parts
            ad_id = int(ad_id)
            action_type = 'normal'
            request_id = None
        elif len(action_parts) == 3:
            action, action_type, ad_id = action_parts
            ad_id = int(ad_id)
            request_id = None
        elif len(action_parts) == 4:
            action, action_type, ad_id, request_id = action_parts
            ad_id = int(ad_id)
            request_id = int(request_id)
        else:
            await query.answer("❌ Неверный формат команды")
            return
        
        ad = get_advertisement(ad_id)
        if not ad:
            await query.answer("❌ Объявление не найдено")
            return
        
        user_id = ad[1]
        user_lang = get_user_lang_db(user_id) or 'ru'
        
        if action == 'approve':
            if action_type == 'vip':
                if request_id is None:
                    await query.answer("❌ Ошибка: request_id не указан")
                    return
                
                result_ad_id = mark_vip_request_approved(request_id)
                if result_ad_id is None:
                    await query.answer("❌ Ошибка: VIP-заявка не найдена")
                    return
                
                update_ad_status(ad_id, 'approved')
                
                photo_path = ad[14]
                instagram_caption = build_instagram_caption(ad)
                facebook_caption = build_facebook_caption(ad)
                
                instagram_url = await publish_to_instagram_with_progress(
                    photo_path, instagram_caption, ad_id, user_id, context
                )
                
                facebook_url = await publish_to_facebook_with_progress(
                    photo_path, facebook_caption, ad_id, user_id, context, method="auto"
                )
                
                if query.message.photo:
                    current_text = query.message.caption or ""
                    new_caption = current_text + f"\n\n✅ VIP ОДОБРЕНО + Instagram + Facebook"
                    if instagram_url and isinstance(instagram_url, str) and instagram_url.startswith('http'):
                        new_caption += f"\n🔗 Instagram: {instagram_url}"
                    if facebook_url and isinstance(facebook_url, str) and facebook_url.startswith('http'):
                        new_caption += f"\n🔗 Facebook: {facebook_url}"
                    
                    try:
                        await query.edit_message_caption(
                            caption=new_caption,
                            parse_mode='HTML',
                            reply_markup=None
                        )
                    except Exception as e:
                        logging.error(f"Не удалось обновить подпись: {e}")
                else:
                    current_text = query.message.text or ""
                    new_text = current_text + f"\n\n✅ VIP ОДОБРЕНО + Instagram + Facebook"
                    if instagram_url and isinstance(instagram_url, str) and instagram_url.startswith('http'):
                        new_text += f"\n🔗 Instagram: {instagram_url}"
                    if facebook_url and isinstance(facebook_url, str) and facebook_url.startswith('http'):
                        new_text += f"\n🔗 Facebook: {facebook_url}"
                    
                    try:
                        await query.edit_message_text(
                            new_text,
                            parse_mode='HTML',
                            reply_markup=None
                        )
                    except Exception as e:
                        logging.error(f"Не удалось обновить текст: {e}")
                
                try:
                    user_lang = get_user_lang_db(user_id) or 'ru'
                    message_text = f"✅ {TRANSLATIONS[user_lang]['ad_approved']}"
                    
                    if instagram_url and isinstance(instagram_url, str) and instagram_url.startswith('http'):
                        message_text += f"\n\n📸 {TRANSLATIONS[user_lang]['instagram_published']}"
                        message_text += f"\n{TRANSLATIONS[user_lang]['instagram_post_link'].format(instagram_url)}"
                    
                    if facebook_url and isinstance(facebook_url, str) and facebook_url.startswith('http'):
                        message_text += f"\n\n📘 {TRANSLATIONS[user_lang]['facebook_published']}"
                        message_text += f"\n{TRANSLATIONS[user_lang]['facebook_post_link'].format(facebook_url)}"
                    
                    await context.bot.send_message(
                        chat_id=user_id,
                        text=message_text,
                        parse_mode='HTML',
                        reply_markup=get_reply_keyboard(user_lang)
                    )
                except Exception as e:
                    logging.error(f"Не удалось уведомить пользователя {user_id}: {e}")
                    
            elif action_type == 'normal':
                update_ad_status(ad_id, 'approved')
                
                if query.message.photo:
                    current_text = query.message.caption or ""
                    new_caption = current_text + "\n\n✅ ОДОБРЕНО (только в каталог)"
                    try:
                        await query.edit_message_caption(
                            caption=new_caption,
                            parse_mode='HTML',
                            reply_markup=None
                        )
                    except Exception as e:
                        logging.error(f"Не удалось обновить подпись: {e}")
                else:
                    current_text = query.message.text or ""
                    new_text = current_text + "\n\n✅ ОДОБРЕНО (только в каталог)"
                    try:
                        await query.edit_message_text(
                            new_text,
                            parse_mode='HTML',
                            reply_markup=None
                        )
                    except Exception as e:
                        logging.error(f"Не удалось обновить текст: {e}")
                
                try:
                    await context.bot.send_message(
                        chat_id=user_id,
                        text=TRANSLATIONS[user_lang]['ad_approved'],
                        reply_markup=get_reply_keyboard(user_lang)
                    )
                except Exception as e:
                    logging.error(f"Не удалось уведомить пользователя {user_id}: {e}")
        
        elif action == 'reject':
            delete_advertisement(ad_id)
            
            if query.message.photo:
                current_text = query.message.caption or ""
                new_caption = current_text + "\n\n❌ ОТКЛОНЕНО"
                try:
                    await query.edit_message_caption(
                        caption=new_caption,
                        parse_mode='HTML',
                        reply_markup=None
                    )
                except Exception as e:
                    logging.error(f"Не удалось обновить подпись: {e}")
            else:
                current_text = query.message.text or ""
                new_text = current_text + "\n\n❌ ОТКЛОНЕНО"
                try:
                    await query.edit_message_text(
                        new_text,
                        parse_mode='HTML',
                        reply_markup=None
                    )
                except Exception as e:
                    logging.error(f"Не удалось обновить текст: {e}")
            
            try:
                await context.bot.send_message(
                    chat_id=user_id,
                    text=TRANSLATIONS[user_lang]['ad_rejected'],
                    reply_markup=get_reply_keyboard(user_lang)
                )
            except Exception as e:
                logging.error(f"Не удалось уведомить пользователя {user_id}: {e}")
        
        return

    # Обработка навигации по результатам поиска
    if query.data.startswith('search_page_'):
        page = int(query.data.split('_')[2])
        context.user_data['search_page'] = page
        await show_search_results(update, context, page)
        return

    if query.data == 'apply_search_filters':
        search_data = context.user_data.get('search_data', {})
        if search_data:
            await show_search_results(update, context, 0)
        else:
            await query.answer("⚠️ Сначала выберите фильтры для поиска")
        return
    
    # Обработка очистки фильтров поиска
    if query.data == 'clear_search_filters':
        context.user_data['search_data'] = {}
        context.user_data['search_page'] = 0
        
        # Удаляем сообщение с результатами поиска
        await query.message.delete()
        
        # Начинаем поиск заново
        lang = get_user_language(context)
        await query.message.reply_text(
            "✅ Фильтры поиска очищены. Начинаем новый поиск.",
            parse_mode='HTML',
            reply_markup=get_category_keyboard(lang, for_search=True)
        )
        return

    if query.data in ('lang_ru', 'lang_uz'):
        lang = 'ru' if query.data == 'lang_ru' else 'uz'
        set_user_language(context, lang)
        update_lang_db(user.id, lang)
        save_user_db(user, lang)

        await query.message.delete()
        await query.message.reply_text(
            t(context, 'choose'),
            reply_markup=get_reply_keyboard(lang)
        )

    if query.data == 'back_to_categories':
        if 'ad_data' in context.user_data:
            context.user_data.pop('ad_data', None)
        await query.edit_message_text(
            t(context, 'choose_cat'),
            reply_markup=get_category_keyboard(lang, for_search=False)
        )
        return

    if query.data in ('post_ad_q', 'find_ad_q'):
        if query.data == 'post_ad_q':
            context.user_data['ad_data'] = {}
            await query.edit_message_text(
                t(context, 'choose_cat'),
                reply_markup=get_category_keyboard(lang, for_search=False)
            )
        return

    # Обработка для публикации объявления
    if query.data in ('nedv_q', 'avto_q', 'tech_q'):
        category_map = {'nedv_q': 'Недвижимость', 'avto_q': 'Автомобили', 'tech_q': 'Техника'}
        context.user_data['ad_data']['category'] = category_map[query.data]
        
        if query.data == 'nedv_q':
            await query.edit_message_text(
                t(context, 'choose'),
                reply_markup=get_nedv_category_keyboard(lang)
            )
        else:
            await query.edit_message_text(
                t(context, 'choose_city'),
                reply_markup=get_cities_keyboard(lang, for_search=False)
            )
        return

    # Обработка для поиска объявлений
    if query.data in ('nedv_search', 'avto_search', 'tech_search'):
        category_map = {'nedv_search': 'Недвижимость', 'avto_search': 'Автомобили', 'tech_search': 'Техника'}
        context.user_data['search_data']['category'] = category_map[query.data]
        
        # После выбора категории Недвижимость спрашиваем тип недвижимости
        if query.data == 'nedv_search':
            await query.edit_message_text(
                t(context, 'choose'),
                reply_markup=get_nedv_category_keyboard(lang, for_search=True)
            )
        else:
            # Для других категорий сразу спрашиваем город
            await query.edit_message_text(
                t(context, 'choose_city'),
                reply_markup=get_cities_keyboard(lang, for_search=True)
            )
        return

    # Обработка выбора города для публикации
    elif query.data.startswith('obl_') and '_search_' not in query.data:
        obl = query.data[4:]
        context.user_data['ad_data']['oblast'] = obl
        
        selection_text = regions_manager.get_region_selection_text(obl, lang)
        
        await query.edit_message_text(
            selection_text,
            reply_markup=get_districts_keyboard(obl, lang, for_search=False)
        )
        return

    # Обработка выбора города для поиска
    elif query.data.startswith('obl_search_'):
        obl = query.data[11:]
        context.user_data['search_data']['oblast'] = obl
        
        selection_text = regions_manager.get_region_selection_text(obl, lang)
        
        await query.edit_message_text(
            selection_text,
            reply_markup=get_districts_keyboard(obl, lang, for_search=True)
        )
        return

    # Обработка выбора региона (района) для публикации
    elif query.data.startswith('region_') and '_search_' not in query.data:
        region = query.data[7:]
        context.user_data['ad_data']['region'] = region
        
        current_oblast = context.user_data['ad_data'].get('oblast', '')
        
        districts = regions_manager.get_districts_by_city(current_oblast)
        
        if districts and region in districts:
            pass
        else:
            context.user_data['ad_data']['oblast'] = region
        
        await query.edit_message_text(
            t(context, 'choose'),
            reply_markup=get_prod_arend_keyboard(lang)
        )
        return

    # Обработка выбора региона (района) для поиска
    elif query.data.startswith('region_search_'):
        region = query.data[14:]
        context.user_data['search_data']['region'] = region
        
        # Для недвижимости продолжаем с остальными вопросами
        if context.user_data['search_data'].get('category') == 'Недвижимость':
            # Спрашиваем тип жилья
            await query.edit_message_text(
                t(context, 'choose_housing_type'),
                reply_markup=get_housing_type_keyboard(lang, for_search=True)
            )
        else:
            # Для других категорий сразу показываем результаты
            await query.edit_message_text(
                "✅ Вы выбрали все фильтры. Показываем результаты...",
                parse_mode='HTML'
            )
            await show_search_results(update, context, 0)
        return

    # Обработка типа недвижимости для публикации
    elif query.data in ('zemlya_q', 'house_q', 'kvart_q', 'kom_pom_q'):
        type_map = {'kvart_q': 'Квартира', 'house_q': 'Дом', 'zemlya_q': 'Земля', 'kom_pom_q': 'Ком. помещение'}
        context.user_data['ad_data']['nedv_type'] = type_map[query.data]
        
        await query.edit_message_text(
            t(context, 'choose_city'),
            reply_markup=get_cities_keyboard(lang, for_search=False)
        )
        return

    # Обработка типа недвижимости для поиска
    elif query.data in ('zemlya_search', 'house_search', 'kvart_search', 'kom_pom_search'):
        type_map = {'kvart_search': 'Квартира', 'house_search': 'Дом', 'zemlya_search': 'Земля', 'kom_pom_search': 'Ком. помещение'}
        context.user_data['search_data']['nedv_type'] = type_map[query.data]
        
        # После выбора типа недвижимости спрашиваем город
        await query.edit_message_text(
            t(context, 'choose_city'),
            reply_markup=get_cities_keyboard(lang, for_search=True)
        )
        return

    # Обработка типа сделки для публикации
    elif query.data in ('prodat_q', 'arenda_q'):
        sale_map = {'prodat_q': 'Продажа', 'arenda_q': 'Аренда'}
        context.user_data['ad_data']['sale_type'] = sale_map[query.data]
        
        await query.edit_message_text(
            t(context, 'choose_housing_type'),
            reply_markup=get_housing_type_keyboard(lang)
        )
        return

    # Обработка типа жилья для публикации
    elif query.data in ('housing_novostroy_q', 'housing_vtorichka_q'):
        housing_map = {'housing_novostroy_q': 'Новостройка', 'housing_vtorichka_q': 'Вторичный рынок'}
        context.user_data['ad_data']['housing_type'] = housing_map[query.data]
        
        await query.edit_message_text(
            t(context, 'choose_building_type'),
            reply_markup=get_building_type_keyboard(lang)
        )
        return

    # Обработка типа жилья для поиска
    elif query.data in ('housing_novostroy_search', 'housing_vtorichka_search'):
        housing_map = {'housing_novostroy_search': 'Новостройка', 'housing_vtorichka_search': 'Вторичный рынок'}
        context.user_data['search_data']['housing_type'] = housing_map[query.data]
        
        # После выбора типа жилья спрашиваем тип строения
        await query.edit_message_text(
            t(context, 'choose_building_type'),
            reply_markup=get_building_type_keyboard(lang, for_search=True)
        )
        return
    
    # Обработка типа строения для публикации
    elif query.data in ('building_kirpich_q', 'building_panel_q', 'building_block_q', 'building_other_q'):
        building_map = {
            'building_kirpich_q': 'Кирпичный',
            'building_panel_q': 'Панельный',
            'building_block_q': 'Блочный',
            'building_other_q': 'Другой'
        }
        context.user_data['ad_data']['building_type'] = building_map[query.data]
        
        await query.edit_message_text(
            t(context, 'choose'),
            reply_markup=get_currency_keyboard(lang)
        )
        return

    # Обработка типа строения для поиска
    elif query.data in ('building_kirpich_search', 'building_panel_search', 'building_block_search', 'building_other_search'):
        building_map = {
            'building_kirpich_search': 'Кирпичный',
            'building_panel_search': 'Панельный',
            'building_block_search': 'Блочный',
            'building_other_search': 'Другой'
        }
        context.user_data['search_data']['building_type'] = building_map[query.data]
        
        # После выбора типа строения спрашиваем количество комнат
        await query.edit_message_text(
            t(context, 'q_room'),
            reply_markup=get_room_num_keyboard(lang, for_search=True)
        )
        return

    # Обработка выбора валюты для публикации
    elif query.data in ('sum_q', 'dol_q'):
        currency_map = {'sum_q': 'Сум', 'dol_q': 'у.е.'}
        context.user_data['ad_data']['currency'] = currency_map[query.data]
        context.user_data['waiting_for'] = 'price'
        
        await query.edit_message_text(t(context, 'enter_price'))
        return

    # Обработка выбора роли для публикации
    elif query.data in ('owner_q', 'agent_q'):
        role_map = {'owner_q': 'Собственник', 'agent_q': 'Посредник'}
        context.user_data['ad_data']['contact_role'] = role_map[query.data]
        
        await query.edit_message_text(
            t(context, 'q_room'),
            reply_markup=get_room_num_keyboard(lang)
        )
        return

    # Обработка выбора состояния для публикации
    elif query.data in ('euro_r_q', 'med_r_q', 'need_r_q', 'chern_r_q', 'other_qual_q'):
        quality_map = {
            'euro_r_q': 'Евроремонт',
            'med_r_q': 'Средний',
            'need_r_q': 'Требует ремонта',
            'chern_r_q': 'Черновая',
            'other_qual_q': 'Другое'
        }
        context.user_data['ad_data']['quality'] = quality_map[query.data]
        
        context.user_data['ad_data']['apartment_facilities'] = []
        context.user_data['waiting_for'] = 'apartment_facilities'
        context.user_data['last_inline_message'] = 'choose_apartment_facilities'
        
        await query.edit_message_text(
            t(context, 'select_apartment_facilities'),
            reply_markup=get_apartment_facilities_keyboard(lang, [])
        )
        return

    # Обработка выбора удобств в квартире
    if query.data.startswith('apartment_'):
        facility_id = query.data.replace('apartment_', '', 1)
        
        if facility_id == 'confirm':
            # Сохраняем выбранные удобства и переходим к объектам рядом
            selected_facilities = context.user_data['ad_data'].get('apartment_facilities', [])
            
            await query.message.delete()
            
            context.user_data['ad_data']['nearby_facilities'] = []
            context.user_data['waiting_for'] = 'nearby_facilities'
            context.user_data['last_inline_message'] = 'choose_nearby_facilities'
            
            await query.message.reply_text(
                t(context, 'select_facilities'),
                reply_markup=get_nearby_facilities_keyboard(lang, [])
            )
            return
        elif facility_id == 'skip':
            # Пропускаем выбор удобств
            context.user_data['ad_data']['apartment_facilities'] = []
            
            await query.message.delete()
            
            context.user_data['ad_data']['nearby_facilities'] = []
            context.user_data['waiting_for'] = 'nearby_facilities'
            context.user_data['last_inline_message'] = 'choose_nearby_facilities'
            
            await query.message.reply_text(
                t(context, 'select_facilities'),
                reply_markup=get_nearby_facilities_keyboard(lang, [])
            )
            return
        else:
            # Обработка выбора/снятия выбора удобства
            apartment_facilities = context.user_data['ad_data'].get('apartment_facilities', [])
            
            if facility_id in apartment_facilities:
                apartment_facilities.remove(facility_id)
            else:
                apartment_facilities.append(facility_id)
            
            context.user_data['ad_data']['apartment_facilities'] = apartment_facilities
            
            await query.edit_message_text(
                t(context, 'select_apartment_facilities'),
                reply_markup=get_apartment_facilities_keyboard(lang, apartment_facilities)
            )
        return

    # Обработка выбора объектов рядом
    if query.data.startswith('nearby_'):
        facility_id = query.data.split('_')[1]
        
        if facility_id == 'confirm':
            # Сохраняем выбранные объекты и переходим к телефону
            selected_facilities = context.user_data['ad_data'].get('nearby_facilities', [])
            
            await query.message.delete()
            
            context.user_data['waiting_for'] = 'phone'
            context.user_data['last_inline_message'] = None
            
            await query.message.reply_text(
                t(context, 'enter_phone'),
                reply_markup=get_phone_keyboard(lang)
            )
            return
        elif facility_id == 'skip':
            # Пропускаем выбор объектов рядом
            context.user_data['ad_data']['nearby_facilities'] = []
            
            await query.message.delete()
            
            context.user_data['waiting_for'] = 'phone'
            context.user_data['last_inline_message'] = None
            
            await query.message.reply_text(
                t(context, 'enter_phone'),
                reply_markup=get_phone_keyboard(lang)
            )
            return
        else:
            # Обработка выбора/снятия выбора объекта
            nearby_facilities = context.user_data['ad_data'].get('nearby_facilities', [])
            
            if facility_id in nearby_facilities:
                nearby_facilities.remove(facility_id)
            else:
                nearby_facilities.append(facility_id)
            
            context.user_data['ad_data']['nearby_facilities'] = nearby_facilities
            
            await query.edit_message_text(
                t(context, 'select_facilities'),
                reply_markup=get_nearby_facilities_keyboard(lang, nearby_facilities)
            )
        return

    if query.data == 'back_to_main':
        await query.message.delete()
        await query.message.reply_text(
            t(context, 'choose'),
            reply_markup=get_reply_keyboard(lang)
        )
        return
# ================= TEXT =================
async def handle_message(update: Update, context: ContextTypes.DEFAULT_TYPE):
    lang = get_user_language(context)
    text = update.message.text

    if update.message.contact:
        phone = update.message.contact.phone_number
        if not phone.startswith('+'):
            phone = '+' + phone

        context.user_data['ad_data']['phone'] = phone
        context.user_data['waiting_for'] = 'contact_name'
        
        await update.message.reply_text(
            t(context, 'enter_contact_name'),
            reply_markup=ReplyKeyboardRemove()
        )
        return

    if text == TRANSLATIONS[lang]['restart']:
        await start(update, context)
        return

    if text == TRANSLATIONS[lang]['help']:
        await update.message.reply_text("Здесь будет помощь...")
        return

    if text == TRANSLATIONS[lang]['back']:
        await update.message.reply_text(
            t(context, 'choose'),
            reply_markup=get_reply_keyboard(lang)
        )
        return

    if text == TRANSLATIONS[lang]['skip_description']:
        if context.user_data.get('waiting_for') == 'description':
            context.user_data['ad_data']['description'] = ''
            context.user_data['waiting_for'] = 'photo'
            context.user_data['last_inline_message'] = None
            
            await update.message.reply_text(
                t(context, 'enter_photo'),
                reply_markup=get_reply_keyboard(lang)
            )
        return

    if text == TRANSLATIONS[lang]['post_ad']:
        context.user_data['ad_data'] = {}
        await update.message.reply_text(
            t(context, 'choose_cat'),
            reply_markup=get_category_keyboard(lang, for_search=False)
        )
        return

    if text == TRANSLATIONS[lang]['find_ad']:
        await start_search(update, context)
        return

    # Проверка, что пользователь отвечает на ожидаемый вопрос с инлайн-кнопкой
    waiting_for = context.user_data.get('waiting_for')
    
    if waiting_for and waiting_for not in ['price', 'square', 'floor', 'building_floors', 'contact_name', 'phone', 'description', 'nearby_facilities', 'apartment_facilities']:
        last_message = context.user_data.get('last_inline_message')
        if last_message:
            try:
                await update.message.delete()
            except:
                pass
            
            if last_message == 'choose_city':
                await update.message.reply_text(
                    t(context, 'choose_city'),
                    reply_markup=get_cities_keyboard(lang, for_search=False)
                )
            elif last_message == 'choose_district':
                oblast = context.user_data['ad_data'].get('oblast', 'Ташкент')
                selection_text = regions_manager.get_region_selection_text(oblast, lang)
                await update.message.reply_text(
                    selection_text,
                    reply_markup=get_districts_keyboard(oblast, lang, for_search=False)
                )
            elif last_message == 'choose_category':
                await update.message.reply_text(
                    t(context, 'choose_cat'),
                    reply_markup=get_category_keyboard(lang, for_search=False)
                )
            elif last_message == 'choose_nedv_type':
                await update.message.reply_text(
                    t(context, 'choose'),
                    reply_markup=get_nedv_category_keyboard(lang)
                )
            elif last_message == 'choose_sale_type':
                await update.message.reply_text(
                    t(context, 'choose'),
                    reply_markup=get_prod_arend_keyboard(lang)
                )
            elif last_message == 'choose_housing_type':
                await update.message.reply_text(
                    t(context, 'choose_housing_type'),
                    reply_markup=get_housing_type_keyboard(lang)
                )
            elif last_message == 'choose_building_type':
                await update.message.reply_text(
                    t(context, 'choose_building_type'),
                    reply_markup=get_building_type_keyboard(lang)
                )
            elif last_message == 'choose_currency':
                await update.message.reply_text(
                    t(context, 'choose'),
                    reply_markup=get_currency_keyboard(lang)
                )
            elif last_message == 'choose_contact_role':
                await update.message.reply_text(
                    t(context, 'enter_contact_role'),
                    reply_markup=get_contact_role_keyboard(lang)
                )
            elif last_message == 'choose_room_count':
                await update.message.reply_text(
                    t(context, 'q_room'),
                    reply_markup=get_room_num_keyboard(lang)
                )
            elif last_message == 'choose_quality':
                await update.message.reply_text(
                    t(context, 'q_quality'),
                    reply_markup=get_qual_kvart_keyboard(lang)
                )
            elif last_message == 'choose_nearby_facilities':
                nearby_facilities = context.user_data['ad_data'].get('nearby_facilities', [])
                await update.message.reply_text(
                    t(context, 'select_facilities'),
                    reply_markup=get_nearby_facilities_keyboard(lang, nearby_facilities)
                )
            elif last_message == 'choose_apartment_facilities':
                apartment_facilities = context.user_data['ad_data'].get('apartment_facilities', [])
                await update.message.reply_text(
                    t(context, 'select_apartment_facilities'),
                    reply_markup=get_apartment_facilities_keyboard(lang, apartment_facilities)
                )
            
            context.user_data['last_inline_message'] = last_message
            return

    if waiting_for == 'price':
        import re
        if re.match(r'^\d+$', text):
            if len(text) <= 10:
                context.user_data['ad_data']['price'] = text
                context.user_data['waiting_for'] = None
                context.user_data['last_inline_message'] = 'choose_contact_role'

                await update.message.reply_text(
                    t(context, 'enter_contact_role'),
                    reply_markup=get_contact_role_keyboard(lang)
                )
            else:
                await update.message.reply_text(
                    t(context, 'price_too_long'),
                    reply_markup=get_photo_keyboard(lang)
                )
        else:
            await update.message.reply_text(
                t(context, 'price_format_error'),
                reply_markup=get_photo_keyboard(lang)
            )
        return

    if waiting_for == 'square':
        import re
        if re.match(r'^\d{1,5}$', text):
            context.user_data['ad_data']['square'] = text
            context.user_data['waiting_for'] = 'floor'
            
            await update.message.reply_text(t(context, 'enter_floor'))
        else:
            await update.message.reply_text(
                t(context, 'square_format_error'),
                reply_markup=get_photo_keyboard(lang)
            )
        return

    if waiting_for == 'floor':
        import re
        if re.match(r'^\d{1,3}$', text):
            context.user_data['ad_data']['floor'] = text
            context.user_data['waiting_for'] = 'building_floors'
            
            await update.message.reply_text(t(context, 'enter_building_floors'))
        else:
            await update.message.reply_text(
                t(context, 'floor_format_error'),
                reply_markup=get_photo_keyboard(lang)
            )
        return

    if waiting_for == 'building_floors':
        import re
        if re.match(r'^\d{1,3}$', text):
            context.user_data['ad_data']['building_floors'] = text
            context.user_data['waiting_for'] = None
            context.user_data['last_inline_message'] = 'choose_quality'

            await update.message.reply_text(
                t(context, 'q_quality'),
                reply_markup=get_qual_kvart_keyboard(lang)
            )
        else:
            await update.message.reply_text(
                t(context, 'building_floors_error'),
                reply_markup=get_photo_keyboard(lang)
            )
        return

    if waiting_for == 'contact_name':
        contact_name = text[:15]
        if len(text) > 15:
            await update.message.reply_text(
                t(context, 'contact_name_error'),
                reply_markup=get_photo_keyboard(lang)
            )
        
        context.user_data['ad_data']['contact_name'] = contact_name
        context.user_data['waiting_for'] = 'description'
        context.user_data['last_inline_message'] = None
        
        await update.message.reply_text(
            t(context, 'enter_description'),
            reply_markup=get_description_keyboard(lang)
        )
        return

    if waiting_for == 'phone':
        import re
        phone_pattern = r'^\+998\d{9}$'
        
        clean_phone = re.sub(r'[\s\-\(\)]', '', text)
        
        if re.match(phone_pattern, clean_phone):
            context.user_data['ad_data']['phone'] = clean_phone
            context.user_data['waiting_for'] = 'contact_name'
            context.user_data['last_inline_message'] = None
            
            await update.message.reply_text(
                t(context, 'enter_contact_name'),
                reply_markup=ReplyKeyboardRemove()
            )
        else:
            await update.message.reply_text(
                t(context, 'phone_format_error'),
                reply_markup=get_phone_keyboard(lang)
            )
        return

    if waiting_for == 'description':
        description = text[:50]
        if len(text) > 50:
            await update.message.reply_text(
                t(context, 'description_too_long'),
                reply_markup=get_description_keyboard(lang)
            )
        
        context.user_data['ad_data']['description'] = description
        context.user_data['waiting_for'] = 'photo'
        context.user_data['last_inline_message'] = None
        
        await update.message.reply_text(
            t(context, 'enter_photo'),
            reply_markup=get_reply_keyboard(lang)
        )
        return
# ================= ОБРАБОТКА ФОТО =================
async def handle_photo(update: Update, context: ContextTypes.DEFAULT_TYPE):
    lang = get_user_language(context)
    
    if context.user_data.get('waiting_for') != 'photo':
        return
    
    photo = update.message.photo[-1]
    
    user_photos_dir = os.path.join(PHOTOS_DIR, str(update.effective_user.id))
    if not os.path.exists(user_photos_dir):
        os.makedirs(user_photos_dir)
    
    import uuid
    filename = f"{uuid.uuid4().hex}.jpg"
    original_filepath = os.path.join(user_photos_dir, f"original_{filename}")
    
    photo_file = await photo.get_file()
    await photo_file.download_to_drive(original_filepath)
    
    context.user_data['photo_path'] = original_filepath
    context.user_data['ad_data']['user_id'] = update.effective_user.id
    
    await send_ad_preview(update, context)

# ================= КОМАНДЫ =================
async def show_regions(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Команда для просмотра доступных регионов с родительными падежами"""
    lang = get_user_language(context)
    
    message = "📍 <b>Доступные города/области:</b>\n\n"
    
    cities = regions_manager.get_all_cities()
    for i, city in enumerate(cities, 1):
        genitive = regions_manager.get_genitive_case(city, lang)
        selection_text = regions_manager.get_region_selection_text(city, lang)
        
        message += f"{i}. <b>{city}</b>\n"
        message += f"   Родительный падеж: {genitive}\n"
        message += f"   Текст запроса: {selection_text}\n"
        
        districts = regions_manager.get_districts_by_city(city)
        if districts:
            message += f"   Районов: <b>{len(districts)}</b>\n"
        message += "\n"
    
    message += f"\n📊 Всего: <b>{len(cities)}</b> городов/областей"
    
    await update.message.reply_text(message, parse_mode='HTML')

async def chat_member_handler(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Обработчик изменений статуса участников канала"""
    await track_channel_subscriptions(update, context)

async def new_invite_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Команда для создания новой одноразовой ссылки"""
    await generate_new_invite_link(update, context)

# ================= MAIN =================
def main():
    TOKEN = "6736837557:AAFW5l91KOfU_YMr6j8vXos-W82ptE-uer0"
    
    init_db()
    
    cities = regions_manager.get_all_cities()
    print(f"✅ Загружено {len(cities)} городов/областей из JSON")
    
    app = Application.builder().token(TOKEN).build()
    app.add_handler(CommandHandler("start", start))
    app.add_handler(CommandHandler("regions", show_regions))
    app.add_handler(CommandHandler("new_invite", new_invite_command))
    app.add_handler(CallbackQueryHandler(button_callback))
    app.add_handler(ChatMemberHandler(track_channel_subscriptions, ChatMemberHandler.CHAT_MEMBER))
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, handle_message))
    app.add_handler(MessageHandler(filters.CONTACT, handle_message))
    app.add_handler(MessageHandler(filters.PHOTO, handle_photo))

    print("\n🤖 Бот запущен с новой функцией поиска объявлений!")
    print("✅ Основные функции:")
    print("   📝 Публикация объявлений")
    print("   🔍 Поиск объявлений с фильтрами")
    print("   ⭐ VIP-публикации")
    print("   📱 Интеграция с Instagram и Facebook")
    print("\n✅ Фильтры поиска:")
    print("   1. Категория")
    print("   2. Тип недвижимости")
    print("   3. Город/Область")
    print("   4. Район")
    print("   5. Тип жилья")
    print("   6. Тип строения")
    print("   7. Количество комнат")
    print("   8. Этаж")
    
    app.run_polling()

if __name__ == "__main__":
    main()