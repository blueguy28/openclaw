# Camera process relevance/interference review (2026-04-28)

대상 trace: `perfetto_traces/cuj-11-camera-20260406T055747Z.perfetto-trace`
- 이유: 최근 camera launch/validation 성격의 trace 중 launch CUJ 분석에 가장 직접적.
- 기준 시점: camera main thread(`com.sec.android.app.camera` / tid 18226) 첫 sched slice `949115954126012`.

## Launch window 집계
### 0~200ms after camera main start
- `system_server`: run 154.4ms / runnable 171.1ms
- `camera.provider-service_64`: run 137.3ms / runnable 49.3ms
- `com.sec.android.app.camera`: run 96.0ms / runnable 216.9ms
- `com.android.systemui`: run 41.5ms / runnable 61.8ms
- `surfaceflinger`: run 22.4ms / runnable 6.1ms
- `logd`: run 16.0ms / runnable 39.1ms
- `launcher`: run 10.6ms / runnable 21.8ms
- `sdhms`: run 7.6ms / runnable 25.0ms
- `cameraserver`: run 7.1ms / runnable 5.2ms

### 0~400ms after camera main start
- `system_server`: run 212.4ms / runnable 196.1ms
- `camera.provider-service_64`: run 197.1ms / runnable 67.8ms
- `com.sec.android.app.camera`: run 130.2ms / runnable 219.5ms
- `com.android.systemui`: run 49.4ms / runnable 66.8ms
- `com.sec.android.app.soundalive`: run 40.4ms / runnable 8.8ms
- `surfaceflinger`: run 38.4ms / runnable 8.8ms
- `logd`: run 23.1ms / runnable 50.6ms
- `launcher`: run 12.8ms / runnable 22.8ms
- `sdhms`: run 10.5ms / runnable 26.6ms
- `cameraserver`: run 10.1ms / runnable 5.4ms
- `smartsuggestions`: run 7.8ms / runnable 7.6ms

## Category 1 — directly related to camera CUJ
- `com.sec.android.app.camera`
  - main thread 44.8ms run, RenderThread 22.6ms run.
  - binder threads also several ms씩 실행. 앱 launch/초기 UI 구성의 직접 주체.
- `/system/bin/cameraserver`
  - binder `2271_3` 7.87ms run, provider 요청 직전/직후 연결.
  - `C3Dev-*`, `CDU-*` threads shortly appear just after app start.
- `/vendor/bin/hw/vendor.samsung.hardware.camera.provider-service_64`
  - launch 직후 binder workers가 집중 실행 (예: binder:1865_2 30.6ms, binder:1865_6 26.7ms, binder:1865_3 17.9ms).
  - camera open / HAL bring-up 경로의 직접 구성원.

## Category 2 — indirectly supporting / system-related
- `system_server`
  - ActivityManager / android.anim / CameraService_w / binder threads 다수. 앱 시작 orchestration, window transition, service mediation 역할.
- `/system/bin/surfaceflinger`
  - surfaceflinger main 19.8ms, binder/RenderEngine 포함. preview UI 표시/합성에 필수.
- `com.android.systemui`
  - run/runnable 규모가 꽤 크지만, launch transition·status/nav bar·window animation 관점에서 보조적 관련성이 있음.
- `com.sec.android.app.launcher`
  - 홈에서 카메라 launch 시 전환 상대편. 직접 camera 기능은 아니지만 launch scene 일부.
- `/vendor/bin/hw/vendor.qti.hardware.display.composer-service`
  - display composition 지원.

## Category 3 — interference candidates (less clearly relevant, but active during launch)
주의: “불필요”라고 단정할 수는 없고, launch critical path와의 직접 연관성이 약한데도 CPU/runnable/activity가 관측된 후보들.

- `com.sec.android.app.soundalive`
  - 0~400ms run 40.4ms. camera launch와 직접 관련성은 낮아 보이며, launch 초반 CPU 점유 후보.
- `/system/bin/logd`
  - 0~400ms run 23.1ms / runnable 50.6ms. 다수의 logging이 스케줄링 경쟁을 만들 가능성.
- `com.sec.android.sdhms`
  - 0~400ms run 10.5ms / runnable 26.6ms. 성능/헬스 모니터링 성격으로 보이며 camera CUJ 직접성은 낮음.
- `com.samsung.android.smartsuggestions`
  - 0~800ms run 39.7ms / runnable 9.5ms. camera open과 직접 관계가 약한 백그라운드 앱 activity 후보.
- `com.samsung.aasaservice`
  - 0~400ms run 6.9ms. launch 순간 동시 activity가 있음.
- `com.samsung.android.spay`, `com.sec.android.diagmonagent`, `/apex/com.android.os.statsd/bin/statsd`, `/vendor/bin/hw/rild`
  - 각자 run/runnable 규모는 중간 이하이지만 launch 창에 동시 활성.
- `erofs_worker/7`
  - 23.7ms run. app/code/resource page-in과 연관될 수 있어 완전히 외생적이라 보기 어렵지만, I/O 비용 관점에서는 지연 원인 후보.
- `traced_probes`
  - 22~32ms run. 측정 인프라 오버헤드라서 제품 동작 interference와는 별개로 해석 필요.

## Guardrails / interpretation
- 이 trace에서는 priority inversion 증거보다, camera/provider/system_server 외 프로세스들이 launch 초반 CPU/runnable slot을 일부 나눠 쓰는 그림이 더 분명함.
- 특히 interference candidate는 “제거 대상”이 아니라, launch CUJ와의 직접 관련이 약한 동시 activity 후보로 보는 것이 적절.
