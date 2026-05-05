class MissingTokenError(Exception):
    """Отсутствует обязательная переменная окружения."""


class ApiResponseError(Exception):
    """Ошибка при получении ответа от API."""


class UnexpectedStatusError(Exception):
    """Неожиданный статус домашней работы."""
