# Codex handoff — public-safe edition

대상 공개 저장소 Gamez0/shin-lowell-research. 무료 데이터, S&P 500 전체, v0.1 실험. U01의 2026-12-09 미국장 종가 스냅샷을 첫 사이클 기준으로 확정했다. 공개 가능한 연구 코드와 일반화한 명세만 저장한다.

## 혁신성장팀 v0.2 단일 사후 실험

가격 검증 95곳에서 v0.1 상위 10곳은 원래와 동일했다. v0.2 순총수익률 +2.29%, 같은 표본의 v0.1 +12.52%, SPY +58.03%로 개선 실패다. 산식 및 동점 규칙과 v0.1 원천·결과를 고정했고, U06 PARTIAL과 완료 5/7을 유지한다. [Failure Ledger 001](FAILURE-LEDGER-001.md) · [v0.2 실험](PIONEER-V02-2023-12-29.md)

## 혁신성장팀 단일 역사적 실험

2023-12-29 종가의 조건부 역사적 구성 500개 발행사 중 100곳이 적격이었다. 2024-01-02~2026-12-09 상위 10곳 동일가중 순총수익률 +12.52%, SPY +58.03%, 차이 −45.50%p, 시장 상회 종목 2/10곳이다. 적격 100곳 전체 실제 동일가중은 미확인 정산 5곳으로 산출을 보류했다. [단일 실험 결과](PIONEER-2023-12-29.md)

## 개발 보존 마감 — 2026-12-12 KST

**U01~U05 PASS · U06 PARTIAL · 완료 5/7.** SEC 원본 1,000개, Dolt 고정 리비전, U05 500개 발행사·1,500개 점수·9,500개 지표와 혁신성장팀 적격 99개 순위를 검증했다. 별도 경로의 오프라인 500개 재실행은 기존 출력과 바이트 일치, 테스트 34개는 통과했다. 6,859개 파일을 보관한 로컬 백업과 표본 복구를 검증했다. 규모·제외 항목·해시·환경·복구 및 조회 명령은 [보존 및 복구](PRESERVATION.md)에 있다.

## U06 후속 공개 원천 체크포인트 — SL-U06-WEB-02

PARTIAL / 5/7 / 승인 분기 0/9 유지. 기준 37bba48c65041936b99bc1f87ff10c64b98ebc1d. 원래 개발 로컬 data/u06 및 data/u05를 사용할 수 없어 seal, replay, 34 tests 재실행 불가. 신규 확인: ELV ANTM→ELV 거래 효력 2022-06-28, 6/30 SPY 보유 평가액/수량과 가격 후보 일치, 7/1 후보 추가(원시 가격·거래량 인증 전 미반영); CTXS·DRE 공식 지수 편출 10/3 개장 전, DRE 계약상 단주 현금 VWAP 산식 확인; SIVB 2024-11-07 기존 보통주 소각 및 배분 없음 SEC 원문 확인(OTC 일별 연결·포지션 손익 미검증). 현금/주식 가용일, 9개 분기 전체 구성 인증, PIT·벤치마크는 열림. 세 팀 역사적 NOT_EVALUABLE 유지. [상세 증거 및 정확한 재개 순서](U06.md#후속-공개-원천-검수--2026-12-12-kst--sl-u06-web-02). 원천 바이트 해시/새 테스트 및 공식 성과는 생성하지 않았다. 원래 개발 환경에서 기존 seal 검증 → replay → 실제 원천만 보충하고 증거 기반 게이트 구현 및 검증. U05·프로토콜·설정 변경 없음.

## U06 역사적 검증과 후보 연구 — 2026-12-11

**PARTIAL · 완료 5/7.** 프로토콜을 성과 산출 전 커밋했다. 예비 파일럿은 9개 평가일에서 구성 후보 4,531관측을 대조했고, 11개 섹터 30개 발행사를 등록했다. 공식 스코어 승인 분기는 0개다. 6개 발행사 × 2개 마감에서 SEC 원문과 같은 accession을 대조했고, AAPL PIT PER 1,255세션을 회귀 검증했다. 현금 인수 대가와 최종 거래 가격은 확인했으나 TWTR·ATVI의 현금 가용일과 SIVB의 터미널 회수는 미확인이다. 역사적 세 주식팀은 각각 NOT_EVALUABLE이다. 현재 후보 10곳의 연구는 `data/u06/candidate_research.json`에 보관했다.

`PYTHONPATH=data/u02/followup/packages bash scripts/run_u06.sh`는 두 번 모두 역사적 데이터 게이트 exit 2를 반환했다. 34개 합성 테스트는 exit 0이었다. 원천 리비전·해시·명령·실패 경로는 [U06 검수](U06.md)에 있다. 다음 실행은 ELV·CTXS·DRE의 2022년 거래 가능 시점과 정산부터 대조하고 파일럿 9개 분기의 공식 구성 증거, 영구 증권 ID, 상폐 정산일, PIT 및 대조 총수익률 입력을 검증한다. U05 고정 설정·원본·결과는 보존했다.

최초 U06 증거 커밋 `d8483500d1bc2ce5248f8996c3e8e68946e119a7`은 공개 main push, 원격 고정 fetch 및 문서 SHA-256 일치를 확인했다. Notion 상세 연구와 상위 센터의 PARTIAL·5/7 및 재개 내용도 재조회했다. 후속 원문 대조에서 CTXS의 2022-09-30 개장 전 정지와 USD 104.00 현금 대가, DRE의 2022-10-03 0.475 PLD 교환을 확인했다. ELV 누락 종가, 대가 가용 시점, 단주 정산은 열린 상태다.

## U01 최종 검수 — 2026-12-11

**PASS**. 기준은 2026-12-09 미국장 종가로 고정했다. 공식 S&P DJI 공지 목록에서 12월 7~9일 효력의 S&P 500 교체를 확인하지 않았다. 직전 교체는 12월 2일 SN 편입·AES 제외와 12월 4일 RKT 편입·TECH 제외였고 두 건 모두 기존 스냅샷과 일치했다. 12월 21일 개장 전 예정인 LNG·ROIV 편입과 ARE·MOS 제외는 아래 출처로 추적한다. 기존 스냅샷에는 ARE·MOS가 남아 있으며 LNG·ROIV는 없다. [S&P 500 공식 페이지](https://www.spglobal.com/spdji/en/indices/equity/sp-500/) · [12월 2일 변경](https://www.spglobal.com/spdji/en/documents/indexnews/announcements/20261123-1485689/1485689_aes54val6hzo.pdf) · [12월 4일 변경](https://www.spglobal.com/spdji/en/documents/indexnews/announcements/20261201-1485892/1485892_tech5.pdf) · [12월 21일 예정 변경](https://www.spglobal.com/spdji/en/documents/indexnews/announcements/20261204-1485929/1485929_shuffle546-december2026.pdf)

| 출처 | 검수한 이용·보관·공개 범위 |
| --- | --- |
| Wikipedia | 무료 열람 및 로컬 보관. 일반 텍스트 재이용은 CC BY-SA 4.0 등의 조건에 따라 출처 표시와 필요 시 동일조건변경허락을 적용하며 제3자 자료 권리는 별도다. HTML과 파생 전체 종목표는 로컬에 둔다. |
| State Street SPY | 무료 공식 공개 다운로드. XLSX 고지에 따라 원본 및 파일 내용은 로컬 검수에만 사용한다. 복제·전송·제3자 공개는 서면 동의 조건이 있어 저장소와 Notion에 공유하지 않는다. |
| SEC EDGAR | 공개 매핑·공시 API 무료 접근 및 로컬 연구 캐시 사용. 운영자 식별 헤더, 초당 최대 5회 및 접근제한 응답 시 중지. 공개 공시의 제3자 저작물까지 재배포 권리가 일괄 부여된다고 가정하지 않는다. 원본은 로컬에 둔다. |
| S&P DJI | 공식 공지 무료 공개 열람. 다운로드 제공 문서의 약관상 사용 범위와 저작권 고지를 유지하고 원본은 로컬 증거로 보관한다. 공개 기록에는 공지 링크와 변경 사실만 남긴다. 공식 전체 구성 데이터는 구매하거나 복제하지 않았다. |

[Wikimedia 이용약관](https://foundation.wikimedia.org/wiki/Policy:Terms_of_Use) · [SPY XLSX 내 고지](https://www.ssga.com/library-content/products/fund-data/etfs/us/holdings-daily-us-en-spy.xlsx) · [SEC 접근 정책](https://www.sec.gov/search-filings/edgar-search-assistance/accessing-edgar-data) · [S&P 이용약관](https://www.spglobal.com/en/terms-of-use)

기존 파일을 다시 수집하거나 구성표를 재생성하지 않았다. 로컬 검수에서 원본 HTML·XLSX·SEC JSON, 정규화 입력, YAML, 출력 CSV의 SHA-256을 기존 manifest와 대조했고, SPY 제외 2행의 식별자와 워크시트 행 위치를 대조했다. CIK 발행사 키, 거래소·티커 증권 키, 클래스, 매핑 상태와 기준일은 기존 계약을 유지했다. 스냅샷 식별은 CSV 내용 해시를 사용한다. 기준일과 실행 시각은 manifest, 원천 링크와 회수 기준일은 이 문서에 있다. SPY 매칭 503행의 표시 통화는 모두 USD였다. 이 값은 스냅샷 속성이며 기존 CSV에는 별도 필드가 없다. 거래소·티커 키는 이 스냅샷의 증권 식별자이며 티커 변경 이후까지 이어지는 영구 식별자는 아니다. 최초 실행 manifest는 당시 판단을 보존한다. 최종 PASS는 이 검수 기록과 로컬 `data/u01/review/final-attestation.json`에 따른다.

공식 조회는 S&P 지수 페이지의 News & Research 공개 목록에서 `curl -fLsSG https://www.spglobal.com/spdji/en/util/redesign/index-specialization-ri-solr-json.dot --data-urlencode indexFamily=equity--us-equity--us-market-cap --data 'date=all&contentType=indexannouncements&pageNumber=1'`로 실행했다(HTTP 200). 개별 PDF 3건은 `curl -LsS` HTTP 200, `pdftotext -layout`로 내용을 검수했다. 별도 위젯은 HTTP 200 응답 본문에서 Unauthorized였고 그 경로는 사용하지 않았다.

| 검수 증거 | SHA-256 |
| --- | --- |
| 공지 목록 | `d53fb92171a9b7bd9c2569e9c79ff8ccff2ad79d217c3b4799228f31a6a377a5` |
| 12월 2일 변경 PDF | `c8ed8e5737dc6424b2dae630ac6d596650a1204972ecdb09b3480dca5ff5ea92` |
| 12월 4일 변경 PDF | `4d1f22e7aaa236f8062260e8d2ca180a62298403c12ea497d70b19890afa54ac` |
| 12월 21일 예정 PDF | `9fe5f53cd1bfc67860f8b67c1b4b5397490e001f0aab7ad4bf85e391e7e8eccd` |

`git diff --check origin/main..HEAD`, `python -m unittest discover -s tests -q`(5건), `git push origin HEAD:refs/heads/main`, `git ls-remote origin refs/heads/main`은 모두 종료 코드 0이었다. 원격에 `28e2be1ec6374dc246edd46f79864c2e8640783f` 반영을 재조회했다. U02 표본 선정은 [U02.md](U02.md)에 사전 기록했다.

## U03·U04 검수 — 2026-12-11

**U03 PASS · U04 PASS.** 기준 커밋 `86358fc`의 고정 유니버스, 표본, 기존 SEC 원본 및 Dolt 리비전을 유지했다. U03은 3개 주식팀 19개 지표 슬롯과 위험관리·대기자금팀 개별 산식을 구현했다. 그룹 매핑과 근거 부족 지표는 보류했다. v0.1 설정 불변 확인, 24개 합성 테스트, 570행 실측 스모크 및 검수 게이트는 모두 exit 0이다. [U03 산식·검수](U03.md)

U04는 30곳 × 3팀의 90개 결과를 생성했다. 실측 지표 92개, 자료·가정 미확보 387개, 산업 예외 91개다. 순위 적격은 혁신성장 2곳이며 시장기회·장기복리는 0곳이다. 커버리지 80% 미만 64건과 별도 산업 정책 24건을 제외했다. AAPL·WMT·AMZN·IBM 원문 기반 재계산 4건과 예외 사례 9개 검사 모두 통과했다. 명령, exit code, 원천 SHA-256, 산출물별 해시 및 재개 범위는 [U04 파일럿](U04.md)에 정리했다. 같은 입력의 파일럿 반복 실행에서 출력 manifest가 일치했다. 로컬 최종 manifest SHA-256은 `ad72a41b47378dc1059d1b5cb6472f4d0ffe046e768c41a2f1ae8a3bded091cc`다.

U05 전에 PIT EPS, 회계 태그 및 미확정 가정을 우선 검수한다. 역사적 구성종목·상폐 터미널 수익·생존 편향과 비용은 U06 조건이다.

구현·실행 커밋 `89085c2c596077203e67cbc61f5c3fef7e4e2583`를 공개 main에 푸시하고 커밋 고정 fetch 및 문서 재조회에 성공했다. Notion 상세 연구 기록과 상위 연구 센터를 갱신한 뒤 U03·U04 PASS 상태를 양쪽에서 재조회했다.

## U05 전체 평가 — 2026-12-11

**U05 PASS · 팀별 활용은 제한적.** 실행 `u05-20261209-cb0aaf6f0831`에서 500개 발행사, 1,500개 기업–팀, 9,500개 지표를 처리했다. 고정 503개 구성 증권과 BRK.A 보조 클래스 1개를 구분했다. 기존 SEC 원본 60개와 신규 HTTP 200 응답 940개의 SHA-256을 재검증했다. 계산 성공 1,857건, 자료·기간·가정 부족 6,772건, 산업 예외 871건이다. 혁신성장 적격 99곳의 상위 10개를 로컬에 저장했다. 시장기회·장기복리는 후보가 없다.

기존 30개×3팀 회귀에서 계산 92→96건, 미확보 387→383건, 적용 불가 91건 유지, 적격 2/0/0 유지였다. AAPL 1,255세션의 PIT PER과 AMZN·HD·WMT 이자를 복구했다. 기존 원문 대조 4건과 추가 재계산 5건이 일치했다. 성장 가속도는 U03의 직전 분기 정의를 유지했고 정상세율·비영업현금·WACC·정상화 EPS 제안은 승인 대기다.

29개 테스트와 30·50·100~500개 전 단계 해시 재현, v0.1 설정 불변, 로컬 산출물 재조회에 성공했다. 최종 manifest SHA-256은 `fbdfe380572ca87e07839db444fcb2b55e10a0acc32bf6b6c776729fa30ae8f9`이다. 상세 명령·exit·원천 리비전·해시·재개 조건은 [U05 검수](U05.md)에 있다. 다음 범위는 U06의 시점별 구성종목, 상폐 터미널 수익률, 생존 편향 및 비용이다.

구현·실행 커밋 `2591a391b7c573417c975151d94a2a94bce8d4c4` 보존, 공개 main 푸시·커밋 고정 fetch·문서 재조회 성공. Notion 상세 연구 기록과 상위 연구 센터에서 U05 PASS 및 완료 5/7을 각각 확인했다.

## U02 후속 검수 — 2026-12-11

**U02 PASS, U03 진행 중.** U01 기준 시점, 503개 증권·500개 발행사, 사전 등록 30곳과 기존 SEC 60건·종가·기업행위 원천을 유지했다. 원천별 SHA-256, 명령, exit code, 회계 지표별 원인 및 재개 조건은 [U02 후속 검수](U02.md#2026-12-11-후속-검수)에 기록했다.

- 공개 DoltHub의 거래일 열거 방식으로 월간 600행을 수집했다. 공식 Dolt CLI v2.8.2로 약 740MiB를 무료 clone했으며 고정 리비전 `vu3q8i6do9e58lu552qtb8tg2gb6l28g`를 로컬 SQL로 재조회했다. 37,144행의 52주·3년·5년 연속성은 각각 30/30·30/30·25/30이며 기존 종가가 30/30 일치했다. AAPL·IBM·WMT 각 1,255세션으로 대표 5년 요건을 확인했다.
- WMT 실제 분할 1건, AAPL 현금배당 2건, META 티커 변경과 2세션 공백, TWTR·ATVI 상폐 전 마지막 거래일을 독립 원문과 비교했다. 5년 잔여 공백, 공급원 조정·터미널 수익·시점별 구성의 한계는 U04·U06 제한이다.
- 2026-12-09 21:00 UTC 기준 SEC TTM CFO 23/30, CAPEX 15/30, 영업이익 15/26 적용 가능, 12분기 매출 17/30을 확인했다. 현지 마감 이후 제출과 확인 불가한 접수 시각은 제외했다. META·AMZN·HD·WMT·AAPL의 iXBRL 입력 37/37을 원문에서 비교했다.
- U03 YAML 보간·가중치·NA·provenance와 합성 산식 검증을 개발했다. v0.1 설정 및 실기업 순위에 변화가 없다. 합성 테스트 17건, Python 컴파일, diff 점검은 exit 0이다. 현재 다음 작업은 U03 지표 산식·예외 완성과 U04 전 장기 가격 5건·기업행위 전수 조정 검수다. 자체 검수 결과이며 원본과 상세 출력은 로컬에 보관한다.

구현·판정 커밋 `7c79f49fc419c97c1895b7f24bc3ad61f936f9dd` 공개 main 푸시와 커밋 고정 fetch/문서 재조회가 성공했다. Notion 상세 연구 기록과 상위 센터의 U01 PASS·U02 PASS·U03 진행 중 상태를 갱신하고 양쪽 페이지에서 재조회했다.

## U02 파일럿 — 2026-12-11

**PARTIAL.** U01 PASS 원격 재조회 이후 30곳을 선정하고 실제 공시를 수집했다. 섹터별 2곳 × 11개와 특수 유형 8곳, 고유 CIK 30개다. SEC submissions 30/30, companyfacts 30/30 모두 HTTP 200이었다. 각 응답의 CIK와 SHA-256을 재검증했다. DoltHub 고정 리비전에서 기준일 종가 30/30, 분할 5행, 배당 500행을 확인했다. 날짜·심볼·OHLCV 및 기업행위 입력은 유효했고 연속 가격 조회는 실패해 U02를 PARTIAL로 유지한다. 표본별 태그와 accession, 지표별 가용성 및 산출 전제는 [U02.md](U02.md)와 로컬 `data/u02/coverage.json`에 있다. SEC 파일, 시세, 응답 원문은 로컬 `data/u02/`에 있다.

| 실행 및 검수 | 결과 |
| --- | --- |
| `SEC_USER_AGENT`를 설정하고 U02 수집 스크립트 실행 | 실제 60건 HTTP 200 및 exit 0. 당시 수집기를 기준으로 정리한 `python scripts/collect_u02_sec.py`로 캐시 영수증 재확인 exit 0 |
| `python scripts/check_u02_coverage.py --as-of 2026-12-09` | exit 0. 회계연도 입력별 확보율 산출 |
| `python -m unittest discover -s tests -v` | 합성 테스트 9건, exit 0 |
| `python -m py_compile scripts/*u02*.py`, `git diff --check` | exit 0 |
| Notion 연구 센터 하위 실행 기록 작성 후 페이지 fetch | 본문과 U01 PASS/U02 PARTIAL 상태 재조회 완료 |

가격 수집은 `python scripts/collect_u02_prices.py --revision vu3q8i6do9e58lu552qtb8tg2gb6l28g --close-only`로 실행했다. 기간 쿼리는 HTTP 503과 curl exit 28을 반복해 첫 5개년 계획을 중단했고(종료 신호), 기준일을 정확히 지정한 쿼리로 전환해 30건을 확보했다. Dolt REST 경로의 직접 커밋 ref는 HTTP 400이었으므로 공개 브랜치 SQL에서 `AS OF '<commit>'`을 사용했다. 기업행위는 같은 SQL 기준으로 `split`·`dividend`의 `ex_date` 범위와 30개 심볼을 제한했다. `date`를 사용한 배당 탐색은 컬럼 오류였고 스키마를 조회해 수정했다. Apple과 IBM 10-K의 원문 대조는 각각 inline XBRL과 첨부 연차보고서로 확인했다.

보충 검수에서 고정 리비전 배당 쿼리의 `COUNT(*)`는 500으로 수신 행 수와 일치했다(HTTP 200, exit 0, 응답 SHA-256 `7942728f8c9511be558810a8a81dcb45fb7672a71937010babd66f6633b015df`). IBM 252거래일 단일 발행사 조회도 두 번 타임아웃으로 종료했다(curl exit 28, 수집 래퍼 exit 2). 기준일 종가의 `--resume` 재조회는 30개 원본 해시를 보존했다.

최종 집계 명령은 `python scripts/check_u02_coverage.py --as-of 2026-12-09 --prices data/u02/dolt/vu3q8i6do9e58lu552qtb8tg2gb6l28g-close --actions data/u02/prices/corporate-actions-manifest.json`이며 종료 코드 0이다. 다음 작업은 무료 시세의 날짜 범위 조회를 월별 등 작은 범위로 나눠 연속 거래일을 검증하고 심볼 변경·상장폐지·조정 방식을 대조하는 것이다. SEC 분기 흐름과 누적 공시를 기간과 공시 시점에 맞춰 연결한 뒤 TTM 및 시세 결합 지표를 확인한다.

| U02 로컬 증거 | SHA-256 |
| --- | --- |
| sample.json | `bd37e1c7a027296a41ce37d4bff4e10cf2498c8627465d72e9e998a0aa53cdac` |
| sec-manifest.json | `280c73a396e351ba1ab64fb0d575a394684421a69af5aeacca5c6262f861a477` |
| prices/public-query-evidence.json | `1deee32f8c70d815ad2470eb36f3928bf1afa13cb77e28b82d325e3060392de4` |
| Dolt 고정 커밋 라이선스 응답 | `298c1c3b5a0cbea109aabed63e32a0bbcb277c66be0e8c5105e717cf0b80b8d6` |
| Dolt 기준일 시세 manifest | `d7bb2cb9b84940d82683b01c02a35cf9d1dcca877eca0c76165fddc09404b6ce` |
| Dolt 기업행위 manifest | `a31ea2fed2e931015cf49e937c0fe6833d0b08d1fd3c163bc25740eff80463ae` |
| SEC·시세 통합 coverage.json | `284fc5db24de22880b45cf8e97221db3e11f17c8a448b9eb20826294cc6fa623` |

U02 수집 코드 커밋 `f0492de0db8f0cab8e3180185f5b490a99b2d128`의 공개 main 푸시와 `git ls-remote origin refs/heads/main` 결과를 확인했다. 첫 원격 재조회 중 HTTP 503이 1회 있었고 재조회는 성공했다. 현재 작업의 자체 검수 결과이며 별도 독립 재실행은 수행하지 않았다.


## U01 이전 실행 결과 — 2026-12-11

- **기계 검증 PASS, 연구 상태 PARTIAL.** 12월 9일 SPY 공식 XLSX 505행에서 USD 현금과 Hologic 인수에 따른 조건부 가치권 2행을 근거와 함께 제외했다. 나머지 503개 증권은 공개 구성표와 양방향으로 일치했고 SEC CIK도 503개 모두 구성표와 일치했다. 증권 중복과 미매핑은 0건이다. 공유 CIK 3개에 각각 클래스 2개를 유지해 총 500개 발행사를 확인했다. 자체 검수다.
- 구성표는 12월 7일자 Wikipedia 리비전 1390039731이다. 스냅샷 기준일 12월 9일은 SPY와 구성표 전수 일치에 근거해 선택했다. 원천 제공자 응답에서 확인한 SPY 파일의 내부 기준일은 12월 9일이며, 응답의 Last-Modified는 12월 10일 17:53:18 UTC였다. SEC JSON의 Last-Modified는 12월 8일 22:22:11 UTC였다. S&P 공식 페이지는 HTTP 200이었으나 공식 전체 구성표와 12월 10일 종가 기준 변경 여부는 확인하지 못했다. [구성표 리비전](https://en.wikipedia.org/w/index.php?title=List_of_S%26P_500_companies&oldid=1390039731) · [SPY XLSX](https://www.ssga.com/library-content/products/fund-data/etfs/us/holdings-daily-us-en-spy.xlsx) · [SEC 매핑](https://www.sec.gov/files/company_tickers_exchange.json) · [S&P 공식 페이지](https://www.spglobal.com/spdji/en/indices/equity/sp-500/) · [Hologic 인수 완료 8-K](https://www.sec.gov/Archives/edgar/data/859737/000119312526144632/d135035d8k.htm)
- 실행 코드 커밋은 `5ed8c7e335c4f583de1e29d08e76adcabbda6dc8`이다. 기존 도구(`395955a`)와 개선 도구 모두 실제 입력에서 exit 0을 반환했다. Python 3.12.14, lxml 6.1.1, openpyxl 3.1.5를 사용했다. `python -m pytest -q`는 pytest 미설치로 exit 1이었으며, `python -m unittest discover -s tests -v`는 합성 테스트 5건으로 exit 0이었다. 산출물 재조회에서 고유 증권·발행사 수, CIK 일치, 다중 클래스와 CSV SHA-256 일치를 확인했다(exit 0).
- 원본과 검증 산출물은 Git에서 제외되는 `data/u01/`에만 저장했다. 최종 경로는 `data/u01/2026-12-09/universe.csv`와 `data/u01/2026-12-09/manifest.json`이다. State Street 원본의 재배포 제한을 확인했다. SEC 요청은 운영자 식별 헤더를 사용했으며 그 값은 작업 파일에 저장하지 않았다.

| 검증 항목 | SHA-256 |
| --- | --- |
| Wikipedia HTML | `c9468cd8d17c1eb19165f1d48dd6de37dc2983ae12faddcea2497e9a50f6159c` |
| SPY XLSX | `c0777168b72c3803dafd0faf8c291e616363c720758426b58a040c724e3ebed9` |
| SEC JSON | `d32a0bdcf3627b78ad54445932ff5a2c8b680877a2414e3cf34dae57a2f357f1` |
| Universe CSV | `e5b6b4564c2c33d7d5127de11a5c901f8f44d9f2375e4f47a1ca18ed40d947e5` |
| Manifest JSON | `42423b26a809c30ef34c28276d558a878203fdfba1f97e9aace8e4349ef489f0` |

실행 명령은 아래와 같다. 각 수집 HTTP GET은 200, 추출과 검증은 각각 exit 0이었다. Hologic 발행사 사이트의 첫 보도자료 URL은 HTTP 404였고 SEC 인수 완료 8-K로 대체 확인했다.

```sh
python -m scripts.prepare_universe --index data/u01/raw/index.html --spy data/u01/raw/spy.xlsx --exclusions data/u01/raw/spy-exclusions.json --out data/u01/prepared-2026-12-09
python scripts/validate_universe.py --index data/u01/prepared-2026-12-09/index.csv --spy data/u01/prepared-2026-12-09/spy.csv --sec data/u01/raw/sec.json --sources data/u01/prepared-2026-12-09/sources.json --as-of 2026-12-09 --spy-as-of 2026-12-09 --expected-securities 503 --expected-issuers 500 --git-commit 5ed8c7e335c4f583de1e29d08e76adcabbda6dc8 --config config/screening.v0.1.yaml --out data/u01/2026-12-09
python -m unittest discover -s tests -v
```

당시 다음 작업은 12월 10일 종가 이후 기준일이 명시된 SPY 원본 확보와 S&P 변경 공지 또는 공식 전체 구성표 확인이다. 구성 변경이 있으면 효력일을 기록하고 스냅샷과 CIK 대조를 새 실행 디렉터리에서 반복한다. 그 결과를 확인한 뒤 U01 연구 상태 갱신과 U02의 30개 표본 선정을 진행한다. GitHub 원격 main은 읽기 확인했으며 이번 변경은 로컬 커밋에 있다.

## 첫 작업 — 저장소 안전 확인

Public visibility explicitly approved; verify owner Gamez0, push and main. Preserve existing files. Maintain README.md, AGENTS.md, docs/HANDOFF.md, docs/SCREENING_SPEC.md, config/screening.v0.1.yaml. Never commit private workspace URLs, account/holdings data, tokens, secrets or restricted datasets. Manual execution only; no scheduled jobs or orders.

## 기술 초안

Python 3.11+, DuckDB, Parquet, CSV, pytest; 무료 로컬 실행, 의존성 잠금. 기술 스택은 잠정안이며 변경 근거 기록. 폴더: universe/us/, src/ingest/, src/normalize/, src/screening/, src/backtest/, config/, tests/, results/, docs/, data/ (raw/cache/DB는 gitignore). 대용량 및 재배포 제한 데이터는 로컬만. 모든 CLI는 명시적 수동 실행, dry-run/limit/as-of/resume, 캐시와 오류 로그, 비밀 환경변수 사용. mock은 단위 테스트에만 허용.

## 단계별 개발 백로그

| ID | 작업 | 완료 조건 |
| --- | --- | --- |
| U01 | S&P 500 구성 수집 | 공식 지수 또는 검증 가능한 구성 출처+SPY 대조, 실제 원본 기준일·hash·증권/기업 수·CIK 매핑, 차이/중복/미매핑 처리 |
| U02 | SEC 및 가격 수집 | 30개 표본, 회사별 facts/submissions, 시세 공급원 무료 조건 및 배당/분할/상폐 범위 확인, 실패 재시도·coverage |
| U03 | 정량 엔진 | v0.1 YAML 및 지표별 산식, 테스트, NA·산업 예외, 점수 provenance |
| U04 | 파일럿 | 30개 실제 평가, 수동 공시 재계산 표본, 결측/순위/오류 보고 |
| U05 | 전체 선별 | 모든 기업 커버리지·각 팀 독립 순위·상위10 후보·미평가 사유 |
| U06 | 연구 및 백테스트 | point-in-time 데이터 가능성, 표본외 검증, 생존 편향/상폐/비용, 결과·제약 |
| U07 | 인계 | 결과 manifest+Notion 연구팀 심층 검증·CIO 판단 대기, 자동 매매 없음 |

## 확인된 공개 원천 문서

- [S&P U.S. Indices Methodology](https://www.spglobal.com/spdji/en/methodology/article/sp-us-indices-methodology//): 공식 구성 규칙 확인. 실제 전체 구성 원본 다운로드 및 이용 조건은 아직 미검증.
- [SPY 공식 일별 전체 보유종목](https://www.ssga.com/us/en/individual/etfs/state-street-spdr-sp-500-etf-trust-spy): 대조 출처. ETF 보유와 지수 구성은 동일하다고 가정하지 않음; 현금 등 제외, 차이 설명. 실제 파일 수집 전.
- [SEC EDGAR APIs](https://www.sec.gov/search-filings/edgar-application-programming-interfaces): companyfacts/submissions API 및 bulk zip.
- [SEC Accessing EDGAR Data](https://www.sec.gov/search-filings/edgar-search-assistance/accessing-edgar-data): company_tickers_exchange.json, 사용자 식별 및 최대 10 req/sec 정책. 구현은 총 5 req/sec 이하, 선언적 User-Agent(연락처 사용자 제공 또는 실행 환경 설정), 캐시·backoff, 403/429 시 정지 또는 지수적 대기. 우회 금지.
- [기존 collection-engine](https://github.com/Gamez0/collection-engine): README의 latest/status 소비 계약 재사용 개념. DGS10 데이터는 동일 main HEAD로 고정한 뒤 재조회, 원천 최신성 별도 확인.
- 가격·배당·역사적 구성종목: 무료 접근 및 라이선스/저장/상폐 커버리지 실제 검증 필요. 아직 확정 공급원 없음. 유료 결제 및 제한 회피 금지.

## 데이터 계약

universe snapshot: snapshot_id, as_of, retrieved_at, source_url, hash, issuer_id/CIK, security_id, ticker, exchange, share_class, company_name, sector, currency, member_status. 증권 클래스 보존 및 issuer_id 단위 순위(대표 클래스 기준 명시). 미매핑은 quarantine, 누락을 삭제로 숨기지 않음.
facts: issuer_id, taxonomy, tag, unit, value, period_start/end, fiscal_year/period, filing_date, accession, form, source, retrieved_at, hash. TTM은 분기 중복/누적값 정리, 공시 시점 이후에만 활용, 재작성은 당시에 알려진 값만. 가격: security_id, session_date, unadjusted/adjusted_close, split, dividends, currency, source. 값의 조정 방식 명확히 기록. 기업 시총은 모든 주식 클래스 포함(유동시총과 구분).
metrics: run_id, as_of, issuer_id, metric_id, raw_value, unit, formula_version, input_refs, status, reason. scores: team, metric_scores, eligible_weight, score, rank, industry_percentile, missing_reasons, config_hash. 위험/유동성 상품은 별도 ID/schema. manifest: git_commit, config_hash, raw_hashes, sources, counts, errors, timestamps, independent_review_state.

## 수동 실행 계약 (구현 예정)

python -m shin_lowell universe --as-of YYYY-MM-DD
python -m shin_lowell ingest --universe us --limit 30
python -m shin_lowell screen --team all --as-of YYYY-MM-DD
python -m shin_lowell validate --run-id ID
python -m shin_lowell backtest --config config/screening.v0.1.yaml
위 CLI는 목표 인터페이스이지 이미 구현된 명령 아님. 먼저 U01에 한 개의 실제 end-to-end vertical slice를 완료하고 테스트한다. 파일명·CLI 변경은 문서와 테스트 동시 갱신.

## 검수 및 재개

각 작업 종료 시 산출물 경로, 커밋 SHA, 원천 기준일, 실행 명령과 exit code, 테스트 수, 결과 건수, 오류 및 미완료 다음 작업을 docs/HANDOFF.md 및 운영센터에 저장·재조회. 기록만으로 완료 금지. 실제 소스 데이터로 검증하며 독립 검증이 아니면 자체 검토로 명시. 현재 다음 작업은 위 U06 PARTIAL의 재개 지점에서 역사적 구성·기업행위·대조군을 검증하는 것이다. 기존 운영 작업 변경 금지. 최신 공개 명세와 U01 체크포인트를 읽고 착수. 내부 운영 기록은 권한 있는 사용자가 별도 조회한다.
