# 사물인터넷 Project 2 · FlexFL 통신량과 종료 비용

[서베이 논문: A Comprehensive Survey on Communication-Efficient Federated Learning in Mobile Edge Environments (Jia et al., 2025)](https://doi.org/10.1109/COMST.2025.3535957) · [구현체 논문: Federated Learning for a Dynamic Edge](https://www.mdpi.com/1424-8220/25/12/3812) · [원본 저장소](https://github.com/leoalmPT/FlexFL) · [MDPI 실험 기준 커밋](https://github.com/leoalmPT/FlexFL/commit/b3eb87c0e089ffe43f6b419bb84e7136d63acc2c)

FlexFL의 비동기 연합학습에서 고정 목표까지 실제로 사용한 모델 업데이트와 종료 직전에 보내고 버린 업데이트를 구분했다. **WSL2 Ubuntu CPU 단일 PC**에서 Zenoh로 서버 1개와 워커 10개를 연결했다. 논문의 분산 환경과 장비·네트워크 구성이 다르므로, 결과는 이 단일 PC 조건을 대상으로 한다.

## 두 가지 변경

1. **업데이트 압축.** 워커→서버 WORK_DONE의 직렬화 결과에만 zlib 레벨 1을 적용한다. 표식을 포함해 더 작을 때 압축하고, 서버는 원래 바이트로 복원해 디코딩한다. 다른 메시지는 원래 형식을 사용한다. 압축판으로 실험할 때 서버와 워커의 FINAL_CODEC 값을 맞춘다.
2. **종료 직전 배정 제한.** 서버의 실제 반영 수와 진행 중인 작업 수로 남은 목표를 계산한다. 진행 중인 작업으로 목표를 채울 수 있으면 추가 학습을 배정하지 않는다. 워커 이탈 시 진행 중인 작업을 제거한 뒤 다시 배정 여부를 확인한다.

[WorkerManager.py](src/flexfl/builtins/WorkerManager.py) · [update_codec.py](src/flexfl/update_codec.py) · [DecentralizedAsync.py](src/flexfl/fl_algos/DecentralizedAsync.py)

## 결과

원본·압축만·배정 제한만·결합 조건을 시드 42~46에서 두 묶음 실행했다. **40회 모두 서버 반영 70건**이었다. 각 묶음에서 원본과 압축만은 시드별 워커 송신 **77건**, 배정 제한만과 결합은 **70건**이었다. 결합판의 같은 시드 원본 대비 **양방향 모델 메시지 바이트** 절감률은 1차 12.32630%, 2차 12.32540%였다.

| 조건 | 워커 송신 | 서버 반영 | 1차 양방향 절감 | 2차 양방향 절감 |
|---|---:|---:|---:|---:|
| 원본 | 77 | 70 | 기준 | 기준 |
| 압축만 | 77 | 70 | 3.557% | 3.557% |
| 배정 제한만 | 70 | 70 | 9.091% | 9.091% |
| 결합 | 70 | 70 | 12.326% | 12.325% |

바이트 수는 워커 WORK_DONE과 서버 WORK 모델 메시지의 **애플리케이션 송신량**이다. 4바이트 송신자 ID와 사용한 압축 표식은 포함하고 네트워크 헤더·제어 메시지는 제외했다. 시드별로 두 방향을 합산하고 같은 묶음 같은 시드 원본 대비 절감률을 구한 뒤 다섯 값의 산술평균을 냈다. **이 실험은 MCC 향상이나 실제 네트워크에서의 속도 개선을 입증하지 않는다.**

![두 묶음 모델 메시지 송신량](project2/figures/model_traffic.svg)

[40회 실행 결과](project2/results/runs_40.csv) · [조건별 평균·표본표준편차](project2/results/summary.csv) · [송신·반영 근거 안내](project2/results/evidence/README.md)

## 실행 원리와 순서

WSL2 Ubuntu의 x86_64 환경에서 uv, curl, taskset(util-linux), ss(iproute2)를 준비한다. Python 3.12.16과 실제 10워커 기준 환경의 고정 패키지는 [requirements.txt](project2/requirements.txt)에 기록했다. 당시 최종 런처는 이 목록에 대한 버전·import 검사 후 환경을 채택했으며, 최종 실행만의 별도 pip freeze는 없다. 데이터·가상환경·결과는 기본적으로 WSL 홈의 ~/.local/share/flexfl-project2 아래에 생긴다. FLEXFL_PROJECT2_HOME 절대경로로 바꿀 수 있다.

1. [데이터 준비](project2/scripts/prepare.sh). 공개 NF-UNSW-NB15-v2를 내려받아 원본 해시를 검사한다. 또는 같은 CSV의 로컬 경로를 넘긴다. 원본 전처리와 10워커 분할을 사용한다.

       bash project2/scripts/prepare.sh
       # 자동 다운로드가 불가능한 경우
       bash project2/scripts/prepare.sh /path/to/NF-UNSW-NB15-v2.csv

2. [한 조건·시드 실행](project2/scripts/run.sh). 한 터미널에서 서버와 워커를 자동 실행한다. 기존 로그의 [프로세스 명령](project2/scripts/baseline-commands.json)으로 시작하고 포트·코어·시드를 실행에 맞춰 설정한다.

       bash project2/scripts/run.sh original 42
       bash project2/scripts/run.sh compression 42
       bash project2/scripts/run.sh budget 42
       bash project2/scripts/run.sh combined 42

3. 결과 경로의 result.json과 trial 아래 로그를 확인한다. [그래프 생성](project2/figures/generate.py)은 기존 summary.csv만 읽으며 matplotlib이 필요하다.

       python project2/figures/generate.py

로컬 3 epoch, 배치 1024, 학습률 0.0001, 반영 계수 0.3, 참여 기준 7, 검증 10회·총 반영 70건, patience 11 및 target_score 2로 실행한다. 기본 원본 조건과 압축만 조건에는 실제 실행에서 쓴 [배정 제한 없는 계측 코드](project2/scripts/variants/DecentralizedAsync.py)를 적용한다. 제출용 스크립트는 기존 코드와 기록을 바탕으로 경로를 정리했으며, 이 브랜치를 만들면서 학습을 다시 실행하지 않았다.

## 원본과 기여 범위

원본 코드 구조, 작성자 표기와 [라이선스](LICENSE)를 유지한다. 이번 기여는 WORK_DONE 압축, 종료 배정 제한, 계측 및 기존 실험의 재현 문서화다. 기존 기반 코드와 원본 연구의 저작권·공로는 원 저작자에게 있다.

---
# Flexible Federated Learning Framework
This repository is a code basis to create and compare different resilient FL approaches
