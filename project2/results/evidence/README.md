# 결과 근거 자료

기존 두 무장애 비교 묶음의 send-audit.csv와 관리 서버 log_0.jsonl에서 공개 가능한 열만 추출했다. batch, condition, seed가 runs_40.csv의 행을 식별하고, 실행 안에서 task 및 applied_index가 송신과 반영을 연결한다. 결과를 다시 실행해서 생성하지 않았다.

- [worker_sends.csv](worker_sends.csv)는 실제 WORK_DONE 송신 2,940건이다. app_bytes는 송신자 ID 4바이트가 포함된 바이트 수다. applied_index가 0이면 해당 송신은 최종 서버 가중치에 미반영됐다.
- [server_applied.csv](server_applied.csv)는 서버의 실제 가중치 반영 이벤트 2,800건이다. elapsed_s의 원점은 해당 서버의 start 이벤트다.
- [runs_40.csv](../runs_40.csv)의 검증 시간은 서버 start부터 마지막 validation_end까지다. 종료 대기는 마지막 검증 완료부터 마지막 자식 프로세스 종료 관측까지로, 저장된 기존 측정값이다.
- [summary.csv](../summary.csv)의 SD는 표본표준편차이다. 절감률은 같은 묶음·시드의 원본 대비 방향별 또는 양방향 바이트로 계산했다.

사용자명, 개인 경로, 패킷 내용, 데이터셋 및 체크포인트는 포함하지 않았다.
