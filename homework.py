import logging
import os
import sys
import time
from http import HTTPStatus

import requests
from dotenv import load_dotenv
from telebot import TeleBot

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

logging.basicConfig(
    format='%(asctime)s [%(levelname)s] %(message)s',
    level=logging.DEBUG,
    handlers=[logging.StreamHandler(sys.stdout)],
)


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
            f'Отсутствует обязательная переменная окружения: '
            f'{", ".join(missing_tokens)}. '
            f'Программа принудительно остановлена.'
        )
        raise MissingTokenError(message)


def send_message(bot, message):
    """Отправляет сообщение в Telegram-чат."""
    try:
        bot.send_message(chat_id=TELEGRAM_CHAT_ID, text=message)
        logging.debug(f'Бот отправил сообщение: "{message}"')
    except Exception as error:
        raise ConnectionError(
            f'Сбой при отправке сообщения в Telegram: {error}'
        )


def get_api_answer(timestamp):
    """Делает запрос к API и возвращает ответ в виде словаря."""
    payload = {'from_date': timestamp}
    try:
        response = requests.get(ENDPOINT, headers=HEADERS, params=payload)
    except Exception as error:
        raise ConnectionError(
            f'Ошибка при запросе к эндпоинту {ENDPOINT}: {error}'
        )
    if response.status_code != HTTPStatus.OK:
        raise ApiResponseError(
            f'Эндпоинт {ENDPOINT} недоступен. '
            f'Код ответа API: {response.status_code}'
        )
    return response.json()


def check_response(response):
    """Проверяет ответ API на соответствие документации."""
    if not isinstance(response, dict):
        raise TypeError('Ответ API не является словарем')
    if 'homeworks' not in response:
        raise KeyError('В ответе API отсутствует ключ "homeworks"')
    homeworks = response['homeworks']
    if not isinstance(homeworks, list):
        raise TypeError('Значение ключа "homeworks" не является списком')
    return homeworks


def parse_status(homework):
    """Извлекает статус и формирует сообщение для отправки."""
    if 'homework_name' not in homework:
        raise KeyError(
            'В информации о домашней работе '
            'отсутствует ключ "homework_name"'
        )
    homework_name = homework['homework_name']
    status = homework.get('status')
    if status not in HOMEWORK_VERDICTS:
        raise UnexpectedStatusError(
            f'Неожиданный статус домашней работы: {status}'
        )
    verdict = HOMEWORK_VERDICTS[status]
    return (
        f'Изменился статус проверки работы '
        f'"{homework_name}". {verdict}'
    )


def check_updates(bot, timestamp, last_error_message):
    """Проверяет обновления статусов и отправляет уведомления."""
    try:
        response = get_api_answer(timestamp)
        homeworks = check_response(response)
        if homeworks:
            for homework in homeworks:
                message = parse_status(homework)
                send_message(bot, message)
                logging.debug(
                    'Отправлено сообщение об изменении статуса'
                )
        else:
            logging.debug('В ответе API нет новых статусов')
        if 'current_date' in response:
            timestamp = response['current_date']
        last_error_message = None
    except Exception as error:
        error_message = f'Сбой в работе программы: {error}'
        logging.error(error_message)
        if error_message != last_error_message:
            try:
                send_message(bot, error_message)
                last_error_message = error_message
            except Exception:
                logging.error(
                    'Не удалось отправить сообщение об ошибке в Telegram'
                )
    return timestamp, last_error_message


def main():
    """Основная логика работы бота."""
    try:
        check_tokens()
    except MissingTokenError as error:
        logging.critical(error)
        sys.exit(1)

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
    main()
