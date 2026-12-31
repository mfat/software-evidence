(() => {
  "use strict";
  const el = id => document.getElementById(id);
  const data = JSON.parse(el("records").textContent);
  const {functions, events, profile, references, coverage} = data;
  const unassigned = new Set(data.unassigned);
  const query = el("query"), kind = el("kind"), detail = el("detail");
  function make(tag, text, className) {
    const element = document.createElement(tag);
    if (text !== undefined) element.textContent = text;
    if (className) element.className = className;
    return element;
  }
  function link(label, href) {
    const element = make("a", label);
    element.href = href;
    return element;
  }
  function source(path, line) {
    const url = data.base + path.split("/").map(encodeURIComponent).join("/");
    return link(path + " · L" + line, url + "#L" + line);
  }
  function refs(fn) {
    const key = fn.name.split(".").pop();
    return Object.hasOwn(references, key) ? references[key] : [];
  }
  function textMatch(text) {
    return text.toLowerCase().replace(/[_./-]+/g, " ");
  }
  const entries = [];
  function add(type, title, path, href, id, gap) {
    entries.push({type, title, path, href, id, gap, terms: textMatch(title + " " + path)});
  }
  profile.features.forEach((feature,i) => add("Workflow", feature.title, "", "#flow-"+i));
  events.forEach((ev,i) => add("Control", ev.control+" · "+ev.signal+" → "+ev.callback,
                               ev.path, "#event-"+i, ev.target, unassigned.has(i)));
  functions.forEach((fn,i) => add("Function", fn.name, fn.path, "#fn-"+i, i));
  let count = 8;
  function search() {
    const words = textMatch(query.value).trim().split(/\s+/);
    const results = entries.filter(r => {
      if (!words.every(word => r.terms.includes(word))) return false;
      switch (kind.value) {
        case "events": return r.type === "Control";
        case "unassigned": return r.gap;
        case "unknown": return r.type === "Control" && r.id === null;
        case "functions": return r.type === "Function";
        case "missing": return r.type === "Function" && !refs(functions[r.id]).length;
        case "measured": return r.type === "Function" && Object.hasOwn(data.measured,r.id);
        default: return true;
      }
    });
    const list = el("list");
    list.replaceChildren();
    for (const r of results.slice(0,count)) {
      const a = link("",r.href);
      const note = r.id === null ? " · unresolved" : "";
      a.append(make("small", r.type + note), make("strong", r.title));
      if (r.path) a.append(make("span",r.path));
      list.append(a);
    }
    el("total").textContent = results.length ?
      "Showing "+Math.min(results.length,count)+" of "+results.length.toLocaleString()+" matches" :
      "No matches in this index. Try a shorter identifier or check the source inventory.";
    el("more").hidden = results.length <= count;
  }
  function listRows(parent, records, render) {
    const list = make("ul","", "scroll");
    for (const row of records) {
      const item = make("li");
      render(item, row);
      list.append(item);
    }
    parent.append(list);
  }
  const externals=new Set(data.external.map(([i,j])=>i+"."+j));
  const evidence=new Map(data.edges.map(([i,j,rule])=>[i+"."+j,rule]));
  function showFunction(i, fromControl) {
    const fn = functions[i], matches = refs(fn);
    detail.append(make("h3", fn.name), source(fn.path,fn.line));
    const file = Object.hasOwn(coverage,fn.path) && coverage[fn.path];
    const observed = file ? file.hit.filter(n => n>fn.line && n<=fn.end).length : 0;
    const missing = file ? file.miss.filter(n => n>fn.line && n<=fn.end).length : 0;
    const note = observed + missing ?
      observed+" lines reached · "+missing+" missed in the source range after the definition line. Nested bodies can overlap." :
      "No body line measurement supplied.";
    detail.append(make("p", note));
    if (fromControl) detail.append(make("p","A handler test alone cannot verify a user interaction.","notice"));
    for (const [anchor, summary] of data.measured[i] || []) {
      detail.append(link("Isolated cases · "+summary, "behavior.html#"+anchor));
    }
    detail.append(make("h3", "Test source · "+matches.length+" name matches"));
    if (!matches.length) detail.append(make("p","No matching call found in indexed test bodies. Coverage remains unknown."));
    else {
      detail.append(make("p","Check each receiver and assertion. Test names and calls alone cannot establish execution."));
      listRows(detail, matches, (li,[test,line,name,marker]) => {
        li.append(make("strong",name), marker ? " · skip or expected-failure marker · " : " · ",
                  source(data.tests[test].path,line));
      });
    }
    const incoming = events.map((ev,j) => [ev,j]).filter(([ev]) => ev.target === i);
    if (incoming.length) {
      detail.append(make("h3","Related controls"));
      listRows(detail, incoming, (li,[ev,j]) =>
        li.append(link(ev.control+" · "+ev.signal+" · L"+ev.line,"#event-"+j)));
    }
    detail.append(make("h3","Which calls appear in this function?"));
    detail.append(make("p","Listed by source line. Conditions, loops and nested expressions affect execution order. Links suggest local definitions or direct imports. Unresolved calls need manual inspection."));
    const ordered = fn.calls.map((row,j)=>[...row,j]).sort((a,b) => a[0]-b[0]);
    if (!ordered.length) detail.append(make("p","No indexed calls in this body."));
    listRows(detail, ordered, (li,[line,name,to,j]) => {
      const key=i+"."+j, rule=evidence.get(key);
      li.append(to === null ? make("code", name+(externals.has(key)?" · probable library":" · unresolved")) : link(name+(rule?" · "+rule:"")+" →","#fn-"+to),
                " · ",source(fn.path,line));
    });
  }
  function input(label, value, multiline) {
    const id = "edit-" + el("criteria").childElementCount;
    const field = make(multiline ? "textarea" : "input");
    field.id = id;
    field.value = value;
    if (multiline) field.rows = 3;
    else field.maxLength = 600;
    const caption = make("label",label);
    caption.htmlFor = id;
    el("criteria").append(caption,field);
    return field;
  }
  const edits = [];
  function edit(feature) {
    const title = input("Workflow name",feature.title,false);
    const criteria = input("Acceptance criteria · one per line",feature.criteria.join("\n"),true);
    edits.push({title,criteria,feature});
  }
  function openEditor() {
    el("editor").open = true;
    el("editor").scrollIntoView();
  }
  function draft(ev) {
    const target = functions[ev.target];
    const start = functions.filter(fn => fn.path === ev.path && fn.line <= ev.line && fn.end >= ev.line)
      .sort((a,b) => (a.end-a.line)-(b.end-b.line))[0];
    if (!start || !target) return;
    const addButton = make("button","Add to a local workflow draft");
    addButton.addEventListener("click", () => {
      const name = ev.control + " · " + ev.signal;
      edit({title:name,criteria:[],event_refs:{"0":ev.id},steps:[
        [ev.path,start.name,ev.line,"Register the control callback."],
        [target.path,target.name,target.line,"Candidate handler. Check the receiver and choose a body line."]
      ]});
      addButton.disabled = true;
      openEditor();
      edits.at(-1).criteria.focus();
    });
    detail.append(addButton);
    const candidates = data.candidates[events.indexOf(ev)];
    if (!candidates.length) return;
    const select = make("select");
    select.setAttribute("aria-label","Choose a candidate effect");
    for (const [effect, path] of candidates) {
      const [line, symbol] = data.endpoints[effect];
      select.append(make("option", symbol+" · "+functions[path.at(-1)].path+":"+line));
    }
    const include = make("button","Draft path to this effect");
    include.addEventListener("click", () => {
      const [effect, path] = candidates[select.selectedIndex];
      const [line, symbol] = data.endpoints[effect];
      const steps = [[ev.path,start.name,ev.line,"Register the control callback."]];
      path.forEach((id,j) => {
        const owner = functions[id];
        const call = j+1 < path.length ? owner.calls.find(c => c[2]===path[j+1]) : null;
        steps.push([owner.path,owner.name,call ? call[0] : line,
          call ? "Candidate call. Verify the receiver and branch." : "Check the operation and its actual outcome."]);
      });
      edit({title:(ev.control+" → "+symbol).slice(0,600),criteria:[],event_refs:{"0":ev.id},steps});
      openEditor();
      edits.at(-1).criteria.focus();
    });
    detail.append(select,include);
  }
  el("goal").value = profile.goal;
  profile.features.forEach(edit);
  el("save").addEventListener("click", () => {
    const output = {...profile, goal:el("goal").value.trim(), features:edits.map(({title,criteria,feature}) =>
      ({...feature, title:title.value.trim(), criteria:criteria.value.split("\n").map(x => x.trim()).filter(Boolean)}))};
    const valid = text => text && text.length <= 600 && !/[\u0000-\u001f\u007f]/.test(text);
    if (!valid(output.goal) || output.features.some(f => !valid(f.title) || !f.criteria.length || !f.criteria.every(valid))) {
      el("message").textContent = "Enter a purpose, workflow names and at least one criterion per workflow. Use up to 600 characters per line.";
      return;
    }
    const blob = new Blob([JSON.stringify(output,null,2)+"\n"],{type:"application/json"});
    const a = link("Save draft", URL.createObjectURL(blob));
    a.download = data.filename;
    a.click();
    setTimeout(() => URL.revokeObjectURL(a.href),1000);
    el("message").textContent = "Draft prepared. The published evidence is unchanged.";
  });
  el("gaps").addEventListener("click", () => {
    kind.value = "unassigned";
    query.value = "";
    count = 8;
    search();
    location.hash = "browse";
    query.focus();
  });
  el("editor").hidden = false;
  el("gaps").hidden = !unassigned.size;
  function navigate() {
    const hash = location.hash;
    const match = /^#(flow|fn|event)-(\d+)$/.exec(hash);
    if (!match) {
      if (/^#(trigger|op)-[0-9]+$/.test(hash)) {
        const node = el(hash.slice(1));
        if (node) {
          node.parentElement.open = true;
          node.open = true;
          node.scrollIntoView();
        }
      }
      detail.hidden = true;
      return;
    }
    const type = match[1], i = Number(match[2]);
    if (type === "flow") {
      const row = el("flow-"+i);
      if (row) {
        row.open = true;
        row.querySelector("summary").focus({preventScroll:true});
        row.scrollIntoView();
      }
      return;
    }
    if (type === "event" ? !events[i] : !functions[i]) return;
    detail.hidden = false;
    detail.replaceChildren(link("↑ Back to search", "#browse"));
    if (type === "event") {
      const ev = events[i];
      detail.append(make("h3",ev.control+" · "+ev.signal+" → "+ev.callback),source(ev.path,ev.line), make("code", ev.id));
      detail.append(link("Follow possible effects", "#trigger-"+i));
      if (ev.target === null) {
        detail.append(make("p","Unresolved callback. Inspect this registration before assigning a handler.","notice"));
      } else {
        detail.append(make("p","Suggested check · Trigger the control once, observe the intended outcome, then repeat with invalid input or cancellation. Check that no unintended action occurs."));
        draft(ev);
        showFunction(ev.target,true);
      }
    } else showFunction(i,false);
    detail.focus({preventScroll:true});
    detail.scrollIntoView();
  }
  query.addEventListener("input", () => { count = 8; search(); });
  kind.addEventListener("change", () => { count = 8; search(); });
  el("more").addEventListener("click", () => { count += 24; search(); });
  window.addEventListener("hashchange", navigate);
  document.addEventListener("click", ev => {
    const a = ev.target.closest("a");
    if (a && a.hash && a.getAttribute("href") === location.hash) navigate();
  });
  el("finder").hidden = false;
  search();
  navigate();
})();
