import logging
import os
import sys
import time
from http import HTTPStatus

import requests
from dotenv import load_dotenv
from telebot import TeleBot, apihelper

from exceptions import (
    ApiResponseError,
    MissingTokenError,
    UnexpectedStatusError,
)

load_dotenv()

PRACTICUM_TOKEN = os.getenv('PRACTICUM_TOKEN')
TELEGRAM_TOKEN = os.getenv('TELEGRAM_TOKEN')
TELEGRAM_CHAT_ID = os.getenv('TELEGRAM_CHAT_ID')

RETRY_PERIOD = 600
ENDPOINT = 'https://practicum.yandex.ru/api/user_api/homework_statuses/'
HEADERS = {'Authorization': f'OAuth {PRACTICUM_TOKEN}'}

HOMEWORK_VERDICTS = {
    'approved': 'Работа проверена: ревьюеру всё понравилось. Ура!',
    'reviewing': 'Работа взята на проверку ревьюером.',
    'rejected': 'Работа проверена: у ревьюера есть замечания.',
}


def check_tokens():
    """Проверяет доступность всех обязательных переменных окружения."""
    tokens = {
        'PRACTICUM_TOKEN': PRACTICUM_TOKEN,
        'TELEGRAM_TOKEN': TELEGRAM_TOKEN,
        'TELEGRAM_CHAT_ID': TELEGRAM_CHAT_ID,
    }
    missing_tokens = [
        name for name, value in tokens.items() if not value
    ]
    if missing_tokens:
        message = (
            'Отсутствует обязательная переменная окружения: '
            f'{", ".join(missing_tokens)}. '
            'Программа принудительно остановлена.'
        )
        logging.critical(message)
        raise MissingTokenError(message)


def send_message(bot, message):
    """Отправляет сообщение в Telegram-чат."""
    logging.debug(f'Начало отправки сообщения в Telegram: "{message}"')
    try:
        bot.send_message(chat_id=TELEGRAM_CHAT_ID, text=message)
        logging.debug(f'Бот отправил сообщение: "{message}"')
        return True
    except (apihelper.ApiException, requests.RequestException) as error:
        logging.error(
            f'Сбой при отправке сообщения в Telegram: {error}'
        )
        return False


def get_api_answer(timestamp):
    """Делает запрос к API и возвращает ответ в виде словаря."""
    payload = {'from_date': timestamp}
    request_params = {
        'url': ENDPOINT,
        'headers': HEADERS,
        'params': payload,
    }
    logging.debug(
        'Начало запроса к API: '
        f'url={request_params["url"]}, '
        f'headers={request_params["headers"]}, '
        f'params={request_params["params"]}'
    )
    try:
        response = requests.get(**request_params)
    except requests.RequestException as error:
        raise ConnectionError(
            f'Ошибка при запросе к эндпоинту {ENDPOINT}: {error}'
        )
    if response.status_code != HTTPStatus.OK:
        raise ApiResponseError(
            f'Эндпоинт {ENDPOINT} вернул неожиданный статус. '
            f'Код ответа API: {response.status_code}'
        )
    return response.json()


def check_response(response):
    """Проверяет ответ API на соответствие документации."""
    if not isinstance(response, dict):
        raise TypeError(
            'Ответ API не является словарем. '
            f'Получен тип: {type(response)}'
        )
    if 'homeworks' not in response:
        raise KeyError('В ответе API отсутствует ключ "homeworks"')
    homeworks = response['homeworks']
    if not isinstance(homeworks, list):
        raise TypeError(
            'Значение ключа "homeworks" не является списком. '
            f'Получен тип: {type(homeworks)}'
        )
    if 'current_date' not in response:
        logging.debug('В ответе API отсутствует ключ "current_date"')
    return homeworks


def parse_status(homework):
    """Извлекает статус и формирует сообщение для отправки."""
    if not isinstance(homework, dict):
        raise TypeError(
            'Информация о домашней работе не является словарем. '
            f'Получен тип: {type(homework)}'
        )
    if 'homework_name' not in homework:
        raise KeyError(
            'В информации о домашней работе '
            'отсутствует ключ "homework_name"'
        )
    if 'status' not in homework:
        raise KeyError(
            'В информации о домашней работе '
            'отсутствует ключ "status"'
        )
    homework_name = homework['homework_name']
    status = homework['status']
    if status not in HOMEWORK_VERDICTS:
        raise UnexpectedStatusError(
            f'Неожиданный статус домашней работы: {status}'
        )
    verdict = HOMEWORK_VERDICTS[status]
    return (
        'Изменился статус проверки работы '
        f'"{homework_name}". {verdict}'
    )


def check_updates(bot, timestamp, last_error_message):
    """Проверяет обновления статусов и отправляет уведомления."""
    try:
        response = get_api_answer(timestamp)
        homeworks = check_response(response)
        all_messages_sent = True
        if homeworks:
            for homework in homeworks:
                message = parse_status(homework)
                if not send_message(bot, message):
                    all_messages_sent = False
        else:
            logging.debug('В ответе API нет новых статусов')
        if all_messages_sent:
            timestamp = response.get('current_date', timestamp)
        last_error_message = None
    except Exception as error:
        error_message = f'Сбой в работе программы: {error}'
        logging.error(error_message)
        if error_message != last_error_message:
            send_message(bot, error_message)
            last_error_message = error_message
    return timestamp, last_error_message


def main():
    """Основная логика работы бота."""
    check_tokens()

    bot = TeleBot(token=TELEGRAM_TOKEN)
    timestamp = int(time.time())
    last_error_message = None

    logging.debug('Бот запущен')

    while True:
        timestamp, last_error_message = check_updates(
            bot, timestamp, last_error_message
        )
        time.sleep(RETRY_PERIOD)


if __name__ == '__main__':
    logging.basicConfig(
        format='%(asctime)s [%(levelname)s] %(message)s',
        level=logging.DEBUG,
        handlers=[logging.StreamHandler(sys.stdout)],
    )
    logging.getLogger('urllib3').setLevel(logging.WARNING)
    logging.getLogger('requests').setLevel(logging.WARNING)

    try:
        main()
    except MissingTokenError as error:
        logging.critical(error)
        sys.exit(1)
