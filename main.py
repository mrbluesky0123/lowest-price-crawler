import os
import sys
import logging
import yaml
from pathlib import Path
from apscheduler.schedulers.blocking import BlockingScheduler

from src.crawler import NaverRealEstateCrawler
from src.storage import PriceStorage, format_price
from src.notifier import TelegramNotifier

logging.basicConfig(
    level=logging.WARNING,
    format="%(asctime)s [%(levelname)s] %(message)s",
)
logger = logging.getLogger(__name__)

CONFIG_PATH = Path(__file__).parent / "config.yaml"


def load_config() -> dict:
    with open(CONFIG_PATH) as f:
        return yaml.safe_load(f)


def check_prices(config: dict, crawler: NaverRealEstateCrawler,
                 storage: PriceStorage, notifier: TelegramNotifier):
    """매물 조회 및 알림."""
    trade_type = config.get("trade_type", "A1")

    for cx in config.get("complexes", []):
        complex_no = cx.get("complexNo")
        complex_name = cx.get("name", "?")

        if not complex_no:
            logger.warning(f"{complex_name}: complexNo 미입력, 건너뜀")
            continue

        logger.info(f"{complex_name} ({complex_no}) 매물 조회 중...")

        area_min = cx.get("exclusiveAreaMin", 0)
        area_max = cx.get("exclusiveAreaMax", 999)
        try:
            articles = crawler.get_articles(
                complex_no, trade_type, size=30,
                exclusive_area_min=area_min, exclusive_area_max=area_max,
            )
        except Exception as e:
            logger.error(f"{complex_name} 매물 조회 실패: {e}")
            continue

        if not articles:
            logger.info(f"{complex_name}: 매물 없음")
            continue

        # DB 저장
        storage.save_articles(complex_no, articles)
        storage.save_snapshot(complex_no, complex_name, articles)

        # 매번 텔레그램 전송
        msg = notifier.format_new_articles(complex_name, articles)
        notifier.send(msg)


def cmd_run():
    """스케줄러로 주기적 시세 체크."""
    config = load_config()
    interval = config.get("check_interval", 3600)
    tg = config.get("telegram", {})
    bot_token = os.environ.get("TELEGRAM_BOT_TOKEN") or tg.get("bot_token", "")
    chat_id = os.environ.get("TELEGRAM_CHAT_ID") or tg.get("chat_id", "")

    crawler = NaverRealEstateCrawler()
    crawler.start()
    storage = PriceStorage(config.get("db_path", "data/prices.db"))
    notifier = TelegramNotifier(bot_token, chat_id)

    logger.info(f"시세 모니터링 시작 (주기: {interval}초)")
    check_prices(config, crawler, storage, notifier)

    scheduler = BlockingScheduler()
    scheduler.add_job(
        check_prices, "interval", seconds=interval,
        args=[config, crawler, storage, notifier],
    )

    try:
        scheduler.start()
    except (KeyboardInterrupt, SystemExit):
        logger.info("종료합니다.")
    finally:
        crawler.stop()
        storage.close()


def cmd_once():
    """한번만 실행."""
    config = load_config()
    tg = config.get("telegram", {})
    bot_token = os.environ.get("TELEGRAM_BOT_TOKEN") or tg.get("bot_token", "")
    chat_id = os.environ.get("TELEGRAM_CHAT_ID") or tg.get("chat_id", "")

    crawler = NaverRealEstateCrawler()
    crawler.start()
    storage = PriceStorage(config.get("db_path", "data/prices.db"))
    notifier = TelegramNotifier(bot_token, chat_id)

    try:
        check_prices(config, crawler, storage, notifier)
    finally:
        crawler.stop()
        storage.close()


def main():
    if len(sys.argv) < 2:
        print("사용법:")
        print("  uv run python main.py once  - 1회 실행")
        print("  uv run python main.py run   - 스케줄러 실행")
        sys.exit(1)

    cmd = sys.argv[1]
    if cmd == "once":
        cmd_once()
    elif cmd == "run":
        cmd_run()
    else:
        print(f"알 수 없는 명령: {cmd}")
        sys.exit(1)


if __name__ == "__main__":
    main()
