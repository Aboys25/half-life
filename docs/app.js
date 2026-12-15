'use strict';
/* Half-Life site: renders docs/data.json and nothing else. Static snapshot,
   labelled with its time; no live calls, no key, no CDN. Every rate is
   printed with the risk set that produced it. */
const $=s=>document.querySelector(s);
const esc=s=>String(s??'').replace(/[\u0000-\u001f\u007f-\u009f\u200b-\u200f\u202a-\u202e\u2066-\u2069\ufeff]/g,'')
  .replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const pct=x=>x==null?'—':(x*100).toFixed(1)+'%';
const ts=s=>s?s.slice(0,16).replace('T',' ')+' UTC':'n/a';
const money=x=>x==null?'—':'$'+Number(x).toLocaleString('en-US',{maximumFractionDigits:0});
let D=null, dim='reserve_usd', age=null, q='', statusF='all', shown=40;

function curveSVG(points,sens){
  const ages=[0,...points.map(p=>p.age_hours)], W=980,H=420,L=64,R=30,T=26,B=64;
  const x=i=>L+i*(W-L-R)/(ages.length-1), y=s=>T+(1-s)*(H-T-B);
  const step=pts=>{let d=`M${x(0)},${y(1)}`,prev=1;
    pts.forEach((p,i)=>{if(p.survival==null)return;
      d+=` L${x(i+1)},${y(prev)} L${x(i+1)},${y(p.survival)}`;prev=p.survival;});return d;};
  let g='';
  [0,.25,.5,.75,1].forEach(s=>{g+=`<line x1="${L}" y1="${y(s)}" x2="${W-R}" y2="${y(s)}"
    stroke="${s===.5?'#7a5c14':'#1b2a30'}" ${s===.5?'stroke-dasharray="6 6"':''}/>
    <text x="${L-10}" y="${y(s)+4}" text-anchor="end" font-size="12" fill="#8fa3a8">${s*100}%</text>`;});
  ages.forEach((a,i)=>{g+=`<text x="${x(i)}" y="${H-B+24}" text-anchor="middle" font-size="13" fill="#d8e2e4">${a}h</text>`;});
  points.forEach((p,i)=>{
    if(p.survival==null){g+=`<text x="${x(i+1)}" y="${H-B+46}" text-anchor="middle" font-size="11" fill="#5b6b70">not due</text>`;return;}
    const[lo,hi]=p.survival_ci95;
    g+=`<line x1="${x(i+1)}" y1="${y(hi)}" x2="${x(i+1)}" y2="${y(lo)}" stroke="#fbbf24" stroke-width="3"/>
      <circle cx="${x(i+1)}" cy="${y(p.survival)}" r="5" fill="#5eead4"/>
      <text x="${x(i+1)+(i===points.length-1?-8:10)}" y="${y(p.survival)-10}" text-anchor="${i===points.length-1?'end':'start'}" font-size="14" fill="#5eead4">${pct(p.survival)}</text>
      <text x="${x(i+1)}" y="${H-B+46}" text-anchor="${i===points.length-1?'end':'middle'}" font-size="11" fill="#8fa3a8">risk ${p.at_risk} · †${p.deaths}</text>`;});
  return `<svg class="curve" viewBox="0 0 ${W} ${H}" font-family="ui-monospace,Menlo,monospace" role="img"
    aria-label="Kaplan-Meier survival curve with migration sensitivity curve">${g}
    <path d="${step(sens)}" fill="none" stroke="#f87171" stroke-width="2.5" stroke-dasharray="7 6"/>
    <path d="${step(points)}" fill="none" stroke="#5eead4" stroke-width="3.5"/>
    <text x="${W-R}" y="${T+4}" text-anchor="end" font-size="12" fill="#5eead4">— migration censored (primary)</text>
    <text x="${W-R}" y="${T+24}" text-anchor="end" font-size="12" fill="#f87171">- - migration = death (sensitivity)</text>
    <text x="${W-R}" y="${T+44}" text-anchor="end" font-size="12" fill="#fbbf24">| 95% CI (Greenwood)</text></svg>
    <p class="asof">Step curve at fixed check ages, equal spacing — pools are checked, not watched.
    The gap between the teal and red curves is the migration uncertainty, published rather than decided away.</p>`;
}

function accounting(points){
  return `<div class="table-wrap" role="region" aria-label="Survival accounting by check age" tabindex="0"><table><thead><tr><th>Age</th><th>At risk</th><th>Deaths</th>
  <th>Migrated / withdrawn</th><th>Unobservable</th><th>Not due</th><th>Hazard</th>
  <th>Survival</th><th>95% CI</th></tr></thead><tbody>${points.map(p=>`<tr>
  <td>${p.age_hours}h</td><td>${p.at_risk}${p.small_risk_set&&p.at_risk?' <span class="small">⚠</span>':''}</td>
  <td class="dead">${p.deaths}</td><td>${p.migrated_or_withdrawn}</td><td>${p.unobservable}</td>
  <td class="dim">${p.not_yet_due_or_unchecked}</td><td>${pct(p.hazard)}</td>
  <td class="alive">${pct(p.survival)}</td>
  <td class="dim">${p.survival_ci95?pct(p.survival_ci95[0])+'–'+pct(p.survival_ci95[1]):'—'}</td></tr>`).join('')}
  </tbody></table></div>`;
}

function explorer(){
  const cohort=D.cohorts[dim];
  const ages=D.sample.check_ages_hours;
  const rows=cohort.rows.map(r=>{
    const p=r.curve.find(c=>c.age_hours===age)||{};
    const bar=p.survival==null?'<span class="asof">no resolved risk set at this age</span>':
      `<div class="bar-track"><div class="bar-fill" style="width:${p.survival*100}%"></div>
       <div class="bar-ci" style="left:${p.survival_ci95[0]*100}%;width:${(p.survival_ci95[1]-p.survival_ci95[0])*100}%"></div></div>`;
    return `<div class="bar-row"><div>${esc(r.bucket)}<br><span class="asof">${r.pools} pools</span></div>
      <div>${bar}</div><div>${p.survival==null?'—':`<b>${pct(p.survival)}</b> · risk ${p.at_risk} · †${p.deaths}
      · migrated ${p.migrated_or_withdrawn} · unobs ${p.unobservable}${p.small_risk_set?' <span class="small">⚠ small</span>':''}`}</div></div>`;}).join('');
  return `<div class="controls">
    <select id="dim" aria-label="Cohort dimension">${Object.entries(D.cohorts).map(([k,v])=>
      `<option value="${k}" ${k===dim?'selected':''}>${esc(v.label)}</option>`).join('')}</select>
    ${ages.map(a=>`<button data-age="${a}" class="${a===age?'on':''}">${a}h</button>`).join('')}</div>
    <div class="panel">${rows||'<p class="note">No pools yet.</p>'}
    <p class="asof">Kaplan–Meier survival within each cohort at the chosen age; amber = 95% CI.
    Cohorts are confounded (reserve, exit cost and venue move together) — leads, not laws.</p></div>`;
}

function poolsTable(){
  const rows=D.pools.filter(p=>(statusF==='all'||p.status===statusF)&&
    (!q||((p.pool_name||'')+' '+(p.dex||'')+' '+p.pool_address).toLowerCase().includes(q)));
  const cell=c=>!c?'<td class="dim">·</td>':
    `<td class="${c.outcome==='dead'?'dead':c.outcome==='alive'?'alive':'dim'}" title="${esc(c.outcome)}">
     ${{dead:'†',alive:'✓',migrated_or_withdrawn:'⇢',unobservable:'?'}[c.outcome]||'·'}</td>`;
  return `<div class="controls"><input id="q" aria-label="Search pools by name, DEX or address" placeholder="search pool, DEX, address…" value="${esc(q)}">
   <select id="statusF" aria-label="Filter pools by status">${['all',...Object.keys(D.statuses)].map(s=>
     `<option ${s===statusF?'selected':''} value="${s}">${s.replaceAll('_',' ')}</option>`).join('')}</select>
   <span class="asof">${rows.length} of ${D.pools.length} pools · ✓ alive † dead ⇢ migrated/withdrawn ? unobservable</span></div>
  <p class="scroll-hint">This table scrolls sideways — Status is the last column.</p>
  <div class="table-wrap" role="region" aria-label="Every pool in the cohort" tabindex="0"><table class="pools"><thead><tr><th>Pool (born)</th><th>DEX</th><th>Start reserve</th>
  <th>Enrolled</th>${D.sample.check_ages_hours.map(a=>`<th>${a}h</th>`).join('')}<th class="status">Status</th></tr></thead>
  <tbody>${rows.slice(0,shown).map(p=>`<tr><td><a href="${esc(p.geckoterminal_url)}" rel="noopener">${esc(p.pool_name||p.pool_address.slice(0,8))}</a>
   <br><span class="asof">${ts(p.pool_created_at_utc)}</span></td><td>${esc(p.dex||'—')}</td>
   <td>${money(p.reserve_usd)}</td><td>${p.enrollment_age_minutes} min old</td>
   ${D.sample.check_ages_hours.map(a=>cell(p.checks['h'+a])).join('')}
   <td class="status">${esc(p.status.replaceAll('_',' '))}${p.event_interval_hours?` <br><span class="asof">(${p.event_interval_hours[0]}–${p.event_interval_hours[1]}h${p.event_leg?', '+esc(p.event_leg):''})</span>`:''}</td></tr>`).join('')
   ||'<tr><td colspan="11">Nothing matches. The cohort is young; that is the point of enrolling it.</td></tr>'}
  </tbody></table></div>
  ${rows.length>shown?`<p><button id="more">Show more (${rows.length-shown} remaining)</button></p>`:''}`;
}

function render(){
  const s=D.sample,c=D.collector,hl=D.median_half_life;
  const dead=D.statuses.dead||0, mig=D.statuses.migrated_or_withdrawn||0,
        cens=D.statuses.censored_unobservable||0;
  $('#app').innerHTML=`
  <div class="hero">
    <div class="kicker">A PROSPECTIVE BIRTH COHORT · SOLANA LONG TAIL</div>
    <h1>How long do new pools <em>actually</em> live?</h1>
    <p class="lede">Everyone has a survival anecdote; almost nobody publishes a denominator.
    Half-Life enrolls Solana pools minutes after they are born — through CoinGecko's onchain
    megafilter, never a trending list, because trending only contains survivors — then checks
    every one at 1, 3, 6, 12, 24 and 72 hours against definitions locked before collection.
    The dead, the migrated, the unmeasurable and the not-yet-due all stay on the page.</p>
    <div class="counters">
      <div class="counter"><b>${s.pools}</b><span>newborn pools enrolled</span></div>
      <div class="counter amber"><b>${c.enrollment_age_minutes?c.enrollment_age_minutes.median.toFixed(1):'—'} min</b><span>median age at enrollment</span></div>
      <div class="counter red"><b>${dead}</b><span>dead</span></div>
      <div class="counter"><b>${mig}</b><span>migrated / withdrawn</span></div>
      <div class="counter amber"><b>${cens}</b><span>censored unobservable</span></div>
      <div class="counter"><b>${hl.hours?'≈'+hl.hours+'h':'—'}</b><span>median half-life</span></div>
    </div>
    <p class="asof">Snapshot ${ts(D.data_as_of_utc)} · births ${ts(s.first_birth_utc)} → ${ts(s.last_birth_utc)}
    · ${c.polls} collector polls · ${c.api_calls_total} recorded CoinGecko calls · ${esc(D.attribution)} · our cohort, not the whole market</p>
    <p class="note"><strong>Median half-life:</strong> ${hl.hours?'≈'+hl.hours+'h — ':''}${esc(hl.status)}.</p>
  </div>

  <section id="curve"><h2>01 · The curve</h2><h3>Kaplan–Meier survival, censoring shown</h3>
    <div class="panel">${curveSVG(D.curve,D.curve_migration_as_death)}</div>
    ${accounting(D.curve)}
    <p class="note">${esc(D.event_definition)}</p></section>

  <section id="cohorts"><h2>02 · Who lasts</h2><h3>Cohort explorer</h3>
    <div id="explorer">${explorer()}</div>
    <h3 style="margin-top:34px">The missing are not random</h3>
    <p class="note">Unobservable checks (no OHLCV bars, no reserve halving) by starting reserve.
    If the unmeasurable cluster where the dying is, every survival rate is a rate among the
    measurable — so this table is printed, not buried.</p>
    <div class="table-wrap" role="region" aria-label="Unobservable checks by starting reserve" tabindex="0"><table><thead><tr><th>Starting reserve</th>
    ${D.sample.check_ages_hours.map(a=>`<th>${a}h</th>`).join('')}</tr></thead><tbody>
    ${D.missingness.by_starting_reserve.map(r=>`<tr><td>${esc(r.bucket)}</td>
      ${D.sample.check_ages_hours.map(a=>{const m=r['h'+a];
        return `<td>${m.checked?m.unobservable+'/'+m.checked+' ('+pct(m.share)+')':'—'}</td>`;}).join('')}</tr>`).join('')}
    </tbody></table></div></section>

  <section id="pools"><h2>03 · Every pool</h2><h3>The cohort, pool by pool</h3>
    <div id="pools-box">${poolsTable()}</div></section>

  <section id="reports"><h2>04 · Reports &amp; open data</h2><h3>Dated reports, a card that carries its n, the dataset</h3>
    <div class="grid">
      <div class="panel"><h3>Daily reports</h3>
        ${D.reports.map(r=>`<p><a href="${esc(r.html)}">${r.date}</a> — ${r.pools} births
          · <a href="${esc(r.markdown)}">Markdown</a></p>`).join('')||'<p class="note">First report generates with the first births.</p>'}
        <p class="note">Regenerated from the cohort log on every build; a young day's 24h line
        fills in as checks resolve, never hand-edited around the results.</p>
        <h3 style="margin-top:26px">Dataset</h3>
        <p>${esc(D.downloads.label)}<br><a href="${esc(D.downloads.csv)}" download>CSV, one row per pool</a>
        · <a href="${esc(D.downloads.json)}" download>JSON with protocol metadata</a></p>
        <p class="note">Born, enrolled, starting reserve, DEX, every check, outcome, interval,
        which leg fired. Recompute everything, or refute it.</p></div>
      <div><img class="card-img" src="${esc(D.card)}" alt="Embeddable survival card with n, window and attribution">
        <p class="asof">Embeddable SVG — n, censored, window and attribution are on the card,
        so a screenshot can't outrun its sample size. <a href="${esc(D.card)}">Open the card</a></p></div>
    </div></section>

  ${D.pilot?`<section><h2>05 · The pilot</h2><h3>Why we built a birth cohort</h3>
    <div class="panel pilot"><span class="tag">PILOT — NOT COHORT DATA</span>
    <p>${esc(D.pilot.label)}</p>
    <p>That morning's mixed-age sample (${D.pilot.observations} observations, ${D.pilot.unique_pools} pools,
    ${ts(D.pilot.window[0])} → ${ts(D.pilot.window[1])}): <strong>${D.pilot.h1.collapsed} of
    n=${D.pilot.h1.n} resolved pools collapsed within one hour (${pct(D.pilot.h1.collapse_rate)})</strong>,
    ${D.pilot.h1.unresolvable} more were unresolvable — every one of them in the thinnest reserve bucket —
    and ${D.pilot.cause_of_death_h1.reserve_only_migration_shaped} of the ${D.pilot.cause_of_death_h1.collapsed}
    deaths were reserve-only, the migration shape. ${esc(D.pilot.sample_note)}</p></div></section>`:''}

  <section id="method"><h2>${D.pilot?'06':'05'} · Method</h2><h3>Protocol first, charts second</h3>
    <p class="note">${esc(s.definition)}</p>
    <p class="note">Definitions, outcomes, analysis outline and the pre-committed
    "what would make us not publish" checkpoint were locked in <code>PROTOCOL.md</code>
    before the first cohort call. Migration is a competing outcome, not a rounding error;
    unobservable is censored, never alive; a median half-life is quoted only when measured
    survival crosses 50%.</p>
    <div class="table-wrap" role="region" aria-label="CoinGecko onchain endpoints used" tabindex="0"><table><thead><tr><th>CoinGecko onchain endpoint</th><th>Why</th></tr></thead><tbody>
      <tr><td><code>GET /onchain/pools/megafilter</code><br><span class="asof">networks=solana · pool_created_hour_max=1 · reserve_in_usd_min=500 · newest first · page 1 · no quality filter</span></td>
          <td style="white-space:normal">The only enrollment list. Trending is excluded on purpose: it contains survivors by construction.</td></tr>
      <tr><td><code>GET /onchain/networks/solana/pools/{address}/ohlcv/minute</code></td>
          <td style="white-space:normal">Cumulative price path per check, before_timestamp pinned to the due instant, pre-enrollment bars dropped.</td></tr>
      <tr><td><code>GET /onchain/networks/solana/pools/{address}</code></td>
          <td style="white-space:normal">Reserve and price at check time — the reserve leg, with its check-time-only limit stated.</td></tr>
    </tbody></table></div>
    <h3 style="margin-top:30px">Bias and limitations, before you quote us</h3>
    <ul class="bias">${s.bias.map(b=>`<li>${esc(b)}</li>`).join('')}</ul>
    <div class="panel warn"><h3>Collection integrity, from the log itself</h3>
    <p class="note">${c.polls} polls · ${ts(c.first_poll_utc)} → ${ts(c.last_poll_utc)} ·
    ${c.api_calls_total} recorded calls (${esc(c.api_calls_note||'run records only')}).
    Gaps over 60 minutes (cadence is 30; cohorts born inside a gap are permanently
    missing, never backfilled): ${(c.collection_gaps_over_60min||[]).map(g=>
      ts(g.after_utc)+' → '+ts(g.until_utc)+' ('+g.minutes+' min)').join('; ')||'none in this snapshot'}.
    Polls that collected data but left no run record:
    ${(c.polls_missing_run_record||[]).map(ts).join(', ')||'none'}.
    Due-check backlog after the last recorded poll: ${c.due_backlog_after_last_poll}.</p></div>
    <h3 style="margin-top:30px">Rebuild it yourself, keyless</h3>
    <pre>python3 -m halflife build    # site, reports, card, downloads from data/cohort.jsonl
python3 -m halflife verify   # hash chain + curve re-derivation
python3 -m unittest discover -s tests</pre>
  </section>`;
  $('#foot').textContent=`Half-Life · ${D.attribution} · snapshot ${ts(D.data_as_of_utc)} · `+
    'survival curves, death/migration labels and cohorts are Half-Life\'s own analysis of that data, not CoinGecko fields · not financial advice · small risk sets are flagged, n=0 is printed as n=0';
  wire();
}

function wire(){
  const d=$('#dim'); if(d)d.onchange=()=>{dim=d.value;$('#explorer').innerHTML=explorer();wire();};
  document.querySelectorAll('[data-age]').forEach(b=>b.onclick=()=>{
    age=+b.dataset.age;$('#explorer').innerHTML=explorer();wire();});
  const qi=$('#q'); if(qi)qi.oninput=()=>{q=qi.value.toLowerCase();shown=40;
    const pos=qi.selectionStart;$('#pools-box').innerHTML=poolsTable();wire();
    const n=$('#q');n.focus();n.setSelectionRange(pos,pos);};
  const sf=$('#statusF'); if(sf)sf.onchange=()=>{statusF=sf.value;shown=40;
    $('#pools-box').innerHTML=poolsTable();wire();};
  const m=$('#more'); if(m)m.onclick=()=>{shown+=80;$('#pools-box').innerHTML=poolsTable();wire();};
}

fetch('data.json').then(r=>{if(!r.ok)throw new Error(r.status);return r.json();})
  .then(d=>{D=d;
    const measured=d.curve.filter(p=>p.survival!=null);
    age=measured.length?measured[measured.length-1].age_hours:1;
    render();})
  .catch(e=>{$('#app').innerHTML=`<div class="panel warn" style="margin-top:60px">
    <h3>The cohort log could not be loaded</h3><p class="note">data.json failed to fetch
    (${esc(e.message)}). Run <code>python3 -m halflife build</code> and serve docs/ over HTTP —
    we would rather show this than a chart with invented numbers.</p></div>`;});
