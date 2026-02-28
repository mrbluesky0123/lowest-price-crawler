import json
import logging

from playwright.sync_api import sync_playwright, Browser, Page

logger = logging.getLogger(__name__)

PAGE_URL_TPL = (
    "https://fin.land.naver.com/complexes/{complex_no}"
    "?tab=article&articleTradeTypes={trade_type}&articleSortingType=PRICE_ASC"
)


class NaverRealEstateCrawler:
    def __init__(self):
        self._pw = None
        self._browser: Browser | None = None
        self._page: Page | None = None

    def start(self):
        self._pw = sync_playwright().start()
        self._browser = self._pw.chromium.launch(headless=True)
        self._context = self._browser.new_context(
            user_agent=(
                "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
                "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/145.0.0.0 Safari/537.36"
            ),
            locale="ko-KR",
        )
        self._page = self._context.new_page()
        logger.info("브라우저 시작")

    def stop(self):
        if self._browser:
            self._browser.close()
        if self._pw:
            self._pw.stop()
        self._browser = None
        self._pw = None
        self._page = None
        logger.info("브라우저 종료")

    def _ensure_page(self, complex_no: str, trade_type: str):
        """단지 페이지를 로딩하여 세션을 확보한다."""
        url = PAGE_URL_TPL.format(complex_no=complex_no, trade_type=trade_type)
        self._page.goto(url, wait_until="domcontentloaded", timeout=30000)
        logger.info(f"페이지 로딩 완료: {self._page.title()}")

    def get_articles(
        self,
        complex_no: str,
        trade_type: str = "A1",
        size: int = 30,
        exclusive_area_min: float = 0,
        exclusive_area_max: float = 999,
    ) -> list[dict]:
        """단지의 매물 목록 조회 (가격 낮은순), 전용면적으로 필터링."""
        self._ensure_page(complex_no, trade_type)

        raw = self._page.evaluate("""async ([complexNo, tradeType, size]) => {
            const resp = await fetch('/front-api/v1/complex/article/list', {
                method: 'POST',
                headers: {'Content-Type': 'application/json'},
                body: JSON.stringify({
                    size: size,
                    complexNumber: complexNo,
                    tradeTypes: [tradeType],
                    pyeongTypes: [],
                    dongNumbers: [],
                    userChannelType: 'PC',
                    articleSortType: 'PRICE_ASC',
                    lastInfo: []
                })
            });
            return await resp.text();
        }""", [complex_no, trade_type, size])

        data = json.loads(raw)
        if not data.get("isSuccess"):
            logger.error(f"API 에러: {data}")
            return []

        result = data.get("result", {})
        articles = []
        for item in result.get("list", []):
            info = item.get("representativeArticleInfo", {})
            price_info = info.get("priceInfo", {})
            space_info = info.get("spaceInfo", {})
            detail = info.get("articleDetail", {})
            dup = item.get("duplicatedArticleInfo", {})

            exclusive = space_info.get("exclusiveSpace", 0)
            if not (exclusive_area_min <= exclusive <= exclusive_area_max):
                continue

            article_no = info.get("articleNumber", "")
            articles.append({
                "articleNo": article_no,
                "link": f"https://fin.land.naver.com/articles/{article_no}",
                "complexName": info.get("complexName"),
                "dongName": info.get("dongName"),
                "dealPrice": price_info.get("dealPrice", 0),
                "supplySpace": space_info.get("supplySpace"),
                "exclusiveSpace": exclusive,
                "supplySpaceName": space_info.get("supplySpaceName"),
                "floorInfo": detail.get("floorInfo"),
                "direction": detail.get("direction"),
                "description": detail.get("articleFeatureDescription", ""),
                "confirmDate": info.get("verificationInfo", {}).get("articleConfirmDate"),
                "duplicateCount": dup.get("duplicateCount", 0),
                "minPrice": dup.get("representativePriceInfo", {}).get("dealPrice", {}).get("minPrice"),
                "maxPrice": dup.get("representativePriceInfo", {}).get("dealPrice", {}).get("maxPrice"),
            })

        logger.info(f"매물 {len(articles)}건 (전용 {exclusive_area_min}~{exclusive_area_max}㎡, 전체 {result.get('totalCount', '?')}건)")
        return articles
