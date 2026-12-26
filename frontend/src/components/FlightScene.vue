<template>
  <svg class="overview-sky" viewBox="0 0 740 200" preserveAspectRatio="xMaxYMid slice" fill="none" aria-hidden="true">
    <defs>
      <linearGradient id="sky" x1="630" y1="0" x2="610" y2="185" gradientUnits="userSpaceOnUse">
        <stop stop-color="var(--zenith)" />
        <stop offset=".66" stop-color="var(--horizon)" />
        <stop offset="1" stop-color="var(--haze)" />
      </linearGradient>
      <linearGradient id="fade"><stop stop-color="white" stop-opacity="0" /><stop offset=".45" stop-color="white" /></linearGradient>
      <linearGradient id="slope" x1="490" y1="78" x2="581" y2="203" gradientUnits="userSpaceOnUse">
        <stop stop-color="var(--rock)" /><stop offset="1" stop-color="var(--ridge)" />
      </linearGradient>
      <linearGradient id="wing" x2=".75" y2="1">
        <stop stop-color="white" /><stop offset="1" stop-color="#d6e3ff" />
      </linearGradient>
      <linearGradient id="fold" x1=".8" x2=".12" y2=".85"><stop stop-color="#868ef7" /><stop offset="1" stop-color="#474fcf" /></linearGradient>
      <radialGradient id="glow"><stop stop-color="var(--sun)" stop-opacity=".65" /><stop offset="1" stop-color="var(--sun)" stop-opacity="0" /></radialGradient>
      <mask id="sky-edge"><path fill="url(#fade)" d="M0 0h740v200H0z" /></mask>
    </defs>
    <g mask="url(#sky-edge)">
      <path d="M0 0h740v200H0z" fill="url(#sky)"/>
      <circle cx="594" cy="104" r="153" fill="url(#glow)"/>
      <circle cx="594" cy="104" r="51" fill="var(--sun)"/>
      <g stroke="white" opacity=".4">
        <circle cx="594" cy="104" r="66" />
        <circle cx="594" cy="104" r="83" stroke-dasharray="1 5" />
      </g>
      <g fill="white" opacity=".77">
        <path d="m310 26 1.5 5 5 1.5-5 1.5-1.5 5-1.5-5-5-1.5 5-1.5zm365 18 1.4 4.6 4.6 1.4-4.6 1.4L675 56l-1.4-4.6L669 50l4.6-1.4zM219 66l1.4 4.6L225 72l-4.6 1.4L219 78l-1.4-4.6L213 72l4.6-1.4z"/>
        <circle cx="646" cy="22" r="1.5"/><circle cx="346" cy="44" r="1.4"/><circle cx="706" cy="73" r="1.7"/>
        <circle cx="399" cy="20" r="1.5"/><circle cx="244" cy="35" r="1.5"/><circle cx="524" cy="81" r="1.4"/>
      </g>
      <g fill="var(--cloud)">
        <path d="M82 103q35-6 61-5c14-9 22-8 35-8 6-24 37-22 43-8 14-4 26 0 31 9 30-2 32 9 72 12Z"/>
        <path d="M584 98q26-6 59-6c9-8 19-9 29-8 17-24 48-20 60-9l10-2v25Z" opacity=".9"/>
        <path d="M293 127q27-2 35-7c12-9 18-5 29-6q13-15 33-5 8-4 14 0c8 10 53 9 60 18Z" opacity=".68"/>
        <path d="M533 81h91l-38-2-13-2Zm61 29h96l-52-4Z"/>
      </g>
      <path fill="var(--distant)" d="m98 152 99-28 29 4 45-15 66 31 47-13 19 2 56-21 31 8 58-35 35 20 27 19 30-14 11-1 58-32 33 10v114H98Z"/>
      <path fill="var(--cloud)" d="m459 112 31 8 58-35 35 20-37-14-12 15 3-8-43 27Zm196 7 54-42 33 10v5l-34-10-32 31 4-10Z"/>
      <path fill="var(--mid)" d="M40 200v-28l97-34 31 11 27-14 60 10 72 19 47-12 40-19 13 4 32-13 33 8 12-5 22-9 18-2 29-11 12 5 31-6 33 8 43-20 24 9 26 10v88Z"/>
      <path fill="url(#slope)" d="m245 200 64-30 18-4 18-8 53-10 24-12 27 3 61-36 15 5 13-6 54 28 46-14 44 16 60-24v93Z"/>
      <path fill="var(--ice)" d="m398 148 24-12 27 3 61-36 15 5 13-6 54 28-42-12-12-11 5 11-26-7-13 13 4-14-42 28-21 6-26-4Z"/>
      <path fill="var(--ridge)" opacity=".64" d="m510 103-4 17-31 39 35-22 20-5 8-30-13 6z"/>
      <path fill="var(--fog)" d="M160 188c80-7 121-26 195-21 91 7 128-24 207-7 37 8 99-39 180-31v71H160Z"/>
      <path fill="var(--near)" d="m258 201 89-18 51-10 21-3 46-12 32-2 32 3 69-17 44-25 22-4 29-10 49-21v119Z"/>
      <path fill="var(--ridge)" d="M471 200c53-6 117-31 155-34l53-23 27-3 36-17v77Z"/>
      <path d="M100 168C238 170 341 91 302 77c-36-14-45 49 29 35 37-7 65-28 82-39"
        stroke="var(--trail)" stroke-width="1.8" stroke-linecap="round" stroke-dasharray="5 6" />
      <g class="plane">
        <path d="m384 55 148-35-93 81-11-32Z" fill="url(#fold)"/>
        <path d="m384 55 148-35-105 51Z" fill="url(#wing)"/>
        <path d="m427 71 12 30 7-26 86-55Z" fill="#5360df"/>
        <path d="m439 101 29-21-22-5Z" fill="#303caa"/>
        <path d="m446 75 86-55-37 74Z" fill="url(#wing)"/>
        <path d="m446 75 86-55-40 62Z" fill="#fcfdff"/>
      </g>
    </g>
  </svg>
</template>

<style scoped>
.overview-sky {
  --zenith: #a6bafa; --horizon: #e2daff; --haze: #fce4ef; --sun: #fffbf0; --cloud: #f4f4ff;
  --distant: #b7b8eb; --mid: #a0a4ec; --rock: #737edc; --ridge: #525ec9;
  --ice: #dddfff; --fog: #adb8ff; --near: #7d8af1; --trail: #6b72db;
  mask-image: linear-gradient(90deg,transparent,black 26%); pointer-events: none; position: absolute; height: 100%; width: min(65%, 780px); top: 0; right: 0;
}
[data-theme="dark"] .overview-sky {
  --zenith: #273270; --horizon: #514e99; --haze: #ad7aba; --sun: #f5dbd9; --cloud: #6965a4;
  --distant: #615a9b; --mid: #47467f; --rock: #3b4289; --ridge: #1c2459;
  --ice: #a5a4f1; --fog: #515395; --near: #333b77; --trail: #bdcaff;
}
.plane { filter: drop-shadow(0 7px 8px #303d9c35); transition: transform .65s cubic-bezier(.22,.61,.36,1) }
.banner:hover .plane { transform: translate(6px,-3px) }
@media (min-width: 911px) and (max-width: 1140px) {
  .overview-sky { mask-image: linear-gradient(90deg, transparent 25%, black 60%) }
}
@media (max-width: 910px) {
  .overview-sky { width: min(74%, 410px); height: 96px; mask-image: linear-gradient(90deg,transparent,black 32%), linear-gradient(black 68%,transparent); mask-composite: intersect }
}
</style>
