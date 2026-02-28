import logging
import requests

from src.storage import format_price

logger = logging.getLogger(__name__)


class TelegramNotifier:
    def __init__(self, bot_token: str, chat_id: str):
        self.bot_token = bot_token
        self.chat_id = chat_id
        self.enabled = bool(bot_token and chat_id)
        if not self.enabled:
            logger.warning("텔레그램 설정 미입력 → 콘솔 출력만 합니다.")

    def send(self, message: str):

        if not self.enabled:
            return

        url = f"https://api.telegram.org/bot{self.bot_token}/sendMessage"
        try:
            resp = requests.post(url, json={
                "chat_id": self.chat_id,
                "text": message,
                "parse_mode": "Markdown",
            }, timeout=10)
            if resp.status_code == 200:
                logger.info("텔레그램 전송 성공")
            else:
                logger.error(f"텔레그램 전송 실패: {resp.status_code} {resp.text}")
        except Exception as e:
            logger.error(f"텔레그램 전송 에러: {e}")

    def format_new_articles(self, complex_name: str, articles: list[dict]) -> str:
        from datetime import datetime
        now = datetime.now().strftime("%Y/%m/%d %H:%M")
        lines = [f"🏠 *{complex_name}* 최저가 매물 TOP {len(articles)}\n⏰ {now} 기준\n"]
        for a in articles:
            price = format_price(a.get("dealPrice", 0))
            space = a.get("supplySpaceName", "?")
            floor = a.get("floorInfo", "?")
            dong = a.get("dongName", "")
            link = a.get("link", "")
            lines.append(f"🔹 {space} | {dong} {floor} | {price}")
            if link:
                lines.append(f"    🔗 {link}")
        return "\n".join(lines)

    def format_snapshot_change(self, complex_name: str, prev: dict, curr: dict) -> str:
        lines = [f"📊 *{complex_name}* 시세 변동\n"]
        lines.append(f"📌 매물 수: {prev['article_count']} → {curr['article_count']}")
        lines.append(f"📉 최저가: {format_price(prev['min_price'])} → {format_price(curr['min_price'])}")
        lines.append(f"📈 최고가: {format_price(prev['max_price'])} → {format_price(curr['max_price'])}")
        return "\n".join(lines)
