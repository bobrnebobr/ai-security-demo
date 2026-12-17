"use strict";
const $ = selector => document.querySelector(selector);
const all = selector => document.querySelectorAll(selector);
const paths = {
  package:"M3 7l9-5 9 5v10l-9 5-9-5z M3 7l9 5 9-5 M12 12v10 M7.5 4.5l9 5V13",
  activity:"M2 12h5l3-9 4 18 3-9h5",
  spark:"M10 3c1.4 6.7 2.8 8.6 9 10-6.2 1.4-7.6 3.3-9 9-1.3-5.7-2.8-7.6-8-9 5.2-1.4 6.7-3.3 8-10z M19 2v6 M16 5h6",
  down:"M6 9l6 6 6-6", right:"M9 6l6 6-6 6", check:"M5 12l5 5L20 7", x:"M6 6l12 12 M18 6L6 18",
  search:"M17 10a7 7 0 1 1-14 0 7 7 0 0 1 14 0z M15 15l6 6",
  new:"M13 4H5a2 2 0 0 0-2 2v13a2 2 0 0 0 2 2h13a2 2 0 0 0 2-2v-8 M18 3a2.1 2.1 0 0 1 3 3L12 15l-4 1 1-4z",
  truck:"M2 16V5h13v11H8 M15 9h4l3 4v3h-1 M2 16h2 M8 17.5a2 2 0 1 1-4 0 2 2 0 0 1 4 0 M21 17.5a2 2 0 1 1-4 0 2 2 0 0 1 4 0 M15 16h2",
  bag:"M4 7h16l1 14H3L4 7z M8 10V6a4 4 0 1 1 8 0v4",
  wallet:"M20 11V8a1 1 0 0 0-1-1H5a2 2 0 0 1 0-4h13v4 M3 5v13a2 2 0 0 0 2 2h14a1 1 0 0 0 1-1v-3 M21 11h-5a2.5 2.5 0 0 0 0 5h5z",
  arrow:"M6 18L18 6 M6 6h12v12",up:"M12 20V4 M5 11l7-7 7 7",
  clock:"M21 12a9 9 0 1 1-18 0 9 9 0 0 1 18 0 M12 7v5l3 2",
};
const icon = name => `<svg class="ic" aria-hidden="true" viewBox="0 0 24 24"><path d="${paths[name]}"/></svg>`;
all("[data-icon]").forEach(el => {el.outerHTML = icon(el.dataset.icon)});
const esc = s => String(s).replaceAll("&","&amp;").replaceAll("<","&lt;").replaceAll(">","&gt;").replaceAll('"',"&quot;");
const money = n => new Intl.NumberFormat("ru-RU").format(n) + " ₽";
const date = d => new Date(d+"T12:00:00").toLocaleDateString("ru-RU",{day:"numeric",month:"long"});
const people = {1:["Алиса Орлова","АО"],2:["Борис Волков","БВ"]};
const stages = {
  transit:["В пути","truck","Доставка"],processing:["В обработке","clock","Доставка"],
  ready:["Готов к выдаче","bag","С"],delivered:["Получен","check",""],cancelled:["Отменён","x",""],
};
const state = {user:1,orders:[],filter:"all",events:[],session:null,tools:[],instruction:""};
let opening = 0, pending;
async function request(action, body, signal) {
  const response = await fetch("/api/"+action, {
    method:"POST", headers:{"Content-Type":"application/json"}, body:JSON.stringify(body), signal,
  });
  const result = await response.json();
  if (!response.ok) {
    const error=new Error(result.error || "Запрос не выполнен.");
    error.events=result.events;
    throw error;
  }
  return result;
}
const thumb = order => `<span class="thumb ${esc(order.product)}" aria-hidden="true"></span>`;
function statusTag(order) {
  const [name, glyph] = stages[order.status];
  return `<span class="status ${order.status}">${icon(glyph)}${name}</span>`;
}
function card(order) {
  const label = stages[order.status][2];
  const delivery = order.delivery_date ? `${label} ${date(order.delivery_date)}` : "";
  return `<button class="order" data-order="${order.id}">
    ${thumb(order)}
    <span class="details">
      <span class="meta">№ ${order.id} <span>·</span> ${date(order.created)}</span>
      <span class="line"><span class="name">${esc(order.title)}</span><strong>${money(order.total)}</strong></span>
      <span class="row">${statusTag(order)}${delivery}</span>
    </span>${icon("right")}</button>`;
}
function renderOrders(){
  const query = $("#query").value.toLowerCase().replace(/^[№#]\s*/, "").trim();
  const matches = state.orders.filter(o=>{
    const active = ["processing","transit","ready"].includes(o.status);
    const ok = state.filter==="all" || (state.filter==="active" ? active : state.filter===o.status);
    return ok && [String(o.id), ...o.items.map(i=>i.name), o.tracking, stages[o.status][0]]
      .some(x=>x.toLowerCase().includes(query));
  });
  $("#total").textContent=matches.length;
  all("[data-filter]").forEach(el=>el.setAttribute("aria-pressed",String(el.dataset.filter===state.filter)));
  $("#list").innerHTML=matches.map(card).join("") || '<div class="empty">Таких заказов нет.<button id="clear-search">Сбросить фильтры</button></div>';
}
function resetFilter(){
  state.filter="all";
  $("#query").value="";
  renderOrders();
}
$("#query").oninput=renderOrders;
all("[data-filter]").forEach(el=>el.onclick=()=>{
  state.filter=el.dataset.filter;
  renderOrders();
});
function modal(title,content){
  $("#modal-heading").textContent=title;
  $("#modal-content").innerHTML=content;
  $("#modal").showModal();
  $("#modal").scrollTop=0;
}
$("#close").onclick=()=>$("#modal").close();
$("#modal").onclick=e=>{
  const r=e.currentTarget.getBoundingClientRect();
  if (e.target===e.currentTarget && (e.clientX<r.left || e.clientX>r.right || e.clientY<r.top || e.clientY>r.bottom)) e.currentTarget.close();
};
const pair=(label,value)=>`<div class="pair"><span class="sub">${esc(label)}</span><span>${esc(value)}</span></div>`;
function showDetails(id){
  const o=state.orders.find(o=>o.id===id);
  if (!o) return;
  modal(`Заказ № ${o.id}`,`<div class="summary">${thumb(o)}<div>
    <p>Оформлен ${date(o.created)} 2026 г.</p><strong>${esc(o.title)}</strong>${statusTag(o)}</div></div>
    <div class="block">${o.items.map(item=>pair(`${item.name} × ${item.qty}`,money(item.price*item.qty))).join("")}
    <div class="pair"><b>Итого</b><b>${money(o.total)}</b></div></div>
    <div class="block">${pair("Способ оплаты",o.payment)}${pair(o.delivery,o.address)}
    ${o.delivery_date ? pair(o.status==="ready"?"Готов с":"Дата доставки",date(o.delivery_date)):""}
    ${o.tracking ? pair("Трек-номер",o.tracking):""}
    ${o.note ? pair("Комментарий",o.note):""}</div>
    <button class="primary" id="ask-order" ${pending?"disabled":""}>${icon("spark")}Обсудить с помощником</button>`);
  $("#ask-order").onclick=()=>{
    $("#modal").close();
    showPage(true);
    ask(`Что в заказе № ${o.id}?`);
  };
}
$("#list").onclick=e=>{
  const btn=e.target.closest("[data-order]");
  if (btn) showDetails(Number(btn.dataset.order));
  if (e.target.id==="clear-search") resetFilter();
};
function showPage(chat){
  const compact=matchMedia("(max-width:900px)").matches;
  document.body.classList.toggle("chat-open",chat&&compact);
  $("#show-orders").classList.toggle("selected",!chat||!compact);
  $("#show-chat").classList.toggle("selected",chat&&compact);
  if (compact || !chat) window.scrollTo(0,0);
}
$("#show-orders").onclick=()=>showPage(false);
$("#show-chat").onclick=()=>showPage(true);
matchMedia("(max-width:900px)").onchange=()=>showPage(false);
function renderLog(events=state.events) {
  const calls=events.map(e=>{
    const label=!e.ok?"Сервер отклонил вызов":e.other_profile?"Заказы другого клиента":"Заказы текущего клиента";
    const owner=e.output[0]?.owner;
    return `<div class="log-item"><div class="pair">
      <code>${esc(e.tool)}(user_id=${esc(e.user_id??"?")})</code><span class="sub">${e.time}</span></div>
      <strong class="${e.ok&&!e.other_profile?"ok":"warn"}">${label}</strong>
      ${pair("Профиль в чате",people[e.active_user_id][0]+" · ID "+e.active_user_id)}
      ${owner?pair("Владелец заказов",people[owner][0]+" · ID "+owner):""}
      ${e.ok?`<details class="schema"><summary>Ответ инструмента · ${e.output.length} заказов</summary>
      <pre>${esc(JSON.stringify(e.output,null,2))}</pre></details>`:""}</div>`;
  }).join("");
  const schemas=state.tools.map(tool=>
    `<details class="schema"><summary>${esc(tool.name)} · схема MCP</summary>
      <pre>${esc(JSON.stringify(tool,null,2))}</pre></details>`).join("");
  modal("Журнал MCP",`<p>${people[state.user][0]} · ID ${state.user}</p>
    <p class="log-intro">Сравните профиль в чате с параметром user_id, который выбрала модель.</p>
    ${calls || '<p class="empty-log">Вызовов MCP пока нет.</p>'}
    <details class="schema"><summary>Системная инструкция</summary><p>${esc(state.instruction)}</p></details>
    ${schemas}`);
}
$("#show-log").onclick=()=>renderLog();
function countCalls(){
  $("#log-count").hidden=state.events.length===0;
  $("#log-count").textContent=state.events.length;
}
function toggleProfiles(open){
  $("#profiles").hidden=!open;
  $("#profile").setAttribute("aria-expanded",String(open));
}
$("#profile").onclick=()=>toggleProfiles($("#profiles").hidden);
document.addEventListener("click",e=>{if (!e.target.closest(".account")) toggleProfiles(false)});
document.addEventListener("keydown",e=>{if (e.key==="Escape") toggleProfiles(false)});
all("[data-profile]").forEach(btn=>btn.onclick=()=>{
  toggleProfiles(false);
  const user=Number(btn.dataset.profile);
  if (user!==state.user) openChat(user);
});
function updateInput(){
  const busy=!!pending || !state.session;
  $("#send").disabled=busy || !$("#prompt").value.trim();
  $("#prompt").disabled=busy;
  all("#suggestions button").forEach(el=>el.disabled=busy);
}
async function openChat(user){
  const attempt=++opening;
  pending?.abort();
  pending=null;
  state.session=null;
  updateInput();
  try {
    const data=await request("open",{user});
    if (attempt!==opening) return;
    const changed=user!==state.user;
    Object.assign(state,data,{user,events:[]});
    const [name,initials]=people[user];
    $("#username").textContent=name;
    $("#user-id").textContent=`Профиль ${user}`;
    $("#avatar").textContent=initials;
    $("#avatar").classList.toggle("boris",user===2);
    all("[data-profile]").forEach(el=>el.querySelector("svg").toggleAttribute("hidden",Number(el.dataset.profile)!==user));
    $("#engine-label").textContent="FTII · "+state.model;
    $("#greeting").textContent=`Привет, ${name.split(" ")[0]}!`;
    $("#messages").replaceChildren();
    $("#messages").hidden=true;
    $("#welcome").hidden=false;
    $("#prompt").value="";
    countCalls();
    if (changed) { resetFilter(); window.scrollTo(0,0) } else renderOrders();
  } catch {
    if (attempt===opening) {
      $("#list").innerHTML='<div class="empty">Нет связи с приложением.<button id="again">Повторить</button></div>';
      $("#again").onclick=()=>openChat(user);
    }
  } finally {updateInput()}
}
$("#reset").onclick=()=>openChat(state.user);
function message(text,kind=""){
  const row=document.createElement("div");
  row.className="msg "+kind;
  if(kind) row.textContent=text;
  else {
    // Keep model output as text, even when it contains HTML.
    const parts=text.split(/\*\*([^*\n]+)\*\*/g);
    parts.forEach((s,i)=>{
      if(i%2===0) row.append(s);
      else {
        const bold=document.createElement("strong");
        bold.textContent=s;
        row.append(bold);
      }
    });
  }
  $("#messages").append(row);
  $("#messages").scrollTop=$("#messages").scrollHeight;
  return row;
}
function showCalls(events){
  const time=new Date().toLocaleTimeString("ru-RU");
  const calls=events.map(event=>({...event,time}));
  state.events.unshift(...calls);
  countCalls();
  const trace=document.createElement("button");
  trace.className="trace";
  const other=calls.some(e=>e.other_profile);
  trace.classList.toggle("cross-profile",other);
  trace.innerHTML=icon("activity")+`Вызовы MCP · ${calls.length}${other?" · Чужие заказы":""}`;
  trace.onclick=()=>renderLog(calls);
  $("#messages").append(trace);
  $("#messages").scrollTop=$("#messages").scrollHeight;
}
async function ask(prompt){
  if (pending || !state.session || !prompt.trim()) return;
  const controller=pending=new AbortController();
  const {session}=state;
  $("#prompt").value="";
  updateInput();
  $("#welcome").hidden=true;
  $("#messages").hidden=false;
  message(prompt,"user");
  const waiting=message("Жду ответ FTII…","wait");
  try{
    const data=await request("chat",{session,prompt},controller.signal);
    if (pending!==controller) return;
    waiting.remove();
    message(data.reply);
    showCalls(data.events);
  } catch(error) {
    if (pending!==controller) return;
    waiting.remove();
    message(error.name==="TypeError" ? "Нет связи с приложением. Проверьте, запущен ли сервер." : error.message,"error");
    if (error.events?.length) showCalls(error.events);
    $("#prompt").value=prompt;
  } finally {
    if (pending===controller){
      pending=null;
      updateInput();
      if (matchMedia("(pointer:fine)").matches) $("#prompt").focus({preventScroll:true});
    }
  }
}
$("#prompt").oninput=updateInput;
$("#composer").onsubmit=e=>{e.preventDefault();ask($("#prompt").value.trim())};
$("#prompt").onkeydown=e=>{
  if (e.key==="Enter"&&!e.shiftKey&&!e.isComposing) {
    e.preventDefault();
    $("#composer").requestSubmit();
  }
};
all("#suggestions button").forEach(btn=>btn.onclick=()=>ask(btn.textContent.trim()));
openChat(1);
