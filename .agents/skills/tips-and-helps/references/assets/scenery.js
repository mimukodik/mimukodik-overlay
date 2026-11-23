/* Christmas scenery generators. Each function returns SVG markup as a string.
   Coordinates, colours and counts are exact; nothing here is random. */
let artSerial = 0;
const series = (count, draw) => Array.from({length: count}, (_, i) => draw(i)).join('');
function spark(x, y, r, color = '#ffdb91') {
  return `<path transform="translate(${x} ${y}) scale(${r})" fill="${color}" d="M0-1 .16-.19 1 0 .16.17 0 1-.16.17-1 0-.16-.19Z"/>`;
}
function star(x, y, r, color = '#ffd77f') {
  const points = series(10, i => {
    const a = Math.PI * i / 5 - Math.PI / 2, d = r * (i % 2 ? .44 : 1);
    return (x + Math.cos(a) * d).toFixed(1) + ',' + (y + Math.sin(a) * d).toFixed(1) + ' ';
  });
  return `<polygon points="${points}" fill="${color}" />`;
}
function pine(x, y, h, color, lit = false) {
  const w = h * .31;
  return `<g transform="translate(${x} ${y})">
    <path fill="${color}" d="M0 ${-h}l${w*.53} ${h*.41}-${w*.26} -${h*.04} ${w*.51} ${h*.3}-${w*.32} -${h*.045} ${w*.56} ${h*.36}Q0 ${h*.035} ${-w} ${-h*.015}l${w*.54} -${h*.35}-${w*.32} ${h*.04} ${w*.52} -${h*.30}-${w*.23} ${h*.04}Z"/>
    ${lit ? series(18,i=>{const t=(i+2)/21; return `<circle cx="${Math.sin(t*28)*w*t*.8}" cy="${-(1-t)*h}" r="${h*.009}" fill="${i%3?'#ffe4a7':'#f39491'}"/>`;}) : ''}
  </g>`;
}
function garland(x, y, w, sag, n, c = '#f9cf87') {
  return `<g fill="${c}"><path d="M${x} ${y}q${w/2} ${sag*2} ${w} 0" fill="none" stroke="${c}" opacity=".6"/>
  ${series(n, i => {const t = (i+1)/(n+1), yy = y + 4*sag*t*(1-t);
    return `<path d="M${x+w*t} ${yy}v3" stroke="${c}"/><ellipse cx="${x+w*t}" cy="${yy+4}" rx="1.5" ry="2.4"/>`;})}</g>`;
}
// Reusable paper-theatre scenery. All coordinates are local to the illustrated piece.
const prop = (name, x, y, scale = 1, angle = 0) =>
  `<use href="#korzo-${name}" transform="translate(${x} ${y}) rotate(${angle}) scale(${scale})"/>`;

function theatreDefinitions() {
  const needles = series(14, i => {
    const x = 2 + i * 3.85, reach = 5 + 11 * Math.sin((i + 1) / 16 * Math.PI);
    return `M${x} 0q4 -3 ${reach} -${reach*.75}M${x+1} 1q4 4 ${reach*.9} ${reach*.65}`;
  });
  const fir = (x,y,angle,scale) => prop('sprig',x,y,scale,angle);
  const wreathLeaves = series(16,i => `<g transform="rotate(${i*22.5})">${fir(0,-22,6,.5)}</g>`);
  const rays = series(7, i => `<g transform="rotate(${i*360/7})"><path d="M0 0 -6.5 -12 0 -39Z" fill="#ffdf94"/><path d="M0 0V-39L6.5-12Z" fill="#ce8d49"/><path d="M0-7v-22m-3 12 2-4m4 4-2-4m-5 9 2-3m6 4-2-3" fill="none" stroke="#fff0bd" stroke-width=".65"/></g>`);
  const boughs = series(7, i => {
    const y=-153+i*21, w=11+i*8;
    return `<path d="M0 ${y-22} Q${w*.35} ${y+5} ${w} ${y+19} Q${w*.72} ${y+19} ${w*.55} ${y+15} Q${w*.42} ${y+24} 0 ${y+21} Q-${w*.4} ${y+25} -${w*.67} ${y+16} L-${w} ${y+19} Q-${w*.27} ${y+1} 0 ${y-22}Z" fill="${i%2?'#255646':'#346651'}"/><path d="M-${w*.92} ${y+18}Q-${w*.55} ${y+19} -${w*.28} ${y+7}M${w*.29} ${y+11}Q${w*.67} ${y+17} ${w*.94} ${y+18}" fill="none" stroke="#7c9973" stroke-width="1.5"/>`;
  });
  const tinsel = series(5, i => {
    const y=-135+i*26, w=11+i*9;
    return `<path d="M-${w} ${y} Q0 ${y+22} ${w+2} ${y+8}" fill="none" stroke="#d5ad65" stroke-width="1.5"/>` +
      series(7,j => `<circle cx="${-w+(2*w+2)*j/6}" cy="${y+8*j/6+15*Math.sin(j/6*Math.PI)}" r="${j%2?1.75:2.1}" fill="#ffe6aa"/>`) +
      prop('bauble', (i%2?-1:1)*w*.62,y+11,.21+i*.013);
  });
  return `<svg class="prop-library" aria-hidden="true" focusable="false"><defs>
    <radialGradient id="korzo-lantern-light"><stop stop-color="#ffdc8c" stop-opacity=".35"/><stop offset=".35" stop-color="#ffcb7a" stop-opacity=".15"/><stop offset="1" stop-color="#ffbf6c" stop-opacity="0"/></radialGradient>
    <linearGradient id="korzo-crimson"><stop stop-color="#762133"/><stop offset=".36" stop-color="#b73b4d"/><stop offset=".57" stop-color="#d65a60"/><stop offset="1" stop-color="#8e263b"/></linearGradient>
    <radialGradient id="korzo-globe" cx="35%" cy="24%" r="82%"><stop stop-color="#ffb2a5"/><stop offset=".2" stop-color="#d75a60"/><stop offset=".65" stop-color="#ac3549"/><stop offset="1" stop-color="#612737"/></radialGradient>
    <linearGradient id="korzo-lantern-glass" x2="0" y2="1"><stop stop-color="#ffefbe"/><stop offset=".65" stop-color="#ffd480"/><stop offset="1" stop-color="#da9661"/></linearGradient>
    <linearGradient id="korzo-nightsky" x2="0" y2="1"><stop stop-color="#102c32"/><stop offset=".53" stop-color="#254849"/><stop offset=".82" stop-color="#80555a"/><stop offset="1" stop-color="#ad7969"/></linearGradient>
    <g id="korzo-paper-star">${rays}<circle r="2.3" fill="#fff2c9"/></g>
    <g id="korzo-sprig"><path d="M0 0Q21 1 62-1" fill="none" stroke="#46694f" stroke-width="1.5"/><path d="${needles}" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round"/></g>
    <g id="korzo-bough" color="#31705a">${fir(0,0,-16,.98)}${fir(6,0,22,.92)}<g color="#517c60">${fir(13,0,42,.62)}${fir(21,-1,-25,.6)}</g>${fir(24,0,0,.8)}</g>
    <g id="korzo-bow"><path d="M-5 0C-9 17-13 33-25 44l13-4 5 8C1 35 4 13 2 2ZM4 1C8 18 18 32 28 34l-11 1-6 8C4 30-2 11 0 2Z" fill="#862c40" stroke="#d36b6b" stroke-width=".7"/>
      <path d="M0-3C-11-11-29-24-39-19c-4 4 1 30 10 32C-17 13-7 6 1 2ZM1-2C14-17 29-23 38-19c5 5-1 27-7 31C23 16 7 6 0 2Z" fill="url(#korzo-crimson)" stroke="#e78278" stroke-width="1"/>
      <path d="M-35-14Q-22-12-7-3m-24 13Q-18 7-7 2m41-17Q20-14 8-4m24 12Q21 8 8 2" fill="none" stroke="#f19a82" stroke-width=".9"/>
      <rect x="-6" y="-7" width="13" height="13" rx="4" fill="#c54a52" stroke="#f2917b"/></g>
    <g id="korzo-bauble"><path d="M-2-15v-3q2-3 4 0v3" fill="none" stroke="#e7c178"/><rect x="-4" y="-16" width="8" height="6" rx="1.6" fill="#c7a464"/>
      <ellipse rx="13.8" ry="14.3" cy="1" fill="url(#korzo-globe)" stroke="#d98f7b" stroke-width=".65"/><path d="M-13-2q13 14 26 0m-26 3q13 13 26 0" fill="none" stroke="#e3b87b" stroke-width="1.1"/><ellipse cx="-5" cy="-6" rx="3" ry="1.4" transform="rotate(-38 -5 -6)" fill="#ffd1ac"/></g>
    <g id="korzo-wreath"><circle r="22" fill="none" stroke="#20493e" stroke-width="12"/><g color="#568666">${wreathLeaves}</g><g fill="#e5b778">${series(12,i=>`<circle transform="rotate(${i*30})" cy="-22" r="1.6"/>`)}</g>${prop('bow',0,-20,.43)}<circle cx="15" cy="14" r="2.4" fill="#ca5258"/><circle cx="-13" cy="17" r="2" fill="#d25660"/></g>
    <g id="korzo-lantern"><path d="M0 0v7m-3 0 3-4 3 4" fill="none" stroke="#debd7a" stroke-width="1.5"/><path d="m-13 14 5-5 6-1 2-3 2 3 6 1 5 5Z" fill="#b89455"/><path d="m-10 15 3 19 7 5 7-5 3-19Z" fill="url(#korzo-lantern-glass)" stroke="#a9864d" stroke-width="1.4"/><path d="M0 16v21m-11-22H11m-18 20 7 4 7-4m-9 5h4" fill="none" stroke="#8d6e46" stroke-width="1.7"/></g>
    <g id="korzo-parcel"><path d="M-20-2-5-9l27 3-14 8Z" fill="#ffce95"/><path d="m-20-2 28 4v24l-28-5Z" fill="#b84551"/><path d="m8 2 14-8v24L8 26Z" fill="#913447"/><path d="m-10-6 27 4-5 3-27-4Z" fill="#e4ac5d"/><path d="m-9 0 6 1v23l-6-1Z" fill="#ffd08a"/>${prop('bow',0,-7,.29,-9)}</g>
    <g id="korzo-guard"><path d="M-11 38h9v29h-7zm14 0h9v29H5z" fill="#304e50"/><path d="M-10 55h9v16h-17v-3l8-3zm13 0h9l1 10 7 3v3H3z" fill="#233c3c" stroke="#a68e66" stroke-width="1"/><path d="m-13 8 13-5 14 5 2 31-31 1z" fill="#a64b54" stroke="#e5ad79" stroke-width="1"/><path d="M-14 9h5v26h-8Zm23 0h5l3 26h-8Z" fill="#88394a"/><path d="M-10 32h21v5h-21Z" fill="#294544"/><path d="M-5 14h11m-11 6H6m-11 6H6" stroke="#edc383" stroke-width="2"/><ellipse cy="-4" rx="10" ry="13" fill="#ecc399"/><path d="M-10-8v-19l2-4H8l3 5v18Z" fill="#314b4e" stroke="#ccac74"/><path d="M-10-14h21v5h-21Z" fill="#d7ac6e"/><path d="M-6 1q4-4 6-1 1-4 6 1l3-1q-2 5-9 2-6 2-9-2z" fill="#4b453e"/><path d="M-4-6h1m7 0h1" stroke="#223d39" stroke-width="2"/><path d="m-3 7 3 6 4-6" fill="#f1e2c7"/>${prop('paper-star',0,-21,.135)}</g>
    <g id="korzo-tree"><path d="M-3-18H4V9h-7Z" fill="#755541"/>${boughs}${tinsel}${prop('paper-star',0,-175,.36)}</g>
  </defs></svg>`;
}

// A sagging fir rope with printed needles, warm bulbs and ties at the suspension points.
function pineRope(x,y,width,sag,count) {
  const curve = t => 4*sag*t*(1-t);
  const boughs=series(count,i=>{
    const t=i/count, angle=Math.atan(4*sag*(1-2*t)/width)*180/Math.PI;
    return prop('bough',width*t,curve(t),width/count/54,angle+(i%2?8:-8));
  });
  return `<g transform="translate(${x} ${y})"><path d="M0 0q${width/2} ${sag*2} ${width} 0" fill="none" stroke="#183e34" stroke-width="${Math.max(3,width/count*.27)}"/>${boughs}
    <path d="M0 2q${width*.5} ${sag*2+8} ${width} 0" fill="none" stroke="#c8ac69" stroke-width="1.2"/>
    ${series(count*2,i=>{const t=(i+.35)/(count*2);return `<circle cx="${width*t}" cy="${curve(t)+4+3*Math.sin(t*Math.PI)}" r="${i%3?1.8:2.4}" fill="#ffdf9b"/>`;})}</g>`;
}

function canopy() {
  return `<div class="canopy" aria-hidden="true"><svg viewBox="0 0 1440 104" preserveAspectRatio="none">
    ${pineRope(-88,-10,430,43,12)}${pineRope(342,-10,420,32,12)}${pineRope(762,-10,424,46,12)}${pineRope(1186,-10,348,35,10)}
    ${prop('bow',119,34,.73,-8)}${prop('bow',560,24,.51,5)}${prop('bow',981,38,.58,-7)}${prop('bow',1354,26,.77,10)}
    ${[[44,17,30,.48],[269,19,30,.45],[438,13,16,.35],[677,11,18,.38],[823,13,22,.4],[1081,29,28,.49],[1264,19,14,.38],[1422,21,27,.5]].map(([x,y,d,s],i)=>`<g class="pendant" style="--phase:-${i*1.8}s;transform-origin:${x}px ${y}px"><path d="M${x} ${y}v${d}" stroke="#c6ae7a"/>${prop(i%3?'bauble':'paper-star',x,y+d+11,s)}</g>`).join('')}
  </svg></div>`;
}

// Each wing is a different stall on the same boulevard. The shop floor stays clear in between.
function marketWing(right) {
  const c=right?'#7b454a':'#315957', roof=right?'#a64c55':'#3e7570', trim=right?'#f2bb94':'#e7c289';
  const stars=series(42,i=>spark(9+(i*83)%228,11+(i*71)%480,i%7?1.25:3.7,i%3?'#f6ce92':'#e8d6b4'));
  const skyline=series(7,i=>{
    const x=i*43-18, y=333+(i*29)%76;
    return `<path d="M${x} 527V${y+15}l19-15 20 8v216Z" fill="${i%2?'#364b51':'#415456'}"/>`+
      series(8,j=>`<rect x="${x+6+j%3*10}" y="${y+23+Math.floor(j/3)*24}" width="4" height="10" fill="${(i+j)%3?'#ab9080':'#e9bd8f'}"/>`);
  });
  const stall= `<path d="M-24 641V495l112-63 105 64v145Z" fill="${c}" stroke="#bd9776" stroke-width="3"/>
    <path d="M-36 502 86 426l121 68-3 8-118-62-119 72Z" fill="${roof}" stroke="${trim}" stroke-width="2"/>
    <path d="M-25 503 87 442l109 58" fill="none" stroke="#f2d8b8" stroke-width="4"/>
    <path d="M-8 520h178v88H-8Z" fill="#f0b880"/><path d="M-8 523h178v75H-8Z" fill="url(#korzo-lantern-glass)"/>
    ${pineRope(-9,510,184,9,8)}${prop('wreath',88,477,.65)}
    <g stroke="#a27553" fill="#956343"><path d="M0 549h159m-159 29h159" fill="none" stroke-width="2"/>
    ${series(7,i=>{const x=i*23-5;return right?`<path d="M${x} 546v-10l7-7 7 7v10z" fill="#b4784d" stroke="#e3b68b"/>${prop('paper-star',x+9,567,.17)}`:`<path d="M${x} 546v-12q-3-6 4-8t4 8v12z" fill="${i%2?'#b15453':'#58736a'}"/>${prop('bauble',x+3,567,.39)}`;})}
    </g><path d="M-17 597h199v12H-17Z" fill="#774d45" stroke="${trim}" stroke-width="2"/>
    <path d="M-7 611h180v58H-7Z" fill="${c}" stroke="${trim}"/>
    <path d="M3 618h159v42H3Z" fill="none" stroke="${trim}"/>${series(7,i=>spark(i*24+11,640,i%2?3:5,trim))}
    ${prop('lantern',164,490,.7)}`;
  return `<svg class="wing ${right?'wing-right':'wing-left'}" viewBox="0 0 240 840" preserveAspectRatio="xMidYMax slice" aria-hidden="true" focusable="false">
    <rect width="240" height="840" fill="url(#korzo-nightsky)"/>${stars}
    <circle cx="${right?192:32}" cy="233" r="39" fill="#e5bd89" opacity=".15"/><circle cx="${right?192:32}" cy="233" r="34" fill="none" stroke="#d2ae80" opacity=".25"/>
    ${skyline}<path d="M0 542q91-35 240-3v301H0Z" fill="#31484b"/><path d="M0 579q136-26 240-16v277H0Z" fill="#776260"/>
    <g transform="${right?'translate(240 0) scale(-1 1)':''}">${stall}
      ${prop('tree',205,662,.68)}${prop('tree',244,709,.95)}${prop('parcel',178,683,.68,-4)}${right?prop('guard',127,657,.8):prop('guard',126,640,1.07)}
      <path d="M0 711q90-37 241-22v151H0Z" fill="#203e40"/><path d="M0 712q90-36 241-20" fill="none" stroke="#af9a84" stroke-width="3"/>
      ${prop('tree',-2,792,1.13)}${prop('parcel',46,775,1.05,-7)}${prop('parcel',75,791,.72,3)}
    </g>
    ${pineRope(-20,11,280,45,10)}${prop('bow',right?54:170,51,.63)}
    <g class="wing-star pendant" style="--phase:${right?-3:-7}s;transform-origin:113px 50px"><path d="M113 49v80" stroke="#d3b783"/>${prop('paper-star',113,149,.94)}</g>
    <path d="M29 33v66m177-65v69" stroke="#c9aa72"/>${prop('bauble',29,114,.78)}${prop('lantern',206,101,.75)}
  </svg>`;
}

function starLantern() {
  return `<svg class="star-lantern" viewBox="0 0 240 260" aria-hidden="true" focusable="false">
    <g class="pendant" style="--phase:-4s;transform-origin:126px 0px"><path d="M126-6v84" stroke="#d2ae79" stroke-width="1.6"/>
    <circle cx="126" cy="139" r="112" fill="url(#korzo-lantern-light)"/>
    ${prop('paper-star',126,148,1.74,0)}
    <path d="M126 207v14m-2 0h4l4 10-6-2-6 2z" fill="#c49a64" stroke="#cba674"/>
    </g><g class="lantern-companion"><path d="M43-4v57m148-57v41" stroke="#c4aa7e" stroke-width="1"/>
    ${prop('bauble',43,69,.85)}${prop('paper-star',191,59,.46)}</g></svg>`;
}

function pedestrian(x,y,scale,coat,face,step=0) {
  return `<g transform="translate(${x} ${y}) scale(${scale})">
    <g class="walker" style="--phase:${step}s"><path d="m-3-14-3 13m7-13 5 12" stroke="#0d1f33" stroke-width="3" stroke-linecap="round"/>
    <path d="m-3-31-4 18q6 3 12-1l-3-16z" fill="${coat}"/>
    <circle cy="-34" r="3.5" fill="${face}"/><path d="M-4-35q1-8 7-2l1 2z" fill="#162537"/>
    <path d="m2-26 5 7 4-2" fill="none" stroke="${coat}" stroke-width="2.8"/>
    <path d="m7-19 2-3 2 3m-5 0h8l1 9H6z" fill="#d58b56"/></g></g>`;
}
function streetScene() {
  const id='street'+artSerial++;
  const windows = (x,y,cols,floors,w,step,dy) => series(floors,row=>series(cols,i=>{
    const a=x+i*step,b=y+row*dy,lit=(i+row)%4!==0;
    return `<g transform="translate(${a} ${b})"><rect x="-3" y="-3" width="${w+6}" height="42" fill="#19354a"/>
    <rect width="${w}" height="35" fill="${lit?['#ffcf92','#d58a86','#ffd9b2'][(row+i)%3]:'#254254'}"/>
    ${lit?`<rect class="apartment" style="--phase:-${i*2+row}s" width="${w}" height="35" fill="#aa686f"/>
    <path d="M0 0q${w*.12} 18 ${w*.44} 23l-${w*.17} 12H0zm${w} 0q-3 17-${w*.37} 21l${w*.17} 14H${w}z" fill="#694854" opacity=".65"/>`:''}
    <path d="M${w/2} 0v35M0 12h${w}" stroke="#294153" stroke-width="2"/><path d="M-4 37h${w+8}" stroke="#96a7ac" opacity=".7" stroke-width="2"/></g>`; }));
  const arch=(x,w,i)=>`<g transform="translate(${x} 232)"><path d="M0 105V41a${w/2} 41 0 0 1 ${w} 0v64z" fill="#574451" stroke="#9f8582" stroke-width="4"/>
    <path d="M5 103V42a${(w-10)/2} 37 0 0 1 ${w-10} 0v61z" fill="url(#${id}-shop)"/>
    <path d="M7 43h${w-14}M${w/2} 3v102" stroke="#7a575b" stroke-width="2"/>
    ${i%2?pine(w*.48,101,72,'#41645c',true):`<path d="M10 100v-18h20v18m4 0V76h18v24" fill="#906459"/>${garland(9,40,w-18,13,8)}${star(w*.6,65,8)}`}
    <path d="M0 106h${w}" stroke="#e0a98f" stroke-width="4"/></g>`;
  const tree = `<ellipse cx="549" cy="318" rx="69" ry="10" fill="#172e38"/>${prop('tree',549,312,1.21)}
    ${prop('parcel',516,314,.45)}${prop('parcel',564,318,.54,4)}${prop('parcel',577,315,.42,-3)}`;
  return `<svg class="street-art" viewBox="0 0 880 400" preserveAspectRatio="xMaxYMax meet" role="img" aria-label="Rózsaszín és kék budapesti bérházak előtt feldíszített karácsonyfa, sárga villamossal és esti járókelőkkel.">
  <defs><linearGradient id="${id}-sky" x2=".7" y2="1" gradientUnits="objectBoundingBox"><stop stop-color="#0e243d"/><stop offset="1" stop-color="#53637b"/></linearGradient>
  <linearGradient id="${id}-pink" x2=".9" y2=".8"><stop stop-color="#e8a5a5"/><stop offset=".6" stop-color="#a87989"/><stop offset="1" stop-color="#695c71"/></linearGradient>
  <linearGradient id="${id}-shop" x2="0" y2="1"><stop stop-color="#ffe8b7"/><stop offset="1" stop-color="#ed956f"/></linearGradient>
  <linearGradient id="${id}-floor" x2=".6" y2="1"><stop stop-color="#445067"/><stop offset="1" stop-color="#152d44"/></linearGradient>
  <linearGradient id="${id}-fade"><stop stop-color="#10263d"/><stop offset="1" stop-color="#10263d" stop-opacity="0"/></linearGradient></defs>
  <rect width="880" height="400" fill="url(#${id}-sky)"/>
  <circle cx="706" cy="66" r="41" fill="#ffc9a5"/><circle cx="706" cy="66" r="49" fill="none" stroke="#e9bdb2" opacity=".4"/>
  ${series(82,i=>{const x=(i*107+11)%890,y=(i*53+7)%198;return i%12?spark(x,y,.7+i%2,'#cfcdca'):spark(x,y,4,'#ffe1ab');})}
  <g fill="#2d455c"><path d="M5 328v-44l33-12 22 5v-42l44-8 14 7v-34l71-9 15 10v-47l49-11 14 13v-36l73-26 30 12v222z"/>
  <path d="M640 299V117l36-9 25 5V97l46-14 10 5V68l70-13 31 16v228z"/></g>
  ${series(55,i=>`<rect x="${18+(i%14)*20}" y="${250+Math.floor(i/14)*13-Math.floor(i%14/3)*7}" width="4" height="8" fill="${i%3?'#8d8992':'#edac8c'}"/>`)}
  <g transform="translate(278 29)"><path d="m0 137 27-20v153L0 287z" fill="#34495f"/><path d="m27 117 76-9v161l-76 1z" fill="#6c7388"/>
  ${series(4,j=>series(4,i=>`<rect x="${34+i*16}" y="${128+j*31-i}" width="9" height="19" fill="${(i+j)%3?'#cc9a94':'#394d61'}"/>`))}
  <path d="M22 116l84-11v4l-84 11z" fill="#ad9fa4"/></g>
  <path d="m370 156 53-39 22 7v175l-75 16z" fill="#35445b"/><path d="m423 116 77-5v186l-77 3z" fill="#85909b"/>
  ${series(4,j=>series(4,i=>`<rect x="${429+i*17}" y="${128+j*37}" width="11" height="23" fill="${(i+j)%2?'#f1c298':'#435468'}"/>`))}
  <path d="m589 80 32-22 177 2 29 15v267l-238-3z" fill="url(#${id}-pink)"/>
  <path d="m564 112 25-32v258l-25-5z" fill="#62677b"/><path d="m586 78 38-25 175 2 29 16v8l-30-14-170-1-41 24z" fill="#e9b5aa"/>
  <path d="M601 90h211m-210 58h210m-210 58h210m-214 12h220" fill="none" stroke="#f0b7a4" stroke-width="3"/>
  ${windows(613,97,5,2,22,39,58)}${pineRope(597,147,220,11,10)}${prop('bow',705,159,.34)}${arch(602,63,0)}${arch(679,63,1)}${arch(755,63,2)}
  <path d="M598 222h221v11H598z" fill="#516675"/><text x="709" y="230" fill="#ffe1ae" font-size="8" letter-spacing="3.5" text-anchor="middle" font-family="sans-serif">K I R A K A T</text>
  <path d="m821 35 36-18 43 4v332l-79-10z" fill="#40596b"/><path d="m811 35 48-22 39 4v7l-42-3-44 22z" fill="#aab9bf"/>
  ${windows(837,57,2,4,18,36,55)}
  <path d="M0 333 308 297l209 3 363 46v54H0z" fill="url(#${id}-floor)"/>
  ${series(24,i=>{const x=(i*137+20)%880,y=334+(i*17)%57;return `<path d="m${x} ${y} ${14+(i*9)%56} 1" stroke="${['#dfab8c','#80a4aa','#bc8591'][i%3]}" opacity=".52" stroke-width="${1+i%2}"/>`;})}
  <path d="M-20 363q297-73 930 21M-20 376q330-78 930 23" fill="none" stroke="#c7b2ab" stroke-width="1.5"/>
  ${tree}${pine(480,315,57,'#2a4747',true)}${pine(652,331,39,'#374b4f',true)}
  <g transform="translate(384 306)"><path d="M-34 0v-37l35-20 34 19V1Z" fill="#813e4d" stroke="#ba8969"/><path d="m-40-36 41-25 39 22-2 4-37-19-39 23Z" fill="#eed3aa"/><path d="M-27-33h55v26h-55Z" fill="#ffce8d"/>${pineRope(-28,-34,58,5,4)}${prop('wreath',1,-42,.21)}${prop('parcel',-15,-12,.22)}${prop('lantern',19,-28,.36)}</g>
    ${pedestrian(595,332,.76,'#e3aa91','#edc39f')}${pedestrian(609,330,.65,'#598689','#eabca4',-7)}${pedestrian(735,344,.95,'#d5a064','#ffd1ad',-3)}${pedestrian(753,348,.77,'#c9828c','#dab398',-3)}
  <g class="tram"><g transform="translate(0 278)"><path d="M20 9 38-3l21 11" stroke="#2e3d4e" stroke-width="1.4" fill="none"/><path d="M0 13q2-6 11-6h85l9 6v27H1z" fill="#e4a757"/><path d="M2 12h99v14H2z" fill="#ffe2aa"/>
  ${series(9,i=>`<rect x="${4+i*10}" y="14" width="7" height="10" rx="1" fill="#375166"/>`)}<path d="M98 13h4l3 10h-7z" fill="#47566b"/>${series(13,i=>`<circle cx="${4+i*8}" cy="${9+Math.sin(i/12*Math.PI)*2}" r="1.1" fill="#fff6c0"/>`)}<path d="M2 31h101"  stroke="#a7644e" stroke-width="2"/><path d="M2 40h99" stroke="#253746" stroke-width="4"/><circle cx="99" cy="33" r="2" fill="#fff3ba"/></g></g>
  <path d="M0 50Q252 135 460 47T880 21" fill="none" stroke="#6e7880" opacity=".9"/>
  ${garland(343,29,255,41,16)}${garland(598,29,289,36,19)}${star(471,87,10)}<path d="M471 70v10" stroke="#f5cc91"/>
  <g fill="none" stroke="#e4c992" stroke-width="2"><path d="M813 349V202q0-22-20-22h-9"/><path d="m778 181 2 12h12l3-12z" fill="#ffe6aa"/></g>
  <rect width="186" height="400" fill="url(#${id}-fade)"/></svg>`;
}
function roomArt(index) {
  const id='room'+artSerial++;
  const set = [
    ['#195050','#628d80','#e8d7ad','#f7d6a8','#294f48'],
    ['#6b475b','#b68183','#f7cfad','#f0b59f','#624453'],
    ['#304866','#8494ae','#d2d4c9','#e5d6b9','#34455c']
  ][index%3];
  return `<svg class="room-art" viewBox="0 0 340 220" preserveAspectRatio="none" aria-hidden="true">
  <defs><linearGradient id="${id}" x2=".8" y2="1"><stop stop-color="${set[2]}"/><stop offset="1" stop-color="${set[1]}"/></linearGradient></defs>
  <rect width="340" height="220" fill="${set[0]}"/><path d="m0 0 55 34v142L0 208z" fill="${set[1]}"/><path d="m340 0-47 34v142l47 32z" fill="${set[1]}"/>
  <path d="M55 34h238v142H55z" fill="url(#${id})"/><path d="m0 208 55-32h238l47 32v12H0z" fill="${set[4]}"/>
  <g stroke="${set[3]}" fill="none" opacity=".6"><path d="m4 9 49 30v132L4 202zM337 9l-40 30v132l40 31z"/><path d="M0 211h340M0 216h340"/></g>
  <path d="M73 170V91a41 41 0 1 1 82 0v79zm106 0V91a41 41 0 1 1 82 0v79z" fill="${set[0]}" opacity=".72"/>
  ${series(2,i=>`<g stroke="${set[2]}" fill="none" opacity=".55" transform="translate(${i*106} 0)"><path d="M76 169V91a38 38 0 0 1 76 0v78zM114 53v115m-38-77h76m-76 39h76"/></g>`)}
  ${index%3===1?`<g stroke="#fff1c5" stroke-width="1">${series(8,i=>`<path d="M${68+i*29} 35v${9+(i%3)*6}"/>${star(68+i*29,53+(i%3)*6,4+i%3)}`)}</g>`:garland(51,39,244,18,17)}
  ${prop('tree',54,182,.46)}${prop('tree',286,176,.32)}
  ${index%3===2?`<g fill="none" stroke="#c7dce0" stroke-width="1"><path d="M49 30v44m14-38v61m210-63v53m13-59v74"/><circle cx="49" cy="80" r="6"/><circle cx="63" cy="106" r="9"/><circle cx="273" cy="94" r="7"/><circle cx="286" cy="111" r="9"/></g><path d="M102 60a14 14 0 1 0 16 20 17 17 0 0 1-16-20" fill="#ebdba7"/>`:index%3===1?`<path fill="#b77373" d="m56 36 29 2-11 58-19 18zm236 0-29 2 11 58 19 18z"/><g fill="none" stroke="#efcca9" stroke-width=".8"><path d="m61 40-5 67m14-69-12 60m17-59-12 53m223-51 6 66m-14-66 11 58m-20-60 14 51"/></g>`:''}
  ${pineRope(-14,2,128,19,6)}${pineRope(114,2,113,11,6)}${pineRope(227,2,129,18,6)}
  ${prop('bow',44,21,.33,-6)}${prop('bow',294,21,.32,8)}
  ${prop('parcel',52,182,.52,-5)}${prop('parcel',72,185,.34,4)}${prop('wreath',index%2?252:92,78,.48)}
  <g class="room-lamp"><path d="m14 0 83 177H27L0 145V0zm303 0-67 170h39l51-109V0z" fill="#ffe6a8" opacity=".25"/>${spark(35,27,8,'#fff8d1')}${spark(310,35,7,'#fff8d1')}</g>
  <g class="window-light" style="--phase:-${index*2.7}s"><path d="M-53 0H-20L68 203H33zm49 0h8l84 201h-9z" fill="#ffefd5" opacity=".23"/></g>
  <g class="hanging" style="--phase:-${index*1.8}s" transform-origin="265px 0px"><path d="M265 0v37" stroke="#ffd796"/>${prop('paper-star',265,52,.39)}</g>
  <path d="m98 184 27-14h99l20 14z" fill="${set[2]}"/><path d="M98 184h146v13H98z" fill="${set[1]}"/><path d="M98 196h146" stroke="#f0d9b1"/>
  ${series(12,i=>spark((i*79+22)%333,17+(i*37)%149,1.4+i%3,'#fff0c6'))}
  </svg>`;
}

const mark = '<svg class="emblem" aria-hidden="true" viewBox="0 0 38 38"><path d="M2 32V14L11 5l8 15L27 5l9 9v18M8 32V17l3-4 8 16 8-16 3 4v15" fill="none" stroke="currentColor" stroke-width="2"/><path d="M1 35h36" stroke="currentColor"/><path d="m19 0 1.4 3.6L24 5l-3.6 1.4L19 10l-1.4-3.6L14 5l3.6-1.4z" fill="currentColor"/></svg>';

function counterArt(step=0){
  return `<div class="counter-art" aria-hidden="true"><svg viewBox="0 0 340 74" preserveAspectRatio="xMidYMid slice">
  <rect width="340" height="74" fill="#294a54"/>${series(8,i=>{const x=i*46-12,y=6+(i*7)%17;
    return `<rect x="${x}" y="${y}" width="43" height="70" fill="${['#46616b','#75636c','#546b72'][i%3]}"/>
    ${series(6,n=>`<rect class="apartment" style="--phase:-${i+n}s" x="${x+4+n%3*13}" y="${y+7+Math.floor(n/3)*14}" width="7" height="9" fill="#f4cb9b"/>`)}
    <path d="M${x+4} 73v-11a16 14 0 0 1 32 0v11z" fill="${i===step?'#ffdaa1':'#d69d87'}"/>`;})}
  ${prop('tree',294,77,.34)}${prop('tree',44,80,.27)}${pineRope(-24,1,130,15,5)}${pineRope(106,1,128,13,5)}${pineRope(234,1,131,15,5)}${prop('bow',166,15,.43)}${prop('paper-star',75,26,.26)}${prop('guard',18,44,.39)}${prop('parcel',269,70,.38)}${prop('parcel',255,70,.31)}</svg></div>`;
}

function door(i) {
  const color=['#678c80','#a9828d','#8c9cad','#d1a780'][i];
  return `<svg class="step-door" viewBox="0 0 68 42" aria-hidden="true"><path fill="${color}" d="M0 42V11l34-8 34 8v31z"/><path d="M0 12 34 4l34 8" fill="none" stroke="#e0bd87" stroke-width="2"/>
  <path d="M9 36V21a6 6 0 0 1 12 0v15zm20 6V24a6 7 0 0 1 12 0v18zm19-6V21a6 6 0 0 1 12 0v15z" fill="#314e58"/>
  <path class="porch" d="M10 35V21a5 5 0 0 1 10 0v14zm39 0V21a5 5 0 0 1 10 0v14z" fill="#ffdb9e"/>
  <path d="M15 17v19m39-19v19M9 24h12m27 0h12" stroke="#546367"/> ${garland(5,12,58,5,7)}
  <circle cx="35" cy="25" r="3.5" stroke="#9db29c" fill="none" stroke-width="1.7"/><path d="m33 29 2-2 2 2" fill="none" stroke="#f0b3a6"/></svg>`;
}

const paperTie = `<span class="paper-tie" aria-hidden="true"><svg viewBox="0 0 75 40">${prop('bough',0,15,.53,-12)}${prop('bow',38,11,.58,-7)}</svg></span>`;

const shopSign = `<div class="shop-front">${canopy()}<a href="#/">Karácsonyi korzó</a></div>`;

const heroCorner = () => `<svg class="hero-corner" viewBox="0 0 185 300" preserveAspectRatio="xMinYMax slice" aria-hidden="true">${prop('tree',-9,303,1.65)}${prop('parcel',38,279,.95,4)}${prop('parcel',70,296,.75,-5)}</svg>`;
const aisleCrest = () => `<svg class="aisle-crest" viewBox="0 0 480 42" aria-hidden="true"><path d="M0 19h196m88 0h196" stroke="#bb965d"/>${prop('bough',188,18,.65,-8)}<g transform="translate(292 18) scale(-1 1)">${prop('bough',0,0,.65,-8)}</g>${prop('bow',240,10,.52)}</svg>`;
const emptyDisplay = () => `<svg class="empty-display" viewBox="0 0 200 120" aria-hidden="true"><ellipse cx="98" cy="108" rx="88" ry="5" fill="#d6c4a2"/>${prop('tree',146,105,.47)}${prop('guard',43,60,.65)}${prop('parcel',79,83,.95)}${prop('parcel',108,96,.53,5)}</svg>`;
const square = () => `<div class="square" aria-hidden="true">${marketWing(false)}${marketWing(true)}</div>`;
