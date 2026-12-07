ASK_CODE = (
    "Привет! Чтобы начать, отправьте код приглашения "
    "или откройте ссылку-приглашение от родителей."
)
INVALID_CODE = "Код не подошёл. Проверьте его и попробуйте ещё раз."
RATE_LIMITED = "Слишком много попыток. Попробуйте через час."
ALREADY_BOUND = "Этот Telegram-аккаунт уже привязан к другому пользователю."
INVALID_LINK = "Ссылка не подошла или устарела. Создайте новую в панели."
THROTTLED = "Слишком часто. Подождите немного."
WELCOME = "Готово, {name}! Вы вошли как {role}."
LINKED = "Telegram привязан, {name}! Вы вошли как {role}."
ROLE_NAMES = {
    "owner": "владелец семьи",
    "parent": "родитель",
    "child": "ребёнок",
}

WEEK_TITLE = "Задания на неделю — сделано {done} из {total}"
WEEK_EMPTY = "На эту неделю заданий пока нет."
SUBJECT_TITLE = "{name}: сделано {done} из {total}"
BACK_TO_WEEK = "← К списку недели"
BACK_TO_SUBJECT = "← К предмету"
TASK_STATE = {
    "todo": "",
    "checking": "⏳ проверяем",
    "done": "⭐ верно",
    "not_done": "✖ не получилось",
}
CARRIED_MARK = "↪ перенесено"
SUBMIT_BUTTON = "Сдать"
SUBMIT_VOICE_BUTTON = "Записать пересказ"
HINT_MORE = "Ещё подсказка"
TASK_RESULT_DONE = "⭐ Верно!"
TASK_RESULT_NOT_DONE = "Не получилось. Задача закрыта."
TASK_CHECKING = "Работа отправлена, мы проверяем."
SUBMIT_PROMPT = (
    "Пришли фото решения (можно несколько), потом нажми «Готово». "
    "В кадре должен быть только лист, номер задачи — в кружочке."
)
SUBMIT_VOICE_PROMPT = "Запиши голосовое сообщение с пересказом и отправь его сюда."
SUBMIT_FILES = "Принято: {count}. Ещё фото или «Готово»."
SUBMIT_NO_FILES = "Сначала пришли хотя бы одно фото."
SUBMIT_DONE_BUTTON = "Готово"
SUBMIT_ADD_BUTTON = "Добавить задачу"
SUBMIT_CANCEL_BUTTON = "Отмена"
SUBMIT_CANCELLED = "Отменено."
SUBMIT_PICK = "Выбери задачи на этом листе:"
SUBMIT_SELECTED = "Выбрано задач: {count}."
SUBMIT_SENT = "Отправлено! Проверяем."
SUBMIT_WRONG_KIND = "Для этой задачи нужно {kind}."
KIND_NAMES = {"photo": "фото", "voice": "голосовое сообщение"}
NO_ACTIVE_SUBMIT = "Сначала открой задачу и нажми «Сдать»."
FILE_TOO_BIG = "Файл не подошёл: слишком большой или не тот формат."
PARENT_HELP = (
    "Здесь придут уведомления: черновик недели, сданные работы. "
    "Команда /review покажет работы, которые ждут проверки.\nПанель: {url}"
)
REVIEW_EMPTY = "Нечего проверять."
REVIEW_ITEM = "{child}: {subject} — {title}\nОтвет эталона: {answer}\n{ai}"
REVIEW_AI = "ИИ: {result}{confidence}{where}"
REVIEW_AI_NONE = "ИИ не проверял эту работу."
REVIEW_RESULTS = {
    "correct": "верно",
    "incorrect": "неверно",
    "unreadable": "не разобрал",
    "needs_parent": "нужен твой взгляд",
}
REVIEW_DONE_BUTTON = "Сделано"
REVIEW_NOT_DONE_BUTTON = "Не сделано"
REVIEW_OPEN_PANEL = "Открыть в панели"
REVIEW_CONFIRMED = "Готово, результаты отправлены."
REVIEW_NOTHING_TO_CONFIRM = "Здесь уже всё проверено."
REVIEW_DECIDED = "Записано: {result}."
REVIEW_PHOTO_CAPTION = "Фото решения"
