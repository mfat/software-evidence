(() => {
  'use strict';
  const el = id => document.getElementById(id);
  const report = JSON.parse(el('report').textContent);
  const projects = report.projects;
  const node = (tag, text, cls) => {
    const x = document.createElement(tag);
    if (text != null) x.textContent = text;
    if (cls) x.className = cls;
    return x;
  };
  const button = (label, selected, action, cls) => {
    const b = node('button', label, cls);
    b.type = 'button';
    b.setAttribute('aria-pressed', String(selected));
    b.addEventListener('click',action);
    return b;
  };
  const link = (text, href, outside=false) => {
    const a = node('a',text);
    a.href = href;
    if (outside) { a.target='_blank'; a.rel='noopener noreferrer'; }
    return a;
  };
  const setOption = (id, labels) => {
    el(id).replaceChildren(...Object.entries(labels).map(([k,v]) => new Option(v,k)));
  };
  const fmt = n => n.toLocaleString('en-US');
  const perPage = 30;
  const statuses = {total:'All matches',documented:'Documented',related_test:'Related test',
    undocumented:'Undocumented',review:'Needs review'};
  const changeText = {same:'File unchanged',changed:'File changed',added:'New file',missing:'Removed on branch',unreadable:'Other revision unreadable'};
  let key, project, revision, view, release, rows, counts, page, filters, byNote;
  const anchor = (f,c) => f.url+'#L'+c.line+'-L'+c.end;
  const label = (f,c) => f.path+':'+c.line;
  const qlink = id => '../answers.html#'+id;

  const automatic=report.automatic;
  const extraStatus={fact:'Source check matched',pending:'Awaiting explanation',queue:'Agent queue',investigation:'Release investigations'};
  const outcomes={pass:'Passed',fail:'Failed',error:'Run error'};
  function displayCases() {
    const area=el('test-cases');
    area.replaceChildren();
    if (!release || !project.cases.length) {
      area.append(node('p',release?'This build has no test observations.':'Tests run only on the pinned release. Switch to Release for those results.','sub'));
      return;
    }
    const first=project.cases[0];
    const summary=node('p','Linux · '+first.checked.replace('T',' ').replace('+00:00',' UTC')+' · ','sub');
    summary.append(link('Workflow run ↗',first.run,true));
    if (report.history) summary.append(' · ',link('Archive','../history/index.html#tests'));
    area.append(summary);
    const batch=project.investigations;
    if (batch) {
      const group=node('p');
      group.append(link('Release investigations · '+batch.passed+' of '+batch.total+' passed →','../'+batch.page));
      area.append(group);
    }
    for (const test of project.cases) {
      const detail=node('details',null,'result'), title=node('summary');
      title.append(node('span',outcomes[test.outcome],'outcome '+test.outcome),node('span',test.title));
      detail.append(title,node('p',test.method),node('p',test.limit,'sub'));
      const links=node('div',null,'source');
      for (const ref of test.source) {
        links.append(link('Source L'+ref.lines[0]+'–'+ref.lines[1]+' ↗',ref.url,true));
      }
      for (const driver of test.drivers) links.append(link('Test · '+driver.split('/').pop()+' ↗',driver,true));
      detail.append(links,node('p','Run this release test from the evidence repository with a local app clone.','sub'),
                    node('code',test.command,'recipe'));
      area.append(detail);
    }
  }

  function displayChecks() {
    const table=el('topics');
    table.replaceChildren();
    let total=0,checked=0;
    for (const kind of ['credentials','process','network','plugin']) {
      const topic=automatic.topics[kind],counts=view.automatic[kind];
      total+=counts.total;
      checked+=counts.checked;
      const row=node('tr');
      row.append(node('th',topic.title));
      for (const [filter,field] of [['fact','checked'],['pending','pending']]) {
        const cell=node('td'), b=node('button',fmt(counts[field]),'link');
        b.type='button';
        b.disabled=!counts[field];
        const unit=counts[field]===1?'call':'calls';
        const status=field==='checked'?'matched a source rule':'awaiting explanation';
        b.setAttribute('aria-label',topic.title+' · '+fmt(counts[field])+' '+unit+' '+status);
        b.onclick=()=>{
          clear(filter,'',kind);
          el('results').scrollIntoView();
        };
        cell.append(b);
        row.append(cell);
      }
      table.append(row);
    }
    el('checked-count').textContent=fmt(checked)+' of '+fmt(total)+' calls matched an argument or syntax check. Select a count to inspect the code.';
    displayCases();
  }

  function displayFact(target,f,c) {
    const rule=automatic.rules[c.fact];
    const topic=automatic.topics[c.category];
    const box=node('div',null,'check-block');
    box.append(node('h3',rule?'Automated source check':extraStatus.pending));
    if (rule) {
      box.append(node('p',rule.claim),node('p',rule.method),node('p',rule.limit,'sub'));
    } else {
      box.append(node('p','The scanner recognized this call, but none of its rules explain how the app uses it.'));
    }
    if (c.investigation) {
      const item=c.investigation, line=node('p');
      line.append(node('span',outcomes[item.outcome],'outcome '+item.outcome),' ',link(item.question,'../'+item.page));
      box.append(node('h3','Release investigation'),line);
    } else if (!c.note) {
      const plan=node('details',null,'next-check');
      plan.append(node('summary','Suggested investigation'),node('p',topic.question),
        node('p',topic.test_plan),node('p','Proposed work. No test result is inferred for this call.','sub'));
      box.append(plan);
    }
    const reproduce=node('details',null,'next-check');
    reproduce.append(node('summary','Reproduce this source record'),
      node('p','Run in the evidence repository with the app clone alongside it. This reads the specified commit without running the application.'),
      node('code','python3 -m portal reproduce --project '+key+' --git ../'+key+' --commit '+view.commit+' --id '+c.evidence,'recipe'),
      node('p','Source lines SHA-256 · '+c.span,'hash'));
    box.append(reproduce);
    target.append(box);
  }

  function contents(target, row) {
    const {f,c,n} = row;
    target.replaceChildren();
    if (n) {
      target.append(node('h3',n.label),node('p',n.description));
      if (n.test_scope) target.append(node('p','Related test · '+n.test_scope,'test'));
    } else if (release && !c.evidence) {
      target.append(node('h3','No explanation for this exact call'),
        node('p','Inspect the enclosing function and add a location-specific explanation in data/architecture.json. A match alone does not indicate a defect.'));
    }
    if (c.evidence && target.id !== 'inspect') displayFact(target,f,c);
    if (target.id !== 'inspect') {
      target.append(node('p',report.rules[c.rule]+' Rule '+c.rule+'.','muted'),
        node('p',c.function+' · column '+c.column+' · '+changeText[f.change]+' · Git blob '+f.blob,'muted'));
    }
    const actions = node('div',null,'source');
    actions.append(link(label(f,c)+' ↗',anchor(f,c),true));
    if (c.evidence) actions.append(link('Link to record','#'+key+'/'+revision+'/'+c.evidence));
    if (n && n.question) {
      actions.append(link('Read the evidence',qlink(n.question)));
      if (n.test_scope) actions.append(link('Inspect the test',qlink(n.question)+'/tests'));
    }
    target.append(actions);
  }

  function drawFlow() {
    const flow = project.flows[Number(el('chooseFlow').value)];
    const wrap = el('flow');
    wrap.replaceChildren();
    if (!flow) return;
    const buttons = [];
    function activate(index) {
      buttons.forEach((b,i)=>b.setAttribute('aria-pressed', String(i===index)));
      contents(el('inspect'),byNote.get(flow.steps[index]));
    }
    flow.steps.forEach((id,i) => {
      const b = button('',i===0,()=>activate(i),'step');
      const row = byNote.get(id);
      b.append(node('small',String(i+1).padStart(2,'0')+'  /  L'+row.c.line),node('span',row.n.label));
      if (i) wrap.append(node('span','→','arrow'));
      buttons.push(b);
      wrap.append(b);
    });
    el('limit').textContent = flow.limit;
    activate(0);
  }
  function drawScope() {
    el('scopeLabel').textContent=fmt(counts.files)+' files read · '+fmt(counts.skipped)+' skipped · Scope and file list';
    const scope = el('scope');
    scope.replaceChildren(node('p',project.scope+' Test and script directories are excluded. Files without matches remain listed below.'),
      node('p','File names determine component groups. Rules can match inactive code and unrelated names, and miss wrappers, indirect calls and macro expansions. The call inventory does not trace runtime behavior. Network matches include local communication. File matches also include streams.'),
      node('p','Revision '+view.commit+' · Scanner SHA-256 '+report.scanner,'hash'));
    const listing = node('div'); listing.id='files';
    for (const f of view.files) {
      const line=node('div', null, 'file row');
      line.append(link(f.path+' ↗',f.url,true), node('span', f.skip?'Skipped · '+f.skip:
        fmt(f.calls.length)+' matches · '+changeText[f.change]));
      listing.append(line);
    }
    scope.append(listing);
  }
  function drawComponents() {
    const groups = Object.entries(view.components).sort(([a],[b])=>a.localeCompare(b));
    el('componentLabel').textContent = 'Component map · '+groups.length+' groups';
    const wrap=el('components');
    wrap.replaceChildren();
    for (const [name,g] of groups) {
      const box=node('div',null,'component');
      const select=node('button',name,'link');
      select.type='button';
      select.disabled=!g.total;
      select.addEventListener('click',()=>{
        clear('total',name);
        el('results').scrollIntoView();
      });
      box.append(select,node('span',fmt(g.files)+' files read · '+fmt(g.skipped)+' skipped'));
      box.append(node('p',g.question));
      const metrics=node('div',null,'group-counts');
      for (const [id,value] of Object.entries(filters)) {
        const b=node('button',fmt(g[id])+' '+value.toLowerCase());
        b.type='button';
        b.disabled=!g[id];
        b.setAttribute('aria-label',name+' · '+b.textContent);
        b.addEventListener('click',()=>{
          clear(id,name);
          el('results').scrollIntoView();
        });
        metrics.append(b);
      }
      box.append(metrics);
      wrap.append(box);
    }
  }
  function matchesStatus(c,kind) {
    if (kind==='documented') return Boolean(c.note);
    if (kind==='undocumented') return !c.note;
    if (kind==='pending') return !!c.evidence && !c.fact;
    if (kind==='queue') return !!c.evidence && !c.note && c.investigation?.outcome!=='pass';
    return kind==='total' || Boolean(c[kind]);
  }
  function clear(status='total',area='',category='') {
    el('search').value='';
    el('area').value=area;
    el('category').value=category;
    el('status').value=status;
    page=0;
    list();
  }
  function list() {
    const kind=el('status').value, area=el('area').value, category=el('category').value;
    el('prompt').hidden=!area;
    el('prompt').textContent=area?view.components[area].question:'';
    const words=el('search').value.trim().toLowerCase().split(/\s+/);
    el('metrics').querySelectorAll('button').forEach(b=>b.setAttribute('aria-pressed',String(b.dataset.kind===kind)));
    const filtered=rows.filter(({f,c,index})=>matchesStatus(c,kind) && (!area||f.area===area)
      && (!category||category===c.category) && words.every(w=>index.includes(w)));
    if(kind==='queue') filtered.sort((a,b)=>Number(a.f.change==='same')-Number(b.f.change==='same')||Number(!!a.c.fact)-Number(!!b.c.fact));
    const hint=el('focus-help');
    hint.hidden=!Object.hasOwn(extraStatus,kind);
    hint.textContent=kind==='investigation'?'Expand a call to follow its release test and read the limits.':
      kind==='pending'?'These calls lack an automatic explanation. A call may already have a walkthrough or a release test.':
      kind==='queue'?(release?'Priority calls without a walkthrough note or passing investigation. ':'All priority calls on this branch. ')+
      'Changed files come first, with calls awaiting explanation at the top of each group. A listed call does not imply a defect.':
      'These checks cover credentials, processes, network communication and plugins. No runtime behavior is inferred.';
    const max=Math.max(1,Math.ceil(filtered.length/perPage));
    page=Math.max(0,Math.min(page,max-1));
    const out=el('list');
    out.replaceChildren();
    el('count').textContent=fmt(filtered.length)+' of '+fmt(rows.length)+' matches';
    if (!filtered.length) out.append(node('p','No matching operations. Try another filter.'));
    for (const row of filtered.slice(page*perPage,(page+1)*perPage)) {
      const {f,c,n}=row;
      const detail=node('details',null,'op'), title=node('summary');
      const left=node('div'),right=node('div'),tags=node('div',null,'tags');
      left.append(node('code',c.symbol),node('small',label(f,c)));
      right.append(node('b',report.categories[c.category]),node('small',f.area));
      if (release) {
        if (c.investigation) tags.append(node('span','Investigation · '+outcomes[c.investigation.outcome],
          c.investigation.outcome==='pass'?'found':'review'));
        else tags.append(node('span',n?'Documented':'Undocumented',n?'':'un'));
        if (c.related_test) tags.append(node('span','Related test'));
      } else tags.append(node('span',changeText[f.change],f.change==='same'?'un':'review'));
      if (c.fact) tags.append(node('span','Source check','found'));
      else if (c.evidence && !n && !c.investigation) tags.append(node('span',extraStatus.pending,'un'));
      if (c.review && release) tags.append(node('span','Review','review'));
      title.append(left,right,tags);
      const more=node('div',null,'detail');
      detail.append(title,more);
      detail.addEventListener('toggle',()=>{if (detail.open && !more.children.length) contents(more,row);});
      out.append(detail);
    }
    el('page').textContent='Page '+(page+1)+' of '+max;
    el('prev').disabled=page===0;
    el('next').disabled=page>=max-1;
  }
  function showProject() {
    const parts=location.hash.slice(1).split('/');
    key=Object.hasOwn(projects,parts[0])?parts[0]:'sshpilot';
    project=projects[key];
    revision=parts[1]==='branch'?'branch':'release';
    release=revision==='release';
    view=project[revision];
    document.title=project.name+' · Architecture and coverage';
    el('projects').replaceChildren(...['sshpilot','flickterm'].map(id=>button(projects[id].name,id===key,()=>{location.hash=id;})));
    el('views').replaceChildren(button('Release',release,()=>{location.hash=key;}),
      button('Default branch',!release,()=>{location.hash=key+'/branch';}));
    el('revision').replaceChildren(node('strong',project.name+' '+(release?project.tag:project.default_branch)),
      link(view.commit.slice(0,10)+' ↗','https://github.com/'+project.repo+'/tree/'+view.commit,true),
      node('span','Checked '+project.observed.replace('T',' ').replace('+00:00',' UTC')));
    counts=view.counts;
    filters=release?statuses:{total:'All matches',review:'Needs review'};
    rows=[]; byNote=new Map();
    const areas=new Map(),cats=new Map();
    for (const f of view.files) for (const c of f.calls) {
      const n=c.note?project.notes[c.note]:null;
      const row={f,c,n,index:[f.path,c.symbol,c.function,c.line,c.rule,f.area,c.evidence,c.fact,c.investigation?.question,automatic.rules[c.fact]?.claim,n?.label,n?.description].join(' ').toLowerCase()};
      rows.push(row);
      if (n) byNote.set(c.note,row);
      areas.set(f.area,1+(areas.get(f.area)||0));
      cats.set(c.category,1+(cats.get(c.category)||0));
    }
    rows.sort((a,b)=>Number(b.c.review)-Number(a.c.review)||Number(!!b.n)-Number(!!a.n));
    const labels = (map,names) => Object.fromEntries([...map].sort(([a],[b])=>a.localeCompare(b)).map(([name,num])=>[name,(names?.[name]||name)+' ('+fmt(num)+')']));
    setOption('area',{'':'All components',...labels(areas)});
    setOption('category',{'':'All operations',...labels(cats,report.categories)});
    setOption('status',{...filters,...extraStatus});
    el('metrics').replaceChildren(...Object.entries(filters).map(([id,title])=>{
      const b=button('',false,()=>{clear(id);el('results').scrollIntoView();});
      b.dataset.kind=id;
      b.append(node('b',fmt(counts[id])),node('span',title));
      return b;
    }));
    el('explain').textContent=(release?
      'Each match is one call site. Undocumented means no walkthrough note. Release investigations and source checks are counted separately. Test links do not prove execution. Review and test counts overlap other categories. ':
      'This is a separate scan of the latest observed branch. Explanations and test links stay with the release. ')+
      'Review flags cover calls in differing files, computed Python open modes and C opens without an explicit write flag.';
    el('walkthrough').hidden=!release || !project.flows.length;
    if (release && project.flows.length) {
      setOption('chooseFlow',Object.fromEntries(project.flows.map((x,i)=>[String(i),x.name])));
      drawFlow();
    }
    drawScope();
    drawComponents();
    displayChecks();
    clear();
    window.scrollTo(0,0);
    if (parts[2]==='evidence') el('automated').scrollIntoView();
    if (parts[2]==='queue') { clear('queue'); el('results').scrollIntoView(); }
    if (/^[a-f0-9]{64}$/.test(parts[2]||'')) {
      el('search').value=parts[2];
      list();
      const record=el('list').querySelector('details');
      if (record) record.open=true;
      else el('list').replaceChildren(node('p','This record is absent from the selected revision. Check the exact commit and the saved evidence JSON.'));
      el('results').scrollIntoView();
    }
  }
  for (const id of ['area','category','status','search']) el(id).addEventListener('input',()=>{page=0;list();});
  el('queue').onclick=()=>{
    const hash='#'+key+'/'+revision+'/queue';
    if(location.hash===hash){clear('queue');el('results').scrollIntoView();}
    else location.hash=hash;
  };
  el('reset').onclick=()=>clear();
  el('prev').onclick=()=>{page--;list();el('results').scrollIntoView();};
  el('next').onclick=()=>{page++;list();el('results').scrollIntoView();};
  el('chooseFlow').onchange=drawFlow;
  el('history').hidden=!report.history;
  window.addEventListener('hashchange',showProject);
  showProject();
})();
