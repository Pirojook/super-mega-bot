import requests
import base64
from pathlib import Path


class FacebookPublisher:
    def __init__(self, access_token, imgbb_api_key):
        """
        Публикатор фото в Facebook Page
        
        access_token - User Access Token (будет заменён на Page Access Token)
        imgbb_api_key - ключ для загрузки локальных изображений
        """
        self.access_token = access_token
        self.imgbb_api_key = imgbb_api_key
        self.base_url = "https://graph.facebook.com/v21.0"
        self.imgbb_url = "https://api.imgbb.com/1/upload"
        self.page_id = None
        
        self.setup()

    # ---------------- SETUP ----------------

    def setup(self):
        print("🔄 Получаем список страниц...")
        pages = self.get_user_pages()

        if not pages:
            print("❌ Страницы не найдены")
            return False

        # Показываем все доступные страницы
        print("\nДоступные страницы:")
        for i, p in enumerate(pages):
            print(f"{i+1}. {p['name']} (ID: {p['id']})")
        
        # Берём первую страницу (можешь выбрать нужную)
        page = pages[0]
        self.page_id = page["id"]
        
        # ВАЖНО: используем токен страницы, а не пользователя
        if "access_token" in page:
            self.access_token = page["access_token"]
            print(f"✅ Получен Page Access Token для: {page['name']}")
        else:
            print("⚠️ Page Access Token не найден в ответе")
            print("⚠️ Используется User Access Token (может не работать)")
        
        print(f"✅ Используем страницу: {page['name']} (ID: {self.page_id})")
        return True

    def get_user_pages(self):
        try:
            url = f"{self.base_url}/me/accounts"
            params = {"access_token": self.access_token}
            r = requests.get(url, params=params)
            data = r.json()

            if "data" in data:
                return data["data"]

            print("⚠️ Ответ API:", data)
            return []

        except Exception as e:
            print("❌ Ошибка получения страниц:", e)
            return []

    def check_token_permissions(self):
        """Проверяет разрешения текущего токена"""
        try:
            url = f"{self.base_url}/me/permissions"
            params = {"access_token": self.access_token}
            r = requests.get(url, params=params)
            data = r.json()
            
            print("\n🔑 Разрешения токена:")
            if "data" in data:
                for perm in data["data"]:
                    status = "✅" if perm["status"] == "granted" else "❌"
                    print(f"   {status} {perm['permission']}")
            else:
                print("   ⚠️ Не удалось получить разрешения")
            
            return data
        except Exception as e:
            print(f"❌ Ошибка проверки: {e}")
            return None

    # ---------------- IMGBB ----------------

    def upload_to_imgbb(self, file_path):
        try:
            file_path = Path(file_path)

            if not file_path.exists():
                print(f"❌ Файл не найден: {file_path}")
                return None

            print(f"📤 Загружаем в ImgBB: {file_path.name}")

            with open(file_path, "rb") as f:
                image_base64 = base64.b64encode(f.read()).decode("utf-8")

            payload = {
                "key": self.imgbb_api_key,
                "image": image_base64
            }

            r = requests.post(self.imgbb_url, data=payload)
            result = r.json()

            if result.get("success"):
                url = result["data"]["url"]
                print(f"✅ Загружено: {url}")
                return url

            print("❌ Ошибка ImgBB:", result)
            return None

        except Exception as e:
            print("❌ Ошибка загрузки:", e)
            return None

    # ---------------- PUBLISH (ОСНОВНОЙ МЕТОД) ----------------

    def publish_image(self, image_source, caption="", method="auto"):
        """
        image_source - путь к файлу или URL
        caption - текст поста
        method - "auto", "photos", "feed"
        
        auto - сначала пробует photos, потом feed
        photos - прямая загрузка фото (требует pages_manage_posts)
        feed - публикация через ссылку (базовые разрешения)
        """
        
        if method == "auto":
            # Сначала пробуем photos
            result = self.publish_via_photos(image_source, caption)
            if result["success"]:
                return result
            
            print("\n⚠️ /photos не сработал, пробуем /feed...")
            return self.publish_via_feed(image_source, caption)
        
        elif method == "photos":
            return self.publish_via_photos(image_source, caption)
        
        elif method == "feed":
            return self.publish_via_feed(image_source, caption)

    # ---------------- МЕТОД 1: PHOTOS (требует App Review) ----------------

    def publish_via_photos(self, image_source, caption=""):
        """
        Публикация через /photos endpoint
        Требует разрешение pages_manage_posts
        """

        if not self.page_id:
            return {"success": False, "error": "Page ID не найден"}

        try:
            # Определяем источник картинки
            if image_source.startswith("http"):
                image_url = image_source
                print(f"🌐 Используем URL: {image_url}")
            else:
                image_url = self.upload_to_imgbb(image_source)
                if not image_url:
                    return {"success": False, "error": "Не удалось загрузить изображение"}

            print("🚀 Публикуем через /photos...")

            url = f"{self.base_url}/{self.page_id}/photos"
            params = {
                "url": image_url,
                "caption": caption,
                "access_token": self.access_token
            }

            r = requests.post(url, params=params)
            data = r.json()

            if "id" in data:
                print(f"✅ Фото опубликовано! Post ID: {data['id']}")
                return {
                    "success": True,
                    "post_id": data["id"],
                    "image_url": image_url,
                    "method": "photos"
                }

            print("❌ Ошибка /photos:", data.get("error", {}).get("message", data))
            return {"success": False, "error": data}

        except Exception as e:
            return {"success": False, "error": str(e)}

    # ---------------- МЕТОД 2: FEED (работает БЕЗ App Review) ----------------

    def publish_via_feed(self, image_source, caption=""):
        """
        Публикация через /feed endpoint
        Работает с базовыми разрешениями, но картинка показывается как превью ссылки
        """
        
        if not self.page_id:
            return {"success": False, "error": "Page ID не найден"}

        try:
            # Загружаем изображение
            if image_source.startswith("http"):
                image_url = image_source
                print(f"🌐 Используем URL: {image_url}")
            else:
                image_url = self.upload_to_imgbb(image_source)
                if not image_url:
                    return {"success": False, "error": "Не удалось загрузить изображение"}

            print("🚀 Публикуем через /feed...")

            url = f"{self.base_url}/{self.page_id}/feed"
            params = {
                "message": caption,
                "link": image_url,
                "access_token": self.access_token
            }

            r = requests.post(url, params=params)
            data = r.json()

            if "id" in data:
                print(f"✅ Пост опубликован! Post ID: {data['id']}")
                print(f"ℹ️ Картинка показана как превью ссылки")
                return {
                    "success": True,
                    "post_id": data["id"],
                    "image_url": image_url,
                    "method": "feed"
                }

            print("❌ Ошибка /feed:", data.get("error", {}).get("message", data))
            return {"success": False, "error": data}

        except Exception as e:
            return {"success": False, "error": str(e)}


if __name__ == "__main__":

    ACCESS_TOKEN = "EAAKyArOotr8BQvJHIjhX6Rhwy1OiCekZAcNeJ5ZC1sXNZCzBNFxAjvP2pecSGMba5u5scqDinlI4Um8TrZBuQ0JygYlqwSDE0ZCwH1c6iZAMJHNqKrGXWd85jYVeSETIWETqVv9UPjjkYjguqzTZBfzglCruRqdc1c4vy70HTgAkfgAfaP51Gq8qtNw3sevEdb06GBYPPaaf5ZAd7dbHcFhQuchKLZCBYM5xauC9qqKyqa5ycHDWjXVAuWw3Ld4KCOGFDWaYcwx8BanZBAsT53Yw4x"
    IMGBB_API_KEY = "030553f8aae20adb0921f9630516a6cc"

    fb = FacebookPublisher(ACCESS_TOKEN, IMGBB_API_KEY)

    if fb.page_id:
        # Проверяем разрешения токена
        fb.check_token_permissions()
        
        photo_path = "D:\\ZiZu2\\0744fcb491094041b521656af88a8bc1.jpg"
        caption = "Тестовая публикация в Facebook 🚀"

        # ВАРИАНТ 1: Автоматический выбор метода (рекомендуется)
        result = fb.publish_image(photo_path, caption, method="auto")
        
        # ВАРИАНТ 2: Принудительно через /feed (без App Review)
        # result = fb.publish_image(photo_path, caption, method="feed")
        
        # ВАРИАНТ 3: Принудительно через /photos (требует pages_manage_posts)
        # result = fb.publish_image(photo_path, caption, method="photos")

        print("\n📊 Результат:", result)
    else:
        print("❌ Не удалось получить страницу")