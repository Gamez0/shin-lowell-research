# SL-US-SCREEN-01 · 보존 및 복구

2026-12-12 KST 검수. **U01~U05 PASS, U06 PARTIAL, 완료 5/7.** 검수 기준 GitHub main `cdeebc6925f5e023837f35644b87d4c23c85f3a4`. U05 기준일은 2026-12-09 21:00 UTC이고 실행 ID는 `u05-20261209-cb0aaf6f0831`이다.

## 검증 결과

- 저장소 루트의 `data/`는 전체 4,388,678,671바이트(디렉터리 포함)다. U05 원본은 `data/u02/sec/`와 `data/u05/sec/`에 있다. 500개 CIK 각각의 SEC Company Facts와 Submissions 원본 1,000개를 기존 수집 manifest의 SHA-256과 대조했다.
- `data/u05/`에 500개 발행사, 1,500개 기업–팀 점수와 9,500개 지표가 있고, `rankings.csv`의 혁신성장팀 적격 발행사는 동순위를 포함해 99개다. U05 manifest의 출력 21개와 코드 14개, U01 승인 증거, U04 파일럿 해시, v0.1 설정을 확인했다. Dolt 로컬 clone 두 곳의 `HASHOF('master')`는 `vu3q8i6do9e58lu552qtb8tg2gb6l28g`와 일치했다.
- U06은 원래 작업공간에서 `python -m scripts.seal_u06 --verify`의 exit 0으로 원천 147개와 결과 13개를 확인했다. 보존 검수에서 역사적 전략이나 백테스트를 실행하지 않았다.
- `PYTHONPATH=data/u02/followup/packages python -m unittest discover -s tests -q`는 exit 0, 34개 통과였다. 별도 작업 경로에서 `python -m scripts.run_u05 --limit 500`을 실행해 exit 0과 모든 단계 manifest, 최종 순위·점수·지표 CSV의 바이트 일치를 확인했다. 기존 `data/u05` 결과는 그대로 보존했다.
- Notion 연구 센터 아래에 적격 99개 기업의 순위, 점수, 가중치 커버리지와 혁신성장팀 6개 지표를 저장했다. 594개 지표 중 계산값 396개, NA 198개 및 사유를 포함한다. 저장 후 99행 전부를 로컬 CSV와 대조했다. 원천 공시나 제한 원본은 포함하지 않았다. Notion 커넥터는 페이지 공유 권한 목록을 반환하지 않아 팀 권한은 독립적으로 확인하지 못했다.

| 검증 파일 | SHA-256 |
| --- | --- |
| `data/u05/manifest.json` | `fbdfe380572ca87e07839db444fcb2b55e10a0acc32bf6b6c776729fa30ae8f9` |
| `data/u05/rankings.csv` | `cbc13f39bfb820b2acc7198ee849fc92d9ba4d4c7454bc995e039be17361f172` |
| `data/u05/metric_values.csv` | `5f5ea37090c63ce9616fafc06c15ba2500b3635e1c21edd805a8d8fdb4f2519e` |
| `config/screening.v0.1.yaml` | `496ccfd13d5b9f7d4c7ebc81ca1960cda1e873f8f72564b7b36d0bcbe821b3e1` |
| 로컬 `data.tar.zst` | `313039057f800155d363bcfbf1c3e821dc8721b3c0e8422b0165d34b2d3d2cc6` |

## 로컬 백업과 복구

작업공간의 저장소 옆 `sl-us-screen-01-backup-2026-12-12/`에 접근 권한을 제한한 별도 백업을 만들었다. `data.tar.zst`는 1,020,610,393바이트이며 6,859개 파일의 압축 해제 바이트를 개별 SHA-256으로 검증했다. `project.bundle`, `SHA256SUMS`, 전체 파일 목록 `data-all.sha256`, 백업 포함 목록 `retained.sha256`, 제외 목록 `excluded.txt`를 함께 보관한다. Git bundle로 새 작업 디렉터리를 만들고 평가 CSV 3개, U05 manifest와 SEC 원본 1개를 복구해 해시가 일치하는지 시험했다.

백업에는 SEC 원본 1,000개와 고정 Dolt clone 1개가 있다. 재복제 권한이 확인되지 않은 State Street 원본·보유내역 사본과 커뮤니티 구성 CSV 2개, 중복 Dolt clone 및 기존 Dolt 사용자 설정은 백업에서 제외했다. 해당 원천은 원래 로컬 경로에 남아 있다. U01 원본 대사나 U06 전체 seal에 필요한 제외 파일은 원래 작업공간에서 확보해야 한다. 권한 범위를 확인하기 전에는 다른 위치로 옮기지 않는다. 이 백업은 같은 작업공간에 있으며 별도 호스트 백업은 없다.

다음은 백업 디렉터리에서 새 경로로 복구하는 명령이다. 완전 압축 해제에는 약 3.61 GB에 더해 재실행 산출물용 공간이 필요하다.

```sh
umask 077
sha256sum -c SHA256SUMS
git clone --branch main "$PWD/project.bundle" /path/to/new-checkout
tar -I zstd -xf data.tar.zst -C /path/to/new-checkout
(cd /path/to/new-checkout && sha256sum -c "$OLDPWD/retained.sha256")
```

Dolt 대조는 복구본의 `data/u02/followup/stocks-db-retry`에서 수행한다. 로컬 Dolt v2.8.2의 `sql -r csv -q "SELECT HASHOF('master') AS revision"`을 사용하고, 기존 사용자 설정 없이 별도 쓰기 가능한 `DOLT_ROOT_PATH`를 지정한다.

## 기존 결과 조회와 오프라인 재실행

`data/u05/rankings.csv`, `team_scores.csv`, `metric_values.csv`는 직접 조회할 수 있다. 팀 점수와 지표의 연결 키는 CIK와 팀이다. Python 3.12.14 Linux x86-64와 로컬 `data/u02/followup/packages`를 사용했다. 확인한 주요 의존성은 PyYAML 6.0.3, lxml 6.1.1, pandas 3.1.2, numpy 2.5.5, exchange-calendars 4.11.3 및 openpyxl 3.1.5이다.

보존본 덮어쓰기를 피하려면 저장소 루트에서 아래처럼 별도 재실행 경로를 만든다. 실행 과정은 원본 폴더에 연결된 입력을 읽고 새 경로의 `data/u05`에만 결과를 쓴다.

```sh
set -eu
source_checkout="$PWD"
replay="$(mktemp -d)"
mkdir -p "$replay/data/u05"
for path in scripts config universe data/u01 data/u02 data/u04; do
  ln -s "$source_checkout/$path" "$replay/$path"
done
for path in collection_manifest.json issuer_plan.json sec market-stream evidence; do
  ln -s "$source_checkout/data/u05/$path" "$replay/data/u05/$path"
done
(cd "$replay" && PYTHONPATH=data/u02/followup/packages python -m scripts.run_u05 --limit 500)
for stage in "$source_checkout"/data/u05/stage-*; do
  if [ -d "$stage" ]; then
    cmp "$stage/manifest.json" "$replay/data/u05/${stage##*/}/manifest.json"
  fi
done
for file in rankings.csv team_scores.csv metric_values.csv; do
  cmp "$source_checkout/data/u05/$file" "$replay/data/u05/stage-500/$file"
done
```

SHA-256 대조 실패 시 대상과 예상 해시를 먼저 기록한다. 백업에 포함된 파일은 새 경로에 복구해 비교하고, 제외 파일은 원래 로컬 보관본에서 확인한다. 이 검수에서 데이터 재수집은 수행하지 않았다.
