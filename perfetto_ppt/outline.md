# cuj-11-camera Perfetto 요약

## Slide 1. 요약 및 결론
- 대상: cuj-11-camera-20260326T074903Z.perfetto-trace
- 1GHz 조건에서 dropped frame 4건 발생
- 동일 시나리오 비교: 2GHz는 1건, 3GHz는 0건
- 결론: 병목은 카메라 실행 전체가 아니라 초기 프레임 표시 시점의 SurfaceFlinger/프레젠트 경로 지연에 더 가깝다
- 시사점: CPU 클럭 여유가 늘면 드롭이 빠르게 줄어들므로, 초기 렌더/합성/프레젠트 구간 최적화가 우선

## Slide 2. 클럭 비교
- 1GHz: 4 frame drops
- 2GHz: 1 frame drop
- 3GHz: 0 frame drops
- 해석: 주파수 상승에 따라 드롭이 단조 감소
- 즉, 고정적인 기능 오류보다 시간 예산 부족(deadline miss) 성격이 강함

## Slide 3. 문제 구간 설명
- 약 +126ms 부근에서 병목 구간이 커짐
- 대표 지연 프레임: 77.7ms, 43.4ms late-present
- 이 구간에서 SurfaceFlinger 쪽 present 타이밍 미스가 누적되어 1GHz 기준 4건 드롭으로 연결
- 직접 trace 스크린샷 대신, 추출된 timing fact 기반 도식화 사용
