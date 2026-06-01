# Camera Perfetto priority review (2026-04-28)

대상 trace
- 2026-04-09 video: `captures/camera-video-perfetto-20260409T074827Z/camera-video-perfetto-20260409T074827Z.perfetto-trace`
- 2026-04-06 launch: `perfetto_traces/cuj-11-camera-20260406T055747Z.perfetto-trace`

핵심 관찰
- 카메라 앱 메인 스레드:
  - 4/9: tid 21675, prio 110 중심(194.8ms), 일부 100/120. runnable 20.8ms로 크지 않음.
  - 4/6 launch: tid 18226, prio 120(25.1ms)+110(19.7ms). launch 중 boost 흔적은 있으나 비정상 급락은 아님.
- 카메라 앱 RenderThread:
  - 4/9 주 RenderThread(tid 21699)는 prio 110 고정, runnable 10.6ms.
  - 4/6 RenderThread(tid 18254)는 prio 110/116 위주, 일부 98(1.3ms). 단발성 변동으로 보이며 지속 저우선순위는 아님.
- SurfaceFlinger:
  - main tid 1953 prio 97 고정, RenderEngine tid 2043 prio 97 고정.
  - SF main runnable 30.2ms/8초, RenderEngine runnable 14.5ms/8초 수준으로 심한 대기 아님.
- system_server launch 관련:
  - android.anim prio 116 고정.
  - ActivityManager 주 스레드(tid 2995) prio 118 중심, 4/9에서 116은 0.032ms뿐.
  - 일부 ActivityManager worker는 130으로 짧게 실행. launch 경로상 이상 징후로 보이지 않음.
- cameraserver:
  - 프레임 처리/상태/대기 스레드 대부분 prio 120.
  - `CDU-20-FramePro` 4/9: prio 120 고정, running 82.8ms.
  - `C3Dev-20-ReqQue` 4/9: prio 98 중심(44.3ms), 120 소량(0.36ms). 큐/요청 처리 역할상 상대 저우선순위일 수 있음.
  - binder:2271_3, binder:2271_5는 prio 120 중심이나 98/110/112로 변동.
- camera provider vendor service:
  - 대형 worker/binder 다수가 prio 120 고정.
  - 일부 binder는 98↔120 변동(예: tid 1896, 1897, 3631 등)하나, 카메라 경로 전체에서 흔한 binder inheritance/작업 유형 차이로 해석 가능.

판단
- critical render/display threads(SurfaceFlinger, camera RenderThread, frame processing)는 대체로 기대되는 높은 우선순위(낮은 numeric prio가 아닌 Linux static prio 기준 97/110/116/118/120 band)로 동작.
- 보이는 priority 변화는 주로 binder/camera worker에서 발생하며, 지속적 저하나 critical path 스레드의 장시간 저우선순위 고정 증거는 없음.
- trace 상 성능 문제를 priority inversion 또는 잘못된 nice/prio 설정 탓으로 직접 연결할 강한 증거는 없음.
- 오히려 일부 provider/cameraserver binder의 runnable 누적(예: vendor binder 다수 400ms대 runnable, cameraserver frame/binder runnable 증가)은 load/serialization/서비스 응답시간 쪽을 추가로 볼 만함.

비고
- trace 테이블에서 직접적인 scheduler class / nice counter는 거의 보이지 않았고, priority 근거는 주로 `sched.priority`와 `thread_state` 기반.
- priority 관련 카운터는 refresh-rate vote 계열만 확인됨 (`VotesStatsReporter...`).
