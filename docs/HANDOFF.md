# Codex handoff — public-safe edition

대상 공개 저장소 Gamez0/shin-lowell-research. 무료 데이터, S&P 500 전체, v0.1 실험. 문서 초기화 단계; 실제 수집/테스트 미완료. 공개 가능한 연구 코드와 일반화한 명세만 저장한다.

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

각 작업 종료 시 산출물 경로, 커밋 SHA, 원천 기준일, 실행 명령과 exit code, 테스트 수, 결과 건수, 오류 및 미완료 다음 작업을 docs/HANDOFF.md 및 운영센터에 저장·재조회. 기록만으로 완료 금지. 실제 소스 데이터로 검증하며 독립 검증이 아니면 자체 검토로 명시. 현재 first pending = U01. 기존 운영 작업 변경 금지. 최신 공개 명세와 U01 체크포인트를 읽고 착수. 내부 운영 기록은 권한 있는 사용자가 별도 조회한다.
