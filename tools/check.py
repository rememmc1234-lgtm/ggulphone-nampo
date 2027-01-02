#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""남포동점 홈페이지 점검
- SK 가격은 계속 '별도 문의' (서대신동 문구 없음)
- 시세표 기본 = 공시지원금 + 현금완납, 할부개통 +5만원·연 5.9%
- 선택약정 = 현금완납가 + 공시지원금, 월 요금 25% 할인
- 통신사별 요금제(KT·LG U+) · 통신사 공식 링크 · 알뜰폰 문의 · 사전승낙 문구 없음
"""
import http.server, json, os, re, sys, threading
from playwright.sync_api import sync_playwright

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ARGS = ["--no-zygote", "--disable-gpu", "--disable-dev-shm-usage", "--single-process"]

class H(http.server.SimpleHTTPRequestHandler):
    def __init__(self,*a,**k): super().__init__(*a, directory=ROOT, **k)
    def log_message(self,*a): pass

def serve():
    http.server.ThreadingHTTPServer.allow_reuse_address = True
    s = http.server.ThreadingHTTPServer(("127.0.0.1",0), H); s.daemon_threads=True
    threading.Thread(target=s.serve_forever, daemon=True).start()
    return s, s.server_address[1]

def main():
    fails=[]
    # ── 파일 단계 점검 ──────────────────────────────────────
    p = json.load(open(os.path.join(ROOT, "prices.json"), encoding="utf-8"))
    for t in p["offers"]["SKT"]:
        for o in p["offers"]["SKT"][t]:
            if o["price"] is not None or o["final"] is not None:
                fails.append(f"prices.json 에 SK 가격 남음: {o['model']} {t}")
    for f in ["index.html", "prices.json", "site.json", "assets/js/app.js", "assets/js/quote.js"]:
        txt = open(os.path.join(ROOT, f), encoding="utf-8").read()
        if "최종 기준" in txt or "최종 금액" in txt: fails.append(f"{f} 에 시세 최종 금액 문구 남음")
        if "페이백" in txt or "최저가" in txt: fails.append(f"{f} 에 금지어(페이백/최저가)")

    # ── 사전승낙서: 남포점 실제 링크(PRE0000193103)만 허용 ──
    for f in ["prices.json", "assets/js/quote.js"]:
        if "사전승낙" in open(os.path.join(ROOT, f), encoding="utf-8").read():
            fails.append(f"{f} 에 '사전승낙' 문구 남음")
    idx = open(os.path.join(ROOT, "index.html"), encoding="utf-8").read()
    if "PRECON_REQ_ID=PRE0000193103" not in idx: fails.append("index.html 에 남포 사전승낙서 링크 없음")
    if "PRE0000196439" in idx: fails.append("index.html 에 서대신동 사전승낙서 링크")
    sj = json.load(open(os.path.join(ROOT, "site.json"), encoding="utf-8"))
    if "PRE0000193103" not in (sj.get("links", {}).get("approvalLetter") or ""):
        fails.append("site.json links.approvalLetter 없음(남포 사전승낙서)")
    if "_VTVxkn" not in (sj.get("links", {}).get("kakao") or ""):
        fails.append("site.json 카톡 링크가 남포 채널(_VTVxkn) 아님")
    if "_ExhFcn" in idx: fails.append("index.html 에 서대신 카톡 채널(_ExhFcn) 남음")

    httpd, port = serve(); url=f"http://127.0.0.1:{port}/index.html"
    with sync_playwright() as pw:
        b=pw.chromium.launch(args=ARGS); pg=b.new_page(viewport={"width":1280,"height":900})
        errs=[]; pg.on("pageerror", lambda e: errs.append(str(e)))
        pg.goto(url, wait_until="load"); pg.wait_for_timeout(1400)
        def txt(sel): return pg.inner_text(sel).strip() if pg.query_selector(sel) else ""
        body = pg.inner_text("body")

        # ── 맞춤 가격: 히어로 바로 아래(고민·시세표보다 위) ──
        if "내 조건 맞춤 가격" not in txt("#finder"): fails.append("맞춤 가격 제목 없음")
        top_f = pg.eval_on_selector("#finder", "el => el.getBoundingClientRect().top + window.scrollY")
        top_p = pg.eval_on_selector("#price", "el => el.getBoundingClientRect().top + window.scrollY")
        top_c = pg.eval_on_selector("#concern", "el => el.getBoundingClientRect().top + window.scrollY")
        if not (top_f < top_p and top_f < top_c): fails.append("맞춤 가격이 히어로 바로 아래가 아님")

        # ── 지점 ────────────────────────────────────────────
        if "남포동" not in pg.inner_text(".brand-sub"): fails.append("지점명 남포동 아님")
        if "서대신" in body: fails.append("남포동 페이지에 서대신동 문구")

        # ── 시세표 기본: KT 현금완납 ────────────────────────
        if "-11만원" not in txt("#priceTable"): fails.append("KT -11만원 없음")
        if "현금완납가" not in txt("#priceTable thead"): fails.append("시세표 머리글이 현금완납가 아님")
        pay = txt(".pay-flag")
        if "현금완납" not in pay or "+5만원" not in pay or "5.9%" not in pay:
            fails.append(f"현금완납·할부 안내 문구 부족: {pay[:60]}")

        # ── SK 별도 문의 유지 ───────────────────────────────
        pg.click("#carrierTabs button[data-key='SKT']"); pg.wait_for_timeout(400)
        t=txt("#priceTable")
        if "별도 문의" not in t: fails.append("SK 탭 별도 문의 없음")
        if any(x in t for x in ["8만원","52만원","62만원","109,000원"]): fails.append("SK 탭에 가격 노출")
        if "사전승낙" in t or "내부" in t: fails.append("SK 별도 문의에 내부 사정 문구")
        if "SKT" in txt("#boardList"): fails.append("히어로에 SK 조건 노출")
        pg.click("#carrierTabs button[data-key='KT']"); pg.wait_for_timeout(300)

        # ── 통신사별 요금제 (KT·LG U+만) ────────────────────
        cards = pg.query_selector_all("#planCards .plan-card")
        if len(cards) != 2: fails.append(f"요금제 카드 2개 아님: {len(cards)}")
        pt = txt("#planCards")
        for need in ["초이스더블 120", "120,000원", "데이터플랜MAX", "85,000원", "플러스플랜95", "95,000원"]:
            if need not in pt: fails.append(f"요금제표에 '{need}' 없음")
        if "베스트109" in pt or "SKT" in pt: fails.append("요금제표에 SK 노출")
        if "요금제 유지 조건" in pt or "지원금" in pt: fails.append("요금제표에 정책 문구")

        # ── 통신사 공식 링크(안내용, SK 포함) ──────────────
        links = pg.eval_on_selector_all("#officialGrid a", "els => els.map(a => a.href)")
        if len(links) != 12: fails.append(f"공식 링크 12개 아님: {len(links)}")
        for need in ["shop.tworld.co.kr/notice", "m.tworld.co.kr/product/renewal/mobileplan/list?filters=F02101",
                     "m.tworld.co.kr/product/mobileplan-add", "www.tworld.co.kr",
                     "help.kt.com/serviceinfo/ShopMobileJoinGuide.do?gubun=sale",
                     "product.kt.com/wDic/index.do?CateCode=6002",
                     "product.kt.com/wDic/index.do?CateCode=6003",
                     "product.kt.com/benefit/membership/web/card.html",
                     "www.lguplus.com/mobile/plan/addon/addon-all", "www.lguplus.com/mobile/plan/mplan/plan-all",
                     "www.lguplus.com", "www.lguplus.com/benefit-affiliate/card-discount"]:
            if not any(need in l for l in links): fails.append(f"공식 링크 누락: {need}")

        # ── 사전승낙서 링크(남포 실제 링크) / 알뜰폰 문의 ──
        al = pg.query_selector("#approvalLink")
        if not al: fails.append("푸터 사전승낙서 링크 없음")
        else:
            href = al.get_attribute("href") or ""
            if "PRE0000193103" not in href: fails.append(f"사전승낙서 링크 href 아님: {href[:70]}")
            if not al.is_visible(): fails.append("사전승낙서 링크 숨김")
            if "사전승낙서" not in al.inner_text(): fails.append("사전승낙서 링크 문구 아님")
        kakaos = pg.eval_on_selector_all("[data-kakao]", "els => els.map(a => a.href)")
        if not kakaos: fails.append("카톡 상담 버튼 없음")
        for k in kakaos:
            if "_VTVxkn" not in k: fails.append(f"카톡 링크가 남포 채널 아님: {k}")
        if "알뜰폰" not in body: fails.append("알뜰폰 개통 문의 안내 없음")

        # ── 검색: KT 기기변경 기준 ──────────────────────────
        pg.click("#findType button[data-key='CHG']"); pg.wait_for_timeout(300)
        pg.fill("#findModel","갤럭시 S26"); pg.wait_for_timeout(500)
        t=txt("#findResult")
        if "8만원" not in t: fails.append(f"검색 결과 현금완납가(8만원) 없음: {t[:80]}")
        if "120,000원" not in t: fails.append("현금완납 시 월 납부액이 요금제만(120,000원) 아님")

        # ── 할부개통 +5만원 + 5.9% ──────────────────────────
        pg.click("#findPay button[data-key='install']"); pg.wait_for_timeout(500)
        t=txt("#findResult")
        if "할부 기기값" not in t or "123,600원" not in t: fails.append(f"할부 기기값 123,600원 아님: {t[:80]}")
        m = re.search(r"월 예상 납부액\s*([\d,]+)원", t)
        if not m or int(m.group(1).replace(",","")) <= 120000: fails.append("할부 선택 후 월 납부액이 늘지 않음")
        pg.click("#findPay button[data-key='cash']"); pg.wait_for_timeout(400)

        # ── 제휴카드: 통신사별 단말할부형/요금할인형 ─────────
        price=pg.inner_text(".fr-price b"); total=pg.inner_text(".fr-total strong")
        pg.select_option("#cardType", "installment"); pg.wait_for_timeout(300)
        if len(pg.query_selector_all("#cardSelect option")) - 1 < 1: fails.append("단말할부형 카드 목록 없음")
        pg.select_option("#cardSelect", "0"); pg.wait_for_timeout(400)
        if pg.inner_text(".fr-price b") == price: fails.append("단말할부형 카드가 기기값을 바꾸지 않음")
        pg.select_option("#cardType", "bill"); pg.wait_for_timeout(300)
        pg.select_option("#cardSelect", "0"); pg.wait_for_timeout(400)
        if "요금할인" not in txt("#findResult"): fails.append("요금할인형 카드 안내 없음")
        if pg.inner_text(".fr-total strong") == total: fails.append("요금할인형 카드가 월 납부액을 바꾸지 않음")
        pg.select_option("#cardType", ""); pg.wait_for_timeout(300)

        # ── 선택약정: 단가표 선약 기준(출고가 − 선약 추가지원금), 25% 할인 ──
        pg.click("#findDiscount button[data-key='seonyak']"); pg.wait_for_timeout(500)
        t=txt("#findResult")
        if "선택약정 기준액" not in t: fails.append(f"KT 선택약정은 1:1 안내여야 함: {t[:90]}")
        pg.click("#findCarrier button[data-key='LGU+']"); pg.wait_for_timeout(500)
        t=txt("#findResult")
        if "선택약정 기기값" not in t or "684,000원" not in t:
            fails.append(f"LGU+ 기기변경 선택약정 기기값 684,000원 아님: {t[:90]}")
        if "86,250원" not in t: fails.append(f"25% 할인 월 요금 86,250원 아님: {t[:90]}")
        pg.click("#findDiscount button[data-key='gongsi']"); pg.wait_for_timeout(300)
        pg.click("#findCarrier button[data-key='KT']"); pg.wait_for_timeout(300)

        # ── 찾기 SK 선택 → 별도 문의 ───────────────────────
        pg.click("#findCarrier button[data-key='SKT']"); pg.wait_for_timeout(400)
        t=txt("#findResult")
        if "별도 문의" not in t: fails.append("찾기 SK 별도 문의 아님")
        if "만원" in t.replace("별도 문의",""): fails.append("찾기 SK 결과에 가격")
        pg.click("#findCarrier button[data-key='KT']"); pg.wait_for_timeout(300)

        # ── 문구 ───────────────────────────────────────────
        if "부가서비스 없음" not in body: fails.append("부가서비스 없음 문구 없음")
        if "부가서비스 미포함" not in body: fails.append("부가서비스 미포함 안내 없음")
        if "지급하는 차비" not in body: fails.append("차비 설명 문구 없음")


        # ── 폰파는녀석들 벤치마킹 구성 요소 ─────────────────
        for sel in ["#detail", "#contact", "#detailCarriers", "#bizInfo", "#approvalLinkInline", "#finder"]:
            if not pg.query_selector(sel): fails.append(f"{sel} 없음")
        n_doors = len(pg.query_selector_all("#contact .door"))
        if n_doors != 4: fails.append(f"상담 문 개수 {n_doors} (4개여야 함)")
        n_dc = len(pg.query_selector_all("#detailCarriers .dc"))
        if n_dc != 2: fails.append(f"통신사별 조건 {n_dc}개 (2개여야 함)")
        if len(pg.query_selector_all("#detail .detail-list li")) != 11:
            fails.append("판매 조건 11개 아님")
        if len(pg.query_selector_all("#contact .cb-item")) != 3:
            fails.append("채널 코드 버튼 3개 아님")
        if len(pg.query_selector_all("#bizInfo > div")) < 6:
            fails.append("사업자 정보 항목 부족")
        if "불법보조금을 지원하지 않습니다" not in txt("#detail"):
            fails.append("불법보조금 미지원 고지 없음")
        if "사전승낙" not in txt("#contact"):
            fails.append("상담 영역에 무선 사전승낙서 없음")
        if "인터넷" in body or "유선" in body:
            fails.append("유선(인터넷) 문구 남음")
        href = pg.get_attribute("#formBtn", "href") or ""
        if not href or href == "#": fails.append("상담 신청서 버튼 링크 비어 있음")
        if "SKT" in txt("#detail") or "베스트109" in txt("#detail"):
            fails.append("남포 판매 상세에 SK 노출")

        # ── 콘솔 오류 ───────────────────────────────────────
        pg.reload(wait_until="load"); pg.wait_for_timeout(1000)
        if errs: fails.append(f"pageerror {errs}")
        b.close()
    httpd.shutdown()
    print("실패:" if fails else "모든 점검 통과")
    for f in fails: print(" -", f)
    return 1 if fails else 0

if __name__ == "__main__":
    sys.exit(main())
