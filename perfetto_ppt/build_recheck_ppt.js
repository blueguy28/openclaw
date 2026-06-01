const pptxgen = require('pptxgenjs');
const path = require('path');
const base = '/home/user/.openclaw/workspace';
const pptx = new pptxgen();
pptx.layout = 'LAYOUT_WIDE'; // 13.333 x 7.5
pptx.author = 'OpenClaw subagent';
pptx.company = 'OpenClaw';
pptx.subject = 'Camera Perfetto MP4 recheck';
pptx.title = '카메라 Perfetto 분석 업데이트';
pptx.lang = 'ko-KR';
tpptx = pptx;

const C = {
  navy: '112244', blue: '1E88E5', red: 'C62828', green: '2E7D32', gray: '5A5A5A',
  light: 'FAFBFD', paleBlue: 'E8F5FD', paleOrange: 'FFF3E0', paleGreen: 'E8F5E9', paleGray: 'F8F9FA'
};
function addTitle(slide, title, subtitle='') {
  slide.addText(title, {x:0.45,y:0.18,w:12.2,h:0.38,fontFace:'Malgun Gothic',fontSize:26,bold:true,color:C.navy});
  if (subtitle) slide.addText(subtitle, {x:0.47,y:0.58,w:12.0,h:0.25,fontFace:'Malgun Gothic',fontSize:10,color:C.gray});
}
function addBullets(slide, items, opts={}) {
  const runs = [];
  items.forEach((t,i)=>{
    runs.push({text:t, options:{bullet:{indent:14}, breakLine:true}});
  });
  slide.addText(runs, Object.assign({x:0.8,y:1.4,w:5.5,h:2.0,fontFace:'Malgun Gothic',fontSize:20,color:'222222',paraSpaceAfterPt:7,margin:0.08,breakLine:false,valign:'top'}, opts));
}
function addBox(slide, text, x,y,w,h, fill, line, fontSize=18, bold=false) {
  slide.addText(text,{x,y,w,h,shape:pptx.ShapeType.roundRect,fill:{color:fill},line:{color:line,pt:1.5},radius:0.12,
    margin:0.12,fontFace:'Malgun Gothic',fontSize,fontBold:bold,color:'202020',valign:'mid'});
}

// Slide 1
let s = pptx.addSlide(); s.background = {color:C.light};
addTitle(s,'카메라 Perfetto 분석 업데이트','이전 Perfetto 해석에 MP4 재검증 결과를 결합한 상세판 · 2026-04-09');
addBox(s,'핵심 결론: Perfetto가 포착한 2회의 dropped frame 이벤트는 유효하지만, 사용자가 실제 영상에서 체감하는 증상은 두 번의 미세 끊김보다 시작 직후 약 3.84초 동안 한 프레임이 유지되는 startup hold/freeze에 더 가깝다.',0.6,1.02,12.05,1.0,C.paleBlue,'42A5F5',21,true);
addBullets(s,[
  '관측 레이어 차이: Perfetto는 내부 프레젠트 경로의 개별 deadline miss를 본다.',
  'MP4 재검증은 최종 표시 결과를 본다. 두 drop 시점 모두 같은 첫 프레임 내부에 묻혀 보인다.',
  '따라서 해석은 모순이 아니라 “이벤트”와 “체감 화면”의 관점 차이다.'
],{x:0.88,y:2.35,w:5.9,h:2.55,fontSize:19});
s.addImage({path:path.join(base,'perfetto_ppt','perfetto_vs_video_interpretation.png'),x:7.02,y:1.95,w:5.72,h:3.32});
addBox(s,'보고 포인트: 원인 진단은 Perfetto가, 사용자 체감 설명은 MP4가 더 직접적이다. 둘을 함께 봐야 “왜 2 drop인데 영상은 더 길게 멈춰 보였는가”가 설명된다.',0.78,5.55,11.9,0.78,C.paleGray,'BDBDBD',18,false);

// Slide 2
s = pptx.addSlide();
addTitle(s,'1. 이전 Perfetto 분석 요약','기존 자료(perfetto_ppt) 기반 요약');
s.addImage({path:path.join(base,'perfetto_ppt','camera_drop_comparison.png'),x:0.55,y:1.18,w:5.8,h:3.26});
s.addImage({path:path.join(base,'perfetto_ppt','camera_trace_problem_timeline.png'),x:6.52,y:1.18,w:6.23,h:3.29});
addBullets(s,[
  '이전 결론: 1GHz 조건에서 dropped frame이 4건까지 증가했고, 2GHz에서는 1건, 3GHz에서는 0건으로 감소.',
  '해석: 기능 오류라기보다 초기 렌더/합성/프레젠트 경로의 시간 예산 부족 성격이 강함.',
  '특히 카메라 시작 구간에서 SurfaceFlinger present 타이밍 miss가 병목으로 의심됨.'
],{x:0.76,y:4.85,w:12.0,h:1.7,fontSize:19});

// Slide 3
s = pptx.addSlide();
addTitle(s,'2. MP4 재검증 방법과 핵심 수치','recheck/analysis_notes.txt 기반');
addBox(s,'재검증 방법',0.65,1.12,1.85,0.42,C.paleOrange,'FFB74D',18,true);
addBullets(s,['ffprobe로 per-frame PTS/duration 확인','0.000s, 2.146s, 2.563s, 3.843s, 3.933s, 4.500s 시점의 still frame 추출','PIL/ImageChops로 이미지 동일성 비교'],{x:0.78,y:1.6,w:5.3,h:1.75,fontSize:19});
addBox(s,'핵심 타이밍 팩트',0.65,3.95,2.15,0.42,C.paleGreen,'81C784',18,true);
addBullets(s,['총 영상 길이 약 12.12s / 총 decoded frame 254개','정상 구간 median frame duration 약 16.9ms','첫 decoded frame(f01) duration = 3.842522s','둘째 frame(f02) 시작 시점 = 3.842522s'],{x:0.78,y:4.42,w:5.3,h:1.9,fontSize:19});
addBox(s,'직접 비교 결과',6.2,1.12,2.0,0.42,C.paleBlue,'64B5F6',18,true);
addBullets(s,['frame_2.146s vs frame_2.563s: RMS diff 0.0','frame_2.563s vs frame_3.843s: RMS diff 0.0','즉 Perfetto가 drop으로 본 두 시점 모두 동일한 정지 화면 안에 존재'],{x:6.33,y:1.6,w:6.0,h:1.75,fontSize:19});
s.addImage({path:path.join(base,'captures','camera-video-perfetto-20260409T074827Z','recheck','timeline_montage.png'),x:7.15,y:3.45,w:4.2,h:3.0});

// Slide 4
s = pptx.addSlide();
addTitle(s,'3. 화면 변화 시점: 실제로는 언제 움직이기 시작했나','정지 화면 유지 → 첫 변화 → 실제 동작 전개');
const imgdir = path.join(base,'captures','camera-video-perfetto-20260409T074827Z','recheck');
[
  ['frame_0.000s.png','0.000s\n첫 화면',0.55],
  ['frame_2.146s.png','2.146s\nPerfetto drop #1',3.25],
  ['frame_2.563s.png','2.563s\nPerfetto drop #2',5.95],
  ['frame_3.843s.png','3.843s\nf02 시작',8.65],
].forEach(([fn, label, x])=>{
  s.addImage({path:path.join(imgdir,fn),x:x,y:1.28,w:2.1,h:2.1});
  s.addText(label,{x:x,y:3.45,w:2.1,h:0.55,fontFace:'Malgun Gothic',fontSize:16,bold:true,align:'center',color:C.navy});
});
[
  ['frame_3.933s.png','3.933s\n아직 변화 작음',2.0],
  ['frame_4.500s.png','4.500s\n실제 움직임 명확',5.2],
  ['contact_selected.png','선택 비교 montage',8.4],
].forEach(([fn,label,x])=>{
  s.addImage({path:path.join(imgdir,fn),x:x,y:4.22,w:2.5,h:2.0});
  s.addText(label,{x:x,y:6.28,w:2.5,h:0.48,fontFace:'Malgun Gothic',fontSize:15,bold:true,align:'center',color:C.navy});
});
addBox(s,'관찰 포인트: 2.146s와 2.563s는 눈으로 봐도 동일 화면이다. 최초 의미 있는 화면 전환은 약 3.84s 이후이며, 체감상 “움직이기 시작했다”라고 느낄 수준은 4.5s 근처에서 더 분명하다.',0.75,6.78,12.0,0.45,C.paleOrange,'FFB74D',16,true);

// Slide 5
s = pptx.addSlide();
addTitle(s,'4. Perfetto 해석 vs 영상 해석 비교','왜 “2 dropped frames”가 영상에서는 “두 번 끊김”으로 보이지 않았나');
s.addImage({path:path.join(base,'perfetto_ppt','perfetto_vs_video_interpretation.png'),x:0.55,y:1.05,w:12.15,h:6.15});

// Slide 6
s = pptx.addSlide();
addTitle(s,'5. 의미와 후속 액션','분석 결과를 어떻게 해석하고 무엇을 봐야 하는가');
addBox(s,'의미',0.7,1.15,1.0,0.4,C.paleBlue,'64B5F6',18,true);
addBullets(s,[
  'Perfetto의 2 drop은 “오탐”이 아니다. 내부 파이프라인에서 실제로 deadline miss가 있었다는 신호다.',
  '다만 사용자 관점의 증상 설명은 개별 drop 수보다 첫 프레임이 얼마나 오래 붙잡혀 있었는지가 더 중요하다.',
  '즉 QA/UX 관점 보고서에는 “startup freeze ~3.84s”를 전면에 두고, Perfetto 2 drop은 근거 데이터로 보조 설명하는 편이 맞다.'
],{x:0.85,y:1.68,w:12.0,h:2.0,fontSize:20});
addBox(s,'추천 후속 점검',0.7,4.1,1.75,0.4,C.paleOrange,'FFB74D',18,true);
addBullets(s,[
  '카메라 launch 직후 첫 유효 preview frame이 앱/SurfaceFlinger/HWC 중 어디에서 지연되는지 추가 계측',
  '첫 preview buffer 도착 시점, SF latch 시점, actual present 시점을 동일 기준축으로 정렬',
  '보고 시 표현 권장: “Perfetto상 2 drop, 사용자 체감상 약 3.84초 startup freeze”'
],{x:0.85,y:4.62,w:12.0,h:1.7,fontSize:20});
addBox(s,'주의사항: 본 결론은 MP4 timeline이 Perfetto capture start와 충분히 정렬된다는 가정 위에 있다. 다만 정렬 오차를 감안해도 2.146s~2.563s 구간이 동일 정지화면이라는 점은 매우 강하게 지지된다.',0.85,6.45,12.0,0.55,C.paleGray,'BDBDBD',16,false);

pptx.writeFile({ fileName: path.join(base,'perfetto_ppt','camera_perfetto_video_recheck_20260409_detailed_ko.pptx') });
