# Бот выгодных авиабилетов

Отдельная папка проекта в репозитории LaserCalc. Бот публикует найденные предложения в Telegram-канал.

## GitHub Actions secrets

Добавьте в Settings → Secrets and variables → Actions:

- `TP_TOKEN` — API token Travelpayouts
- `TG_TOKEN` — токен Telegram-бота от BotFather
- `TG_CHANNEL` — @username канала или chat ID; бот должен быть администратором с правом публикации
- `TP_MARKER` — партнёрский marker Travelpayouts (необязательно)
- `PEXELS_KEY` — API key Pexels для фотографий (необязательно)

## Запуск

Actions → flight-bot → Run workflow:
- `check` — проверка API и прав бота
- `test` — собрать варианты без публикации
- `post` — обычный запуск с публикацией не более одного поста

По расписанию запускается каждые 20 минут. Ограничение — до 5 публикаций в день, не чаще одной за 90 минут, в промежутке 09:00–21:59 по Москве.

Пока секреты не добавлены, автоматические запуски не смогут подключиться к API.
