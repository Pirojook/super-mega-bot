import json
import os
from typing import Dict, List, Optional
import logging


class RodMan:
    def __init__(self, json_file_path='regions.json'):
        # Загружаем данные для получения всех городов
        with open(json_file_path, 'r', encoding='utf-8') as f:
            self.regions_data = json.load(f)
        
        # Словари для родительного падежа (расширенный)
        self.genitive_cases = {
            'ru': {
                'Ташкент': 'Ташкента',
                'Ташкентская область': 'Ташкентской области',
                'Андижанская область': 'Андижанской области',
                'Бухарская область': 'Бухарской области',
                'Ферганская область': 'Ферганской области',
                'Джизакская область': 'Джизакской области',
                'Хорезмская область': 'Хорезмской области',
                'Наманганская область': 'Наманганской области',
                'Навоийская область': 'Навоийской области',
                'Кашкадарьинская область': 'Кашкадарьинской области',
                'Сырдарьинская область': 'Сырдарьинской области',
                'Сурхандарьинская область': 'Сурхандарьинской области',
                'Самаркандская область': 'Самаркандской области',
                'Самаркандская': 'Самаркандской области',
                'Бухарская': 'Бухарской области',
                'Ферганская': 'Ферганской области',
                'Кашкадарьинская': 'Кашкадарьинской области',
                'Андижанская': 'Андижанской области',
                'Наманганская': 'Наманганской области',
                'Сурхандарьинская': 'Сурхандарьинской области',
                'Хорезмская': 'Хорезмской области',
                'Джизакская': 'Джизакской области',
                'Навоийская': 'Навоийской области',
                'Сырдарьинская': 'Сырдарьинской области',
                'Республика Каракалпакстан': 'Республики Каракалпакстан',
                'Каракалпакстан': 'Каракалпакстана',
                'Р. Каракалпакстан': 'Республики Каракалпакстан',
            },
            'uz': {
                'Ташкент': 'Тошкентнинг',
                'Ташкентская область': 'Тошкент вилоятининг',
                'Андижанская область': 'Андижон вилоятининг',
                'Бухарская область': 'Бухоро вилоятининг',
                'Ферганская область': 'Фарғона вилоятининг',
                'Джизакская область': 'Жиззах вилоятининг',
                'Хорезмская область': 'Хоразм вилоятининг',
                'Наманганская область': 'Наманган вилоятининг',
                'Навоийская область': 'Навоий вилоятининг',
                'Кашкадарьинская область': 'Қашқадарё вилоятининг',
                'Сырдарьинская область': 'Сирдарё вилоятининг',
                'Сурхандарьинская область': 'Сурхондарё вилоятининг',
                'Самаркандская область': 'Самарқанд вилоятининг',
                'Самаркандская': 'Самарқанд вилоятининг',
                'Бухарская': 'Бухоро вилоятининг',
                'Ферганская': 'Фарғона вилоятининг',
                'Кашкадарьинская': 'Қашқадарё вилоятининг',
                'Андижанская': 'Андижон вилоятининг',
                'Наманганская': 'Наманган вилоятининг',
                'Сурхандарьинская': 'Сурхондарё вилоятининг',
                'Хорезмская': 'Хоразм вилоятининг',
                'Джизакская': 'Жиззах вилоятининг',
                'Навоийская': 'Навоий вилоятининг',
                'Сырдарьинская': 'Сирдарё вилоятининг',
                'Республика Каракалпакстан': 'Қорақалпоғистон Республикасининг',
                'Каракалпакстан': 'Қорақалпоғистоннинг',
                'Р. Каракалпакстан': 'Қорақалпоғистон Республикасининг',
            }
        }
    
    def get_genitive_case(self, city_name: str, lang: str = 'ru') -> str:
        """Получить название города/области в родительном падеже"""
        return self.genitive_cases.get(lang, {}).get(city_name, city_name)


class RegionsManager:
    def __init__(self, json_file_path: str = "regions.json"):
        self.json_file_path = json_file_path
        self.data = self.load_data()
        self.config = self.data.get("config", {})
        
        # Инициализируем менеджер родительных падежей
        self.rod_man = RodMan(json_file_path)
    
    def load_data(self) -> Dict:
        try:
            if not os.path.exists(self.json_file_path):
                logging.error(f"Файл регионов не найден: {self.json_file_path}")
                return {"config": {}, "Cities": {}}
            
            with open(self.json_file_path, 'r', encoding='utf-8') as f:
                data = json.load(f)
            
            logging.info(f"Данные регионов загружены из {self.json_file_path}")
            return data
            
        except Exception as e:
            logging.error(f"Ошибка при загрузке данных регионов: {e}")
            return {"config": {}, "Cities": {}}
    
    def get_config(self) -> Dict:
        return self.config
    
    def get_default_cities_per_row(self) -> int:
        return self.config.get("default_cities_per_row", 2)
    
    def get_default_districts_per_row(self) -> int:
        return self.config.get("default_districts_per_row", 2)
    
    def get_city_rows_config(self, city_name: str) -> Optional[List[int]]:
        """Получение конфигурации рядов для конкретного города"""
        city_data = self.data.get("Cities", {}).get(city_name)
        if city_data and "rows_config" in city_data:
            return city_data["rows_config"]
        return None
    
    def get_all_cities(self) -> List[str]:
        cities = list(self.data.get("Cities", {}).keys())
        
        sorted_cities = []
        preferred_order = [
            "Ташкент",
            "Ташкентская область",
            "Самаркандская",
            "Бухарская",
            "Ферганская",
            "Кашкадарьинская",
            "Андижанская",
            "Наманганская",
            "Сурхандарьинская",
            "Р. Каракалпакстан",
            "Хорезмская",
            "Джизакская",
            "Навоийская",
            "Сырдарьинская"
        ]
        
        for city in preferred_order:
            if city in cities:
                sorted_cities.append(city)
        
        for city in cities:
            if city not in sorted_cities:
                sorted_cities.append(city)
        
        return sorted_cities
    
    def get_districts_by_city(self, city_name: str) -> List[str]:
        """Получение списка районов для города/области БЕЗ сортировки"""
        city_data = self.data.get("Cities", {}).get(city_name)
        if city_data and "districts" in city_data:
            # Возвращаем районы в том порядке, в котором они указаны в JSON
            return city_data["districts"]
        return []
    
    def is_valid_city(self, city_name: str) -> bool:
        return city_name in self.data.get("Cities", {})
    
    def is_valid_district(self, city_name: str, district_name: str) -> bool:
        if not self.is_valid_city(city_name):
            return False
        
        districts = self.get_districts_by_city(city_name)
        return district_name in districts
    
    def get_city_by_district(self, district_name: str) -> Optional[str]:
        for city_name, city_data in self.data.get("Cities", {}).items():
            districts = city_data.get("districts", [])
            if district_name in districts:
                return city_name
        return None
    
    def get_genitive_case(self, city_name: str, lang: str = 'ru') -> str:
        """Получить название города/области в родительном падеже"""
        return self.rod_man.get_genitive_case(city_name, lang)
    
    def get_region_selection_text(self, city_name: str, lang: str = 'ru') -> str:

    
        if city_name == "Ташкент" or city_name == "Toshkent":
            # Это город Ташкент
            genitive = self.get_genitive_case(city_name, lang)
            if lang == 'ru':
                return f"Выберите район города {genitive}:"
            else:
                return f"{genitive} туманини танланг:"
        else:
            # Это область или любой другой регион
            genitive = self.get_genitive_case(city_name, lang)
            if lang == 'ru':
                return f"Выберите район {genitive}:"
            else:
                return f"{genitive} туманини танланг:"

# Создаем глобальный экземпляр менеджера регионов
regions_manager = RegionsManager()


# Вспомогательные функции для работы с регионами
def get_cities_for_keyboard() -> List[List[str]]:
    """Формирует список городов для клавиатуры"""
    cities = regions_manager.get_all_cities()
    columns = regions_manager.get_default_cities_per_row()
    keyboard = []
    
    for i in range(0, len(cities), columns):
        row = cities[i:i + columns]
        keyboard.append(row)
    
    return keyboard


def get_districts_for_keyboard(city_name: str) -> List[List[str]]:
    """
    Формирует список районов для клавиатуры с индивидуальной конфигурацией рядов
    """
    districts = regions_manager.get_districts_by_city(city_name)
    rows_config = regions_manager.get_city_rows_config(city_name)
    
    keyboard = []
    
    if not rows_config:
        # Используем настройку по умолчанию
        columns = regions_manager.get_default_districts_per_row()
        for i in range(0, len(districts), columns):
            row = districts[i:i + columns]
            keyboard.append(row)
    else:
        # Используем индивидуальную конфигурацию рядов
        district_index = 0
        for row_size in rows_config:
            if district_index >= len(districts):
                break
            
            # Создаем ряд с заданным количеством кнопок
            row = districts[district_index:district_index + row_size]
            if row:  # Добавляем только непустые ряды
                keyboard.append(row)
            
            district_index += row_size
        
        # Если остались нераспределенные районы, добавляем их с настройкой по умолчанию
        if district_index < len(districts):
            remaining_districts = districts[district_index:]
            columns = regions_manager.get_default_districts_per_row()
            for i in range(0, len(remaining_districts), columns):
                row = remaining_districts[i:i + columns]
                keyboard.append(row)
    
    return keyboard


# Тестирование
if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    
    manager = RegionsManager()
    
    print("=" * 60)
    print("📊 ТЕСТИРОВАНИЕ МЕНЕДЖЕРА РЕГИОНОВ")
    print("=" * 60)
    
    print("\n📌 Конфигурация по умолчанию:")
    print(f"  • Городов в строке: {manager.get_default_cities_per_row()}")
    print(f"  • Районов в строке: {manager.get_default_districts_per_row()}")
    
    print("\n📌 Все города/области:")
    cities = manager.get_all_cities()
    for i, city in enumerate(cities, 1):
        print(f"  {i:2}. {city}")
    
    print("\n📌 Тест родительного падежа:")
    test_cases = [
        'Ташкент',
        'Ташкентская область',
        'Бухарская область',
        'Самаркандская область',
        'Республика Каракалпакстан',
        'Р. Каракалпакстан',
        'Наманганская область',
        'Ферганская область',
        'Хорезмская область'
    ]
    
    for city in test_cases:
        if city in cities:
            ru_text = manager.get_region_selection_text(city, 'ru')
            uz_text = manager.get_region_selection_text(city, 'uz')
            print(f"\n  • {city}:")
            print(f"    RU: {ru_text}")
            print(f"    UZ: {uz_text}")
        else:
            print(f"\n  • {city} - НЕ НАЙДЕН в списке городов!")
    
    print("\n📌 Тест порядка районов для Каракалпакстана:")
    districts = manager.get_districts_by_city("Р. Каракалпакстан")
    if districts:
        print(f"  • Всего районов: {len(districts)}")
        print(f"  • Порядок (первые 10): {districts[:10]}")
    else:
        print("  • Районы не найдены")
    
    print("\n📌 Тест порядка районов для Ташкента:")
    districts = manager.get_districts_by_city("Ташкент")
    if districts:
        print(f"  • Всего районов: {len(districts)}")
        print(f"  • Порядок (первые 10): {districts[:10]}")
    else:
        print("  • Районы не найдены")
    
    print("\n" + "=" * 60)
    print("✅ ТЕСТИРОВАНИЕ ЗАВЕРШЕНО")
    print("=" * 60)