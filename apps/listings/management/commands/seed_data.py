from django.core.management.base import BaseCommand

STARTER_CATEGORIES = [
    ("Электроника", "electronics"),
    ("Мебель", "furniture"),
    ("Услуги", "services"),
    ("Транспорт", "transport"),
    ("Жильё и аренда", "housing"),
    ("Отдам даром", "free"),
]


class Command(BaseCommand):
    help = "Заполняет стартовые категории LocalSpot"

    def handle(self, *args, **options):
        # запись в модель Category добавим позже
        self.stdout.write(f"Каркас seed_data готов ({len(STARTER_CATEGORIES)} категорий).")
