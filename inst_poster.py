import requests
import time
import base64
from pathlib import Path

class InstagramPublisher:
    def __init__(self, access_token, imgbb_api_key):
        """
        Инициализация публикатора Instagram с поддержкой ImgBB
        
        Args:
            access_token: Токен доступа Facebook/Instagram Graph API
            imgbb_api_key: API ключ ImgBB для загрузки изображений
        """
        self.access_token = access_token
        self.imgbb_api_key = imgbb_api_key
        self.base_url = "https://graph.facebook.com/v18.0"
        self.imgbb_url = "https://api.imgbb.com/1/upload"
        self.instagram_account_id = None
        
        # Автоматически получаем Instagram Account ID
        self.setup()
    
    def setup(self):
        """Автоматическая настройка и получение Instagram Account ID"""
        print("🔄 Настройка соединения...")
        
        # Получаем список страниц пользователя
        pages = self.get_user_pages()
        if not pages:
            print("❌ Не найдено Facebook страниц")
            return False
        
        # Ищем Instagram аккаунт
        for page in pages:
            ig_id = self.get_instagram_id_from_page(page['id'])
            if ig_id:
                self.instagram_account_id = ig_id
                print(f"✅ Подключен к Instagram Account ID: {ig_id}")
                return True
        
        print("❌ Instagram бизнес-аккаунт не найден")
        print("Убедитесь что:")
        print("1. У вас Instagram БИЗНЕС-аккаунт")
        print("2. Он подключен к Facebook странице")
        return False
    
    def get_user_pages(self):
        """Получает список Facebook страниц пользователя"""
        try:
            url = f"{self.base_url}/me/accounts"
            params = {'access_token': self.access_token}
            response = requests.get(url, params=params)
            data = response.json()
            
            if 'data' in data and len(data['data']) > 0:
                print(f"📄 Найдено страниц: {len(data['data'])}")
                for page in data['data']:
                    print(f"   - {page['name']} (ID: {page['id']})")
                return data['data']
            else:
                print("⚠️  Страницы не найдены")
                return []
        except Exception as e:
            print(f"❌ Ошибка получения страниц: {e}")
            return []
    
    def get_instagram_id_from_page(self, page_id):
        """Получает Instagram Account ID из Facebook страницы"""
        try:
            url = f"{self.base_url}/{page_id}"
            params = {
                'fields': 'instagram_business_account',
                'access_token': self.access_token
            }
            response = requests.get(url, params=params)
            data = response.json()
            
            if 'instagram_business_account' in data:
                return data['instagram_business_account']['id']
            return None
        except:
            return None
    
    def upload_to_imgbb(self, file_path):
        """
        Загружает локальный файл на ImgBB и возвращает публичный URL
        
        Args:
            file_path: Путь к локальному файлу изображения
        
        Returns:
            str: URL загруженного изображения или None при ошибке
        """
        try:
            file_path = Path(file_path)
            
            if not file_path.exists():
                print(f"❌ Файл не найден: {file_path}")
                return None
            
            print(f"📤 Загружаем файл на ImgBB: {file_path.name}")
            
            # Читаем файл и конвертируем в base64
            with open(file_path, 'rb') as file:
                image_data = base64.b64encode(file.read()).decode('utf-8')
            
            # Отправляем на ImgBB
            payload = {
                'key': self.imgbb_api_key,
                'image': image_data
            }
            
            response = requests.post(self.imgbb_url, data=payload)
            result = response.json()
            
            if result.get('success'):
                url = result['data']['url']
                print(f"✅ Файл загружен на ImgBB: {url}")
                return url
            else:
                print(f"❌ Ошибка загрузки на ImgBB: {result.get('error', {}).get('message', 'Unknown error')}")
                return None
                
        except Exception as e:
            print(f"❌ Ошибка при загрузке файла: {e}")
            return None
    
    def publish_image(self, image_source, caption=""):
        """
        Публикует пост с изображением
        
        Args:
            image_source: Путь к локальному файлу или URL изображения
            caption: Текст поста
        
        Returns:
            dict: Результат публикации
        """
        if not self.instagram_account_id:
            return {'success': False, 'error': 'Instagram аккаунт не настроен'}
        
        try:
            # Определяем, это локальный файл или URL
            if image_source.startswith('http://') or image_source.startswith('https://'):
                image_url = image_source
                print(f"📸 Используем URL изображения: {image_url}")
            else:
                # Это локальный файл - загружаем на ImgBB
                image_url = self.upload_to_imgbb(image_source)
                if not image_url:
                    return {'success': False, 'error': 'Не удалось загрузить изображение на ImgBB'}
            
            # Шаг 1: Создаем контейнер медиа
            container_url = f"{self.base_url}/{self.instagram_account_id}/media"
            container_params = {
                'image_url': image_url,
                'caption': caption,
                'access_token': self.access_token
            }
            
            print("🔄 Создаем контейнер медиа...")
            container_response = requests.post(container_url, params=container_params)
            container_data = container_response.json()
            
            if 'id' not in container_data:
                return {'success': False, 'error': container_data}
            
            creation_id = container_data['id']
            print(f"✅ Контейнер создан: {creation_id}")
            
            # Шаг 2: Публикуем контейнер
            publish_url = f"{self.base_url}/{self.instagram_account_id}/media_publish"
            publish_params = {
                'creation_id': creation_id,
                'access_token': self.access_token
            }
            
            # Задержка для обработки медиа
            print("⏳ Ожидание обработки изображения...")
            time.sleep(3)
            
            print("🚀 Публикуем пост...")
            publish_response = requests.post(publish_url, params=publish_params)
            publish_data = publish_response.json()
            
            if 'id' in publish_data:
                print(f"✅ Пост успешно опубликован! ID: {publish_data['id']}")
                return {
                    'success': True,
                    'post_id': publish_data['id'],
                    'image_url': image_url,
                    'message': 'Пост успешно опубликован!'
                }
            else:
                return {'success': False, 'error': publish_data}
                
        except Exception as e:
            return {'success': False, 'error': str(e)}
    
    def publish_video(self, video_url, caption=""):
        """
        Публикует пост с видео по URL
        Примечание: ImgBB поддерживает только изображения, для видео используйте прямой URL
        
        Args:
            video_url: Прямая ссылка на видео (должна быть публично доступна)
            caption: Текст поста
        
        Returns:
            dict: Результат публикации
        """
        if not self.instagram_account_id:
            return {'success': False, 'error': 'Instagram аккаунт не настроен'}
        
        try:
            print(f"🎥 Публикуем видео: {video_url}")
            
            # Создаем контейнер для видео
            container_url = f"{self.base_url}/{self.instagram_account_id}/media"
            container_params = {
                'media_type': 'VIDEO',
                'video_url': video_url,
                'caption': caption,
                'access_token': self.access_token
            }
            
            print("🔄 Создаем контейнер для видео...")
            container_response = requests.post(container_url, params=container_params)
            container_data = container_response.json()
            
            if 'id' not in container_data:
                return {'success': False, 'error': container_data}
            
            creation_id = container_data['id']
            print(f"✅ Контейнер создан: {creation_id}")
            
            # Ждем пока видео обработается
            print("⏳ Ожидание обработки видео (это может занять до 30 секунд)...")
            time.sleep(20)
            
            # Публикуем
            publish_url = f"{self.base_url}/{self.instagram_account_id}/media_publish"
            publish_params = {
                'creation_id': creation_id,
                'access_token': self.access_token
            }
            
            print("🚀 Публикуем видео...")
            publish_response = requests.post(publish_url, params=publish_params)
            publish_data = publish_response.json()
            
            if 'id' in publish_data:
                print(f"✅ Видео успешно опубликовано! ID: {publish_data['id']}")
                return {
                    'success': True,
                    'post_id': publish_data['id'],
                    'message': 'Видео успешно опубликовано!'
                }
            else:
                return {'success': False, 'error': publish_data}
                
        except Exception as e:
            return {'success': False, 'error': str(e)}


# Пример использования
if __name__ == "__main__":

    # Вставьте ваши токены
    ACCESS_TOKEN = "EAAUBwVJFwUkBQsURnZCfHtYzpa8QtOgsVhMgAlUISWFZAZAHiGrrCEIw9wZC71e0pKOvDd8F5d4sPlZBBxqEqZAjJaybdsjTsb4boKoLeloDZB5SioLS9Y830xZAoPBfKjYy9zZA7PwDeo7ZBN45MC8VSgO6qZBeEw1IpceNnbgQmsAp4rwvaqOLZAkFz5gichOv0hhbgh7QzbvK9xo4ZBsq3m7tMAZBV6ic29AvjcftscXNMogTG2gZBoaXrSvnhFcCGdhaZCSnyybiEizSyb1Yz7i7PgfqQAZDZD"
    IMGBB_API_KEY = "030553f8aae20adb0921f9630516a6cc"  # Получите на https://api.imgbb.com/
    
    # Создаем публикатор
    publisher = InstagramPublisher(ACCESS_TOKEN, IMGBB_API_KEY)
    
    # Проверяем что всё настроено
    if publisher.instagram_account_id:
        
        # ВАРИАНТ 1: Публикуем ЛОКАЛЬНЫЙ файл (автоматически загрузится на ImgBB)
        local_image = "D:\\ZiZu2\\photos\\1274853032\\a50efc441d114dcab9e98b94871a745e.jpg"  # Укажите путь к вашему файлу
        caption = "Тестовый пост с локального файла"
        
        result = publisher.publish_image(local_image, caption)
        print("\n" + "=" * 60)
        print("📊 РЕЗУЛЬТАТ:")
        print(result)
        print("=" * 60)
        
        # ВАРИАНТ 2: Публикуем по прямому URL (без загрузки на ImgBB)
        # image_url = "https://example.com/image.jpg"
        # result = publisher.publish_image(image_url, "Пост по URL!")
        
        # ВАРИАНТ 3: Видео (только по URL, ImgBB не поддерживает видео)
        # video_url = "https://example.com/video.mp4"
        # result = publisher.publish_video(video_url, "Видео пост! 🎬")
    else:
        print("\n❌ Не удалось настроить подключение к Instagram")
        print("Проверьте требования выше")