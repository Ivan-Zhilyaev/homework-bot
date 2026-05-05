class MissingTokenError(Exception):
    """Отсутствует обязательная переменная окружения."""

    pass


class ApiResponseError(Exception):
    """Ошибка при получении ответа от API."""

    pass


class UnexpectedStatusError(Exception):
    """Неожиданный статус домашней работы."""

    pass
