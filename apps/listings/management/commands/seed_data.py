from django.core.management.base import BaseCommand

from apps.listings.models import Category

STARTER_CATEGORIES = [
    ("Электроника", "electronics"),
    ("Мебель", "furniture"),
    ("Услуги", "services"),
    ("Транспорт", "transport"),
    ("Жильё и аренда", "housing"),
    ("Отдам даром", "free"),
]


class Command(BaseCommand):
    help = "Идемпотентно заполняет стартовые категории LocalSpot"

    def handle(self, *args, **options):
        created_count = 0
        for name, slug in STARTER_CATEGORIES:
            _, created = Category.objects.get_or_create(
                slug=slug,
                defaults={"name": name},
            )
            created_count += int(created)

        self.stdout.write(
            self.style.SUCCESS(
                f"Категории синхронизированы (всего: {len(STARTER_CATEGORIES)}, "
                f"новых: {created_count})."
            )
        )
